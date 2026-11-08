# M2-A 迁移矩阵与依赖/风险登记

**任务编号**：V5-M2-AUTO-001 / M2-A
**编制日期**：2026-11-08
**基线**：`824e4e6`
**输入**：`m2a_business_inventory.md`（12 项真实调用链）
**状态口径**：`REUSE`（直接复用）/ `ADAPT`（适配）/ `DESIGN_ONLY`（仅契约）/ `BLOCKED_P0` / `DEFER`

---

## 1. 迁移矩阵

| # | 业务项 | V4 事实源 | V5 现状（M1 后） | 迁移方式 | M2 目标交付 | 依赖安全能力 | 验收命令/断言 | P0 依赖 |
|---|---|---|---|---|---|---|---|---|
| 1 | 输入文件解析 | `upload.py:30 validate_mesh` | `v5_agent_api.py:261 not_validated` | `REUSE` + `ADAPT` | `imaging_adapter.validate_input()` 复用 `validate_mesh`，隔离根约束 | 路径规范化、白名单、P0 R-02 未修故只在隔离目录内约束 | `pytest`-style 脚本 5 组正负例 | 无 |
| 2 | 预处理 | `preprocess/**`、`predictor.py:230` | 无 V5 入口 | `REUSE` | 只记录 `cut_info` / `warnings`，不重写算法 | 无标注不得伪造 cut | 断言 `no_cut` + `no_annotation` | 无 |
| 3 | 上下颌识别 | `jaw_classifier.py:284` | 工具链复用 | `REUSE` | 契约记录 + 显式 jaw 调用 | 0.70 阈值、缺失即抛异常 | 三分支契约测试 | 无 |
| 4 | cut / no_cut | `segmentation.py:100-125` | 同上 | `REUSE` + `ADAPT` | `manifest_adapter` 原样透传 mode/warnings | WARNING 不得降级 | mode/warnings 断言 | 无 |
| 5 | 分割调用 | `predictor.py:1679`、`segmentation.py:72` | 生产工具链已通 | `REUSE`(隔离) / `BLOCKED_P0`(生产) | 隔离 smoke 脚本，**不注册工具/不暴露 HTTP** | 生产接入需单独授权 | smoke 日志 + `NOT_VERIFIED` 登记 | ⛔ **是** |
| 6 | 单牙结果生成 | `predictor.py:944/511` | 无 V5 呈现 | `ADAPT` | 产物扫描 → `Artifact` 记录 | 成对性、数量一致、SHA-256 | 文件/记录双向一致性 | 无 |
| 7 | FDI 映射 | `predictor.py:45/50` | 前端 `fdi=null` | `ADAPT` | 只读镜像 + 合法性校验 | 智齿规则、不得伪造 | 14 类逐项 + 非法 FDI 拒绝 | 无 |
| 8 | STL/GLB 导出 | `predictor.export_tooth` | V5 无产物路由 | `ADAPT` | manifest 内相对 URL（后端给定） | 不改下载接口、不新增路由 | URL↔文件一一对应 | ⛔ 下载接口 P0 |
| 9 | QC | `qc.py:33 QCReport` + 4 函数 | 无持久化/API | `REUSE` + `ADAPT` | `qc_reports` 表结构设计 + 隔离实现，序列化 `to_dict()` | 四态不弱化、NOT_EVALUATED 保留 | 4 类 QC + 异常降级检测 | 无 |
| 10 | 产物登记 | `schemas.py:Manifest` + `planner.unique_output_dir` | 无 `artifacts` 表 | `ADAPT` + `DESIGN_ONLY` | `Artifact` 模型 + 隔离登记，以 `Manifest` 为唯一事实源 | §3.4 原则 3/5/6、根约束、不覆盖 | 存在⇔记录双向断言 | 无 |
| 11 | 任务状态/历史 | `store.py` 5 表、`service.py` | 复用，无产物关联 | `DESIGN_ONLY` | M2-C 事件映射契约 | ⛔ 确认机制缺陷未修 | 静态一致性检查 | ⛔ **是** |
| 12 | 前端 manifest 注入 | `app.py:996 /api/teeth` | **M1 新契约 `re0.viewport.manifest/v1`**，后端无生成能力 | `ADAPT`（**M2-B 核心**） | `imaging_adapter.build_viewport_manifest()` | URL 由后端给定、`fdi` 不伪造 | M1 `loadManifest` 真实浏览器加载 | 无 |
| 13 | 🆕 三维视口 | V4 `teeth_viewer_web.html` | **M1 已完成**（`viewport_core.js`） | 已完成 | 本阶段只消费其契约 | 零 CDN、真实 WebGL | 复用 M1 E2E 46/46 | 无 |
| 14 | 🆕 牙位图谱 | V4 侧栏点选 | **M1 已修复空态** | 已完成 | M2 用真实产物 FDI 驱动 `window.__v5_setTeethFromArtifacts` | 无真实产物不标 detected | 隔离 manifest 联动断言 | 无 |

