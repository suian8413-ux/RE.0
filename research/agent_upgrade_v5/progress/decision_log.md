# 决策记录（decision_log）

**最后更新**：2026-11-06 21:10　**批次**：`V5-BATCH-20261106-001`

| ID | 决策 | 依据 / 理由 | 影响 | 决策者 | 状态 |
|---|---|---|---|---|---|
| DEC-001 | 本手册 v2.0《全流程自主工程实施手册》为当前**最高优先级执行规范**，覆盖并重构 `autonomous_execution_status.md` 的旧阶段索引 | 用户 2026-11-06 20:34 下发；其第十五章重新定义阶段 0~8 与 G0~G8 | 旧文档保留但不作为进度权威；技术路线确认为 LangGraph + LangChain + RE.0 自有业务层 | 用户 | ACCEPTED |
| DEC-002 | 阶段 0 报告输出至**新目录 `phase0_v2/`**，不覆盖 `phase0/` 历史报告 | `u0/U0_protected_files.md:16` 明确 `phase0/`、`phase1/` 保护不覆盖；历史报告基于 4478/1333/428 行旧快照，行号体系仍有参考价值 | 新增 11 份文档；旧文档标注为「历史快照」 | AI（依手册 §16 保护纪律） | ACCEPTED |
| DEC-003 | 本批次**仅执行阶段 0 只读审计**，不进入阶段 0.5 代码实施 | 前序《技术路线调整与并行实施计划书 v2.0》明确「阶段 0.5 授权需单独给出」「不自动构成代码实施授权」；手册第十七章第三步也要求生成阶段 0 报告后停在审查 | 停在 G0 用户审查门禁 | AI（依授权边界） | ACCEPTED |
| DEC-004 | 生产数据库核验采用 `sqlite3.connect('file:...?mode=ro&immutable=1', uri=True)` | 手册 §3.7「只读检查生产数据」、`§16`「禁止修改生产 SQLite」；immutable 模式不产生 WAL/SHM 副作用 | 得到 5 表行数，未写入任何字节 | AI | ACCEPTED |
| DEC-005 | 仅运行 3 个已证明隔离的测试，其余 33 个文件**不运行** | 手册 §3.8「如果无法证明测试与生产数据隔离，不执行该测试」；`test_v42_upload.py`/`test_task_store.py`/`test_task_planner.py` 等有 ROOT 写入证据 | 测试基线为 3 个文件的真实结果 + 其余的静态隔离判定，不伪造全量通过 | AI | ACCEPTED |
| DEC-006 | 测试运行前后强制登记生产数据 SHA-256 | `r0/R0_data_integrity_report.md` GAP-D1 教训 + 手册 §3.7 | 得到隔离证明：`38ea250927a5` / `46805f36c421` 前后一致 | AI | ACCEPTED |
| DEC-007 | `agent_context.db` 哈希变更**如实登记为 P0-R1，不回写、不掩盖、不宣称零改动** | 手册 §2.5「保留现场」+「先验证，再宣称完成」+「不能把未知项伪装成已完成」 | G0 判定为 PASS WITH CONDITIONS | AI | ACCEPTED |
| DEC-008 | 状态词严格使用手册 §1.3 十态；前序「阶段 1 首屏」在任务板中标 `ACCEPTED` 但附「建议用户追认」 | 手册 §1.3 禁止 `IMPLEMENTED` 直接标 `ACCEPTED`；阶段 1 有前序交付报告 + 5 张截图 + 浏览器验收证据，但未经 G0 | G0 报告列为 P0-R3 待用户决策 | AI | **NEEDS_REVIEW** |
| DEC-009 | 契约处置**建议以现有代码为权威修订契约**，而非按冻结契约补 5 个空实现 | `phase0_api_inventory.md` §5：5 个未实现端点中 pause/resume 契约自标 NOT_IMPLEMENTED；重规划实际走 `/api/v5/chat action=replan`；SSE 契约与前端协议冲突 | 待用户确认后才能执行 A-10 | AI（建议） | **NEEDS_REVIEW** |
| DEC-010 | 受保护文件 `teeth_viewer_web.html` 的 4 个前端缺陷**只登记不修复** | 手册 §16；该文件 2026-11-06 已有一次用户明确授权的 +25 行按钮改动，属已登记例外 | C-10 为 BLOCKED，需单独授权 | AI | ACCEPTED |
| DEC-011 | 文件所有权按真实目录划分，`app.py` / `store.py` / `api_client.js` 列为**共享文件** | 手册 §13.1-13.2；`app.py:113-115` 蓝图注册与 24 条旧路由共存 | 任一主线修改共享文件需暂停另一方、提交变更申请、跑双方测试 | AI | ACCEPTED |
| DEC-012 | 三条不可破坏边界继续有效 | 前序 v2.0 技术路线计划书 | LangGraph 不取代 TaskService；Checkpoint 不取代 Plan Snapshot；模型不绕过 Tool Registry | 用户（前序） | ACCEPTED |

