# 08 · 回归测试报告

> 原则：本任务修改了 `agent_console.js`（凭据链路宿主文件），必须全量回归凭据与执行链路。

## 1. 测试套件结果（2026-11-10，本分支工作树）

| 套件 | 命令 | 结果 | 与修改前基线 |
|---|---|---|---|
| UI 凭据流静态守卫（C1-C16，一次性票据防重） | `node tests/test_ui_credential_flow.mjs` | ✅ 16/16 | 持平（16/16） |
| V5 Agent 核心（executor/service 语义） | `python -I tests/test_v5_agent_core.py` | ✅ 16/16 | 持平 |
| B005-R02 确认安全（对抗审查防线） | `python -I tests/test_b005_r02_confirmation.py` | ✅ 45/45 | 持平 |
| Agent 工具 | `python -I tests/test_agent_tools.py` | ✅ 2/2 | 持平 |
| V5 工具执行器 | `python -I tests/test_tool_executor_v5.py` | ✅ 27/27 | 持平 |
| **合计** | | **✅ 106/106** | 零回归 |

## 2. 真实 E2E（作为回归补充）

- 分割任务两次真实运行全部 COMPLETED（2/2 步），QC sample_id 回填正常，票据重放未发生 → 热修行为在本次 UI 改动后保持。
- 判颌对无 input_path 病例失败为**既有后端边界**（与 UI 改动无关，登记于 04 报告 #4）。

## 3. 源码守卫兼容性说明

`agent_console.js` 本轮改动（import morphicon、stepRow 图标、updateSteps 转换 morph）经 C1-C16 正则守卫逐条验证：确认凭据流（confirmation_token、authorizing 锁、finally 复位等）全部保持。改动未触碰 `authorize()/rejectPlan()/renderConfirmBar()` 任何逻辑。

## 4. 未执行项（如实登记）

- V431 旧执行链路（tests/test_v431_execution.py）：本任务未触碰 v431 路径，未执行。
- 前端构建：仓库为无构建 MPA，无构建步骤可跑；以静态语法检查（Node import 实测）+ 浏览器加载代替。
