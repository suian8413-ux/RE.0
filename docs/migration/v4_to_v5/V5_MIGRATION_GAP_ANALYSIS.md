# V5 迁移缺口分析（G0 · 2026-11-08）

> 只写**真实缺口**：每条给出触发它的代码事实与影响面。
> 已被现有实现覆盖的，明确写「不需要新建」，避免重复建设。

---

## 1. 缺口全景

```
                       ┌──────────────────────────────┐
                       │ 后端 Agent 链路：已完整        │
                       │ segment→collect→qc→export     │
                       │ （M3-C 已交付）                │
                       └───────────────┬──────────────┘
                                       │  缺 ①：没有对外查询/交付层
                       ┌───────────────▼──────────────┐
                       │ HTTP 查询层：完全缺失          │  ← M4-B
                       │ 0 个 artifacts/qc/manifest 端点│
                       └───────────────┬──────────────┘
                                       │  缺 ②：前端拿不到数据
                       ┌───────────────▼──────────────┐
                       │ 前端消费：视口空转 / 牙位图空   │  ← M4-C
                       │ 任务页 12 行占位               │  ← M4-D
                       └───────────────┬──────────────┘
                                       │  缺 ③：从未真实跑通一次
                       ┌───────────────▼──────────────┐
                       │ 真实 E2E：0 次                 │  ← G3
                       │ 迁移工作树 output/ 无真实产物   │
                       └──────────────────────────────┘
```

---

## 2. 缺口 ①：HTTP 查询/交付层（阻塞 M4-C / M4-D / G3 验收）

### 2.1 事实

| 检查 | 结果 |
|---|---|
| `grep -c "artifacts" src/server/v5_agent_api.py` | **0** `[实测]` |
| V5 blueprint 路由清单（11 个） | `chat` / `files` / `sessions` / `messages` / `plans` / `capabilities` / `health` / `startup` / `/v5/` ×3 —— **无一是产物查询** `[实测]` |
| `grep -c "artifacts\|viewport_manifest" src/ui/v5/pages/workbench.html` | **0** `[实测]` |
| `api_client.js` 方法清单 | `chat`/`sessions`/`uploadFiles`/`messages`/`plan`/`capabilities`/`health`/`tasks`/`task`/`taskEvents`/`cancelTask`/`files` —— **无 artifacts** `[实测]` |

**结论**：V5 后端的查询能力全部封装在 **Agent 工具层**（供 LLM 调用），
**没有任何一条路径供浏览器直接查询**。这不是「工具不好用」，是「前端根本调不到」。

### 2.2 已具备、不需要重建的部分

| 能力 | 已有实现 | 说明 |
|---|---|---|
| 按 sample 查产物 | `imaging_tools.py:345` `list_artifacts`；`artifacts.py` `records(sample_id)` | 可直接复用 |
| 单产物详情 + 文件校验 | `imaging_tools.py:358` `get_artifact`（存在性 + SHA-256） | 可直接复用 |
| 按 task 查产物 | `context/store.py:331` `artifacts_of_task(task_id)` | **已有，但未接到工具/HTTP** |
| 样本反查任务 | `context/store.py:338` `tasks_of_sample(sample_id)` | 注释即写「M4-B 详情页用」 |
| QC 查询 | `imaging_tools.py:387` `get_qc_report` | 可直接复用 |
| Manifest 读取 + 契约校验 | `imaging_tools.py:410` `get_viewport_manifest` | 可直接复用 |

> **M4-B 不需要新建数据模型、不需要新库、不需要 ORM。** 计划书 §4.3 的
> 「复用 M4-A 数据模型」是成立的：`artifacts`(v1) / `samples`(v2) / 索引(v3) /
> `task_artifacts`(事实库 v5) 全部就位。

### 2.3 三个真实参数缺口

| 缺口 | 现状 | 影响 |
|---|---|---|
| `task_id` 过滤 | `ListArtifactsArgs` 只有 `sample_id`/`kind`/`limit`（`imaging_tools.py:77-81`） | 计划书 §4.2-1 明确要求「根据 task_id 查询产物」，当前不可达 |
| `offset` 分页 | 只有 `limit`（`ge=1, le=1000`），无偏移 | 计划书 §4.2-7「基本分页」无法实现；`total` 有返回但取不到第二页 |
| `fdi_id` 过滤 | 无该参数 | 计划书 §4.2-8「牙齿编号过滤」缺失；v3 索引 `idx_artifacts_fdi` 已建但没人用 |

### 2.4 跨库一致性（ADR-002 的附加要求）

`samples`（派生库）与 `task_artifacts`（事实库）分属两个 SQLite。
D-4 决策要求：**查询时必须标记索引同步状态，未完成索引的样本不得假装完整登记**。

现状：`src/imaging/reconcile.py` 有三级事实源合并逻辑，但**没有任何查询路径
把「索引是否同步」暴露给调用方**。M4-B 必须补一个字段（如
`index_state: synced|pending|stale`），否则前端会把「还没扫完」当成「没有产物」。

### 2.5 M4-B 最小交付清单

