# Batch 005 四线任务板（终版）

**批次**：`V5-BATCH-20261107-005`
**名称**：关键技术决策收敛、异常恢复验证审批与 G1 隔离验收准备
**建立**：2026-11-07 12:12（GMT+8）｜**终版**：2026-11-07
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`（未提交、未合并）
**权限实际使用**：R0 + R1｜**R2/R3/R4 一次未用**
**批次状态**：**`NEEDS_REVIEW`**

---

## 1. 任务终态表（10 项）

| ID | 任务 | 主责 | 前置 | 权限 | 终态 | 证据等级 | 交付 | 完成度 |
|---|---|---|---|---|---|---|---|---|
| `PRE-005` | 启动核查（4 项） | D | — | R0/R1 | **`VERIFIED`** | 有执行证据 | 4 份 + 任务板 | 4/4 |
| `A005-01` | Adapter 契约收敛（六项决策） | A | PRE-005 | R0/R1 | **`IMPLEMENTED`** | 文档编制 | `A005_01/02/03` | 3/3 |
| `A005-02` | 权限与审计方案 | A | A005-01 | R0/R1 | **`IMPLEMENTED`** | 文档编制 | `A005_04/05/06` | 3/3 |
| `A005-03` | Adapter 冻结申请（三分法） | A | A005-01/02 | R0/R1 | **`READY_FOR_REVIEW`** | 待用户裁定 | `A005_07` | 1/1 |
| `A005-04` | E1-E4 复核 + R2 申请 | A | PRE-005 | R0/R1 | **`NEEDS_REVIEW`** | 待用户批准 | `A005_08/09` | 2/2 |
| `B005-01` | SSE 契约冻结 | B | PRE-005 | R0/R1 | **`IMPLEMENTED`** | 文档编制 | `B005_01/02/03` | 3/3 |
| `B005-02` | G1 隔离验收准备 | B | PRE-005 | R0/R1 | **`IMPLEMENTED`** | 文档编制 | `B005_04/05/06/07` | 4/4 |
| `C005-01` | 旧功能迁移准备 | C | PRE-005 | R0/R1 | **`IMPLEMENTED`** | 文档编制 | `04_migration/` 5 份 | 5/5 |
| `D005-01` | 测试体系准备 | D | PRE-005 | R0/R1 | **`IMPLEMENTED`** | 文档编制 | `05_quality/` 5 份 | 5/5 |
| `REVIEW-005` | 联合审查（10 项） | 集成 | 上列全部 | R0/R1 | **`IMPLEMENTED`** | 文档编制 | `06_joint_review/` 4 份 | 4/4 |
| **合计** | — | — | — | — | — | — | **35 份** | **35/35** |

### 状态词统计（指令第十三章）

| 词 | 数量 | 任务 |
|---|---|---|
| `NOT_STARTED` | **0** | — |
| `IN_PROGRESS` | **0** | 全部已收敛 |
| `IMPLEMENTED`（＝文档编制完成） | **7** | A005-01/02、B005-01/02、C005-01、D005-01、REVIEW-005 |
| `VERIFIED`（有核查证据） | **1** | PRE-005 |
| `READY_FOR_REVIEW`（交付准备态） | **1** | A005-03 |
| `NEEDS_REVIEW`（等用户审查） | **1** | A005-04 |
| `ACCEPTED` | **0** | **无一条获验收** |
| `BLOCKED` | **0**（任务级） | 但下游能力多项 BLOCKED（见 §5） |

> **纪律声明**：`IMPLEMENTED` 在本批次严格等于「文档编制完成」，**不含代码实现、不含验收**。
> 全批次 **`ACCEPTED` = 0**，符合「不得将文档完成记为验收」。

---

## 2. 四线进度视图

```
                     ┌─────────────────────────────────────────┐
   PRE-005 ████████  │ VERIFIED  环境/保护/交付/风险 4 项齐备   │  4/4
                     └─────────────────────────────────────────┘
        │
        ├── A 线（Agent）─────────────────────────────────────────
        │   A005-01 ███ IMPLEMENTED  契约 12 请求/12 响应/10 异常
        │   A005-02 ███ IMPLEMENTED  权限 14 工具/审计 8+7 字段
        │   A005-03 ███ READY_FOR_REVIEW  F-12 / D-15 / T-8 三分
        │   A005-04 ███ NEEDS_REVIEW  E1-E4 复核（5 缺陷）+ R2 申请
        │                                              → 9 份
        │
        ├── B 线（SSE + G1）──────────────────────────────────────
        │   B005-01 ███ IMPLEMENTED  SSE-1 契约 + D1/D2/D3 三缺陷
        │   B005-02 ███ IMPLEMENTED  G1-ISO-1 + 12 项清单 + 数据盘点
        │                                              → 7 份
        │
        ├── C 线（迁移）──────────────────────────────────────────
        │   C005-01 ███ IMPLEMENTED  23 LEG + R1~R5 保护规则
        │                                              → 5 份
        │
        └── D 线（质量）──────────────────────────────────────────
            D005-01 ███ IMPLEMENTED  10 层架构 + 4 种作弊禁止
                                                       → 5 份
                     ┌─────────────────────────────────────────┐
   REVIEW-005 ██████ │ IMPLEMENTED  10 项交叉 + J-01~J-10      │  4/4
                     │ R01~R22 风险增量 + 最终报告              │
                     └─────────────────────────────────────────┘
                                        ↓
                                  NEEDS_REVIEW
                                        ↓
                                      STOP
