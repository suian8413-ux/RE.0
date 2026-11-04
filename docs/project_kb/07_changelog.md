# 变更记录（2026-10 起）

> **当前状态提示（2026-11-04）**：本文件 2026-10 的条目是**当时的历史记录**，
> 其中"Qwen2-VL-2B""10 个工具"等描述已不代表当前实现。
> 当前默认 VLM 为 `Qwen3-VL-4B-Instruct` + NF4，注册表为 11 个工具；
> 以 `README.md`、`docs/project_kb/05_limitations.md` 与代码为准。
> 2026-11-04 的变更记录见文末。

## 2026-10-17

- 上颌模型与接口接入：`get_model(jaw)` 按颌缓存，`/segment`、`/segment-enhanced` 支持 upper。
- 上颌输出目录加 `_upper`，避免与下颌互相覆盖。
- 上颌牙冠域切割方向修正：上颌牙冠朝 -z，切面取最高牙齿体素 + margin。
- 新增 `tests/test_jaw_interface.py`。

## 2026-10-23（Day 1–5）

### 分割契约与 Backend

- `src/agent/schemas.py`：`SegmentationRequest`、`Manifest`、`SegmentationResult`、`DetectedInfo`。
- `src/agent/backends/segmentation.py`：调 `predict_single`、写 `manifest.json`、支持 `jaw=auto`。
- `src/agent/cli.py`：`segment`、`tools`、`call` 子命令。

### 判颌分类器

- `src/agent/tools/jaw_classifier.py`：32³ 占据栅格 + `JawNet3D` + 8 变换 TTA。
- `scripts/train_jaw_classifier.py`：患者级划分、缓存、训练、早停、指标。
- 已训练权重：`models/agent/jaw_classifier_latest.pth`，`best_state` best_epoch=23，best_accuracy≈0.9958；TTA 240 例验证 accuracy=1.0。
- `JawClassifier.load` 兼容 `state_dict` / `best_state` / `model_state_dict`，默认 `jaw_classifier.pth` 缺失时回退 latest。

### 渲染与指标

- `src/agent/tools/render.py`：beauty / normal_flat / curvature / defects / distance 多视图与拼图。
- `src/agent/tools/metrics.py`：边界环、最大环=牙颈缘、额外闭环、开放链、非流形边、连通片、距离、凹度。
- 合成孔洞测试：`boundary_loops 1→2`，defects 图红色闭环可见。

### 工具层

- `src/agent/tools/registry.py`：ToolRegistry、权限（READ/SAFE_ACTION/DANGEROUS）、确认门禁、审计 ID。
- `src/agent/tools/project_tools.py`：10 个工具。
- `src/agent/io/audit.py`：`output/_agent/audit.jsonl`。

### 测试

- `tests/test_jaw_classifier.py` 6/6
- `tests/test_auto_jaw_backend.py` 4/4
- `tests/test_agent_metrics.py` 6/6
- `tests/test_agent_tools.py` 2/2
- `tests/test_agent_rag.py` 3/3

### Day 6：项目知识库 + RAG

- 新增 `docs/project_kb/` 7 篇项目知识文档；
- 新增 `src/agent/rag/`：Markdown/docstring 切块、BM25 索引、检索器；
- `search_docs` 从关键词检索升级为 BM25，返回 `path/heading/lines` 引用；
- 索引文件 `data/processed/agent_rag/index.json`（gitignore）。

### Day 7：规则版 Chat Agent

- 新增 `src/agent/chat/`：规则路由、Persona、Memory、Guardrails；
- CLI 新增 `chat` 子命令，支持多轮、确认、危险请求拒绝；
- 支持查病例、解释 FDI、项目 RAG、跑分割/渲染/导出；
- 规则路由将作为 Day 8 VLM 的兜底。

### Day 8：Qwen2-VL-2B 接入

- 新增 `src/agent/vlm/`：Qwen2-VL Client、Router prompt/validator、QC Evaluator；
- `chat --vlm` 可用；VLM 输出非法/低置信度自动回退规则 Router；
- 真实模型路由 4/4 关键指令；QC 单牙验证中 2B 误报 hole，被
  `extra_boundary_loops=0` 的 validator 丢弃；
- 权重仍在外部 `D:\RE.0_vlm_spike\models\Qwen2-VL-2B-Instruct`，不入 git。

### UI：自动 / 手动 + 聊天面板

- 左上角新增「手动 / 自动」切换；
- 手动模式保留原有上传/分割/查看器；
- 自动模式隐藏手动面板、页头页脚，左侧只显示聊天窗口；
- 新增 `POST /agent/chat`，每个浏览器 session 一个 ChatAgent；
- 聊天支持 📎 上传 `.obj/.ply/.stl`，右侧本地预览；
- 上传后自动判颌 + 牙龈/牙冠域启发式预检，再根据“分割/查看/检查”路由；
- 分割确认完成后，返回 `sample_name` 并自动把结果 GLB 加载到右侧 3D 视口；
- 输出目录已有结果时，聊天分割自动改用 `_chat_<时间戳>` 新目录，避免 `output_exists`；
- 新增 `/agent/vlm/status` 自检；`run.py` 启动时打印解释器并检查 transformers。
- VLM 改为**独立进程 + 自己的 spike venv**：`scripts/vlm_service.py`，
  主服务通过 `HttpVLMClient`（`RE0_VLM_URL`）调用；`run.py` 自动拉起/停止。
  主服务不再依赖 transformers，VLM 失败只影响“模型版”。
- 聊天标题栏可切换「规则版 / 模型版」；模型版懒加载 Qwen2-VL-2B；
- 无同名标注时不能自动切冠，界面明确提示按未切割处理。

## 2026-11-04（4B 升级与安全修复）

- VLM 默认切换为 `Qwen3-VL-4B-Instruct` + NF4（权重 8.28 GB，显存 2.71 GB），
  2B 目录保留为回退；`RE0_VLM_QUANTIZE=auto` 按权重体积自动开关量化。
- 样本级分析移除硬编码 `512*512` 像素上限，默认原图；`max_pixels` 纳入缓存键。
- 新增独立 VLM HTTP 服务 `/generate`、`/health`、`/model` 与 38 项后端契约测试。
- 新增阶段一项目只读审计报告 `docs/agent/phase1_audit_report.md`。
- 修复高风险项：`05_limitations.md` 的 VLM 状态事实错误；RAG 索引新增
  基于源文件 mtime 的失效检查与自动重建；`prepare_report` 补上 VLM 路由映射；
  VLM 服务恢复后清除失败锁；训练空数据集给出明确错误；判颌默认权重名修正；
  契约/架构/FAQ/README/依赖清单口径同步。
- 详细评估与实测数据见 `docs/notes/vlm_8b_upgrade_assessment.md`。

## 待办

- Day 9：语音。
- Day 10：虚拟形象。
- 后续：`run_qc` 工具化、聊天 UI、LoRA 微调。
