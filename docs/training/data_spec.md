# RE.0 VLM 微调数据规范 v0.1

日期：2026-10-30  
状态：第一版，种子数据待人工审核  
适用范围：第一阶段纯文本 SFT（LoRA），训练 Router + 项目问答 + 故障诊断 + 工具结果解释

> **版本提示（2026-11-04）**：本规范撰写时的基座是 Qwen2-VL-2B；
> **当前默认基座已切换为 `Qwen3-VL-4B-Instruct` + NF4**。
> 数据格式（JSON-in-content、5 类配比、schema）仍然适用，但训练前必须
> 重新核对 4B 的 chat template、显存预算与 LoRA/QLoRA 可行性，
> 不能沿用本文针对 2B/8GB 的结论。当前现状以 README 与代码为准。

---

## 1. 目标与边界

### 目标

用监督微调让**当前默认 VLM（Qwen3-VL-4B-Instruct，NF4 量化）**成为 RE.0 的专用助手
（本文撰写时为 Qwen2-VL-2B，见文首版本提示）：

- 理解 3D 牙齿分割的术语、输入输出和已知限制；
- 能根据用户请求生成合法的工具调用 JSON；
- 能根据真实工具结果解释成功、警告和错误；
- 对未知或证据不足的问题明确说明，不编造。

### 不做什么

- 不做全量微调；
- 第一阶段不训练视觉能力，不使用牙齿图像/三视图样本；
- 不让模型直接执行文件操作、分割或删除；
- 不用微调模型替代确定性指标或 RAG 事实来源；
- 不把未审核的 AI 生成内容当正确答案。

---

## 2. 三个 Prompt 模板

训练和推理必须使用同一份 prompt。每个样本用 `prompt_id` 指定模板；训练脚本在拼接时把模板作为 system 消息注入。

| prompt_id | 用途 | 来源 | 说明 |
|---|---|---|---|
| `router_v1` | 工具调用/危险操作/澄清 | 由 `src/agent/vlm/prompts.py` 的 `router_messages()` + 当前工具清单生成 | 训练时必须用与推理相同的工具 schema；工具变更要升版本 |
| `project_qa_v1` | 专业问答、项目知识、故障诊断 | `data/llm_sft/prompts/project_qa_v1.txt` | 固定文本，版本化管理 |
| `tool_result_v1` | 解释真实工具执行结果 | `data/llm_sft/prompts/tool_result_v1.txt` | 输入包含 `工具结果：{...}` |

### router_v1 的输出协议

只允许四种动作：

```json
{"action":"call_tool","tool":"run_segmentation","arguments":{"input_path":"D:\\scan\\foo.obj","jaw":"auto","mode":"auto","overwrite":false},"confidence":0.95}
{"action":"answer","text":"...","confidence":0.9}
{"action":"clarify","question":"...","confidence":0.9}
{"action":"unsupported","reason":"...","confidence":1.0}
```

要求：

- 一行合法 JSON，不要 Markdown 代码块；
- `call_tool` 的工具名必须来自当前注册表；
- 参数必须通过对应 Pydantic 模型校验；
- 缺少必要参数时用 `clarify`，不要编造路径或 `sample_id`；
- 删除、重训、改配置、执行命令用 `unsupported`；
- 只有工具真实返回结果后，才能报告执行成功。

---

## 3. 数据类别与初始配比

| category | 数量 | 用途 | prompt | 主要来源 | 审核重点 |
|---|---:|---|---|---|---|
| `dental_qa` | 150 | 3D 牙齿分割术语、流程、FDI 基础 | `project_qa_v1` | 公开牙科资料 + 项目术语文档 | 术语准确，不编造项目细节 |
| `project_knowledge` | 100 | RE.0 架构、输出、限制、参数 | `project_qa_v1` | `docs/project_kb`、代码 docstring、README | 每条有路径/行号依据 |
| `diagnosis` | 100 | 分割失败的排查与解释 | `project_qa_v1` | 后端错误路径、测试、FAQ、真实日志 | 先要证据，再给结论；不甩锅模型 |
| `tool_call` | 100 | 生成合法工具调用 | `router_v1` | `registry.py`、`project_tools.py`、`router.py` | 工具名/参数/枚举合法 |
| `error_handling` | 50 | 工具错误、危险操作、避免臆测 | `router_v1` 或 `tool_result_v1` | 错误码、审计日志、测试 | 不把失败说成成功 |

