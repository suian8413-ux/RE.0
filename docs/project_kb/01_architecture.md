# RE.0 架构总览

## 项目是什么

RE.0 是一个齿科 3D 网格分割系统：输入上颌或下颌的 OBJ/STL/PLY 网格，输出每颗牙的 STL/GLB，并可选生成质检指标与多视图渲染。

它不是 DICOM/NIfTI 体数据管线；当前输入是**表面网格**，不是 CBCT 原始体数据。

## 分层

```text
preprocess/   网格加载、牙冠域切割、PCA 归一化、体素化、凹度通道
train/        3D U-Net 结构、数据集、训练器
inference/    predictor、后处理、切分导出
server/       Flask API 与查看器（/segment、/segment-enhanced）
agent/        Agent 层：判颌、工具、渲染/指标、RAG、VLM 路由与 QC 评估
```

## 核心文件

- `src/inference/predictor.py`：推理主链路 `predict_single` / `predict_single_enhanced`
- `src/train/model.py`：`UNet3D`，2 通道输入、15 类输出
- `src/agent/backends/segmentation.py`：`SegmentationBackend`，支持 `jaw="auto"`
- `src/agent/tools/jaw_classifier.py`：上下颌分类器
- `src/agent/tools/render.py`：pyvista 多视图渲染
- `src/agent/tools/metrics.py`：拓扑/距离/凹度指标
- `src/agent/tools/project_tools.py`：Agent 可调用的项目工具
- `src/agent/tools/registry.py`：工具注册表、权限、审计
- `src/agent/rag/`：项目知识库检索

## 模型

- 3D U-Net，`base_channels=16`，约 5.65M 参数；
- 输入 `2 × 128 × 128 × 128`：占据 + 凹度；
- 输出 `15 × 128³`：背景 + 14 颗牙；
- 上下颌各一个权重：`models/finetuned/lower_unet_best.pth`、`upper_unet_best.pth`。

## Agent 层

Agent 目前是**后置质检与项目操作层**，不修改分割核心：

```text
输入网格
  → JawClassifier（可选，jaw=auto）
  → 3D U-Net 分割
  → output/<sample>/tooth_<FDI>.stl/glb
  → Renderer + Metrics
  → ToolRegistry / RAG
  → Qwen3-VL-4B-Instruct（NF4）Router / QC 评估 / 话术改写
```

工具权限：

- READ：列病例、查 manifest、查指标、判颌、解释 FDI、检索文档；
- SAFE_ACTION：跑分割、渲染、生成三视图报告（`prepare_report`）、导出报告；
- DANGEROUS：删除、重训、改配置，默认不注册。

（注册表共 11 个工具，以 `src/agent/tools/project_tools.py:123-173` 为准。）

## 单向依赖

`src/inference/predictor.py` 与 `src/server/app.py` 的**模块顶层**不 import Agent；
`app.py` 在聊天相关函数内按需导入 `src.agent.*`，通过 `SegmentationBackend` 和文件契约
调用分割核心。因此分割核心不反向依赖 Agent，但"app 完全不 import Agent"的说法不准确。
