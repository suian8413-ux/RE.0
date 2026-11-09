# Batch006 五线任务板

**批次**：`V5-BATCH-20261107-006`
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**更新时间**：2026-11-07
**权限**：R0 + R1（本批次）

---

## 0. 状态词（严格七态，不得混用）

| 状态 | 含义 | 允许的下一步 |
|---|---|---|
| `NOT_STARTED` | 未开始 | 设计 / 申请授权 |
| `DESIGNED` | 设计完成，**零代码** | 申请 R3 |
| `CONTRACT_FROZEN` | 契约经用户确认冻结 | 据契约实施 |
| `IMPLEMENTED` | 代码已写，**未测** | 跑测试 |
| `TESTED` | 有测试且通过 | 联调 |
| `INTEGRATED` | 与关联线联调通过 | 用户验收 |
| `ACCEPTED` | **用户明确验收** | 关闭 |

**禁止**：
- 把"文档完成"记为 `IMPLEMENTED`
- 把"单测通过"记为 `INTEGRATED`
- 任何未经用户确认的项记 `ACCEPTED`

**本批次实测：`IMPLEMENTED` = 0，`TESTED` = 0，`INTEGRATED` = 0，`ACCEPTED` = 0。**

---

## 1. 总览

| 线 | 名称 | 本批次贡献 | 阻塞状态 |
|---|---|---|---|
| **A** | Agent 与后端核心 | SSE 契约、Adapter 契约 | 等 R3 + `D-16` |
| **B** | UI 与三维工作台 | — | **等 A 线 SSE 接通** |
| **C** | 旧功能迁移 | — | 等 R3 + 数据授权 |
| **D** | 测试与质量 | 统计勘误 | 等 R2/R3 |
| **E** | Character System | **4 份接口设计 + 1 份调查** | 等 A 线 SSE + B 线挂载点 |

---

## 2. A 线：Agent 与后端核心

| ID | 任务 | 状态 | 依赖 | 授权 |
|---|---|---|---|---|
| `A-01` | SSE 契约（`id:` 帧、游标、空闲超时、`stream_error`） | **`DESIGNED`** | `D-16` 裁定 | R3 |
| `A-02` | `store.events(after_id=)` 游标参数 | **`DESIGNED`** | — | R3 |
| `A-03` | `RE0ToolAdapter` + 四类型转换 | **`DESIGNED`** | `D-06` 裁定 | R3 |
| `A-04` | 幂等台账（`operation_id` 主键，预写意图） | **`DESIGNED`** | — | R3 |
| `A-05` | TaskService 真实接入（去 `confirm=True` 硬编码） | `NOT_STARTED` | `D-06` | R3 |
| `A-06` | Plan Snapshot 持久化与版本递增 | `NOT_STARTED` | — | R3 |
| `A-07` | 权限与确认真实校验（`confirmation_token`） | `NOT_STARTED` | `D-06` | R3 |
| `A-08` | **统一状态词**（`B006-R01`） | `NOT_STARTED` | — | R3 |

### 2.1 A-08 是本批次新增

`WAITING_FOR_CONFIRMATION` 与 `WAITING_CONFIRMATION` 不一致，导致 12 个任务（31.6%）在 v5 前端不可操作。

**它不是重构，是修复一个当前就在发生的功能缺陷。** 建议优先级高于 A-06。

### 2.2 A 线的三条边界（不可破坏）

| 边界 | 内容 |
|---|---|
| B1 | Tool Registry / UnifiedToolService 是唯一工具入口 |
| B2 | LangGraph 只能经 `RE0ToolAdapter` 调工具 |
| B3 | TaskService 是任务事实唯一源，Checkpoint 不取代 Plan Snapshot |

---

## 3. B 线：UI 与三维工作台

