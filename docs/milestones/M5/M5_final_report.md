# M5 综合验收 — 最终报告

> 计划编号 `V5-M5M6-MIGRATION-001` · 2026-11-08 · 分支 `feature/v5-imaging-migration`
> 医学效果：**NOT_VERIFIED**（无合规医学样本与评价标准；本报告只证明工程链路）。

## 1. 六域验收结论

| 域 | 范围 | 结论 | 核心证据 |
|---|---|---|---|
| M5-A 功能完整性 | 上传/判颌/分割/产物QC/视口/历史恢复 六域 38 场景 | **PASS**（36 PASS + 2 NOT_TESTED） | `M5_functional_acceptance_report.md`（逐场景四元组） |
| M5-B 真实端到端 | 下颌+上颌真实推理全链路 | **PASS** | G3 lower 41/41（87.9s）、G3 upper 41/41（79.0s，jaw=upper conf=0.981） |
| M5-C 安全 | R-M4A-01/02/03/05 + 新-01/新-02 | **PASS**（R-M4A-01 BLOCKED 如实登记） | `M5_security_audit.md`、M5-C 安全验收 24/24 |
| M5-D 稳定性恢复 | 服务重启/数据完整性/恢复报告 | **PASS** | 重启演练：29 产物+27 任务全保留、reconcile 零增量、20 待确认如实分流 |
| M5-E 前端真实功能 | 双尺寸渲染+13 端点+刷新恢复 | **PASS** | 无头 Chrome 1280/1920 实测截图；前端消费的全部 GET 端点 200 |
| M5-F 全量回归 | 全部套件本轮重跑 | **PASS** | `M5_regression_report.md` |

## 2. 本轮修复的真实缺陷（验收发现）

| 等级 | 缺陷 | 修复 | 提交 |
|---|---|---|---|
| P2 | V5 上传端点只查扩展名，弱于 V4（空文件/超大文件被接受） | `validate_upload_size` 守卫：空文件/超 512MB 入口拒绝 | e5ea4e5 |
| P2 | 新-01：无 input_path 时四类 QC 全部静默跳过 | `run_partial_qc`：三类照常评估 + input 显式 NOT_EVALUATED | c2a3449 |
| P2 | 新-02：reconcile 把 V4 目录登记为 V5 产物 | `sample_kind=v4_legacy` 如实标记 | c2a3449 |
| P1→关闭 | R-M4A-05：prepare_report/export_report 有副作用但无需确认 | requires_confirmation=True，票据流程锁定 | c2a3449 |
| — | M3-D 审计测试锁定旧缺口状态 | 断言反转为「缺口保持关闭」，R2-4 扩展到 4 工具 | 3ddd355 |

## 3. 验收标准对照（计划 §4.8）

- 核心业务场景全部有明确验收结论 ✅（38 场景逐条判定）
- P0/P1 问题关闭或经授权裁定 ✅（无 P0；P1 类 R-M4A-05 已关闭）
- 关键安全风险得到处理 ✅（R-M4A-02/03 有测试锁定；01 BLOCKED 如实登记）
- 恢复机制经过真实验证 ✅（真实杀进程重启演练）
- 前后端状态一致 ✅（13 端点 200 + 渲染实测）
- 测试报告完整 ✅（本目录 8 份）
- 医学效果标注 NOT_VERIFIED ✅

## 4. 遗留问题

见 `M5_issue_register.md`：无 P0/P1 未关闭项；P2/P3 与 NOT_TESTED 项已登记处置意见。