```

---

## 3. 交付物索引（35 份）

| 目录 | 份数 | 文件 |
|---|---|---|
| `00_preflight/` | 5 | `PRE005_environment_report` / `PRE005_protection_check` / `PRE005_delivery_inventory` / `PRE005_risk_baseline` / `batch005_task_board` |
| `01_agent_line/` | 7 | `A005_01_adapter_final_contract` / `A005_02_type_mapping_matrix` / `A005_03_operation_id_idempotency_design` / `A005_04_permission_matrix` / `A005_05_confirmation_protocol` / `A005_06_audit_event_contract` / `A005_07_unresolved_decisions` |
| `02_recovery/` | 2 | `A005_08_E1_E4_review` / `A005_09_R2_execution_approval_request` |
| `03_sse_g1/` | 7 | `B005_01_sse_protocol_contract` / `B005_02_sse_frontend_backend_mapping` / `B005_03_sse_acceptance_cases` / `B005_04_g1_runtime_plan` / `B005_05_u2_to_implementation_matrix` / `B005_06_g1_acceptance_checklist` / `B005_07_g1_test_data_inventory` |
| `04_migration/` | 5 | `C005_01_legacy_migration_final_matrix` / `C005_02_quick_segmentation_preservation` / `C005_03_segmentation_tool_integration_design` / `C005_04_artifact_qc_migration_design` / `C005_05_migration_regression_cases` |
| `05_quality/` | 5 | `D005_01_test_architecture` / `D005_02_test_isolation_rules` / `D005_03_http_sse_test_plan` / `D005_04_browser_3d_test_plan` / `D005_05_real_e2e_acceptance_plan` |
| `06_joint_review/` | 4 | `BATCH005_joint_review` / `BATCH005_risk_delta` / `BATCH005_final_report` / `batch005_task_board_final` |

---

## 4. 关键指标

| 指标 | 值 |
|---|---|
| 交付文档 | **35 份** |
| 主仓代码改动 | **0 行** |
| 生产文件变化 | **0**（四文件 + plans 198 全一致） |
| 服务启动次数 | **0** |
| 新建 worktree / venv | **0 / 0** |
| 执行测试 | **0 条** |
| 声明 PASS 的用例 | **0 条**（全部 `NOT_RUN`） |
| 新增风险 | **22**（`B005-R01`~`R22`）+ 3 项 SSE 技术债 |
| 关闭风险 | **0** |
| 待裁定决策 | **18**（D-01~D-18）+ 2 项补充（J-05/J-06） |
| 待冻结契约 | **12**（F-01~F-12） |
| 待真实测试事项 | **8**（T-01~T-08） |
| 联合审查发现 | **10**（`J-01`~`J-10`，其中 S2 级 6 项） |

---

## 5. 阻塞与待裁定

### 5.1 当前 BLOCKED 的能力（非任务）

| 能力 | 阻塞原因 | 解除条件 |
|---|---|---|
| G1 全量验收 | P0-1~P0-4 未满足；#4/#5/#8/#11 代码即判必败 | `G1-A1~A5` + 3D 模块 + SSE 前端 |
| 3D 模型加载 / 旋转缩放 | 全前端无 Three.js / Loader / OrbitControls | R3 接入 3D 共享模块 |
| 任务事件实时更新 | `P0-R2-SSE` + `SSE-D1/D2` + `R19`（映射 3/12） | R3 修后端 + 前端 `EventSource` |
| QC 结果展示 | 无页面（`05_artifacts_qc` 缺失） | R3 建页 + 消费 `/api/qc/<id>` |
| 真实工具调用（分割） | 需 R3 + GPU/权重 + 写真 `output/` | 单独授权 |
| L4 人工复核 | 无数据模型/表/接口/UI | R3 + R4 |
| 权限与确认生效 | 无运行期分级 + token 零校验 | R3（`R01`/`R02`） |
| E1-E4 异常恢复验证 | `R2-1` 未批准 | 用户批准 |

### 5.2 待用户裁定清单

| 组 | 数量 | 内容 |
|---|---|---|
| 契约冻结 | 12 | F-01~F-12 |
| 决策裁定 | **18** | D-01~D-18（A 线 15 + B 线 3） |
| 补充裁定 | 2 | J-05 恢复权威归属、J-06 `plan_version` 规则 |
| R2 批准 | 4 | R2-1~R2-4 |
| G1 授权 | 5 | G1-A1~A5 |

---

## 6. 后续依赖与门禁

```
                    ┌── D-07 裁定（thread 持久化）──┐
                    │                                │
