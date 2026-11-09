# 阶段 0.5 验证代码清单（主仓仅存清单，代码留在隔离 worktree）

**批次**：`V5-BATCH-20261106-002`
**代码根目录**：`D:\RE.0_v5_stage05_langgraph\stage0_5\`（**未复制到主仓 `src/`，未接入生产服务**）
**哈希口径**：文件字节 SHA-256 前 12 位；行数含空行。

| 文件 | 行数 | SHA-256(12) | 职责 |
|---|---:|---|---|
| `common.py` | 235 | `1304c2510c03` | 隔离路径强校验、六类 ID、operation 台账（执行前置幂等）、invocations 计数、日志、Checks、生产哈希只读核对 |
| `mock_model.py` | 69 | `2f8eb9b83bbd` | `IsolatedChatModel(BaseChatModel)`：确定性假模型，支持 normal/structured/timeout/service_error/long_context |
| `probe_api.py` | 131 | `cb2383d873cd` | API 探测：确认已安装版本的真实可用接口，避免凭文档猜参数 |
| `resume_driver.py` | 126 | `5f7d3f2ab379` | 跨进程驱动：`start/inspect/resume/reject/badtoken/crash/recover`，每次为独立进程 |
| `run_all.py` | 478 | `760ee993dd4f` | 10 项验证统一执行器 + 汇总 + 生产哈希前后校验 |
| `task_adapter.py` | 126 | `b27c933c4aca` | 真实 TaskService/ChatStore 隔离适配 + `NODE_WRITE_MATRIX` |
| `tool_adapter.py` | 146 | `91ef3e53a988` | `IsolatedToolRegistry`：Schema/发现/校验/权限/确认/异常转换/幂等；3 个模拟工具 |
| `workflow.py` | 271 | `d55527b15245` | `StateGraph` 最小流程 + 条件边 + `interrupt()` + 动态重规划 + 稳定 operation_id |

**依赖锁定**：`requirements-stage05.lock`（29 包，纯净 venv `pip freeze`）
**证据**：`evidence/` 下 13 个文件（T01~T10 JSON、test_results.json、session.json、run_all_console.log）
**日志**：隔离 worktree `stage0_5/_isolated/logs/*.jsonl`

## 复核方式

```bash
cd D:/RE.0_v5_stage05_langgraph
./.venv_stage05/Scripts/python.exe stage0_5/probe_api.py
./.venv_stage05/Scripts/python.exe stage0_5/run_all.py
```

预期输出：`TOTAL: 124 passed, 0 failed` / `PRODUCTION UNCHANGED: True` / 退出码 0。

## 边界声明

- 上述 `.py` 文件**不属于** RE.0 生产代码，不在 `src/` 下，不被任何 Flask 路由导入
- 主仓 `research/agent_upgrade_v5/stage0_5/` 仅含 Markdown 报告、`.lock`、证据 JSON 与日志文本
- 隔离验证结果**未接入**生产服务（指令 §五禁止项）
- 若用户批准后续集成，应走 G2 契约冻结 + 独立授权，不得直接复制进 `src/`