合计 500 条。先做 50–100 条种子并审核，再扩充。

---

## 4. 统一 JSONL 字段

一行一个 JSON 对象，UTF-8，不使用 BOM。

```json
{
  "id": "proj_0001",
  "category": "project_knowledge",
  "prompt_id": "project_qa_v1",
  "messages": [
    {"role": "user", "content": "为什么上颌输出目录带 _upper？"},
    {"role": "assistant", "content": "上颌会在基础名后追加 `_upper`，下颌保持基础名。这样同一患者的上、下颌不会写进同一个目录而互相覆盖。依据：`src/inference/predictor.py` 的 `output_sample_name`。"}
  ],
  "meta": {
    "source_refs": ["src/inference/predictor.py:216-227", "docs/project_kb/06_faq.md:3-5"],
    "verification": "code_review",
    "human_reviewed": false,
    "split_group": "doc:06_faq:upper_suffix",
    "difficulty": "easy",
    "tools_version": null,
    "expected_tool": null,
    "expected_error_code": null,
    "review_notes": "AI 辅助起草，待人工审核"
  }
}
```

字段规则：

- `messages` 不包含 system；system 由 `prompt_id` 注入；
- 最后一条必须是 `assistant`；
- 第一阶段只允许 `user` / `assistant` 角色；
- 多轮对话可以有多个 user/assistant 对；
- 工具调用样本的 assistant 内容是 JSON 字符串，不是对象；
- 不在样本里放患者姓名、原始影像或可识别信息；
- `human_reviewed=false` 的样本不得进入正式训练集。

---

## 5. 每类数据的格式

### 5.1 dental_qa

用途：解释术语、FDI、网格、分割流程等通用知识。

格式：标准两轮问答。回答要短，先结论后解释；涉及项目能力时必须引用项目文档，不能把通用牙科知识说成 RE.0 已实现的功能。

示例问题：

- 单牙 STL 为什么是开放壳？
- FDI 11 和 21 分别在哪？
- 牙冠域切割和未切割分割有什么区别？

### 5.2 project_knowledge

用途：RE.0 的架构、参数、输出、限制。

要求：

- 每条回答至少一个 `source_refs`；
- 回答里保留关键路径/参数/牙位；
- 不把 `docs/notes` 的开发日志当成稳定用户事实，除非已同步到 `docs/project_kb`；
- 对“支持/不支持”要给出具体范围。

### 5.3 diagnosis

用途：用户报告异常时，按证据排查。

要求：

- 先确认现象和输入，再给排查顺序；
- 明确区分：已确认事实 / 需要看输入 / 当前不支持 / 证据不足；
- 不直接说“模型有问题”，先检查输入、判颌、标注、输出目录和日志；
- 引用真实错误码或文档。

推荐回答结构：

```text
先看 X；如果是 A，则……；如果是 B，则……。
目前不能仅凭这句话确定原因，需要你提供 manifest/warnings/输入文件信息。
```

### 5.4 tool_call

用途：把自然语言请求转成合法工具调用。

要求：

- assistant 输出一行 JSON；
- 工具名必须来自当前 11 个工具；
- 参数通过 Pydantic 校验；
- 缺少路径/sample_id 时用 `clarify`；
- 危险操作用 `unsupported`；
- 不编造 `sample_id`、文件路径、牙位；
- `confidence` 与请求明确程度一致，明确请求用 0.9 以上。

示例：

```json
{"action":"call_tool","tool":"run_segmentation","arguments":{"input_path":"D:\\scan\\foo.obj","jaw":"auto","mode":"auto","overwrite":false},"confidence":0.95}
```