R2-1~R2-4 批准 ─────┤                                ├──→ E1-E4 执行
                    │                                │      （E4 需先定 J-05）
                    └── J-05 裁定（恢复权威）────────┘
                                                          ↓
                                                    R03/R16/R20/R22

R3 授权 + D-04 ──→ 修 executor_v5.py:108 ──→ R02
R3 授权 + D-01 ──→ Adapter 权限预检 ──────→ R01

D-16/D-17/D-18 ──→ SSE 后端修（id 帧/游标/空闲超时）
                        ↓
                  前端 EventSource + 映射扩至 12/17 ──→ R19 / SSE-D1/D2
                        ↓
                  G1 #8 具备验收条件

R3 + 3D 共享模块 ──→ G1 #4/#5/#10 具备验收条件
                        ↓
G1-A1~A5 ──→ G1 全量验收 ──→ G1 结论
```

**门禁规则（不变）**：关闭条件 + 原始证据 + 实际验证 + 交叉复核 + 用户确认，五项缺一不可。

---

## 7. 相对初版任务板的变化

| 项 | 初版（12:12） | 终版 |
|---|---|---|
| 任务数 | 10 | 10（无增减） |
| 状态 `IN_PROGRESS` | 9 | **0** |
| 状态 `IMPLEMENTED` | 0 | **7** |
| 状态 `VERIFIED` | 0 | **1** |
| 交付物 | 0 | **35** |
| 新增风险 | 0 | **22 + 3** |
| 待裁定 | 未知 | **18 + 2** |
| 3D 能力 | 疑问 | **确证不存在**（13 条用例全 BLOCKED） |
| SSE 现状 | 已知冲突 | **确证从未被前端消费** |
| G1 可否直跑 | 未明 | **确证不可**（`PROJECT_ROOT` 硬编码 → 必写生产） |
| E1-E4 设计 | 视为完备 | **确证缺 I3 窗口**（新增 E3b） |

---

## 8. 任务板结论

| 项 | 结论 |
|---|---|
| 35 份交付是否齐全 | **是**（preflight 5 + agent 7 + recovery 2 + sse_g1 7 + migration 5 + quality 5 + review 4） |
| 是否有任务未完成 | **否**（10/10 收敛） |
| 是否有验收通过项 | **否**（`ACCEPTED` = 0） |
| 是否可关闭本批次 | **待用户审查** |
| 是否可进入 Batch 006 | **需 18+2 项裁定 + R2 批准后方可** |

**任务板状态：`NEEDS_REVIEW`。等待用户审查后关闭或退回。**
