# C005-02 快速分割保留方案

**批次**：`V5-BATCH-20260707-005`｜**任务**：C005（指令 §六）
**权限**：R0 只读 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**结论**：**快速分割必须在 V5 保留为独立模式，不得被 Agent 工作台取代**

---

## 1. 两条分割路径的真实差异（逐行实测）

| 维度 | **快速分割**（旧 `/segment`） | **Agent 分割**（`run_segmentation`） |
|---|---|---|
| 入口 | `POST /segment`（`app.py:763`） | 工具 `run_segmentation`（`project_tools.py:179-186`） |
| 调用 | `predict_single(...)` 直接调用（`app.py:819-826`） | `SegmentationBackend().run(SegmentationRequest)`（`p_tools:190`）→ `predict_single`（`segmentation.py:179`） |
| 参数 | `file`、`jaw_type`、`assume_crown` | `input_path`、`jaw`、`mode`、`output_dir`、`overwrite` |
| **`mode` 控制** | ❌ **无**（无法指定 no_cut/cut） | ✅ 有（`mode`） |
| **`overwrite` 控制** | ❌ 无（默认行为） | ✅ 有 |
| **写 `manifest.json`** | ❌ **不写**（`:776-870` 无 manifest 调用） | ✅ 写，原子替换（`segmentation.py:240-251`） |
| **任务落库** | ❌ 无 | ✅ 由 V5 编排经 `TaskService.create_task` |
| **事件记录** | ❌ 无 | ✅ `record_event` |
| **进度/取消** | ❌ 同步阻塞，无进度、不可取消 | ⚠ 有任务状态，但 SSE 未通（`P0-R2-SSE`） |
| `assume_crown` 作用 | **仅抑制警告**（`app.py:811-812`） | 无此参数（由 `on_missing_anchor` 语义决定） |
| 判颌 | 前端/用户传 `jaw_type`（默认 `lower`） | `jaw` 可 auto（`AutoJawConfidenceError` 置信度门禁，`segmentation.py:35-41`） |
| 后处理 | 无 | 自动 `_prepare_report`（三视图 + metrics） |
| 输出目录约束 | 由 `predict_single` 决定 | **强制** `output_dir` 必须在 `output_root` 下（`p_tools:184-188`） |
| 超时 | 无（HTTP 请求阻塞） | 900s（`RE0_SEG_TIMEOUT`） |
| 确认 | 无 | `requires_confirmation=True` |

## 2. 「不写 manifest」的后果（必须登记的真实功能缺口）

| 后果 | 说明 |
|---|---|
| `get_sample_info` 不可用 | 它读 `manifest.json`（`project_tools.py:140-143`）→ 快速分割产物**查不到** |
| QC 不可用 | `run_quality_control` 依赖 manifest/sample 结构 → 快速产物**无法 QC** |
| 病例列表相关性 | `list_samples` 扫 `output/`，无 manifest 的目录可能被跳过或显示不完整 |
| 牙位数来源 | 快速路径只能从 `/segment` 返回的 `teeth[]` 得知，无法事后查询 |

**→ 这是旧系统既有缺陷，不是迁移引入的。按纪律：登记不擅自修复（`B005-R12`）。**
**修复会改变旧产物生成规则 → 触碰 §1 R5 红线 → 必须单独授权。**

## 3. 保留方案（`QS-KEEP-1`）

### 3.1 产品层：双模式共存

```
RE.0 V5 工作站
├── 智能工作台（Agent 模式）      ← 自然语言 → Plan → 确认 → 执行
└── 快速分割（Quick 模式）        ← 选病例/上传 → 选颌位 → 一键分割 → 直接看结果
     ↑ 与 Agent 模式【共享】：病例、3D 视口、产物目录、牙位规则
```

| 项 | 规定 |
|---|---|
| 共享 | 病例状态、3D 视口实例、产物目录、FDI 规则 |
| 不共享 | Plan/Task 生命周期（快速模式不创建 Agent 任务） |
| 入口位置 | 主工作台显式切换（U2 `01_main_workbench` 已有模式区） |
| 默认 | 记住上次模式（会话级） |

