# P3 变更日志（P3_CHANGELOG）

> 增量记录：只列本阶段（2026-11-18）真实发生的变更，每条含动机 → 改动 → 验证。
> 分支 `feature/v5-ui-morphicons-001` @ 68ec5f0，全部未提交；对并行开发线（renderConfirmBar 契约 / ASR / errorHint / P1-05）严格增量，不回退。

## 2026-11-18 · P3 工作流修复 + 真实 E2E + Character 稳定性终验

### Added
- **新增回归防线套件 `tests/test_p3_workflow_ux.mjs`（19 断言）**：锁定 P1-1/P1-2/P2-1/P2-2/P2-3 五项修复（W1a–W7b 分组），防止回退。验证：套件 19/19 PASS（P3_TEST_RESULTS.md §2）。
- **新增四份 P3 归档文档**：`P3_PROGRESS.md`（完成率看板 12/13=92.3%）、`P3_CHANGELOG.md`（本文件）、`P3_RISK_REGISTER.md`（风险台账）、`P3_FINAL_AUDIT.md`（终审计）。
- **P0_CLOSEOUT 新增 §六**（Stage 4 交互动回归电池 B1–B6）与 **§七**（服务重启复验记录），§五遗留项改判 PASSED。
- **新增真实产出** `output/970b4374_0EJBIPTC_v431_20261118_132301/`：二次真实链路运行（12 颗 FDI 11-16/21-25/27，jaw=upper conf 0.998661，25 artifacts sha256 全对，QC PASS×3，verify ok）。
- E2E 截图证据 4 张（`evidence/p3_workflow_e2e/02–05*.png`）。

### Changed
- **`src/ui/v5/js/agent_console.js`（P3 审计五项修复，全部最小增量）**：
  - **P1-1 上传逐文件结果**：send() 区分成功 ids / 失败文件；`errors` 映射 failed Map；命中文件标 done 并记 fileId；未命中标 failed 并写 `p.failReason`（含服务端未返回记录的兜底文案）；catch 分支全部待上传标 failed 并截断错误消息；`clearAttachments()` 仅清除有 fileId 的芯片。
  - **P1-2 未送达标记**：`appendUser` 返回元素；新增 `markNotDelivered`（`dataset.bounced` 幂等守卫 + `.bounce-note` 提示）；runChat 支持 `onFail` 回调，`e?.code !== 'TIMEOUT'` 才触发（TIMEOUT=可能已被后台受理）；send / resume-replan / replan-adjust 三调用点接线。
  - **P2-1 ASR 泄漏**：`dispose()` 返回前对存活 micSession 先取快照再 `micReset() + micCleanup(session)`。
  - **P2-2 聚合 toast**：部分上传失败时 toast 列出失败文件名并明示"已保留附件栏可重试"；气泡含 `已上传 X/Y` 分母。
  - **P2-3 ASR hint 透传**：失败 toast 输出 `（${d.hint}）`，复活服务端真实提示（asr_api.py:59）。
  - 验证：19/19 静态断言 + E2E 实跑（含 §6.2 上传契约负向用例）+ 192 全量回归无回退。
- **`src/ui/v5/css/app.css`（最小 CSS 增量）**：新增 `.msg.user.bounced` 灰化 + `.bounce-note` 展示样式（P1-2 配套，W2f 锁定）。
- **`docs/p2_optimization/P0_CHARACTER_STABILITY_CLOSEOUT.md`**：§五遗留项改判（重启复验 PASSED）、§浸泡结果补"历史 PID/计划内重启"注记、新增 §六/§七。
- **`docs/p2_optimization/P3_TEST_RESULTS.md`**：初轮 5 处 FAIL 根因透明记录（过期断言 vs 已演进事实：credential C5 confirmation_token 契约、finalization P1/P3/P4 页面数 16→17、P5 avatar.html 豁免），**有据更新非弱化**。

### Fixed
- **G4 恢复条 stale 残留处置确认**（非缺陷）：一次性凭据在整页导航窗口送达后按安全契约失效，仅余 resume 条；行为符合设计（安全契约），已在 E2E 两端验证并写入 CLOSEOUT §六 B6 专项。
- **会话记录勘误**：此前"ASR :8021 自 11:38 起运行"为过期信息——重启前 8021 实际未监听；13:27 重启后才首次实际拉起（venv + sherpa-onnx 模型在位验证后启动）。已在 CLOSEOUT §七 与 P3_TEST_RESULTS.md §4 口径对齐。

### Verified（关键实测快照）
- 自动化回归：10 套件 / **192/192 断言**，退出码全 0，0 跳过。
- 真实 E2E ×2：`task_20261118_130603_83a69719`（81s 全链路 PASS）+ 二轮 `970b4374`（13:23:01–13:23:42 服务端独立完成，mid-run 切页零影响）。
- Character 电池 B1–B6：0 失败（14 页策略 / ×30 拖拽 / ×30 展开 / ×10 硬刷新 / ×20 隐藏恢复 / 工作流中切页）。
- 服务重启复验：安全窗口（running=[]、无 in-flight 写入）→ 幂等重启 → 4 端口 listening（8000/26560、8010/24548、8021/17364、8797/39572）→ FAB 位置与 LS 五键逐值恢复 → 探活 ok:true（5ms / 76ms 两轮）。
- 浸泡归档：33.46min / 372 采样 / 0 错误 / maxW=maxE=1 / bridge 全程 true。

### 未验证（诚实边界）
- P1-2 TIMEOUT 豁免线上触发（静态 W2c 已覆盖；无线上场景证据）→ NOT_VERIFIED，自动顺延。
- 医学正确性：NOT_VERIFIED（工程验收不声明医学判断；"程序质检 PASS ≠ 医学正确"免责已在 QC 页与任务记录双处落盘）。

### 运维插曲（2026-11-18 14:18 首次 / 11-20 07:5x 复现；收口后；RISK_REGISTER R11）
- **现象**：Flask/VLM/ASR 三个 python 进程两次无预警消失（Flask 日志末行均为正常 200、无 traceback、无 shutdown 输出；node 渲染器 :8797 两次均未受影响）。
- **根因（已定位）**：WER APPCRASH 显示 python.exe 0xc0000005 崩于 **Qt6Core.dll (6.12.0)**——两个 venv 均无任何 Qt 包，该 DLL 为第三方桌面软件注入 python.exe 的全局钩子，在 VLM 加载等特定时机触发访问违例。**非 RE.0 代码缺陷**。
- **处置**：11-20 07:59:11 四端口复起（8000→41200、8010→44212、8021→33004、8797→39572 保持）；python 服务改用 Start-Process + 日志重定向启动（`logs_flask_stdout/stderr.log`、`logs_asr_stdout/stderr.log`），退出时有迹可查；冒烟 PASS（/api/tasks total=50、/api/v5/health ok:true tools=25）；任务记录零丢失。