| # | 端点 | 复用 | 新增 |
|---|---|---|---|
| 1 | `GET /api/v5/samples/<sid>/artifacts` | `list_artifacts` | `offset`、`fdi_id`、`index_state` |
| 2 | `GET /api/v5/tasks/<tid>/artifacts` | `artifacts_of_task` | 新工具方法/直连 store |
| 3 | `GET /api/v5/artifacts/<aid>` | `get_artifact` | 无（原样暴露） |
| 4 | `GET /api/v5/samples/<sid>/qc` | `get_qc_report` | 无 |
| 5 | `GET /api/v5/samples/<sid>/viewport-manifest` | `get_viewport_manifest` | 无 |

**不做**：排序、统计、复杂搜索、全文检索（计划书 §4.2 明确「根据实际前端需求决定」）。

---

## 3. 缺口 ②：三维视口联动（M4-C）

### 3.1 事实：组件是好的，接线是断的

| 检查 | 结果 |
|---|---|
| `viewport_core.js` 能力 | 真实 WebGL：`loadManifest`(276)、`selectObject`(341)、`focusObject`(360)、`setObjectVisible`(350)、`screenshot`(379)、`getObjectList`(384) `[读码]` |
| `workbench.html:529` | `const vpSource = ?manifest || window.RE0_VIEWPORT_MANIFEST || meta[...]` —— **三个来源全是外部注入** `[实测]` |
| `workbench.html:531` | `if (vpSource) { loadManifest(...) }` —— 无注入则**永不加载** `[实测]` |
| `viewer.html:126` | 自述「尚未接入影像数据来源…当前为真实空视口，未加载任何模型」 `[实测]` |
| 牙位图 | `renderTeeth()` 启动时无参调用（= `null`）；`window.__v5_setTeethFromArtifacts` 定义了但**无人调用** `[实测]` |
| QC 展示 | 视口侧无任何 `qc_summary` 消费者 `[实测]` |

### 3.2 安全缺口（计划书 §5.3 的核心约束）

`manifest.objects[].url` 目前形如 `/output/<sid>/tooth_31.glb`，由
`build_viewport_manifest` 的 `_safe_url()` 保证「相对、无 `..`、无盘符」。
**但该 URL 指向的是 V4 的裸静态路由**：

```python
# src/server/app.py:1263
@app.route("/output/<path:filepath>")
def serve_output(filepath):
    return send_from_directory(OUTPUT_DIR, filepath)   # 无鉴权、无登记校验
```

`send_from_directory` 只防目录穿越，**不校验**：
- 该文件是否在 `artifacts` 表登记过
- 该文件是否属于当前会话/样本
- 该文件 SHA 是否与登记一致

计划书 §5.3 明确：「Manifest 不能被当作可信任的任意文件路径来源，必须由后端
经过校验后提供受控访问能力」。**当前实现不满足**——manifest 里的 URL 一旦被
篡改（或攻击者手工构造），前端就会去请求任意 `output/` 下的文件。

**M4-C 必须新增受控文件端点**：按 `artifact_id` 取文件，后端反查登记表 +
校验 SHA + 限定样本归属，而不是让前端拿路径直接取。

### 3.3 M4-C 最小交付清单

| # | 项 | 说明 |
|---|---|---|
| 1 | manifest 端点 | 复用缺口 ① 的第 5 项 |
| 2 | **受控产物文件端点** | `GET /api/v5/artifacts/<aid>/file`：反查 rel_path → `safe_join` → 校验 SHA → `send_file`。**不暴露任意路径** |
| 3 | 前端自动接线 | 任务 `COMPLETED` 后（`pollTaskStatus` 已有钩子）用 `task.sample_ids[0]` 取 manifest → `wbViewport.loadManifest(url)` |
| 4 | 牙位图接真实 FDI | 从 `manifest.objects[].fdi` 取，调 `__v5_setTeethFromArtifacts(fdiList)`；无产物时保持空态（**不得伪造**） |
| 5 | QC 状态展示 | 从 manifest 的 `qc_summary.overall` 渲染徽标；`NOT_EVALUATED` 原样显示 |
| 6 | 错误处理 | 文件缺失 → `artifact_file_missing`；SHA 不符 → `artifact_integrity_mismatch`；manifest 不一致 → 展示 `validation_issues`，不静默吞掉 |

### 3.4 验收边界

- 有真实分割产物 → 可标记 `E2E_VERIFIED`
- 只有合成夹具 → 只能标「测试环境验证」，**不得描述成真实医学样本验收**（计划书 §5.4）

---

## 4. 缺口 ③：前端工作台（M4-D）