**统计**：14 项中 `REUSE` 4 / `ADAPT` 6 / `DESIGN_ONLY` 1 / `BLOCKED_P0` 1（第 5 项生产侧）/ 已完成 2。
**医学影像业务链在 V5 的迁移完成率仍为 0%**（M1 只完成了承载层，未完成业务链）。

---

## 2. 依赖关系图（M2-B）

```
隔离输入样本（公开非患者 / 合成网格）
        │
        ▼
[1] validate_input()  ──复用──▶ src.agent.context.upload.validate_mesh（只读，不改）
        │
        ▼
[2] SegmentationRequest(显式 output_dir=隔离目录)
        │
        ▼
[3] SegmentationBackend.run() ──▶ predictor.predict_single（保护文件，只读调用）
        │                              │
        │                              ├─ 判颌(显式 jaw) / mode(no_cut + warning)
        │                              └─ 生成 tooth_<FDI>.stl/.glb + manifest.json
        ▼
[4] scan_artifacts()  ──▶ 复用 schemas.Manifest 校验磁盘一致性
        │
        ├──▶ [5] Artifact 登记（隔离 SQLite，新增 artifacts/qc_reports 表）
        │
        ├──▶ [6] QC 适配（复用 qc.py 四类函数 + QCReport.to_dict）
        │
        └──▶ [7] build_viewport_manifest() → re0.viewport.manifest/v1
                        │
                        ▼
              [8] M1 viewport_core.loadManifest() 真实浏览器加载
```

**硬串行**：`1 → 2 → 3`（真实推理）或 `1 → 4`（契约测试可跳过 3，用预置产物）。
**可并行**：`5 / 6 / 7` 都只依赖 4 的产物目录。

---

## 3. 依赖与风险登记（M2 新增）

沿用 `migration_risk_register.md` 的 P0×8（全部仍 `BLOCKED_BY_AUTHORIZATION`）。以下为 M2 新增：