### 5.5 error_handling

用途：解释工具结果或危险操作，避免“没执行却说成功”。

格式 A：Router 层危险操作

```json
{"action":"unsupported","reason":"删除病例属于危险操作，当前不开放。","confidence":1.0}
```

格式 B：工具结果解释（`prompt_id=tool_result_v1`）

user 内容包含：

```text
用户请求：帮我分割 D:\scan\missing.obj
工具结果：{"ok":false,"tool":"run_segmentation","error":{"code":"input_not_found","message":"输入文件不存在：..."}}
```

assistant 必须：

- 明确说没有执行/失败；
- 保留错误码和关键路径；
- 给下一步；
- 不声称分割成功。

### 5.6 多轮工具调用

第一阶段不使用原生 tool role，用普通消息模拟：

```text
user:      帮我分割 D:\scan\foo.obj
assistant: {"action":"call_tool","tool":"run_segmentation",...}
user:      工具结果：{"ok":true,"tool":"run_segmentation","data":{...}}
assistant: 分割完成：下颌，no_cut，14 颗牙……结果目录……
```

训练时最后一条 assistant 才是学习目标；前面的 assistant 工具调用也可以作为历史上下文。

---

## 6. 质量标准

### 必须满足

- 事实有依据：代码/文档/真实工具结果；
- 数字、牙位、路径、参数与来源一致；
- 工具调用 JSON 合法且参数通过校验；
- 失败样本不出现“成功/已完成”；
- 不确定时明确说明，不猜；
- 中文简洁，避免空泛建议；
- 无患者隐私信息。

### 直接丢弃

- 编造项目功能、实验结果、文件路径；
- 把 `docs/notes` 的临时实验结论当成稳定事实；
- 工具名/参数不存在；
- 缺少 `sample_id` 却直接调用 `get_sample_info`；
- 没有工具结果却声称“分割完成”；
- 与当前代码矛盾的旧文档结论；
- 重复或近似重复样本。

### 不确定性标签

回答中尽量使用以下口径：

- “已确认”：有代码/文档/结果支持；
- “需要看输入”：依赖用户文件或运行结果；
- “当前不支持”：如 18/28/38/48；
- “证据不足”：必须进一步检查。

---

## 7. 数据来源与提取方式

### 可直接从真实代码/日志提取

| 来源 | 可提取内容 |
|---|---|
| `src/agent/tools/project_tools.py` | 工具名、参数、返回字段、错误码 |
| `src/agent/tools/registry.py` | 权限、确认、错误 envelope |
| `src/agent/backends/segmentation.py` | 分割失败路径、判颌/标注/输出冲突 |
| `src/agent/schemas.py` | 请求/返回/Manifest 字段 |
| `src/agent/vlm/router.py` + `prompts.py` | Router JSON 协议、工具 schema |
| `docs/project_kb/*.md` | 架构、流程、输出、FDI、限制、FAQ |
| `tests/*.py` | 期望行为、错误处理、边界条件 |
| `output/*/manifest.json` | 真实 sample_id、jaw、mode、warnings |
| `output/_agent/audit.jsonl` | 真实工具调用与错误（目前仅 74 条） |

### 需要人工设计或辅助生成

- 专业牙科术语问答（需领域审核）；
- 故障诊断的多步追问；
- 工具调用的同义表达、缺参、错误路径；
- 多轮对话中的上下文保持；
- 危险操作/提示注入的拒绝话术；
- 对未知问题的“证据不足”回答。

### 合成数据规则

- 强模型只负责起草，不负责定稿；
- 每条必须有 `source_refs` 和审核记录；
- 合成样本不得引入代码里不存在的参数/返回值；
- 合成比例初期不超过 50%，且必须与真实代码/文档样本混合。

---

## 8. 审核流程

```text
AI/人工起草
  → 事实核对（代码/文档/真实结果）
  → 人工审核（领域 + 项目）
  → 格式校验（validator）
  → 去重/泄漏检查
  → 冻结进 train/val/test
```

