# Day 7：规则版 Chat Agent + Persona + Memory

日期：2026-10-23

## 目标

不接 VLM，先用规则路由把“工具 + RAG”包成可对话、会确认、有基本共情的 Agent。
Day 8 接 Qwen2-VL-2B 时，它就是 VLM 输出非法/低置信度时的兜底。

## 新增

```text
src/agent/chat/
  __init__.py
  agent.py        # ChatAgent 主循环、工具调用、结果格式化
  router.py       # 规则意图路由
  persona.py      # 语气、共情、回复模板
  memory.py       # 当前病例 + 最近轮次 + 偏好
  guardrails.py   # 危险操作/提示注入/医疗安全
tests/test_agent_chat.py
```

CLI 新增：

```bash
python -m src.agent.cli chat
python -m src.agent.cli chat --sample 01343APK_upper_tooltest
```

## 支持的意图

| 意图 | 示例 | 行为 |
|---|---|---|
| 列病例 | 列出最近的病例 | `list_samples` |
| 查病例 | 01343APK_upper 怎么样 | `get_sample_info` + `get_metrics` |
| 解释 FDI | 16 号牙是什么 | `explain_fdi` |
| 项目知识 | 为什么没有 18 号牙 | `search_docs`（BM25 RAG，带引用） |
| 跑分割 | 帮我分割 D:\scan\foo.obj | 先确认，再 `run_segmentation` |
| 渲染 | 渲染 01343APK_upper | 先确认，再 `render_sample` |
| 导出 | 导出 01343APK_upper 报告 | `export_report` |
| 危险操作 | 删除这个病例 | 拒绝，不调工具 |
| 情绪 | 我有点担心 | 共情回复 |
| 帮助/寒暄 | 你好 / 能做什么 | Persona 模板 |

## 确认流程

```text
用户：帮我分割 D:\scan\foo.obj
RE.0：要我现在分割 foo.obj（jaw=auto，mode=auto）吗？
      确认执行吗？回复 y/是 执行，n/否 取消。
用户：y
RE.0：分割完成：foo_upper，上颌，cut，13 颗牙……
```

未确认前不会调用 `run_segmentation` / `render_sample`。

## Memory

- 当前 `sample_id`；
- 最近 12 轮对话；
- 简单偏好；
- 默认持久化到 `data/processed/agent_chat/memory.json`（gitignore）。

支持：

```text
sample 01343APK_upper      # 切换当前病例
clear                      # 清空记忆
```

## Guardrails

- 删除/清空/重训/改配置/执行命令 → 拒绝；
- 提示注入 → 拒绝；
- 医疗问题自动加“具体请以医生检查为准”；
- 工具错误转成人话，不抛 traceback。

## 测试

```text
tests/test_agent_chat.py  7/7 passed
tests/test_agent_rag.py   3/3 passed
tests/test_agent_tools.py 2/2 passed
```

## 端到端示例

```text
你> 16号牙是什么
RE.0> 16 是上颌右侧第一磨牙。当前 14 类分割支持这个牙位。

你> 为什么没有18号牙
RE.0> 根据项目文档：
      - 当前 14 类只覆盖 11–17 / 21–27 / 31–37 / 41–47；
        18/28/38/48 智齿未训练。（docs/project_kb/06_faq.md:11-14）

你> 01343APK_upper_tooltest 怎么样
RE.0> 上颌，cut，13 颗牙。自动判颌 confidence=0.9986。
      指标未见额外边界环或非流形边。
      以上是技术质检信息，不构成临床诊断；具体请以医生检查为准。
```

## 已知限制

- 规则路由不是自然语言理解；同义改写可能落到 unknown；
- 不接 VLM，不能看图/出报告；
- 不做长期用户画像；
- 多步任务（先渲染再查指标）需要继续对话，不会自动编排；
- 危险操作只拒绝，不做二次确认流程。

## 下一步

Day 8：Qwen2-VL-2B 接入，规则 Router 作为兜底。
