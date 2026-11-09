# Adapter 契约未决问题登记（A004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-01（子件 7/7）｜权限 R0/R1｜状态 **READY_FOR_REVIEW**｜证据等级：现状 VERIFIED / 未决项 UNKNOWN
**目标**：集中登记契约冻结前必须由用户/后续批次裁定的问题，不擅自选乐观结论
**执行内容**：汇总本目录 6 份文件的 UNKNOWN + 只读核查新发现
**测试命令**：无｜**证据路径**：本目录各文件｜**风险**：见下表｜**未完成**：全部未决项｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户逐项裁定后冻结契约

## 1. 阻塞契约冻结的未决项（需用户裁定）

| ID | 问题 | 证据 | 影响 | 建议 |
|---|---|---|---|---|
| `A004-U01` | **L0/L1/L2 正式定义及与 `PermissionLevel` 三态的对应关系** | 代码内 Grep `L0|L1|L2` in `src/` = No matches；`protocol.py:34-37` 只有三态 | 权限边界文档的分级映射只是推断 | 用户确认映射；若确认则 L2 当前为空集 |
| `A004-U02` | 是否扩展 `V5_ERROR_CODES` 增加 `ARTIFACT_MISSING`/`DUPLICATE_CALL`/`RECOVERY_CONFLICT` | `protocol.py:112-124` 11 码无对应；`service.py:383-428`/`qc.py:117-123` 真实存在产物缺失语义 | 10 类异常中 3 类无规范码 | 用户决定；**本批次不改 `protocol.py`** |
| `A004-U03` | `operation_id` 最终键语义是否冻结为 `graph_thread_id:step_id` | `operation_id_idempotency_analysis.md` 六维分析已完成 | 幂等主键 | 建议维持现状键，用户冻结 |
| `A004-U04` | `task_id` 语义校正：契约要求填真实 task_id，不沿用 `executor_v5.py:108` 的 plan_id 漂移 | `executor_v5.py:106-109` | 影响所有工具调用审计关联 | 用户确认是否允许后续 R3 整改 |
| `A004-U05` | 主仓 `task_events` 是否增加 `operation_id` 列 | `store.py:65-73,311-320` 当前无该列 | 三方对账关联 | G2 契约冻结决定（R3） |
| `A004-U06` | `confirmation_token` 是否由 Adapter 补校验 | `protocol.py:160` 定义、`unified.py:105` 透传、全仓无校验点 | 确认安全 | 用户确认；不得声称主仓已校验 |

## 2. 需后续批次核对的 UNKNOWN

| ID | 问题 | 证据/说明 |
|---|---|---|
| `A004-U07` | `inspect_case`（隔离）在主仓的对应实现 | `src/` 全仓无匹配；候选 `get_sample_info`(`project_tools.py:140-143`)/`check_mesh`(`:156-160`)；不可直接认定 |
| `A004-U08` | `auto_jaw` 命名 | 主仓无该注册工具；`detect_jaw`(`:152-155`) 是工具、`resolve_auto_jaw`(`jaw_classifier.py:284`) 是内部函数 |
| `A004-U09` | V5 工具级审计是否有旁路补偿 | `agent_core.py:38` 未传 audit_logger → `unified.py:58-59` None → `executor.py:60` 不写 `audit.jsonl`；是否有其它补偿未查 |
| `A004-U10` | `RESULT_INVALID`/`TASK_CANCELLED`/`TOOL_DEGRADED` 产出方 | `src/` 全仓仅定义/警告/消费，无产出点 |
| `A004-U11` | 10 个 READ 工具 `timeout_s=None` 是否有意 | `registry.py:51` 默认；`project_tools.py:136-178` 未设置 |
| `A004-U12` | `ToolStatus` 四态真实数据来源 | 14 个 ToolSpec 均未显式传 status → 全默认 AVAILABLE(`registry.py:55`)；其余三态无真实数据 |
| `A004-U13` | 工具数量口径 11/13/14 | `project_tools.py:3` docstring=11、`app.py:589`=13、`:134-202` 实测 14 |
| `A004-U14` | `project_tools.py` 自定义 legacy 码完整清单 | 散落 `:207,216,219,238,329,459,479,483,563` 等，未全量枚举 |
| `A004-U15` | Planner 是否校验 `step_id` 唯一 | `planner.py:27-51` 未见校验；影响 operation_id 唯一性前提 |
| `A004-U16` | 失败工具是否产生部分副作用 | 隔离侧失败不写台账允许重试；真实分割可能已部分落盘（`segmentation.py:164-169` overwrite 清理范围有限） |
| `A004-U17` | 超时线程无法强杀导致后台重复副作用 | `protocol.py:71-72` 明示；需 E1~E4 验证 |
| `A004-U18` | `graph_thread_map` 映射表结构与落库 | `batch003/02_agent_line/langgraph_taskservice_consistency_design.md` §2 仅为候选 |

## 3. 与既有风险的关联（全部保持 OPEN）

| 关联风险 | 本契约对应缺口 |
|---|---|
| `S05-R01` 双持久化无事务 | 台账是第三方存储，E1~E4 待验证 |
| `S05-R02` `_recover_stale()` 启动副作用 | 恢复责任矩阵方案二待用户裁定 |
| `S05-R03` `plan_snapshots` 不存在 | 契约不解决版本历史 |
| `S05-R04` 全模拟工具 | 本契约明确 14 真实 vs 3 mock，禁止混淆 |
| `S05-R07` `finish_task` 重复终态事件 | 需 R3 整改 |
| `S05-R08` operation_id 派生 | 本文件 `A004-U03` |
| `B003-OBS-02` 同名类型不同构 | `tool_type_mapping_matrix.md` |
| `CF-001` / `P0-R2-SSE` | 本契约不涉及 SSE，仍 BLOCKING |
| `CF-005` `ChatStore.__init__` 启动即写 | 构造 Adapter 时不得触发 |

## 4. G004-1 自检

| 条件 | 结论 |
|---|---|
| 真实接口已核查 | ✅ `adapter_current_state_audit.md`（全部带行号） |
| 类型映射明确 | ✅ `tool_type_mapping_matrix.md` |
| 错误映射明确 | ✅ `adapter_error_mapping.md` |
| 权限边界明确 | ⚠ 明确，但 L0/L1/L2 映射为推断（`A004-U01`） |
| operation_id 策略明确 | ✅ 六维分析 + 明确决策，待用户冻结 |
| 契约无明显自相矛盾 | ✅ 请求/响应/异常/权限/幂等五部分一致 |
| **状态** | **`READY_FOR_REVIEW`**，等待用户冻结；**不是 ACCEPTED、不是 IMPLEMENTED** |

## 5. 权限与未完成

- 权限：R0/R1；未实现 Adapter 代码、未修改工具层、未安装依赖
- 未完成：18 项 UNKNOWN/未决、全部实施需 R3、契约冻结需用户
- 生产数据前后核对：五项基线零变化
- 下一步：用户对 §1 六项裁定 → 冻结 `re0_tool_adapter_contract_v1.md`；或先启动 A004-02 R2 申请（互不依赖）