## 待用户决策（DEC 未决项汇总）

| # | 事项 | 关联决策 | G0 报告章节 |
|---|---|---|---|
| 1 | 追认生产 DB schema 变更 + 更新受保护基线哈希 | DEC-007 | §5 表 #1 |
| 2 | 契约处置路线（修订契约 vs 补实现） | DEC-009 | §5 表 #2 |
| 3 | 追认阶段 1 首屏 + 重建门禁纪律 | DEC-008 | §5 表 #3 |
| 4 | 授权阶段 0.5 LangGraph 隔离验证 | DEC-003 | §5 表 #4 |
| 5 | 授权修复受保护文件旧缺陷 | DEC-010 | `risk_register.md` P1-R6 |

---

## 批次 `V5-BATCH-20261106-002` 决策（2026-11-06 21:55）

| ID | 决策 | 依据 / 理由 | 影响 | 决策者 | 状态 |
|---|---|---|---|---|---|
| DEC-013 | G0 保持 `PASS WITH CONDITIONS`，**不升级无条件 PASS**；4 项 P0 全部保留在问题登记表 | 用户指令 §一 | 关闭动作只能由用户执行；本批次证据与设计不自动关闭任何 P0 | 用户 | ACCEPTED |
| DEC-014 | 双重权威原则：**现有代码 = 实现事实权威**；**修订并冻结的契约 = 目标行为权威** | 用户指令 §三 | 矩阵以真实代码逐项标注；不创建空壳接口凑数量 | 用户 | ACCEPTED |
| DEC-015 | **不修改任何冻结版契约正文**：矩阵/SSE 设计作为「待冻草案」，实质变更需用户冻结（契约 §7:96） | 指令 §九授权边界 + 契约 §7 | `api_contract_implementation_matrix.md` §八列出 7 项修订动作 | AI（依授权边界） | ACCEPTED |
| DEC-016 | 重建 G0-G8 门禁为**用户新定义**（0.5 降为 G7 前置验证；新增 G6 一致性验收；G5 改九页面） | 用户指令 §四 | `gate_g0_g8_definition.md` 取代手册第十五章原定义 | 用户 | ACCEPTED |
| DEC-017 | 阶段 0.5 代码**仅存隔离 worktree**，主仓只放报告/证据/锁定/清单；不接入生产服务 | 指令 §五禁止项 + §九 | 主仓 `src/` 零 Python 新增 | AI | ACCEPTED |
| DEC-018 | 依赖安装失败后主动停止默认源、改用国内镜像；发现残留包后**重建纯净 venv** | 手册 §2.5 根因定位 + 依赖锁定准确性 | 29 包锁定文件可复现 | AI | ACCEPTED |
| DEC-019 | 阶段 0.5 失败的修复方式：**修复实现**，不放宽断言/不删断言/不改测试预期 | 手册 §2.5 第七步 | 轮 2 的「失败原因可追溯」通过给日志补 `args` 解决，断言保持不变 | AI | ACCEPTED |
| DEC-020 | `operation_id` 不含 `plan_version`；幂等改为**执行前置查台账**而非事后去重 | T08/T09 真实证据 | 已写入架构适配建议 §四 | AI（建议） | ACCEPTED |
| DEC-021 | 推荐 SSE 方案 **B**（后端零改动、前端改 EventSource），但**最终由用户裁定**（D-05） | `sse_protocol_remediation_design.md` §三 | 方案 A/C 需改既有 24 路由，违反 A0 红线 | AI（建议） | **NEEDS_REVIEW** |
| DEC-022 | `plan_snapshots` 当前为**未实现**，降级为 G7 目标行为；短期契约如实声明「无版本列表」 | `store.py` 5 表全量 Grep | 不创建空壳接口 | AI（建议） | **NEEDS_REVIEW** |
| DEC-023 | 功能迁移五类分类中「废弃」必须**经用户批准**；本批次仅登记 2 项候选，不删除 | 指令 §七 + 手册 §16 | `LEG-LEGACY-001/002` 保持 DEFERRED | AI | ACCEPTED |

## 待用户决策（本批次新增/更新）

| # | 事项 | 关联 | 位置 |
|---|---|---|---|
| 1 | 阶段 0.5 技术验证报告审查（关闭 P0-R4） | DEC-017/019 | `stage0_5_technical_validation_report.md` |
| 2 | 7 项契约待决策 D-01~D-07（尤其 SSE D-05） | DEC-014/021/022 | `api_contract_implementation_matrix.md` §三 |
| 3 | 修订版 API 契约冻结 | DEC-015 | 同上 §八 |
| 4 | G2 统一 Adapter 契约冻结 | DEC-023 | `v431_migration_matrix.md` 验收条件 6/7 |
| 5 | G1 重新验收（需授权启动服务 + 浏览器验证） | DEC-016 | `gate_g0_g8_definition.md` G1 |
| 6 | 生产 DB 写入重新授权 / 受保护文件缺陷修复 | DEC-013 | `risk_register.md` |
