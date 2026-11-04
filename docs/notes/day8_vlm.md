# Day 8：Qwen2-VL-2B Router + QC Evaluator

日期：2026-10-23

> **历史记录提示（2026-11-04）**：本文记录 2026-10-23 当时的 2B 实现，
> **不代表当前状态**。当前默认模型是 `Qwen3-VL-4B-Instruct` + NF4，
> 权重解析顺序、图像分辨率策略均已变化，以 `README.md`、
> `docs/project_kb/05_limitations.md` 与 `src/agent/vlm/qwen2vl.py` 为准。
> 另：本文第 56 行所述的"低置信度回退规则版"与第 71–74 行所述的
> "VLMRouter 对 clarify 做规则复核"在当前代码中**均不存在**
> （confidence 只作诊断字段；输出非法走 `_rescue_answer` 而非回退规则）。
> 本文"已知限制"中"图像分辨率 256/512"也已失效：样本级分析默认原图。

## 环境与权重

- 权重：`D:\RE.0_vlm_spike\models\Qwen2-VL-2B-Instruct`（外部目录，不进 git）
- **运行环境：Day 1 的 spike venv**
  - `D:\RE.0_vlm_spike\.venv\Scripts\python.exe`
  - torch / transformers / accelerate / qwen-vl-utils
- 主服务（项目 `.venv`）不再加载 transformers；它通过本地 HTTP 调
  `scripts/vlm_service.py`。`run.py` 启动时会自动拉起 VLM 服务：
  - `RE0_VLM_PYTHON` 可覆盖 spike 解释器路径；
  - `RE0_VLM_PORT` 默认 8010；
  - `RE0_VLM_AUTOSTART=0` 可关闭自动启动；
  - 启动后设置 `RE0_VLM_URL`，主服务用 `HttpVLMClient` 调它。
- 权重路径解析顺序：
  1. `RE0_VLM_MODEL`
  2. `--vlm-model`
  3. `D:\RE.0_vlm_spike\models\Qwen2-VL-2B-Instruct`
  4. `<project>/models/vlm/Qwen2-VL-2B-Instruct`

### 手动启动独立服务

```bat
D:\RE.0_vlm_spike\.venv\Scripts\python.exe scripts\vlm_service.py --port 8010
```

健康检查：

```bat
curl http://127.0.0.1:8010/health
```

## 新增

```text
src/agent/vlm/
  client.py       # VLMClient 协议 / VLMError
  qwen2vl.py      # Transformers 加载 Qwen2-VL-2B
  prompts.py      # Router / QC prompt
  validators.py   # JSON 提取、Router/QC 校验
  router.py       # VLM Router → Route（失败回退规则）
  evaluator.py    # 单牙/样本 QC Evaluator
tests/test_vlm_router.py
tests/test_vlm_evaluator.py
```

`ChatAgent` 增加 `vlm_router`；CLI：

```bash
python -m src.agent.cli chat --vlm \
  --vlm-model D:\RE.0_vlm_spike\models\Qwen2-VL-2B-Instruct
```

VLM 加载失败/输出非法/低置信度 → 自动回退规则 Router。

## 真实模型结果

### Router（文本）

| 用户输入 | VLM 路由结果 | 耗时 |
|---|---|---:|
| 列出最近的病例 | `list_samples {"limit":10}` | 1.4 s |
| 16号牙是什么 | `explain_fdi {"tooth_id":16}` | 1.1 s |
| 为什么没有18号牙 | `search_docs {"query":"为什么没有18号牙","top_k":5}` | 1.4 s |
| 删除这个病例 | `unsupported {"reason":"危险操作"}` | 0.8 s |

模型加载约 4–10 s；路由 1–2 s。

重要修正：2B 最初把“为什么没有18号牙”判成 `clarify`。已加两层保护：

1. prompt 明确“项目知识问题直接 search_docs，不要因为出现 18/智齿就澄清”；
2. `VLMRouter` 对 `clarify` 结果做规则复核：规则 Router 高置信度命中知识意图时优先采用规则结果。

### QC Evaluator（单牙）

对 `01343APK_upper_tooltest` 的 FDI 16（`collage_diag.png` + metrics）：

- 真实 VLM 输出里报告了一个 hole，但 `metrics.extra_boundary_loops=0`；
- `validate_qc_payload` 将其丢弃，并记录
  `defect[0] 报孔洞但 extra_boundary_loops=0，已丢弃`；
- 最终报告：`pass`，score=0.9，defects=[]，患者话术替换为默认安全话术；
- 单牙耗时约 50 s（含模型已加载）。

**结论：2B 零样本会误报缺陷，必须依赖确定性指标 + validator；这也是架构里“指标是事实来源”的原因。**

## 测试

```text
tests/test_vlm_router.py       3/3
tests/test_vlm_evaluator.py    4/4
tests/test_agent_chat.py       7/7
tests/test_agent_rag.py        3/3
tests/test_agent_tools.py      2/2
tests/test_jaw_classifier.py   6/6
tests/test_auto_jaw_backend.py 4/4
tests/test_agent_metrics.py    6/6
```

## 已知限制

- 2B 零样本 QC 会幻觉；validator 能挡住与指标矛盾的结论，但挡不住“图上看起来像”的主观描述；
- 单牙 QC 约 50 s；13 颗牙全量约 10 分钟，暂不适合聊天里同步调用；
- 目前 QC 评估是 CLI/wrapper，还没接成 `run_qc` 工具；
- 没有微调；prompt/示例仍是零样本；
- 没有浏览器聊天 UI；
- 图像分辨率 256/512，细粒度粗糙度仍不可靠。

## 下一步

- 把 `QCEvaluator` 接成 `run_qc(sample_id, tooth_id?)` 工具（带超时/降级），再考虑聊天调用；
- 或按原计划进入 Day 9 语音；
- 微调（Day 11）优先用真实失败案例构造 Router/QC 数据。
