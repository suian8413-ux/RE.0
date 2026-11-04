# 模型注册表（Model Registry）

> 基准 commit：`f45e21b` ｜ F5 修复：本篇是"当前权重评估记录"的权威来源；
> 文档/RAG 中的历史数字若与本篇冲突，以 `models/agent/*.json` 实测为准。

## 分割权重（生产）

| 权重 | 路径 | 大小 | 说明 |
|---|---|---|---|
| 下颌 UNet | `models/finetuned/lower_unet_best.pth` | 22,656,223 B | base16，约 5.65M 参数，2ch→15cls |
| 上颌 UNet | `models/finetuned/upper_unet_best.pth` | 22,656,223 B | 同结构，独立训练 |

评估记录：`output/*/agent/metrics.json`（按病例）；**无跨版本对照评估**——"最新比上一版好多少"目前无可回答数据，必须如实说明。

## 判颌分类器（生产）

- 权重：`models/agent/jaw_classifier.pth`
- **当前评估记录（权威）**：`models/agent/jaw_classifier_metrics.json` ——
  `val accuracy = 1.0（240 样本，confusion tn=120 fp=0 fn=0 tp=120）`，
  best_epoch=23，train 480 患者/960 样本。
- ⚠️ 历史数字漂移警示：项目文档/RAG 中流传过 99.58% 等数字；
  引用准确率时必须指向 metrics.json 并注明评估集，不得直接使用记忆中的历史数字（V3.0 F5）。

## VLM（助手底座）

- 生产：`Qwen3-VL-4B-Instruct` + NF4（路径 `D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct`，可用 `RE0_VLM_MODEL` 覆盖）
- 回退：`Qwen2-VL-2B-Instruct`（历史版本，非当前默认）
- 实验资产（未上生产）：`models/sft/lora_v1~v4/`（LoRA 实验适配器）
- 查询工具：MCP `list_model_checkpoints`（.pth 仅元数据，白名单限制）

## 版本记录

- re0_git：每个病例 manifest 的 `re0_git` 字段记录生成时代码版本
- VLM 切换历史：2B → 4B（2026-11-04，见 docs/project_kb/07_changelog.md）
