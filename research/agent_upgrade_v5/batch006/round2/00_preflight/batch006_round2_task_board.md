# Batch006 第二轮五线任务板

**批次：** `V5-BATCH-20261107-006` 第二轮
**阶段：** A（授权前收敛）**已完成**；B（授权后实施）**未启动**
**更新时间：** 2026-11-07

---

## 1. 五线状态总览

| 线 | 本轮重点 | 交付 | 状态 |
|---|---|---|---|
| **A 线**（Agent/后端） | SSE 契约收口、D-16 决策 | `sse_d2_evidence.md`、`sse_d16_decision.md` | **`DESIGN_CLOSED`**，代码未动 |
| **B 线**（UI/工作台） | B006-R01 状态兼容 | `b006_r01_scope.md` | **`SCOPE_READY`**，待 `R3-F` |
| **C 线**（旧功能迁移） | 本轮不扩大 | — | **`PAUSED`**（按用户 §2 要求，不制造文档） |
| **D 线**（测试） | 测试运行方式与隔离 | `r3_test_isolation_plan.md` | **`PLAN_READY`** |
| **E 线**（Character） | 首批文件清单 | `r3a_character_scope.md`、`r3b_adapter_scope.md` | **`SCOPE_READY`**，待 `R3-a/b` |

---

## 2. 本轮 12 份交付

| # | 文件 | 线 | 状态 |
|---|---|---|---|
| 1 | `round2/00_preflight/g1_runtime_path_review.md` | A/D | `READY_FOR_REVIEW` |
| 2 | `round2/00_preflight/g1_final_authorization_request.md` | — | **`READY_FOR_USER_REVIEW`** |
| 3 | `round2/00_preflight/production_baseline_report.md` | D | `READY_FOR_REVIEW` |
| 4 | `round2/01_scope/b006_r01_scope.md` | B | `READY_FOR_REVIEW` |
| 5 | `round2/01_scope/r3a_character_scope.md` | E | `READY_FOR_REVIEW` |
| 6 | `round2/01_scope/r3b_adapter_scope.md` | E | `READY_FOR_REVIEW` |
| 7 | `round2/01_scope/r3_file_ownership.md` | 全部 | `READY_FOR_REVIEW` |
| 8 | `round2/01_scope/r3_test_isolation_plan.md` | D | `READY_FOR_REVIEW` |
| 9 | `round2/02_decisions/sse_d2_evidence.md` | A | `READY_FOR_REVIEW` |
| 10 | `round2/02_decisions/sse_d16_decision.md` | A | `READY_FOR_REVIEW` |
| 11 | `round2/02_decisions/round2_review_report.md` | — | `READY_FOR_REVIEW` |
| 12 | `round2/03_authorization/r3_implementation_authorization_request.md` | — | **`READY_FOR_USER_REVIEW`** |

**13 份（含本任务板）。**

---

## 3. 两个申请包的详细任务分解

### 3.1 G1 第一阶段（`g1_final_authorization_request.md`）

| 编号 | 任务 | 判据 | 阻塞 |
|---|---|---|---|
| `G1R-A1` | 创建 `D:/RE.0_v5_g1` @ `83c28979` | worktree 可列出 | 无 |
| `G1R-A2a` | 创建 `output/agent/` | 目录存在 | A1 |
| `G1R-A2` | 以 §4 方式在 8031 启动 | 进程存活、端口监听 | A1, A2a |
| `G1R-A2b` | `GET /api/v5/health` 一次 | A1~A9 九项全过 | A2 |
| `G1R-A2c` | 停止 + post_stop 五项 | P1~P5 全过 | A2b |

**预期耗时**：5 分钟。

### 3.2 R3（`r3_implementation_authorization_request.md`）

| 编号 | 任务 | 文件 | 建议批次 |
|---|---|---|---|
| `R3-E` | 建 `_impl` worktree + 分支 | — | **第 1 批** |
| `R3-F` | 状态别名修复 | 2 文件 7 行 | **第 1 批** |
| `R3-T` | 4 个测试文件 | 4 新增 | **第 1 批** |
| `R3-S` | 8032 单次启动验证 | — | **第 1 批** |
| `R3-a` | Character 核心 | 9 新增 | 第 2 批 |
| `R3-b` | 两个 Adapter | 2 新增 + 1 增量 | 第 3 批 |
| `R3-C` | 本地提交 | — | 各行完成后 |

