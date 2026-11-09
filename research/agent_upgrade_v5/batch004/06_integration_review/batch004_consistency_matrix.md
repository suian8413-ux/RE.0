# Batch 004 跨主线一致性矩阵（联合审查 1/4）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：联合审查｜权限 R0/R1｜状态 **VERIFIED**（文档实测）｜证据等级 VERIFIED
**目标**：按指令第十章 10 项交叉检查，发现冲突必须登记、不允许自行选版本覆盖
**执行内容**：读完 `batch004/00~05` 全部 36 份文档（5+7+5+6+6+7）及本目录 4 份，与真实代码行号复核
**测试命令**：无｜**证据路径**：本目录 + 各主线文档
**风险**：见 `batch004_issue_register.md`｜**未完成**：冲突闭环｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：最终决策报告

## 1. 十项交叉检查

| # | 检查项 | 结论 | 证据 |
|---|---|---|---|
| 1 | Adapter 契约与真实 `UnifiedToolService` 一致？ | **一致（设计层）**：`re0_tool_adapter_contract_v1.md` 每字段标注真实行号或「契约新增」；明确不能直调、需 Adapter；14 真实工具 vs 3 mock 分列 | `01_agent_adapter/adapter_current_state_audit.md` §1-2 |
| 2 | Adapter 与 LangGraph 工作流接口一致？ | **一致（设计层）**：请求/响应/异常语义统一；失败值语义→结构化异常；operation_id 维持 `graph_thread_id:step_id`；幂等前置去重 | `tool_type_mapping_matrix.md` §4、`operation_id_idempotency_analysis.md` |
| 3 | 任务状态与前端展示一致？ | **部分一致**：`states.js:5-18` 12 态；但两套后端映射（8 态 `service.py:20-29` / 7 态 `agent_core.py:159-167`）、`needs_review` 语义陷阱（`taskstore.py:8`/`app.py:661`）→ **冲突已登记** | `04_migration/migration_blockers.md` `MIG-T09` |
| 4 | API 契约与 SSE 协议一致？ | **不一致，已知阻断**：`app.py:539-569` SSE vs `api_client.js:67` JSON 消费；契约 `:29` vs `:88` 自相矛盾 → `P0-R2-SSE` BLOCKING | `05_quality/sse_acceptance_matrix.md` |
| 5 | UI 展示的功能是否真实存在？ | **否**：17 项中 8 项 REAL_IMPLEMENTED，5 NOT_IMPLEMENTED、2 PLACEHOLDER、1 MOCK、1 STATIC；4 设计页完全缺失 | `03_ui_g1/g1_page_feature_matrix.md` §3 |
| 6 | 迁移矩阵是否覆盖 UI 需求？ | **覆盖但状态脱节**：20 个 `LEG-*` 覆盖上传/判颌/分割/3D/牙位/Artifact/QC/导出/任务历史/快速分割；但 V5 侧多数 NOT_STARTED，UI 需求（3D/产物/QC/导出）无实现支撑 | `04_migration/legacy_feature_migration_status.md` |
| 7 | 测试矩阵是否覆盖迁移功能？ | **覆盖（设计层）**：L2 含旧 24 路由 + V5 9 handler，L4/L4.5 覆盖上传→分割→QC→产物→导出；但全部未运行 | `05_quality/http_test_matrix.md`、`real_business_e2e_scenarios.md` |
| 8 | 真实数据场景能否覆盖核心业务闭环？ | **链条设计完整但数据受限**：七步闭环可设计；**无 CBCT**，只有表面网格 OBJ/STL/PLY；真实推理/3D/产物展示当前 BLOCKED → 无法证明闭环 | `05_quality/real_business_e2e_scenarios.md` §1/§6 |
| 9 | 异常恢复方案与 TaskService/Checkpoint/Plan Snapshot 职责一致？ | **一致（设计层）**：`recovery_responsibility_matrix.md` 明确 7 职责、两方案对比、建议独立协调层；`plan_snapshots` 不存在已登记 `S05-R03`；E1~E4 与三方对账一致 | `02_recovery_testing/`、`batch003/02_agent_line/` |
| 10 | 权限系统能否覆盖所有工具调用入口？ | **不能（真实缺口）**：主仓运行期无 `PermissionLevel` 分级放行（`executor.py:22,64`），仅 `requires_confirmation`；`confirmation_token` 无校验点；`executor_v5.py:108` 硬编码 `confirm=True` → Adapter 契约要求校正，但**未实施** | `01_agent_adapter/adapter_permission_boundary.md` §1/§3 |

## 2. 共享文件与文件所有权遵守

| 检查 | 结果 |
|---|---|
| `src/server/app.py`（共享） | **零改动**；SSE 方案 B 后端零改动最安全 |
| `src/agent/tools/*`、`runtime/service.py`、`context/store.py`（A 主责） | **零改动**，仅只读核查 |
| `src/ui/v5/*`（B 主责） | **零改动** |
| `src/agent/planner.py`/`qc.py`/`backends/`（C 主责） | **零改动** |
| `predictor.py`/`teeth_viewer_web.html`/`output/agent/`（受保护） | **零改动/零写入** |
| 并发写同一文件 | 无（单一 Agent 顺序产出） |

## 3. 重复定义检查

| 项 | 结论 |
|---|---|
| `D-05` 编号 | 已消歧 `API-DEC-D05` / `TASK-D05`，历史引用保留 |
| 错误码映射 | A 线 `adapter_error_mapping.md` 与 C 线 Adapter 契约候选（**003-B 未产出**）可能重复定义 → 登记 `B004-I03`，G2 冻结时对齐 |
| 状态词映射 | A 线 `tool_type_mapping_matrix.md` 与 B 线 `states.js`、C 线迁移矩阵三处涉及 → 登记 `B004-I04` |
| Mock 清单 | `g1_mock_placeholder_inventory.md` 与 `g1_page_feature_matrix.md` 口径一致，无重复定义 |

## 4. 未说明的 Mock / 未知项检查

- 阶段 0.5 三个 mock 工具、U2 设计稿截图、`workbench.html` 硬编码牙位网格、静态 SVG 视口、STATIC 空状态均已显式标注
- E1~E4 故障注入替身标注为「模拟」，不冒充真实工具
- 5 项原 UNKNOWN + `B003-U01~U10` + `A004-U01~U18` 全部保持，未被伪装成已解决
- 真实 CBCT 数据缺失、参考图尺寸矛盾、工具数量口径 11/13/14 等均登记 UNKNOWN

## 5. 结论

跨主线**设计层一致性成立**，但**实现层与验收层存在大量缺口**：SSE 阻断、主仓运行期权限缺失、UI 占位、无真实 E2E、G2 未冻结。所有冲突已登记在 `batch004_issue_register.md`，**未自行选择任一版本覆盖另一版本**。
