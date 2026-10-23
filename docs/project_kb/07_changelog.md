# 变更记录（2026-10）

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

## 待办

- Day 8：Qwen2-VL-2B Router/Evaluator。
- Day 9：语音。
- Day 10：虚拟形象。
