# RE.0 SFT 数据目录

第一阶段 Qwen2-VL-2B 纯文本 LoRA 微调数据。规范见
[`docs/training/data_spec.md`](../../docs/training/data_spec.md)。

## 目录

```text
data/llm_sft/
  prompts/
    project_qa_v1.txt      # 专业问答/项目知识/诊断
    tool_result_v1.txt     # 工具结果解释
  seeds/
    seed_v1.jsonl          # 50 条样本，覆盖 5 类
  schema.json              # 样本 JSON Schema
```

`router_v1` 不单独存文件：训练时由
`src/agent/vlm/prompts.py::router_messages()` + 当前工具注册表生成，
确保训练和推理使用同一份工具 schema。

## 生成/扩充种子

`scripts/make_seed_sft.py` 是旧的 15 条生成器，已过时，**不要运行**，
否则会覆盖当前 50 条数据。

当前扩充脚本：

```bat
cd /d D:\RE.0
.venv\Scripts\python.exe scripts\make_seed_sft_v2.py
```

`make_seed_sft_v2.py` 只用于 15 → 50 的扩充：它读取现有 15 条、应用
已确认的修订、追加 35 条；如果文件已经是 50 条会直接退出，不会覆盖。
人工审核时如果直接改 JSONL，就不要再重跑生成脚本；两种方式不要混用。

## 校验

```bat
cd /d D:\RE.0
.venv\Scripts\python.exe scripts\validate_sft_data.py data\llm_sft\seeds\seed_v1.jsonl
```

当前种子结果：

```text
samples   : 50
categories: dental_qa 15, project_knowledge 10, diagnosis 10, tool_call 10, error_handling 5
errors    : 0
warnings  : 50  # 全部是 human_reviewed=false，正式训练前必须审核
```

校验器会检查：

- JSONL / 字段 / 类别 / prompt_id；
- 工具名是否存在、必填参数、Pydantic 参数校验；
- `tool_result_v1` 是否包含工具结果标记；
- `ok=false` 时是否错误声称成功；
- 重复 id / 完全重复消息；
- `source_refs` 文件是否存在。

## 重要限制

- **50 条样本都是 `human_reviewed=false` 的草稿**，不能直接用于正式训练；
- 不含患者影像/姓名；
- 第一阶段纯文本，不含三视图或视觉样本；
- 工具调用样本必须与当前 11 个工具 schema 对齐；工具变更后升
  `tools_version` 并重新生成。

## 下一步

1. 人工审核 50 条样本，审核通过后再把 `human_reviewed` 改为 `true`；
2. 增加 split / 去重 / 泄漏检查；
3. 通过后按需要扩到约 500 条并进入 LoRA smoke test。
