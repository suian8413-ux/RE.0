# P3 自动化回归测试结果（P3_TEST_RESULTS）

> 阶段：P3 工作流修复 · 自动化回归
> 日期：2026-11-18（Asia/Shanghai）
> 执行方式：`node tests/<suite>.mjs`，全部为对源码的**只读静态断言**（read-only regex/source assertions），不修改任何被测文件。
> 判定口径：**只认 PASS；FAIL 必须先根因再处置**（修复代码或以事实为据更新过期断言，禁止跳过/弱化/mock 放行）。

---

## 1. 总表（10 套件 / 192 断言 / 全绿）

| # | 套件 | 断言数 | PASS | FAIL | 退出码 | 覆盖对象 |
|---|------|--------|------|------|--------|----------|
| 1 | test_asr_modal_fill.mjs | 5 | 5 | 0 | 0 | ASR 弹窗填充链路（P2-1/P2-3 关联） |
| 2 | test_bc_interaction.mjs | 19 | 19 | 0 | 0 | 看板娘交互（气泡/拖拽/生命周期） |
| 3 | test_character_stability.mjs | 22 | 22 | 0 | 0 | Character 稳定性守卫（W/E 泄漏、桥、隐藏策略） |
| 4 | test_dynamic_island.mjs | 21 | 21 | 0 | 0 | 灵动岛交互 |
| 5 | test_p3_workflow_ux.mjs | 19 | 19 | 0 | 0 | **本轮新增**：P1-1/P1-2/P2-1/P2-2/P2-3 五项修复的回归防线 |
| 6 | test_ui_credential_flow.mjs | 17 | 17 | 0 | 0 | 凭据/授权流（C1–C16） |
| 7 | test_ui_finalization.mjs | 15 | 15 | 0 | 0 | 收尾结构守卫（P1–P15） |
| 8 | test_v5_ia_navigation.mjs | 33 | 33 | 0 | 0 | IA 导航结构 |
| 9 | test_v5_liquid_fusion.mjs | 20 | 20 | 0 | 0 | 液态融合视觉 |
| 10 | test_v5_motion.mjs | 21 | 21 | 0 | 0 | 动效链路 |
| | **合计** | **192** | **192** | **0** | — | |

> 注：test_character_stability.mjs 与 test_p3_workflow_ux.mjs 的输出格式为
> `N passed, M failed`（非 `[PASS]/[FAIL]` 逐条），故汇总脚本中 pass/fail 计数显示为 0/0，
> 已单独复跑取尾部行核对：`22 passed, 0 failed` / `19 passed, 0 failed`，退出码均为 0。

---

## 2. 本轮新增套件：test_p3_workflow_ux.mjs（19 断言）

锁定五项 P3 修复，防止回退：

| 组 | 断言 | 锁定内容 |
|----|------|----------|
| P1-1 | W1a/W1b/W1c | 上传逐文件结果：`errors` 映射 `failed Map`；命中文件标 done 并记 fileId；未命中文件标 failed 并写入 `p.failReason`（含“服务端未返回该文件的记录”兜底文案）；catch 分支将全部待上传文件标记 failed 并截断错误消息 |
| P1-1 | W1d/W1e | `clearAttachments()` 仅清除已上传（有 fileId）的芯片；`state.pendingFiles` 仅过滤有 fileId 项（失败项保留可重试） |
| P1-2 | W2a/W2b | `appendUser` 返回元素；`markNotDelivered` 幂等（`dataset.bounced` 守卫）并注入 `.bounce-note`（“未送达——请重试”文案） |
| P1-2 | W2c/W2d/W2e | runChat 支持 `onFail` 回调；catch 中 `e?.code !== 'TIMEOUT'` 才触发（TIMEOUT 语义 = 可能已被后台受理，不可标未送达）；send/resume-replan/replan-adjust 三个调用点全部接线 |
| P1-2 | W2f | `.msg.user.bounced` 灰化样式 + `.bounce-note` 展示样式存在于 app.css |
| P2-1 | W3a | `dispose()` 在返回前对存活 micSession 依次执行 `micReset()` + `micCleanup(session)`（先取快照再清理，避免竞态） |
| P2-2 | W4a/W4b | 部分上传失败时 toast 列出失败文件名并明示“已保留附件栏可重试”；气泡文本包含 `已上传 X/Y` 分母信息 |
| P2-3 | W5a/W5b/W5c/W7b | ASR 失败 toast 输出 `（${d.hint}）`（复活服务端真实提示 asr_api.py:59）；旧写法（hint 两分支皆空串、永不展示）已消除 |
| 契约 | W6a/W6b/W6c | renderConfirmBar 契约（`confirmation_token` 优先）与 `c.confirmation_token || c.token` 回传保持一致 |

