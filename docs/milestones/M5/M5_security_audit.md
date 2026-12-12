# M5-C 安全审计报告

> 2026-11-08 · 执行器：`m4a_isolated/tests/test_m5c_security.py`（24/24）+ 全量安全回归

## 1. 延续风险处置结果

| 编号 | 风险 | 本轮处置 | 状态 |
|---|---|---|---|
| R-M4A-01 | 文件级 symlink 测试 2 条 SKIP | 实测 `os.symlink` → **WinError 1314（无特权）**；WSL 被沙箱策略阻止 | **BLOCKED**（环境限制，需特权/开发者模式环境复验；不冒充 PASS） |
| R-M4A-02 | 路径校验到实际打开之间的窗口 | 受控端点**每次请求现算 SHA-256**（v5_artifacts_api.py:377）——机制获测试锁定；残余窗口仅为「单次请求内 SHA 计算完成到 send_file 读取之间」 | **保留限制**（影响面已量化并登记） |
| R-M4A-03 | 同 inode 原地改写 | 测试证明：原地改写（含**尺寸不变**改写）→ 409 `artifact_integrity_mismatch`；路径替换 → 409 | **缓解措施验证通过** |
| R-M4A-05 | prepare/export_report 确认边界 | 两工具改 `requires_confirmation=True`；无票据调用 → `CONFIRMATION_REQUIRED`；票据流程（签发→绑定校验→一次性消费）测试锁定；M3-D 审计断言反转为「缺口保持关闭」 | **已关闭** |

## 2. 新观察项处置

| 编号 | 内容 | 处置 | 状态 |
|---|---|---|---|
| 新-01 | 无 input_path 时四类 QC 全部静默跳过 | 新增 `run_partial_qc`：result/output/task 照常评估，input 显式 `NOT_EVALUATED` 并写明原因；真实样本试算验证 `{'input':'NOT_EVALUATED','result':'PASS','output':'WARNING','task':'PASS'}`——不伪造 PASS | **已关闭** |
| 新-02 | reconcile 顺带登记 V4 目录 | 无 `agent/viewport_manifest.json` 的目录登记时标记 `sample_kind=v4_legacy`；零表结构变更；测试锁定 V4 目录标记、V5 样本不受影响 | **已关闭** |

## 3. 攻击场景测试矩阵（本轮新增）

| 场景 | 结果 |
|---|---|
| 同 inode 原地改写（内容变化） | 409 artifact_integrity_mismatch ✅ |
| 尺寸不变的原地改写（更隐蔽） | 409 ✅ |
| 登记后文件路径被替换为其他内容 | 409 ✅ |
| 登记行 rel_path 被污染为越界路径 | 409 artifact_record_invalid（不执行）✅ |
| 伪 artifact_id | 404 ✅ |
| sample_id/task_id 归属声明不符 | 403 ✅（C1 套件） |
| 路径穿越（编码 `%2e%2e`） | 404 ✅（live） |
| write 工具无票据调用 | CONFIRMATION_REQUIRED ✅ |
| 硬链接伪造 | 硬链接本身免特权可建，但内容不同即 409 ✅ |
| 文件级 symlink | BLOCKED（WinError 1314）|

## 4. 安全验收标准对照（计划 §4.4）

- P0/P1 安全问题全部关闭 ✅（R-M4A-05 为最高优先级问题，已关闭）
- 未关闭问题有明确风险等级和处置意见 ✅（R-M4A-01 BLOCKED 登记）
- 所有文件访问经过受控入口 ✅（受控端点是唯一取文件途径）
- Manifest 不被当作可信路径来源 ✅（按 artifact_id 反查登记行）
- 不允许前端自行拼接文件路径 ✅（viewport_core 仅透传后端 URL）
- 不允许将安全检查跳过冒充安全通过 ✅（BLOCKED/SKIP 如实标注）

## 5. 本轮全量安全回归

A5 路径安全 85+2SKIP、故障注入 77、M3-安全 7、M3-D 审计 52（更新后）——全部 PASS。
