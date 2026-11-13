# M5 验收计划与执行方式

> 2026-11-08 · 依据《V5-M5M6 计划书》§4 编制并已执行完毕。

## 验收域与执行方式

| 域 | 方式 | 执行器/证据 |
|---|---|---|
| M5-A 功能完整性 | 活服务 HTTP + 套件引用，38 场景逐条记录输入/预期/实际/证据/状态 | `m4a_isolated/tests/test_m5ab_acceptance.py` |
| M5-B 真实端到端 | 真实推理（上下颌）+ 12 场景映射 | `g3_real_e2e.py --sample 00OMSZGW_lower/upper` |
| M5-C 安全 | 攻击场景注入 + 真实环境探测（symlink/WSL） | `test_m5c_security.py`、`test_m5a_upload_guard.py` |
| M5-D 稳定性 | 真实杀进程重启演练 + A4/故障注入回归 | 演练记录见 stability 报告 |
| M5-E 前端 | 无头 Chrome 双尺寸渲染 + 13 端点核对 + 深链接刷新 | 截图 + live 探测 |
| M5-F 回归 | 全部套件本轮重跑 | regression 报告 |

## 状态词约定

PASS / FAIL / SKIP / NOT_TESTED / BLOCKED 五态分开统计，不混计为「通过」。

## 报告索引

- `M5_functional_acceptance_report.md` — 38 场景明细（生成自本轮 JSON）
- `M5_e2e_report.md` — 12 端到端场景映射
- `M5_security_audit.md` — 安全验收
- `M5_stability_frontend_regression.md` — D/E/F 三合一
- `M5_issue_register.md` — 问题登记
- `M5_final_report.md` — 最终裁定
