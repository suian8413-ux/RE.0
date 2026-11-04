# RE.0 牙齿 3D 分割系统

3D U-Net 对**牙颌表面三角网格**（OBJ / STL / PLY，不是 CBCT 体数据）做 15 类
（背景 + 每颌 14 颗 FDI 牙）体素分割：先把网格归一化并体素化为 128³ 的
**双通道**输入（占据 + 凹度），推理后把逐类概率三线性传播回原始网格顶点，
**按牙切分原始网格**导出每颗牙的 STL / GLB——几何来自原始顶点坐标，
沟壑与表面细节保留。上下颌各一份权重。

## 目录结构

```
src/
  preprocess/   网格加载、归一化对齐、牙冠域切割、体素化、凹度通道、标签生成
  train/        3D U-Net、数据集、训练器（Focal + Tversky）
  inference/    推理管道、后处理、顶点标签传播/补洞、按牙切分导出
  server/       Flask 服务（/viewer、/segment、/segment-enhanced、/agent/*）
  ui/           浏览器端 3D 查看器
  agent/        Chat Agent、规则/VLM 路由、工具注册表、BM25 检索、QC 评估
scripts/        标定、诊断、冒烟对比、SFT 数据工具
  vlm_service.py  独立 VLM HTTP 服务（在 spike venv 中运行，127.0.0.1:8010）
tests/          单元测试（python tests/test_*.py）
data/splits/    训练/验证/测试名单（数据本体不入库）
```

## 环境

```bash
pip install -r requirements.txt
# torch 需按 CUDA 版本安装，见 https://pytorch.org
```

**依赖是刻意分环境隔离的**：

| 环境 | 用途 |
|---|---|
| 项目 `.venv` | Flask 主服务、训练/推理、Agent 工具层 |
| `D:\RE.0_vlm_spike\.venv` | VLM 服务（transformers / accelerate / qwen-vl-utils / bitsandbytes），主服务不加载 transformers |
| `D:\RE.0_agent\.venv` | pyvista / vtk 渲染（`RE0_AGENT_PYTHON` 可覆盖） |

## 数据与权重放置（不随仓库分发）

| 内容 | 位置 |
|---|---|
| 原始网格 `*_lower.obj` / `*_upper.obj` | `data/raw/train/lower/` `data/raw/train/upper/` |
| 逐顶点标注 JSON | `data/annotations/lower/` `data/annotations/upper/` |
| 处理后 npy（**三个**） | `data/processed/train/` 下 `<id>_voxel.npy`、`<id>_label.npy`、`<id>_curv.npy` |
| 分割权重 | `models/finetuned/lower_unet_best.pth` / `upper_unet_best.pth` |
| 判颌权重 | `models/agent/jaw_classifier_latest.pth` |
| VLM 权重 | `D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct`（默认）/ `Qwen2-VL-2B-Instruct`（回退） |

## 使用

```bash
# 训练（下颌为例）
python src/train/trainer.py --jaw lower

# 一键启动可视化服务（浏览器自动打开）
python run.py
# 打开 http://localhost:8000/viewer
```

### 训练前置条件

`ToothDataset` 默认 `use_curv=True`，**每个样本必须有 `_curv.npy`**。
先用 `python -m src.preprocess.batch_preprocess` 重跑预处理生成三个 npy；
若产物不全，数据集构造会直接报出明确错误，而不是静默返回空数据集。

### 推理前置条件（重要）

模型只在**牙冠域切割后**的网格上训练。`prepare_crown_input()` 需要同名标注 JSON
锚定切面；找不到标注时：

- Agent 工具链的 `mode=cut` 会直接报错，`mode=auto` 会降为 `no_cut`；
- UI `/segment` 放行并给出 `NO_CUT_WARNING`（未切割域逐类 Dice 约 0.43~0.54，
  有标注时约 0.87）。

## VLM / Agent

默认 VLM 为 `Qwen3-VL-4B-Instruct` + NF4 4bit 量化（`RE0_VLM_QUANTIZE=auto`
按权重体积自动开关），2B 目录作为回退。`run.py` 启动时在独立 venv 拉起
`scripts/vlm_service.py`，主服务经 `HttpVLMClient` 调用 `/generate`、`/health`、`/model`。

常用开关：

| 变量 | 作用 |
|---|---|
| `RE0_VLM_MODEL` | 覆盖权重目录 |
| `RE0_VLM_QUANTIZE` | `auto` / `1` / `0` |
| `RE0_VLM_MAX_PIXELS` | 图片像素上限，默认不限制（原图） |
| `RE0_VLM_AUTOSTART=0` | 不自动拉起 VLM 服务，仅用规则版 |

工具调用使用 prompt 约束的 **JSON-in-content**，不依赖原生 Function Calling。
确定性指标（`agent/metrics.json`）是事实来源，与指标矛盾的 VLM 结论会被
`src/agent/vlm/validators.py` 丢弃。

## 测试

```bash
python tests/test_split_export.py
python tests/test_fill_label_holes.py
python tests/test_dataset_flip.py
python tests/test_propagation.py
python tests/test_jaw_interface.py
python tests/test_vlm_backend.py
python tests/test_vlm_router.py
python tests/test_vlm_evaluator.py
python tests/test_agent_rag.py
```
