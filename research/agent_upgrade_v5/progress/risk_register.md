# 风险登记（risk_register）

**最后更新**：2026-11-06 21:10　**批次**：`V5-BATCH-20261106-001`
**状态词**：OPEN / MITIGATED / ACCEPTED / BLOCKED / CLOSED

## P0（需用户决策，阻塞 G0 无条件通过）

| ID | 风险 | 证据 | 影响 | 缓解 / 回滚 | 需要谁 | 状态 |
|---|---|---|---|---|---|---|
| **P0-R1** | 生产 `agent_context.db` 哈希变更：`247fc0a7…`/483328B → `46805f36c421`/503808B (11-06 17:52:17) | `phase0_v2/phase0_git_baseline.md`、`phase0_task_data_audit.md` §6 | 「生产零改动」声明不成立；需确认无数据丢失 | `immutable` 只读核验已证明 `tasks`=38 行与 R0 分布一致、`chat_messages`=0、`tasks.jsonl` 与 plans 未变；页级 diff 需备份对比；**不回写、不掩盖** | 用户追认 + 授权只读深查 | **OPEN** |
| **P0-R2** | 冻结契约与实现实质偏差：缺 5 端点、`plan_snapshots` 表不存在、SSE 契约与前端协议冲突、`/api/v5/files` 契约外新增 | `phase0_v2/phase0_api_inventory.md` §5；`phase0_task_data_audit.md` §7 | 直接开 A1 集成会产生空实现/联调失败 | 建议以代码为权威修订契约；修订前冻结新契约并跑一致性矩阵；旧 24 路由行为不改 | 用户 + 集成负责人 | **OPEN** |
| **P0-R3** | 阶段顺序倒置：阶段 1 首屏在阶段 0 审计/G0 之前完成；九页面对照设计稿缺 4 个 | `phase0_v2/phase0_frontend_interaction_inventory.md` §5；`autonomous_execution_status.md` | 手册第十五章门禁此前未生效 | 建议追认已交付阶段 1 并重新建立 G0~G8 纪律；缺页登记为 B 线欠账 | 用户 | **OPEN** |

## P1（纳入后续批次）

| ID | 风险 | 证据 | 缓解 | 状态 |
|---|---|---|---|---|
| P1-R4 | 两套错误 envelope、两套任务状态词、两套状态映射表（8 态 vs 7 态） | `phase0_api_inventory.md` §4-5；`phase0_task_data_audit.md` §4 | 统一映射层 + 契约冻结 + 双向映射测试 | OPEN |
| P1-R5 | 无 pytest/配置/收集器；6 个测试在主工作区运行会写生产路径；V5 蓝图 9 handler 零 HTTP 测试 | `phase0_test_baseline.md` §1/§3/§6 | D-04 建统一收集器 + conftest 强制 root 隔离；D-05 补 HTTP 测试；ROOT 依赖测试仅 worktree | OPEN |
| P1-R6 | 旧 UI 静态确证缺陷 5 项（下载按钮恒 disabled、相对路径、`/simple` 死链、`glb_url:null`、innerHTML 未转义） | `phase0_frontend_interaction_inventory.md` §6 | **受保护文件，需单独授权**；C-10 提交证据+影响+方案+回滚 | **BLOCKED** |
| P1-R7 | 3D Viewer dispose 不彻底、弹窗无 resize、Three.js r160 仅 CDN | `phase0_3d_viewer_audit.md` §1/§3 | 提取前补行为测试（golden 截图 + GPU 资源计数 + CDN 离线回退） | OPEN |
| P1-R8 | 既有工程文档大面积过时（契约/审计/基线行号） | 各报告「文档差异」章节 | 以本批次 `phase0_v2/` 为当前权威；旧文档标注「历史快照，勿直接引用」 | OPEN |
| P1-R9 | `api.files()` 指向无路由的 `/api/files/list`，404 被静默吞掉；7 个 API 方法前端 0 调用 | `phase0_api_inventory.md` §5 | B-06 统一 API 层修正 + 契约对齐 | OPEN |
| P1-R10 | 服务当前未运行；系统 `python run.py` 后台启动因 `os.execv` 静默退出 | `phase0_git_baseline.md`；前序实测 | 统一用 `.venv/Scripts/python.exe run.py`；改进 run.py 的 execv 在非交互环境的处理（需授权改代码） | OPEN |

## P2（继承 / 登记）

| ID | 风险 | 来源 | 状态 |
|---|---|---|---|
| GAP-D1 | `tasks.jsonl` 恢复前 SHA-256 未登记，完整性只能 HIGH CONFIDENCE | `r0/R0_data_integrity_report.md:19-35` | ACCEPTED（不可追溯弥补） |
| TD-01 | 两套任务事实源（SQLite vs JSONL） | `phase0/v5_technical_debt.md` | OPEN |
| TD-02 | `plan_version` 恒 1 | 同上 | OPEN |
| TD-06 | 只登记原始上传文件，不登记产物 | 同上 | OPEN |
| TD-07 | QC 无持久化、审计未关联 task_id/step_id | 同上 | OPEN |
| TD-08 | 状态跳转无约束 | 同上 | OPEN |
| TD-10 | 900s 超时线程不可强杀 | 同上 | OPEN |
| TD-13 | 900ms 轮询无退避、断网未验证 | 同上 | OPEN |
| TD-14 | Three.js CDN 离线不可用 | 同上 | OPEN |
| TD-16 | 两套聊天管线可独立触发真实分割 | 同上 | OPEN |
| TD-17 | 三处文件白名单不一致 | 同上 | OPEN |
| TD-20 | QC `missing_teeth` 语义陷阱 | 同上 | OPEN |
| TD-26 | `/segment*` 绕过工具层/权限/审计 | 同上 | OPEN |
| TD-28 | 无 3D 交互自动化测试 | 同上 | OPEN |
| B4 | 断网/500 时 loading 清理未验证 | `phase0/phase0_review_report.md` | OPEN |
| P2-TEST-01 | 6 个 ROOT 依赖测试在 worktree 失败（环境依赖型，非 V5 回归） | `r0/R0_test_reconciliation_report.md:22-32` | ACCEPTED |
| R-A4 | 「测试只写隔离测试库」纪律执行需复核（生产 DB 已被写入） | `a1u3/A1U3_risk_register.md:22` | OPEN（与 P0-R1 关联） |
| — | 真实 GPU 分割端到端 UNVERIFIED，I0 单列场景 | `autonomous_execution_status.md` | OPEN |