| 项 | 现状 | 缺口 |
|---|---|---|
| 上传 | `workbench.html:236` 附件 + 拖拽 | 无（已可用） |
| 输入文件信息 | 无展示 | 需显示文件名/大小/格式/校验状态 |
| 判颌结果 | Agent 文本回复里有，UI 无结构化展示 | 需展示 `jaw` + `confidence` + `low_confidence` |
| 分割模式 | 无控件 | 需 `auto/cut/no_cut` 选择 |
| 启动任务 | 靠自然语言 | 可接受（Agent 原生），但需明确入口提示 |
| 执行状态 | `pollTaskStatus` 2s 轮询 + 步骤条 | 基本可用 |
| 用户确认 | `renderPlan` 渲染确认按钮 + `confirmStep` | 已可用 |
| 分割结果 | 视口空转 | 缺口 ② |
| 单牙浏览 | 视口有 `selectObject`/`focusObject`，但无对象列表 UI | 需牙齿列表 + 显隐 + 聚焦 |
| QC 状态 | 无 | 缺口 ② |
| 产物列表 | 无 | 需表格式列表（含 kind/fdi/size/sha 状态） |
| 任务历史 | `tasks.html` 12 行 | **需整页实现** |
| 下载导出 | 无 | 需按钮 → 缺口 ① 的下载端点 |

---

## 5. 缺口 ④：真实 E2E（G3，最高优先级）

### 5.1 事实：一次都没跑过

| 证据 | 内容 |
|---|---|
| 迁移工作树 `output/` | 只有 `_agent`、`agent`，**无任何 `tooth_*.glb`** `[实测]` |
| M2 smoke | 自述「输入为隔离生成的合成网格（非牙颌几何）」`[实测]` |
| M3-C S3 | 只断言「确认前 `output_dir` 不存在」（S3-11），**确认后未执行** `[实测]` |
| M3-C S6 | 导出用的是已有 `m3c_ok` 样本，非本次分割产物 `[实测]` |
| 全部 M4-A 测试 | 用 `make_sample()` 造夹具，非真实推理 `[实测]` |

### 5.2 可行的真实样本（已确认存在）

| 文件 | 说明 |
|---|---|
| `data/raw/inference/0Y047OQK_lower.stl` | 推理集，**首选**（非训练集，避免泄漏质疑） |
| `data/raw/train/lower/00OMSZGW_lower.obj` | V4 结项报告的验收样本（14 颗牙 / 25.2s） |
| `data/raw/train/lower/01343APK_lower.obj` | 同上批次 |
| 权重 | `models/finetuned/lower_unet_best.pth`（22MB，存在） |
| 标注 | `data/annotations/lower/`（切割域需要同名 JSON） |

### 5.3 G3 必须产出的证据

1. 一次完整计划：`validate → jaw(auto) → segment(确认) → collect(确认) → qc`
2. 真实推理耗时、真实牙数、真实 FDI 列表
3. `output/<sid>/tooth_<FDI>.stl` + `.glb` 真实落盘（含大小）
4. `agent/viewport_manifest.json` 真实生成且通过 `validate_viewport_manifest`
5. `artifacts` 表记录数 = `2 × 牙数 + 1`（manifest 也算一件，口径见 M4-A 故障注入）
6. `qc_reports` 四类记录
7. 三维视口加载成功（浏览器截图或 `E2E` 断言）
8. 全链路可追溯：task_id → sample_id → artifact_id 三级可查

---

## 6. 缺口 ⑤：任务恢复前端（M4-E）

后端已完整（`recovery.py` 324 行 + `/api/v5/startup` + 136 项测试），
缺的是**前端消费**：启动时无人调 `/api/v5/startup`，用户看不到
「哪些任务要恢复/需人工处理」。

计划书 §8.2 的八项验证里，后端已覆盖六项（进程退出、文件先于库、
QC 中断、重启、reconcile、历史查询），缺：
- 「三维展示期间文件缺失」（需前端配合，缺口 ② 完成后可测）
- 「数据库登记完成但 Manifest 不完整」（`recovery.py` 有检测，但无前端呈现）

---

## 7. 缺口依赖关系

```
M4-B（HTTP 查询层）
  ├── M4-C（视口联动）  ← 必须先用 M4-B 的 manifest/artifact 端点
  │     └── M4-E（恢复前端，需展示产物状态）
  ├── M4-D（工作台）    ← 产物列表/下载/任务页都依赖 M4-B
  └── G3（真实 E2E）    ← 验收需要 M4-B 的查询来「证明产物真实登记」
```

**关键判断**：M4-B 是唯一的关键路径起点。它不做，后面三件事都无法验收。
反过来，M4-B 的工作量最小（复用现有 store + 工具，只加薄 HTTP 层）。

---

## 8. 明确「不建设」的清单

| 项 | 理由 |
|---|---|
| 新数据库 / ORM | 计划书 §4.3 明令禁止；现有 SQLite 足够 |
| 全文搜索 / 复杂排序 / 统计聚合 | 计划书 §4.2「根据实际前端需求决定」；当前无需求 |
| 新的 Manifest 体系 | §1.8 已有 `re0.viewport.manifest/v1`，重建即重复建设 |
| 新的 QC 体系 | §1.7 已有四类持久化 QC |
| 手动精修（笔刷/橡皮） | V4 无此能力（M0 已核实），属从零新建 |
| 身份认证 | V4 无（`grep` 零命中），属新建，不在本轮 |
| 预处理查看 / 切割预览 | V4 有（`/preprocess-view`、`/cut-preview`），但不在第一条闭环，暂缓 |