| ID | 任务 | 状态 | 依赖 | 授权 |
|---|---|---|---|---|
| `B-01` | 主工作台（5 区域布局） | `NOT_STARTED` | — | R3 |
| `B-02` | SSE 客户端（`EventSource` + 去重 + 重连） | `NOT_STARTED` | `A-01` | R3 |
| `B-03` | 任务展示（Plan / Step / 实时事件） | `NOT_STARTED` | `B-02` | R3 |
| `B-04` | 3D 视口（Three.js，真实渲染） | `NOT_STARTED` | — | R3 |
| `B-05` | 病例与产物展示 | `NOT_STARTED` | — | R3 |
| `B-06` | 角色挂载点（`<div id="character-mount">`） | `NOT_STARTED` | — | R3 |
| `B-07` | 其余 8 个页面 | `NOT_STARTED` | — | R3 |

### 3.1 `B-06` 是 E 线的唯一依赖

E 线需要的只是：

```html
<div id="character-mount" data-collapsed="false"></div>
```

**一个 div + 一个属性。** 这是 B 线对 E 线的全部义务。

### 3.2 3D 视口的防伪要求

`B-04` 必须使用**真实 Three.js 渲染**。验收时需三证齐备（缺一判 FAIL）：

1. 浏览器 console 无 Three.js 报错
2. `renderer.info.render.triangles > 0`
3. 截图包含模型轮廓（不是纯色块）

**历史教训**：深青色渐变块截图像"已加载的视口"，曾是 Batch005 的视觉陷阱。

---

## 4. C 线：旧功能迁移

| ID | 任务 | 状态 | 依赖 | 授权 |
|---|---|---|---|---|
| `C-01` | 迁移矩阵（23 项 `LEG-*`） | **`DESIGNED`**〔既有〕 | — | R1 |
| `C-02` | 第一条链路：病例→模型→任务→产物→QC | `NOT_STARTED` | A/B 线 | R3 |
| `C-03` | 分割接入（复用旧 `/segment`） | `NOT_STARTED` | `C-02` | R3 + 业务授权 |
| `C-04` | 产物 QC 四态展示 | `NOT_STARTED` | `C-02` | R3 |
| `C-05` | 快速分割双模式共存 | `NOT_STARTED` | — | R3 + 业务授权 |

**本批次未推进 C 线**——它依赖 A/B 线先形成可展示的工作台。这不是遗漏，是顺序。

---

## 5. D 线：测试与质量

| ID | 任务 | 状态 | 依赖 | 授权 |
|---|---|---|---|---|
| `D-01` | 统计口径勘误（4 处） | **`DESIGNED`→已执行** | — | R1 ✅ |
| `D-02` | 10 层测试架构 | **`DESIGNED`**〔既有〕 | — | R1 |
| `D-03` | 三库隔离规范（六层路径检查） | **`DESIGNED`**〔既有〕 | — | R2 |
| `D-04` | E1-E4 异常注入 | **`DESIGNED`**〔既有〕 | `J-05` | **R2** |
| `D-05` | HTTP/SSE 测试（12 用例） | **`DESIGNED`**〔既有〕 | `A-01` | R3 |
| `D-06` | 浏览器/3D 测试（22 用例） | **`DESIGNED`**〔既有〕 | `B-04` | R3 |
| `D-07` | 真实 E2E（7 步闭环） | **`DESIGNED`**〔既有〕 | 全部 | R3 |

### 5.1 `D-01` 是本批次唯一已执行的项

4 处统计不一致已修正并落盘（`07_acceptance/review_stats_correction.md`）。

**它是 R1 文档操作，不是测试。**

---

## 6. E 线：Character System

| ID | 任务 | 状态 | 依赖 | 授权 |
|---|---|---|---|---|
| `E-01` | 架构与模块边界 | **`DESIGNED`** | — | R1 ✅ |
| `E-02` | 状态模型（10 态 + 投影表） | **`DESIGNED`** | — | R1 ✅ |
| `E-03` | 事件协议（9 类 + 映射） | **`DESIGNED`** | `A-01` | R1 ✅ |
| `E-04` | Manager / Adapter 边界 | **`DESIGNED`** | — | R1 ✅ |
| `E-05` | 桌宠能力调查 | **`INVESTIGATED`（未发现）** | — | R0 ✅ |
| `E-06` | `states.py` + 22 条用例 | `NOT_STARTED` | `E-02` | R3 |
| `E-07` | `manager.py` + `NullAdapter` | `NOT_STARTED` | `E-04` | R3 |
| `E-08` | 前端 `character_store.js` | `NOT_STARTED` | `E-02` | R3 |
| `E-09` | `character_bridge.js`（SSE 订阅） | `NOT_STARTED` | `A-01`、`B-02` | R3 |
| `E-10` | `character_view.js` + css | `NOT_STARTED` | `B-06` | R3 |
| `E-11` | `DesktopCompanionAdapter` | `NOT_STARTED` | 桌宠存在 | **无法实施** |

