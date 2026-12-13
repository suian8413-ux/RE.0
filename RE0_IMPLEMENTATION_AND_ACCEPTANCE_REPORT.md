# RE.0 全项目完善与阶段验收报告

- 日期：2026-12-13
- 性质：P0 根因修复 + P1 阻断处理 + P2/P3 核查与实测，非医学正确性验证
- 起始基线：`1e270d34a67ab4f7e6d26c1bc0ddd7aa1a42607c`
- 结束 HEAD：以本报告提交后的 commit 为准（见 §7）
- 证据口径：PASS/PARTIAL/FAIL/NOT_VERIFIED；接口存在 ≠ 功能完成；工程验收 ≠ 医学 VERIFIED。

---

## 1. 实施概览

| 阶段 | 内容 | 结论 |
|---|---|---|
| P0 | 看板娘"打开不显示"根因修复 | **PASS（已真实端到端验证）** |
| P1 | V4/V5 状态机与取消 | **经核查已修复，无需改动**（审计报告基于旧分支文档） |
| P1 | 身份认证与权限安全 | **PARTIAL**：按用户确认，仅改默认绑定 127.0.0.1，不引入认证 |
| P1 | 服务依赖与故障恢复 | **PASS**：看门狗已有 18 项测试；渲染器配置与 run.py 同源 |
| P2/P3 | 功能完善核查 + 实测 | PARTIAL：多数能力已实装；3 项守卫失败经查为陈旧断言（记录不改） |

## 2. P0 看板娘修复（核心成果）

### 2.1 根因
前端 iframe/全身层/角色页舞台固定指向 `http://127.0.0.1:8797`（RuiC-2D 外部渲染器），
但 README 推荐的启动入口 `python run.py` 只拉起 VLM(8010)+Flask(8000)，
**从不启动 8797 渲染器**——只有 `scripts/start_re0_workstation.bat` 会启动三件套。
因此按 README 启动时，看板娘必然空白。叠加两项历史因素：
8944 死页 tab；`shell.js` 旧版仅在"点击展开"路径设置 `frame.src`（已在该轮之前修复）。

### 2.2 改动（提交 2527746）
- `src/config.py`：新增 `renderer_port=8797` / `renderer_root` / `renderer_autostart`，
  均可用 `RE0_RENDERER_*` 环境变量覆盖（配置单一事实源）。
