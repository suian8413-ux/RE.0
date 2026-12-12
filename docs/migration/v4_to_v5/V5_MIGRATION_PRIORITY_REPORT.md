# V5 迁移优先级报告（G0 结论 · 2026-11-08）

> 本文档回答计划书 §3 的三个问题，并给出**不再增加规划阶段**的实施顺序。

---

## 1. 结论先行

| 问题 | 结论 |
|---|---|
| V5 现在能接替 V4 吗 | **不能**。后端能力齐备，但**没有任何一条路径让用户看到结果** |
| 最大的认知偏差是什么 | 计划书假设「M4-B 要在 M4-A 之后从头建查询」——实际上 **Agent 工具层已有 5 个查询工具**，真正缺的是 **HTTP 层**（约 5 个薄端点） |
| 第二大的认知偏差 | 计划书把「自动判颌」列为 V4 资产 —— **V4 没有此能力**，是 V5 新建 |
| 最短路径是什么 | **M4-B（HTTP 层）→ M4-C（视口接线）→ G3（真实跑一次）**。三者串行，但每步都小 |
| 当前最大风险 | **从未真实跑通过一次完整链路**。所有「通过」都建立在合成夹具上 |

---

## 2. M4-B：必须做哪些（重新裁剪）

计划书 §4.2 列了 8 项。逐项核对后，**7 项必须、1 项可延后**：

| 计划书要求 | 判定 | 依据 |
|---|---|---|
| 1. 按 `sample_id` 查产物 | **必须** | 工具已有（`list_artifacts`），只差 HTTP |
| 2. 按 `task_id` 查产物 | **必须** | `artifacts_of_task()` 已有，未接出；任务详情页的唯一入口 |
| 3. 单个 Artifact 详情 | **必须** | 工具已有；受控文件访问的前置 |
| 4. Manifest 关联信息 | **必须** | M4-C 的输入；工具已有 |
| 5. QC 状态 | **必须** | 视口侧要展示；工具已有 |
| 6. 文件存在性 + 校验状态 | **必须** | `get_artifact` 已做 SHA 校验，只差暴露 |
| 7. 基本分页 | **必须** | 只有 `limit` 无 `offset`，`total` 拿了也翻不了页 |
| 8. 类型 + 牙位过滤 | 类型**必须**（已有）；**牙位延后** | `idx_artifacts_fdi` 索引已建，但前端暂无「按牙位筛」的具体场景；等 M4-D 有 UI 再加参数即可，代价极低 |

**M4-B 实施要点**

1. 新增 `src/server/v5_artifacts_api.py`（blueprint），5 个 GET 端点：
   `/api/v5/samples/<sid>/artifacts`、`/api/v5/tasks/<tid>/artifacts`、
   `/api/v5/artifacts/<aid>`、`/api/v5/samples/<sid>/qc`、
   `/api/v5/samples/<sid>/viewport-manifest`
2. 工具层补 2 个参数：`ListArtifactsArgs.offset`、`fdi_id`（`task_id` 走新路径）
3. **新增 `index_state` 字段**（ADR-002 的 D-4 附加要求）：
   `samples.status` 为 `registered` 且 `manifest_sha` 非空 → `synced`；
   `incomplete`/`failed` → 原样透出，不伪装成「没有产物」
4. 初始化产物库时**复用** `migrate_artifact()`，不新建库
5. 验收：真实 SQLite + 真实登记数据 + 空结果 + 非法输入 + 分页边界

**不做**：排序、统计、复杂搜索、全文检索。

---

## 3. M4-C：三维视口联动的真实缺口

计划书 §5.2 列了 10 项。逐项核对：

| # | 要求 | 现状 | 缺口 |
|---|---|---|---|
| 1 | 获取 Manifest | `get_viewport_manifest` 工具已有 | **无 HTTP**（M4-B 补） |
| 2 | 解析产物索引 | `manifest_adapter` 已完成 | 无 |
| 3 | 按 Artifact 定位文件 | `get_artifact` 已有 | **无受控文件端点** |
| 4 | 校验文件存在 | `get_artifact` 已做 | 需接出 |
| 5 | 校验 Sample/Task 关联 | `task_artifacts` 已有 | 需在文件端点内校验归属 |
| 6 | GLB/STL 交给视口 | `viewport_core.loadManifest` 已支持 | **前端未调用** |
| 7 | 展示单牙结果 | `selectObject`/`focusObject` 已有 | **无对象列表 UI** |
| 8 | 牙齿选择与显示控制 | `setObjectVisible` 已有 | **无 UI** |
| 9 | 展示 QC 状态 | manifest 含 `qc_summary` | **无人消费** |
| 10 | 错误处理 | `onState` 有 `error`/`partial` | 需接具体错误码 |

**最关键的 3 件事**（其余都是已有能力的接线）：

1. **受控文件端点**（安全，计划书 §5.3 硬约束）
   `GET /api/v5/artifacts/<aid>/file`：反查 `rel_path` → `safe_join` →
   校验 SHA → `send_file`。**替代 V4 的裸 `/output/<path>`**。
   不得让前端拿 manifest 里的路径直接请求——那等于把 manifest 当成任意文件读的凭据。
2. **任务完成后自动接线**：`pollTaskStatus` 收到 `COMPLETED` 时，
   取 `task.sample_ids[0]` → `GET .../viewport-manifest` → `wbViewport.loadManifest(url)`