**结论：19/19 PASS。** 五项修复全部落地且有回归防线。

---

## 3. 初轮全量回归发现的失败与处置（透明记录）

初轮 10 套件出现 5 处 FAIL，逐一根因后全部为**过期断言 vs 已演进事实**，非本轮代码缺陷：

| 失败项 | 根因 | 处置（有据更新，非弱化） |
|--------|------|--------------------------|
| credential C5 | agent_console.js:443 现为 `confirmationToken: c.confirmation_token \|\| c.token \|\| ''`（11-17 开发线的契约修复：服务端已改用 confirmation_token，旧 `c.token` 读出 undefined 会导致确认必然 403）；测试正则仍匹配旧写法 | 正则更新为匹配现行健壮写法；保留 `!/confirm_step:/` 反向断言不变 |
| finalization P1 | 页面清单断言 16，实际 17（另一开发线合法新增 tasks/qc/artifacts + avatar.html） | 断言更新为 17 并列明新增页 |
| finalization P3 | shell 覆盖断言 16；实测 17/17 页均含 rail+topbar（含 avatar.html） | 断言更新为 17 |
| finalization P4 | 四段样式链断言 16；实测 17/17 页均引用 tokens/components/app/character.css | 断言更新为 17 |
| finalization P5 | 导航豁免清单缺 avatar.html——其无导航项、无 ALIASES 归并（router.js:26 仅 agent.html）、无页面内链，为直链直达的独立渲染管理页（iframe 宿主） | 豁免清单加 avatar 并注释依据 |

**事实核验方式**：`Get-ChildItem src/ui/v5/pages -Filter *.html` = 17 个文件（mtimes 2026-11-13 至 11-18，来自既有开发线）；自写临时脚本实测 17/17 页 shell+CSS 双达标（脚本已用后即删）。

---

## 4. 运行环境快照（回归执行时）

- Flask :8000（PID 42528）、RuiC-2D :8797（PID 20852）、VLM :8010（PID 23016）：回归执行窗口内持续运行、无中断。
- 勘误：ASR :8021 在回归窗口内**并未监听**（早前"自 11:38 起运行"为过期记录）；13:27 服务重启复验时首次实际拉起（venv + sherpa-onnx 模型在位）。ASR 相关断言（P2-1/P2-3）为源码级静态断言，不依赖 8021 在线。
- 浸泡测试（33.46min / 372 采样 / 0 错误）已结束并归档至 P0_CHARACTER_STABILITY_CLOSEOUT.md，浏览器页签已释放，不影响回归。

---

## 5. 静态回归的边界声明

本文件结论仅覆盖**源码级静态守卫**（regex/结构断言）。以下不属静态回归能证明的范围，另行验证：

- 真实上传→分析→授权→分割→交付链路 → 见 P3_WORKFLOW_UX_AUDIT.md §6（E2E 回填）；
- Character 长时稳定性/压力项 → 见 P0_CHARACTER_STABILITY_CLOSEOUT.md（浸泡 0 错误）+ 浏览器逐项实操；
- 生产服务重启再验收 → 单列（安全窗口评估后处置，宁 BLOCKED 不假 PASS）。