- `run.py`：新增 `_renderer_health()`（探 `/__bridge/hello`，异常一律视为不可用）与
  `start_renderer_service()`：端口已有健康渲染器则复用；目录/脚本缺失静默降级；
  必须用 `node --import ./bridge-preload.mjs server.mjs`（历史 /__bridge/* 404 事故防线）；
  输出重定向日志；主服务退出时 terminate。启动 banner 增加渲染器地址。
- `src/ui/v5/pages/character.html`：角色舞台增加一次性失败态探测，8797 不可达时在气泡
  明确提示恢复命令（只提示不改渲染逻辑）。
- `tests/test_renderer_startup.py`：11 项针对性测试（配置/探活/复用/降级/拒绝重复启动/
  bridge-preload argv/超时终止），全部用 monkeypatch，**不启动真实进程**。
- `.gitignore`：新增 `logs/`（运行日志不入库）。

### 2.3 真实验证（PASS）
1. 备用端口 8897 按相同 argv 拉起渲染器 → `/__bridge/hello` 返回 `{"ok": true}`，进程随即终止。
2. **完整 `run.py` 集成**：`RE0_VLM_AUTOSTART=0 python run.py`
   → Flask `/health` 200（status=ok, ui=v5）且绑定 `127.0.0.1:8000`；
   → 日志显示 `[RENDERER] 启动…` / `[OK] 看板娘渲染器就绪`；
   → `http://127.0.0.1:8797/__bridge/hello` 返回 ok=true。
   → 测试进程结束后清理了孤儿渲染器，8797 已释放。
3. 已知边界：若 `run.py` 被 Windows `TerminateProcess` 强杀（非 Ctrl+C），Python `finally`
   不执行，渲染器会成孤儿；工作站看门狗 `scripts/watch_re0_workstation.py` 为该场景的设计兜底。

## 3. P1 阻断处理

### 3.1 Agent V4/V5 状态与取消（PASS，无需改动）
审计怀疑的 G1（状态拼写漂移）与 G12（cancel 状态脱钩）在**当前 main 已修复**：
- `src/agent/state_vocab.py` 为唯一权威，`normalize_task_status()` 容错旧拼写；
  `runtime/service.py`、`v5/agent_core.py`、`v5_agent_api.py` 均已接线，
  `GET /api/v5/capabilities` 暴露同一词表。
- 取消为协作式：`executor.cancel()` → `should_cancel()` 在步骤边界检查 →
  `planner.py` 置 `plan.status="cancelled"` → 映射为 DB `CANCELLED`，终态一致。
- 证据：`tests/test_state_vocab.py`、`test_workflow_authorization_p2.py`、`test_agent_router.py`
  全通过；未重复开发已验收功能。

### 3.2 安全默认绑定（PASS，用户确认后实施）
- 用户选择"仅改默认绑定，不加认证"：`src/config.py` 默认 `host` 由 `0.0.0.0` → `127.0.0.1`，
  保留 `RE0_HOST` 覆盖；无认证的工具执行面不再默认暴露局域网。
- `tests/test_renderer_startup.py` 增加默认绑定与覆盖两项测试。
- **未做**：真实用户登录/token/身份体系——属核心安全边界变更，本轮按用户决策不实施，
  仍是生产部署门槛（详见 §6）。

### 3.3 服务依赖与恢复（PASS）
- `scripts/watch_re0_workstation.py` 的渲染器路径/端口改为从 `config` 读取（与 run.py 同源），
  避免两处漂移；异常时落回历史默认值，守护不失效。18 项看门狗测试全通过。

## 4. P2/P3 核查与实测

### 4.1 已有能力（PASS，未重复开发）
医学主链（分割/缺牙 R0–R8/修复几何/全链）、影像 QC/FDI、21 个真实工具、服务端 grant 票据、
任务重启恢复、V5Brain（默认 off）、ASR（外部依赖已在位，503 诚实降级）均为现状已实装。

### 4.2 测试实测（如实记录，未改标准）
| 套件 | 结果 | 说明 |
|---|---|---|
| pytest（全量） | **450 PASS / 1 FAIL**（451） | 唯一失败 `test_char_full_chain::test_full_chain` |
| Node 守卫（12 脚本） | 9 全绿 / 3 失败 | DI-2、IA-13、test_ui_finalization |
| 渲染器针对性测试 | 11/11 PASS | 新增 |
| 看门狗 | 18/18 PASS | 原有 |

**三项失败的性质判定（均记录，未修改测试）：**
1. `test_full_chain`：期望 segment→collect 两次确认，但代码在 P0-A「一次授权执行到底」
   （`docs/p2_optimization/P2_FINAL_AUDIT.md:24` 有验收证据）后，服务端自动派生后续步骤票据，
   一次确认即跑完整链。测试契约已陈旧。
2. DI-2：守卫正则 `mountAgentIsland\(\)` 要求空括号，`shell.js:787` 实际为
   `mountAgentIsland({ host: ... })`——功能正确、断言过严。
3. IA-13 / UI-finalization：期望 `cases.html` 的 `active: 'cases'` 与 19 页；
   实际 `active: 'results'`（导航已收敛到"结果包"，`shell.js:16-19` 有说明）与 21 页
   （新增 avatar/dental_visualization）。均为陈旧断言。
按纪律"不得通过修改测试标准制造通过结果"，本轮不修改这些测试与守卫。

### 4.3 性能与稳定性
- 未重新跑 3D U-Net 性能门禁（重活且需生产数据）；沿用审计基线：
  `gate_latest.json` verdict=FAIL（缺牙 F1 0.8837<0.98，全链 6900ms>2500ms，评估于 2026-12-10）。
- 本轮新增证据：`run.py` 启动→健康检查→渲染器就绪全链真实通过（秒级，无阻塞）。
- 未验证：长时间运行/多任务并发/内存泄漏（NOT_MEASURED，不编造）。

## 5. Git / 归档

| 项 | 状态 |
|---|---|
| 修改前快照 | `D:/RE.0_snapshot_pre_improvement_2026-12-13/`（全量 bundle 141MB verify 通过 + 5 个未跟踪文件备份 + 状态清单） |
| P0 提交 | `2527746217d2de5645669199bb890ffcec0fc37a`，已推送并复核 |
| P1 提交 | `fc5a5dd7b6e7ddef9281403785e130453c8e8139`，已推送并复核 |
| 推送方式 | 均为快进（1e270d3→2527746→fc5a5dd），未强推、未覆盖历史 |
| 敏感检查 | 每次提交前对 staged diff 扫描密钥/Token/私钥/口令模式，0 命中；未跟踪的个人 C 盘报告与 `re0_push_plan.json` 不入库 |

## 6. 未解决问题与遗留（诚实登记）

1. **无真实用户认证**：仅默认绑定收口；生产仍需鉴权反代或完整认证体系（用户已决定本轮不做）。
2. **3 项陈旧守卫 + 1 项陈旧 pytest**：契约与 P0-A/导航收敛后的代码不一致，需产品/测试负责人决定
   是更新契约还是回退行为；本轮不改标准。
3. **性能硬指标未达标**：缺牙 F1 与全链耗时（沿用门禁 FAIL）。
4. **CBCT/DICOM、case 实体、多轮记忆注入、会话持久化**等 P2 大项仍缺（见 `RE0_PROJECT_AUDIT_REPORT.md`）。
5. **渲染器孤儿进程**：强杀 run.py 时需看门狗兜底；未做进程组级联动终止。
6. **医学正确性**：本轮全部为工程功能验收，未做也不宣称任何医学 VERIFIED。

## 7. 架构精简评估（仅评估，未执行）

`RE0_PROJECT_AUDIT_REPORT.md` §6 列出 D1–D12 债务。本轮判断：
- **可低风险收敛**：状态词表（已做）、看门狗/启动配置同源（已做）、默认绑定（已做）、
  陈旧守卫契约更新（需决策）。
- **暂不动**：双状态机兼容路径（V4/V5 共生，删 V4 有回归风险）、三代 chat API（产品决策）、
  `old_versions/` 992 文件与 23 worktrees（历史成果与并行线，用户明确不删）、
  模型架构与 API（P4 暂缓）。
- 精简必须在系统通过阶段验收且单独评估后进行，本轮未删除/重构任何内容。

## 8. 阶段结论

P0（看板娘）已根因修复并真实验收通过；P1 中状态/取消经核查已修复、安全按用户决策收口默认绑定、
服务恢复配置同源；P2/P3 完成核查与针对性实测，4 项失败均判定为陈旧断言并如实记录、未改标准。
**当前状态：功能验证级原型 → 已修复关键可用性 Bug 的工程原型**；距"完整产品"仍有 §6 所列缺口。
未提前转向模型迁移或大规模重构。等待下一步指令（尤其是陈旧测试的契约决策与 P2 大项排期）。
