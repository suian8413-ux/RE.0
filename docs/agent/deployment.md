# RE.0 专业 AI 助手部署文档（阶段八）

> 更新：2026-11-04 ｜ 对应版本：阶段一~八成果（git `0bfea90` 之后）

## 1. 架构总览

```text
用户查询
  → AgentRouter（src/agent/router/，三层分类：skill / ambiguous / unknown）
      ├─ skill 命中   → Skill 执行（src/agent/skills/，8 个）
      │                 → ToolRegistry（src/agent/tools/registry.py，权限/确认/审计）
      ├─ ambiguous    → 返回候选 + RAG 参考答案
      └─ unknown      → 只读检索回退（MCPBridge → src/agent/retrieval/）
                        + RAG 文档检索（src/agent/rag/，BM25，索引自动重建）
                        → 4B 合成自然语言回答（带 来源: path 引用）
  审计落盘：output/agent/（AuditLogger）
```

VLM：`Qwen3-VL-4B-Instruct` + NF4（bitsandbytes 双量化），默认路径
`D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct`（可用 `RE0_VLM_MODEL` 覆盖）。
显存峰值约 4.4GB（推理），RTX 5060 Laptop 8GB 内安全。

## 2. 运行环境

| 项 | 值 |
|---|---|
| Python venv（VLM/全链路） | `D:\RE.0_vlm_spike\.venv`（torch 2.11+cu128、transformers 5.20.2、bitsandbytes、peft 0.21.2、mcp 2.3.0） |
| Python venv（工具/测试） | `D:\RE.0\.venv` |
| 入口脚本 | `scripts/agent_pipeline.py` |
| 评测资产 | `evals/baseline/`（50 题测试集 + runner）、`evals/train_sft.py` |

## 3. 快速开始

```bat
:: 单次查询
D:\RE.0_vlm_spike\.venv\Scripts\python.exe scripts\agent_pipeline.py "模型能分割智齿吗？"

:: 交互 REPL
D:\RE.0_vlm_spike\.venv\Scripts\python.exe scripts\agent_pipeline.py

:: 不加载 4B（纯检索模式，秒回）
D:\RE.0_vlm_spike\.venv\Scripts\python.exe scripts\agent_pipeline.py --no-vlm "项目的输入是什么格式"

:: 挂载可选 LoRA（阶段七 lora_v1，事实 +10.4pp 但有轻微回退，默认不推荐）
D:\RE.0_vlm_spike\.venv\Scripts\python.exe scripts\agent_pipeline.py --adapter models/sft/lora_v1 "..."
```

## 4. 配置选型结论（阶段六~八实测）

| 配置 | 事实 | 工具 | 证据 | 结论 |
|---|---|---|---|---|
| A 裸 4B | 37.91% | 100% | 100% | 会做事，不识项目 |
| B1 LoRA SFT | 48.33% | 95% | 90% | 事实 +10pp 但有回退，不稳定 |
| **C 裸 4B + RAG** | **75%+** | 100% | 100% | **生产选型：RAG 主管道** |

失分归因（C）：全部为 BM25 top-3 召回未命中（模型正确拒答而非编造），
后续优化方向是检索（top_k、查询改写、索引分块），不是训练。

## 5. MCP 服务（可选对外暴露）

```bat
:: stdio JSON-RPC，8 个只读工具，窄白名单（metrics.json ≤256KB、.pth 仅元数据）
D:\RE.0\.venv\Scripts\python.exe -m src.agent.mcp_server
```

客户端配置（如 Claude Desktop / 通用 MCP host）：command 指向上面的 python，
args 为 `["-m", "src.agent.mcp_server"]`，cwd 设为 `D:\RE.0`。

## 6. 安全边界

- 权限三级：READ（自由调用）/ SAFE_ACTION（run_segmentation、render_sample 需确认）/ DANGEROUS（删除、重训、改配置——默认不注册）；
- 管道默认 `confirm=False`：SAFE_ACTION 返回 needs_confirmation，CLI 加 `--confirm` 才放行；
- 全部工具调用经 AuditLogger 落盘审计。

## 7. 已知边界与遗留

- Router 对含具体 sample_id 的查询（"01343APK 的检测结果"）目前走检索回退而非工具直调，回答可用但非最优（阶段五消解表待扩充）；
- 受限执行工具（run_jaw_classifier 等 5 个）待权限模型授权后实现；
- 评分器存在同义低报 / 子串高报噪声（阶段六报告 §8），改进不影响选型结论。