### 6.1 `E-11` 的状态说明

**不是 `BLOCKED`，是"无对象可适配"。** 若用户后续提供桌宠信息，它转为 `BLOCKED`（等接口探测）。

**当前应记为 `NOT_APPLICABLE`，不是"部分完成"。**

### 6.2 E 线可脱离其它线独立推进的部分

| 可独立 | 不可独立 |
|---|---|
| `E-06`（纯函数 + 22 用例） | `E-09`（需 SSE） |
| `E-07`（纯状态机） | `E-10`（需挂载点） |
| `E-08`（纯状态管理） | `E-11`（需桌宠） |

**3 / 9 个文件可立即开工**（R3 授权后）。这比"等全部就位"要好。

---

## 7. 依赖图

```
G1 第一阶段（等批准）
   │
   ├──► R3 授权
   │      │
   │      ├──► A-01/A-02 (SSE) ──┬──► B-02 ──► B-03
   │      │                      └──► E-09
   │      ├──► A-03/A-04 (Adapter)
   │      ├──► A-08 (状态词统一) ──► B-03 (否则 12 任务不可见)
   │      ├──► E-06/E-07/E-08 (可并行)
   │      └──► B-01/B-04/B-06
   │             │
   │             ├──► E-10 (需挂载点)
   │             └──► C-02 ──► C-03/C-04
   │
   └──► R2 授权（独立于 R3）
          └──► D-04 (E1-E4)，需先裁 J-05
```

### 7.1 关键路径

**A-08 → B-03** 是关键路径上的第一环：状态词不统一，任务列表就是坏的。

**E-06/E-07/E-08 是唯一可以"不依赖任何人"立即开工的部分。**

---

## 8. 本批次（Batch006 第一轮）实际完成

| 线 | 交付 | 状态 |
|---|---|---|
| A | `sse_contract.md`、`adapter_contract.md` | `DESIGNED` |
| B | — | `NOT_STARTED` |
| C | — | `NOT_STARTED` |
| D | `review_stats_correction.md` | 已执行（R1） |
| E | 4 份设计 + 1 份调查 | `DESIGNED` / `INVESTIGATED` |

**合计 11 份新文档 + 4 份勘误。**

---

## 9. 本批次不做的五件事

| # | 不做 | 原因 |
|---|---|---|
| 1 | 不建 worktree | 等 `G1R-A1` 批准 |
| 2 | 不启动服务 | 等 `G1R-A2` 批准 |
| 3 | 不写任何业务代码 | 等 R3 |
| 4 | 不执行任何测试 | 等 R2/R3 |
| 5 | 不宣称 E 线"已接入桌宠" | 无对象 |

---

## 10. 待用户裁定（汇总）

| # | 事项 | 文档 |
|---|---|---|
| 1 | `G1R-A1/A2/A2a/A2b/A2c` 5 项授权 | `02_g1_isolation/g1_stage1_execution_request.md` |
| 2 | `D-16` 认证方案（影响 SSE 客户端形态） | `03_agent/sse_contract.md` §6 |
| 3 | `D-06` `confirmation_token` 如何传给 LangGraph | 见 `A005_07` |
| 4 | `J-05` 恢复权威（方案 A / B） | 见 `A005R_01` |
| 5 | `J-E1~J-E4`（`event_id` 类型、`EventSource` 选型、并发行为、诊断事件可见性） | `06_character/character_event_protocol.md` §11 |
| 6 | 桌宠是否存在（若存在，提供 §3 的 5 项信息） | `06_character/desktop_companion_investigation.md` §3 |
| 7 | `B006-R01` 是否优先修（12 个任务不可见） | `01_preflight/preflight_report.md` §5.1 |