## 保护边界提醒（手册 §16）

以下操作**必须停止并申请单独授权**：修改生产 SQLite/JSONL/plans、删除历史数据、真实数据迁移、修改 `src/inference/predictor.py`、修改 `teeth_viewer_web.html`、删除旧前端、改变核心分割算法/牙位规则/产物语义、覆盖用户历史资料。
本批次**未触发任何一项**。

---

## 批次 `V5-BATCH-20261106-002` 更新（2026-11-06 21:55）

### P0 状态（用户指令 §一第 4 条：全部保留，直到验收条件真正满足）

| ID | 状态 | 本批次变化 | 关闭条件 |
|---|---|---|---|
| P0-R1 生产 DB 变更 | **OPEN** | 观察基线 `46805f36c421` 已追认；旧基线 `247fc0a7…` 保留；变更事件记录补齐（时间 17:52:17 / 代码路径 `v5_agent_api.py:42 → store.py:402-406` / 触发条件服务启动）；`chat_messages` 0 行空表核实；`_recover_stale()` 本次**零记录写入**实证（`task_events.max(ts)` 仍 11-05、状态分布 38 不变） | 用户确认「生产 DB 写入需重新授权」控制生效 |
| P0-R2 契约与实现差异 | **OPEN** | 20 URL 五态矩阵 + 19 条契约外 URL 处置 + 7 项待决策 + SSE 专项设计 + `/api/v5/files` 归属 + `plan_snapshots` 方案 + 四方交叉核对完成 | 修订契约用户冻结 + **SSE 阻断项通过验收** |
| P0-R3 阶段顺序与门禁 | **OPEN** | G0-G8 按用户新定义发布；占位页面/静态按钮禁令写入门禁文件 | G1 真实运行验收通过 + 门禁纪律生效 |
| **P0-R4 阶段 0.5 验证授权** | **IN_PROGRESS**（新增，验证已完成） | 124/124 断言通过、5 类交付齐备；**用户审查尚未进行** | 用户审查通过 `stage0_5_technical_validation_report.md` |

### 新增阻断项

| ID | 风险 | 级别 | 阻断规则 | 状态 |
|---|---|---|---|---|
| **P0-R2-SSE** | SSE 协议冲突（契约 §6:88 与 §2:29 自相矛盾；前端 JSON 消费后端事件流） | **BLOCKING** | 关闭前，依赖 `api.taskEvents()`/任务事件时间线/实时进度推送的功能验收状态**不得高于 `TESTING`**；G7 门禁条件 ③ | **OPEN** |
| `S05-R01` | Checkpoint 与 TaskService 双持久化无事务，异常注入未验证 | P1 | 正式集成前必须补 4 类异常注入 | OPEN |
| `S05-R02` | `TaskService._recover_stale()` 启动副作用与 LangGraph 恢复可能冲突 | P1 | 集成前定义恢复责任方 | OPEN |
| `S05-R03` | `plan_snapshots` 历史版本表仍不存在 | P1 | G7 交付，不得用 Checkpoint 替代 | OPEN |
| `S05-R04` | 阶段 0.5 全部为模拟工具，未验证真实工具链 | P1 | 不得据此宣称医学业务闭环 | OPEN |
| `S05-R11` | 主仓未安装 langgraph/langchain，验证结论不代表生产可运行 | P1 | 禁止直接接入生产 | OPEN |
| `S05-R05/06/07/08` | pydantic 版本兼容 / 1.x API 变化 / `finish_task` 重复事件 / `operation_id` 派生 | P2 | 见 `stage0_5_environment_and_risks.md` §四 | OPEN |
| `S05-R09/10` | 默认 PyPI 解析超时 / 沙箱 safe-delete 拦截 unlink | P3 | 已用镜像 + 清空表解决 | **MITIGATED** |
| `CF-001~CF-008` | 8 项并行开发冲突登记 | 中 | `file_ownership_conflict_register.md`；本批次无并发写冲突 | OPEN/MONITORED/CLEARED |

### 保护边界复核（本批次）

- 生产 `tasks.jsonl 38ea250927a5`、`agent_context.db 46805f36c421` 前后**完全一致**
- `teeth_viewer_web.html c223d521f649`、`predictor.py f8d6fd2997c1` 零改动
- `plans/` 198 个未变；未启动 Flask；未调用真实分割工具；隔离验证代码未进入主仓 `src/`

**指令 §一第 4 条遵守声明**：P0-R1/R2/R3/R4 全部保留在登记表，无一项因本批次交付而移除或降级。
