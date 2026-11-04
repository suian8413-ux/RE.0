# 目录结构地图

> 基准 commit：`f45e21b` ｜ 由真实 `ls` 核对（2026-11-05）

## 顶层

```text
data/            数据（raw/processed/annotations/splits/llm_sft/sft）
docs/            文档（project_kb/、agent/、contracts/、notes/、training/）
evals/           评测与训练资产（baseline/、v3_audit/、train_sft.py、gen_sft_v3.py）
models/          权重（agent/、finetuned/；vlm/ 权重实际在 D:\RE.0_vlm_spike\models）
output/          病例输出（<sample_id>/，含 agent/ 子目录）
research/        V3.0 升级产出（agent_upgrade/）
scripts/         生产链路与服务（agent_pipeline.py、vlm_service.py）
src/             源码五层 + ui/utils
tests/           测试（25 个 test_*.py，独立 main() 入口，逐文件运行）
```

## data/ 细节（真实核对）

- `data/annotations/{lower,upper}/`：同名逐顶点标注 JSON（推理切冠依据）
- `data/processed/`：预处理产物（含训练体素/label；D7 缺陷记录 _curv 缺失问题）
- `data/raw/`：原始网格
- `data/splits/`：训练/验证划分
- `data/llm_sft/`、`data/sft/`：SFT 数据（v3 数据集在 data/sft/）
- 病例命名：下颌 `output/<ID>/`，上颌 `output/<ID>_upper/`（03_outputs 契约）

## 关键文件速查

| 需求 | 文件 |
|---|---|
| 推理入口 | `src/inference/predictor.py`（predict_single / predict_single_enhanced） |
| UNet 定义 | `src/train/model.py` |
| 分割后端 | `src/agent/backends/segmentation.py` |
| 工具注册表 | `src/agent/tools/project_tools.py`（11 工具） |
| 生产链路 | `scripts/agent_pipeline.py` |
| MCP 服务 | `src/agent/mcp_server/server.py` |
