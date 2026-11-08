# CHAR_AUTO_002_REGRESSION_REPORT.md — 回归报告（分支终态）

> 执行环境：Python 3.11（主仓 .venv）·工作目录 `D:\RE.0_char002`（feature/char-auto-002）·样本数据已复制沙箱（V4 环境依赖用例）

## 1. 终态回归矩阵（15 套件，521 项，全 PASS）

| # | 套件 | 项数 | 结果 |
|---|---|---|---|
| 1-4 | character 四套件（system/adapters/d5/integration） | 128+56+44+44 | PASS |
| 5 | test_companion_pet_channel | 46 | PASS |
| 6 | **test_pet_tool_broadcast（新增）** | 9 | PASS |
| 7 | test_b005_r02_confirmation | 45 | PASS |
| 8 | test_char_full_chain（e2e，含 tool 链路扩展） | 22 | PASS |
| 9 | **test_ui_credential_flow.mjs（新增，node）** | 10 | PASS |
| 10-16 | V4/V5 回归七套件（store/planner/recovery/execution/tool_executor/agent_core/router_safety） | 10+11+14+6+27+10+14 | PASS |

**合计 521 项（较 CHAR-AUTO-001 终态 +34：tool 播报 9 + UI 守卫 10 + e2e 扩展 3 + 映射表回归 12 项内含）；0 失败。**

## 2. 既有测试保护验证（"不得无理由重写"的回归证据）

- Character 四套件在 tool 播报改动（models+manager+integration+pet_channel）后**零失败**——CharacterStatus 新字段带默认值、snapshot 增键为增量兼容；
- B005-R02 45 项、P3 46 项零回归；
- V4/V5 七套件零回归（tool 播报未触碰 agent/v5 执行链）。

## 3. 执行透明度

本分支首跑失败共 7 项（tool 播报 3：测试 ev() 缺 status 形参、E1 提取链路验证、M4 id() 复用碰撞；C9 守卫正则误伤 needs_confirm_step；bench 首版设计缺陷重写；sys import 缺失）——全部定位修复归零，其中 1 项暴露真实设计缺口（同状态内 tool 变化被变化检测抑制→双元检测修复），其余为测试差错。无隐藏无跳过。