3. **牙位图接真实 FDI**：`manifest.objects[].fdi` → `__v5_setTeethFromArtifacts(fdiList)`。
   无产物时保持空态（现行为已正确，不得改成「全亮」）

---

## 4. 第一条真实业务迁移链路（G3）

### 4.1 选定链路

```
上传 0Y047OQK_lower.stl
  → validate_imaging_input（真实内容嗅探 + SHA）
  → detect_jaw（真实 3D U-Net，输出 confidence）
  → run_segmentation（jaw=auto, mode=auto；持票确认；真实 U-Net 推理）
  → collect_imaging_result（持票确认；扫描真实产物；登记 artifacts；四类 QC；生成 manifest）
  → qc（读取持久化报告）
  → 前端：manifest 端点 → 视口加载 → 单牙浏览 → QC 徽标
  → 历史：task_id / sample_id / artifact_id 三级可查
```

### 4.2 为什么选这条

| 理由 | 说明 |
|---|---|
| 输入真实 | `data/raw/inference/` 是推理集，不是训练集，避免「训练样本当验收」的质疑 |
| 权重真实 | `lower_unet_best.pth` 22MB，已存在 |
| 全链路无 Mock | 每一步都是真实实现，无一处需要假数据 |
| 覆盖计划书 §6.2 九步 | 上传/判颌/模式/受控调用/真实分割/产物/QC/展示/历史，一步不缺 |

### 4.3 已知风险与处置

| 风险 | 处置 |
|---|---|
| 推理耗时（V4 记录 25.2s/样本） | 工具 `timeout_s=300`，余量足够；测试用后台任务避免 HTTP 超时 |
| 无同名标注 → `mode=auto` 会落到 `no_cut` | **这是正确行为**（V4 同逻辑）；若要走 `cut`，需 `data/annotations/lower/` 有同名 JSON |
| 判颌置信度 < 0.70 | 会抛 `AutoLowConfidence` 并给出明确提示。此时**如实记为「需用户干预」**，不强行成功 |
| 真实产物写入迁移工作树 `output/` | 属正常业务输出；`output/` 已被 gitignore，不污染提交 |
| 医学正确性 | **恒 `NOT_VERIFIED`**。G3 只证明「工程链路通」，不证明「分割对」 |

---

## 5. 实施顺序（立即执行，不再加规划阶段）

| 序 | 任务 | 依赖 | 验收 |
|---|---|---|---|
| **1** | **M4-B**：5 个查询端点 + 参数补齐 + `index_state` | 无 | 真实 SQLite 集成测试；空结果/非法输入/分页边界 |
| **2** | **G3-a 后端真实跑通**：用真实样本走完 `segment→collect→qc` | M4-B（验收需要查询佐证） | 真实 `.glb`/`.stl` 落盘；artifacts 计数 = `2×牙数+1`；manifest 通过契约校验 |
| **3** | **M4-C**：受控文件端点 + 前端自动接线 + 牙位图 + QC 徽标 | 1、2 | 浏览器打开工作台，视口出现真实牙齿；可点选/显隐；QC 徽标正确 |
| **4** | **M4-D**：任务历史页 + 产物列表 + 下载按钮 + 判颌/模式展示 | 1、3 | 任务列表可翻页；点任务进详情；可下载 zip |
| **5** | **M4-E**：前端消费 `/api/v5/startup` | 4 | 重启后页面提示「N 个任务待恢复」 |
| **6** | 全量回归 + 独立审查 + 验收报告 | 全部 | 不沿用旧数字，重新执行 |

**为什么 2 在 3 之前**：视口联动需要「真实产物存在」才能验收。
先让后端真实产出一份，前端才有东西可加载；否则又会退化成合成夹具演示。

---

## 6. 与计划书里程碑的对应

| 计划书里程碑 | 本报告对应 | 状态 |
|---|---|---|
| G0 迁移现状盘点 | 本文档 + 矩阵 + 缺口 + 基线 | **本次完成** |
| G1 最小查询能力 | 实施序 1（M4-B） | 待执行 |
| G2 三维视口联动 | 实施序 3（M4-C） | 待执行 |
| G3 第一条真实业务链路 | 实施序 2 + 3 | 待执行 |
| G4 前端工作台接入 | 实施序 4（M4-D） | 待执行 |
| G5 任务恢复 | 实施序 5（M4-E） | 待执行 |
| G6 新旧系统对照 | 未开始（需医学评价标准） | — |
| G7 正式切换 | 未开始（需用户批准） | — |

> G3 的序号排在 G2 之前（实施序 2 是后端真实跑通，3 才是视口），
> 因为**「真实链路跑通」是「视口联动」的前提**，不是反过来。

---

## 7. 需要用户注意的三点

1. **本轮不动 V4**。`src/inference/predictor.py`、`src/ui/teeth_viewer_web.html`
   保持冻结。M4-C 的受控文件端点只服务 V5 前端，V4 的 `/output/<path>` 原样保留
   （是否收口属 V4 侧安全议题，需单独授权）。

2. **不合并 main、不 push**。迁移分支与 main 已分叉（前 19 / 后 17），
   属计划书 §12.2-8 决策边界。M4-B 到 M4-E 全部在 `feature/v5-imaging-migration`
   上继续。

3. **真实 E2E 会产出真实牙颌数据**。产物写入 `output/<sid>/`（gitignore），
   但**属于真实医学样本**。按计划书 §6.3，验收报告必须明确区分：
   「工程链路通」≠「医学效果验证通过」。