---

## 4. 依赖图

```
G1R-A1 ──→ G1R-A2a ──→ G1R-A2 ──→ G1R-A2b ──→ G1R-A2c
                                        │
                                        └── 产出：隔离有效性证据

R3-E ──┬──→ R3-F ──→ R3-T(前端部分) ──→ R3-S ──→ R3-C
       │
       ├──→ R3-a ──→ R3-T(Character) ──→ R3-C
       │        │
       │        └──→ R3-b ──→ R3-T(Adapter) ──→ R3-C
       │
       └──→ （全部不依赖 G1，可并行）
```

**关键：G1 与 R3 完全独立，可同时批准、并行执行。**

**唯一交集**：都要求"生产哈希不变"，但各自测各自的 worktree。

---

## 5. 状态词表（本批次使用）

| 状态 | 含义 |
|---|---|
| `READY_FOR_REVIEW` | 文档完成，等审查（不需裁定） |
| `READY_FOR_USER_REVIEW` | 申请文件完成，等**裁定/授权** |
| `SCOPE_READY` | 范围明确，等授权 |
| `PLAN_READY` | 方案明确，等授权 |
| `DESIGN_CLOSED` | 设计收口，等实施阶段 |
| `PAUSED` | 按用户要求主动暂停 |
| `BLOCKED` | 有明确阻塞项 |
| `NOT_STARTED` | 未开始 |
| `NOT_AUTHORIZED` | 未获授权 |
| `RUNTIME_PENDING` | 静态已确认，等运行时验证 |
| `NOT_IMPLEMENTED` | 功能不存在 |

**禁用**：`PASS` / `ACCEPTED` / `DONE`（除非用户明确认可）

---

## 6. 本批次**不做**的五件事

| # | 不做 | 原因 |
|---|---|---|
| 1 | 不创建 worktree | 等 G1/R3 授权 |
| 2 | 不启动服务 | 同上 |
| 3 | 不修改任何代码 | 等 R3 |
| 4 | 不执行 E1-E4 异常注入 | 属 R2，且需 `J-05` 裁定 |
| 5 | 不扩写架构设计文档 | 用户 §1.1「不应再次展开大规模设计」 |

---

## 7. 授权后第一批可以立刻做的三件事

按"投入产出比"排序：

| 序 | 事 | 投入 | 产出 |
|---|---|---|---|
| 1 | `R3-F` + `R3-T` + `R3-S` | 30 分钟，7 行代码 | **12 条生产任务显示修复 + 截图证据** |
| 2 | `G1R-A1~A2c` | 5 分钟 | **隔离机制有效性的第一份实证** |
| 3 | `R3-a` | 2 小时 | **Character System 可运行（14 条测试）** |

---

## 8. 下一轮（第三轮）的候选任务

**前提：本轮两份申请获批并执行完毕。**

| 候选 | 说明 | 需额外授权 |
|---|---|---|
| R3-b | 两个 Adapter | 已含在 R3 申请 |
| SSE 服务端实现 | 改 `app.py` 的 600s/无 id/无 heartbeat | **需扩 R3 到 `src/server/app.py`** |
| SSE 客户端实现 | `streamRequest()` 手写解析 ~70 行 | 需扩 R3 到 `api_client.js` |
| `/api/v5/character` 端点 | 让 `snapshot()` 有 HTTP 出口 | 需扩 R3 到 `v5_agent_api.py` |
| `R3-merge` | 合并到 main | 独立授权 |

**这些都不在本轮申请内。**

---

## 9. 本轮合规自检

| 项 | 结果 |
|---|---|
| R0/R1 权限内 | ✅ |
| 未创建 worktree | ✅ |
| 未启动服务 | ✅ |
| 未调用 health | ✅ |
| 未执行异常注入 | ✅ |
| 未修改代码 | ✅（`git status -- src/` 空） |
| 未写生产数据 | ✅（全部 `mode=ro`） |
| 未改受保护文件 | ✅（四哈希不变） |
| 未装依赖 | ✅（`pip` 0 次） |

---

**任务板状态：`READY_FOR_REVIEW`**
**阶段 A 完成。阶段 B 等待授权。**