| 编号 | 风险 | 级别 | 证据 | 影响 | 处置 | 状态 |
|---|---|---|---|---|---|---|
| **R-M2-01** | 样本规则禁止真实牙颌数据，分割质量/FDI 语义无法验证 | **P1** | 隔离 worktree 无 `data/annotations/`；仅公开非患者模型与合成网格 | 无法宣布「牙齿分割迁移完成」 | 单独登记 `NOT_VERIFIED`；smoke 只证明调用链与契约 | OPEN |
| **R-M2-02** | `RE0_OUTPUT_DIR` 不控制分割输出 | **P1** | `src/utils/paths.py` 硬编码 `ROOT_DIR/output`；全仓仅 `audit.py:47` 读该变量 | 若误以为环境变量已隔离，测试会写进 worktree `output/` | M2-B **强制** `SegmentationRequest.output_dir` 指向独立目录，并在测试前断言 | 已缓解（设计中） |
| **R-M2-03** | 隔离脚本直接调用 `SegmentationBackend` 可能被误读为「绕过授权」 | **P1** | `run_segmentation` 工具需确认，backend 本身无授权概念 | 违反用户第五条 | 明确：脚本只在隔离测试中调用、**不注册工具/不暴露 HTTP/不设 confirm=True/不改 Executor**；文档与代码头双重声明 | 已缓解（约束） |
| **R-M2-04** | 生产工具接入受 P0 阻断 | **P0** | 确认票据缺失、`_YES` 授权、下载穿越 | M2 无法形成 Agent 驱动的业务闭环 | `BLOCKED_BY_AUTHORIZATION`，M2-C 只交付契约 | OPEN |
| **R-M2-05** | V4 `Manifest` 与 M1 `re0.viewport.manifest/v1` 格式不兼容 | P1 | `schemas.py:Manifest` vs `viewport_core.js:284` | 前端无法加载真实产物 | M2-B 适配器，字段逐一映射，`fdi` 仅真实产物才填 | 待实现 |
| **R-M2-06** | `QCReport` 被 M0 描述为「不存在」，可能导致重复建设 | P2 | `qc.py:33` 实际有 dataclass | 若新建 QCReport 类会造成双事实源 | **复用** `qc.py:QCReport`，只补持久化契约 | 已缓解（结论修正） |
| **R-M2-07** | 无标注强制 `cut` 会报错；`no_cut` 的 Dice 显著下降 | P1 | `prepare_crown_input` 文档：有标注 Dice≈0.87，无标注≈0.43~0.54 | 用 `no_cut` 结果冒充分割质量 | `warnings` 原样透传，QC 不降级，报告明示 | OPEN |
| **R-M2-08** | `data/annotations/` 缺失导致隔离环境只能 `no_cut` | P2 | 实测目录不存在 | 无法验证 `cut` 分支 | 契约测试覆盖 `mode=cut` 异常分支；真实 `cut` 标 `NOT_VERIFIED` | OPEN |
| **R-M2-09** | V5 后端无 manifest 生成端点 | P1 | `v5_agent_api.py` 10 个装饰器无产物路由 | M1 视口在产品中仍为空态 | M2-B 生成 manifest **文件**；HTTP 端点归属 M4 且需后端改动授权 | DEFER |
| **R-M2-10** | 新增 `artifacts`/`qc_reports` 表若接入生产 SQLite 会违反生产数据保护 | **P1** | `store.py` 现有 5 表 | 污染生产库 | M2-B 只在**独立测试 SQLite** 建表，生产库零连接 | 设计中 |
| **R-M2-11** | 真实推理产物由非牙颌合成网格产生，FDI 标签无医学意义 | **P1** | 模型按 14 类输出，输入非牙颌 | 若当作「14 颗牙分割成功」即伪造 | QC/manifest 中标注 `sample_kind=synthetic`，报告单列；**不得作为牙齿分割验收** | 设计中 |
| **R-M2-12** | GPU 推理耗时/显存不确定 | P2 | torch 2.11+cu128、128³ 3D U-Net | 测试超时 | 设超时与失败记录；失败不改断言，标 `NOT_VERIFIED` | OPEN |

---

## 4. 依赖兼容性结论

| 依赖 | 版本/来源 | M2-B 用法 | 冲突 |
|---|---|---|---|
| pydantic v2 | `schemas.py` BaseModel | 复用 `Manifest`/`SegmentationRequest`/`SegmentationResult` | 无 |
| trimesh 5.1.0 | `validate_mesh`、`export_tooth` | 只读复用 | 无（M0 已记 5.1 API 口径） |
| torch 2.11.0+cu128 | `predictor.load_model` | 隔离 smoke | GPU 可用；CPU 回退未测 |
| three.js 0.160.0 | M1 本地化 | 前端加载 GLB | 无 |
| SQLite | `store.py` | 独立测试库建新表 | 生产库零连接 |
| `RE0_OUTPUT_DIR` | 仅 audit 日志 | **不作为隔离手段** | 见 R-M2-02 |

**无需新增第三方依赖。**

---

## 5. M2-A 验收自检

| 验收条件 | 结果 |
|---|---|
| 完成 V4/V5 医学影像调用链映射 | ✅ `m2a_business_inventory.md` 12 项逐项 7 字段 |
| 完成迁移矩阵 | ✅ 本文件 §1（14 项） |
| 完成依赖与风险登记 | ✅ 本文件 §3（12 条）+ §4 |
| 完成 M2-B 实施方案 | ✅ `m2b_implementation_plan.md` |
| 验证 M0 结论在 M1 后是否仍成立 | ✅ `m2a_business_inventory.md` §0，发现 2 处需修正/补充 |
| 未重复 M0 静态盘点 | ✅ 聚焦调用链与 M1 后变化，未重列 24 路由/95 功能项 |
| 未把未实现能力标为已实现 | ✅ 医学影像业务链完成率仍标 0% |

**M2-A 判定：PASS。**