### 3.2 实现层：两条路径**并列**，不合并

| 方案 | 评价 |
|---|---|
| A. 快速模式改调 `run_segmentation` 工具 | ❌ **不可**：会改变旧行为（写 manifest、需确认、900s 超时、mode 语义）→ 违反 R1/R5 |
| B. 快速模式新增 V5 端点，内部**复用 `predict_single` 同参调用**（等价 `/segment`） | ✅ **推荐**：行为等价、不碰 manifest 规则、不改 `predictor.py` |
| C. 快速模式直接调旧 `/segment` | ✅ 最保守（前端换皮即可），但错误 envelope 是 `{code,msg}` 旧格式 |

**C005 建议：方案 C 优先（零后端改动），方案 B 作为后续优化（统一 envelope）。**
**两者都要求：不修改 `app.py:763-870` 现有 `/segment` 实现。**

### 3.3 V5 侧最小接入清单（供后续 R3）

| # | 内容 | 依赖 | 风险 |
|---|---|---|---|
| 1 | 快速模式页签/按钮（主工作台） | 无 | 低 |
| 2 | 病例选择（`list_samples` 只读） | `LEG-CASE-001` | 低 |
| 3 | 上传（复用 `POST /api/v5/files`） | 已有 | 低 |
| 4 | 颌位选择（lower/upper 手选） | 无 | 低 |
| 5 | 调用 `/segment`（方案 C） | 无 | 低 |
| 6 | 结果列表渲染（`teeth[]`） | 无 | 低 |
| 7 | **3D 加载产物** | 共享 3D 模块（**未实现**） | **高** |
| 8 | 进度提示 | 无（同步阻塞）→ 只能显示 loading | 中（用户可能误以为卡死） |
| 9 | 错误映射（400/422/500 → 中文） | 无 | 低 |

**关键阻塞：#7 依赖 3D 共享模块（`LEG-VIEW-002`）。快速分割即使接通，#7 之前也只能给「文件列表 + 下载链接」，不能给三维结果。**

## 4. 与 Agent 模式的产物一致性

| 场景 | 快速分割产物 | Agent 分割产物 | 一致？ |
|---|---|---|---|
| 文件命名 | `tooth_<fdi>.glb/.stl` | 同 | ✅ |
| 目录 | `output/<sample>/` | 同（`output_dir` 可控） | ✅ |
| `manifest.json` | **无** | 有 | ❌ **不一致** |
| 牙位集合 | 由 `predict_single` 决定 | 同 | ✅ |
| 可否 QC | ❌ | ✅ | ❌ |

**→ 同一病例若先用快速分割、后用 Agent 分割，会产生两个目录、其中一个无 manifest。展示层必须能处理「无 manifest 的病例」。**
**登记 `B005-R13`。**

## 5. 不得做的事（红线）

| # | 禁止 | 依据 |
|---|---|---|
| 1 | 修改 `app.py:763-870` 的 `/segment` 行为 | §1 R1 |
| 2 | 让 `assume_crown` 参与切割决策 | §1 R2 |
| 3 | 修改 `predictor.py` | §1 R3 |
| 4 | 改产物命名或目录规则 | §1 R4 |
| 5 | 给快速分割补写 manifest（改变旧生成规则） | §1 R5（需单独授权） |
| 6 | 删除快速分割入口用 Agent 取代 | 指令 §六 |
| 7 | 为了统一而强制快速模式创建 TaskService 任务 | 会改变旧行为与性能 |

## 6. 结论

| 项 | 结果 |
|---|---|
| 快速分割是否保留 | ✅ **是，必须保留为独立模式** |
| 是否已在新 UI 实现 | ❌ **NOT_STARTED**（无任何入口） |
| 实现路径 | 方案 C（调旧 `/segment`）优先，零后端改动 |
| 最大阻塞 | 3D 共享模块未实现 → 无法显示三维结果 |
| 本批次改动 | **零** |
