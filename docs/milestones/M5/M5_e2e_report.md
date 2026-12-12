# M5-B 真实端到端验收 — 12 场景映射

> 2026-11-08 · 计划 §4.3 的 12 个业务场景与本轮证据的对应关系。

| # | 计划场景 | 实际执行 | 结果 | 证据 |
|---|---|---|---|---|
| 1 | 正常下颌完整流程 | 真实推理 19.7MB 下颌 OBJ 九步全链 | **PASS** | G3 lower 41/41（87.9s），样本 154746 |
| 2 | 正常上颌完整流程 | 真实推理 21MB 上颌 OBJ 九步全链 | **PASS** | G3 upper 41/41（79.0s），jaw=upper conf=0.981，12 牙，样本 160121 |
| 3 | 低置信度判颌 | 机制单测（阈值、标记、前端如实标注）；真实低置信样本缺失 | **PASS（机制）+ NOT_TESTED（真实样本）** | test_auto_jaw_backend 4 项；issue I-9 |
| 4 | 无效输入文件 | live 上传空文件/非法扩展/伪 file_id + A5 套件空 STL | **PASS** | M5-A 场景 A3/A4/A6 + 上传守卫 6 项 |
| 5 | 分割失败 | 故障注入：坏输入/中断/失败落库 | **PASS** | test_fault_injection 77/0 |
| 6 | QC WARNING | 真实样本 output=WARNING 如实保留 | **PASS** | 154746 样本 qc_summary（live 可查）|
| 7 | QC FAIL | 空 STL FAIL、无 manifest 诚实 FAIL、NOT_EVALUATED 显式 | **PASS** | test_qc_module 15 + M5-C S-F |
| 8 | 产物缺失 | 未登记 404 / 文件缺失 409 / SHA 不符 409 | **PASS** | C1 56 + M5-C S-B |
| 9 | 下载校验 | 下载字节 SHA-256 与登记对账 | **PASS** | M5-A F1（live）|
| 10 | 任务中断 | 强杀进程重启演练 + A4 恢复套件 | **PASS** | stability 报告 + A4 155/0 |
| 11 | 重复请求 | 读路径幂等 live 断言；写路径去重登记为观察项 | **PASS（读）/ I-8 登记** | M5-A H2 |
| 12 | 多任务并发 | 并发查询 8×16 全 200；真实推理并行 NOT_TESTED（单 worker 串行设计） | **PASS（查询）+ NOT_TESTED（并行推理）** | M5-A H3/H4 |

## 医学边界声明

以上全部为工程链路验收。分割/判颌质量 **NOT_VERIFIED**，
待 G6 依据医学评价标准与合规样本独立验证。