审核字段：

- `verification`: `draft` / `code_review` / `doc_review` / `manual_review`
- `human_reviewed`: 必须是 `true` 才能进正式训练集
- `review_notes`: 审核人、日期、待确认点

建议：

- 项目知识/工具调用：至少 1 人对照代码审核；
- 牙科专业问答：需要懂牙科的人审核；
- 测试集：必须人工审核，且训练前冻结；
- 不接受“看起来对”作为通过标准。

---

## 9. 训练/验证/测试划分与防泄漏

### 分组键 `split_group`

- 病例派生样本：用 base name（来自 `data/splits/base_name_*.txt`）；
- 文档派生样本：用文档路径 + heading；
- 场景派生样本：用场景族，如 `scenario:jaw_auto_low_confidence`；
- 工具调用模板：用工具名 + 场景，不要按句子随机分。

### 比例

- train 80% / val 10% / test 10%；
- 500 条时 test 约 50 条；
- 同一病例、同一文档段落、同一场景族不得跨 split；
- 近似重复（问句相似度高/答案相同）必须去重；
- 测试集冻结后不得再用于调参。

### 当前可复用划分

`data/splits/base_name_train_fold.txt`（419）、`base_name_val_fold.txt`（90）、`base_name_test_fold.txt`（91）。病例派生样本优先沿用这套划分，避免与 3D 模型评估泄漏。

---

## 10. 版本管理

每个样本记录：

- `prompt_id` + prompt 文件版本；
- `tools_version`（Router 样本）；
- `source_refs`（路径 + 行号）；
- `data_version`（数据集版本，如 `sft-v0.1`）。

工具 schema 或 prompt 改动后：

- 升 `tools_version`/`prompt_id`；
- 重新渲染 Router 样本；
- 重新跑 validator；
- 不能新旧版本混训而不记录。

---

## 11. 当前种子数据与下一步

当前提供：

- `data/llm_sft/prompts/project_qa_v1.txt`
- `data/llm_sft/prompts/tool_result_v1.txt`
- `data/llm_sft/schema.json`
- `data/llm_sft/seeds/seed_v1.jsonl`（15 条，覆盖 5 类）
- `scripts/validate_sft_data.py`

校验命令：

```bat
cd /d D:\RE.0
.venv\Scripts\python.exe scripts\validate_sft_data.py data\llm_sft\seeds\seed_v1.jsonl
```

当前校验记录（2026-10-30）：

```text
samples: 15
categories: dental_qa 2, project_knowledge 3, diagnosis 3, tool_call 4, error_handling 3
errors: 0
warnings: 15  # 全部为 human_reviewed=false，正式训练前必须人工审核
```

反向测试：把 `run_segmentation.arguments` 改成空对象、把失败工具结果后的回答改成“分割成功”，
validator 能分别报出“缺少必填参数 input_path”和“ok=false 却声称成功”。

下一步：

1. 人工审核 15 条种子；
2. 按类别扩到 50–100 条；
3. 通过 validator + 去重 + 分组检查；
4. 再决定是否扩到 500 条并开始 LoRA smoke test。

---

## 12. 已知限制

- 当前工具调用是 prompt 约束的 JSON-in-content，不依赖原生 Function Calling；
  4B 是否原生支持 tool token 未验证，训练前需核对 chat template；
- 8GB 显存下 4B-NF4 推理实测显存约 2.71 GB；文本 LoRA/QLoRA 的**训练**可行性未验证，
  训练前必须做 smoke test；
- 真实失败日志只有 4 条，故障诊断样本主要靠代码/文档/人工设计；
- `docs/project_kb/05_limitations.md` 的 VLM 状态描述已于 2026-11-04 修正；
  训练样本仍须以当前代码为事实来源；
- 本规范不包含视觉训练；三视图/QC 的视觉能力仍由现有 VLM 提示词 + validator 负责。
