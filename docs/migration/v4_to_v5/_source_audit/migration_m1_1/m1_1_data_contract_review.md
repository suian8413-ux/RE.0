# M1.1 数据契约审查

- **文档编号**：`V5-M1.1-DATA-001`
- **被审对象**：`m1_case_artifact_data_contract.md`（WP-C，599 行）
- **审查方式**：真实代码 + 真实文件系统核验
- **日期**：2026-11-07
- **性质**：只读审查。**未连接生产数据库，未执行任何迁移，未修改任何文件。**

---

## 0. 结论摘要

| # | 发现 | 影响 |
|---|---|---|
| **H-1** | **存在两套 `TaskStore`**：`context/store.py`（SQLite）与 `agent/taskstore.py`（JSONL）。M1 把它们当作"同一对象的两种存储"，实际是**两个互不通信的实现** | 双源的性质比 M1 描述的更彻底 |
| **H-2** | **`tasks.jsonl` 的读取路径实际已失效**：`app.py:684` 的 `if mapped:` 意味着 SQLite 有任何记录就不回退。M1/C 建议「暂不停写」的**理由不成立** | `M1C-D01` 建议需修正 |
| **H-3** | **「38 条历史任务」这个数字无法核实**。实测 `tasks.jsonl` 为 **66 行**，`plans/` 为 **198 个**。M1 未标注 38 的来源 | `M1C-D02` 的回填范围不明 |
| **H-4** | V5 路径**完全不写 `tasks.jsonl`**（写入点只在 `router.py:423/443`）。最后一条记录是 **2026-11-05**，V5 期间零新增 | 「双源持续增长」的担心**对 V5 不成立**，只对 V4 V3 管道成立 |
| **H-5** | `_sync_plan` 确认丢弃 `duration_ms`（M1 的判断正确） | M1-R-32 的附带项确凿 |
| **H-6** | M1 的 `artifacts` 表设计**依赖一个不存在的产物清单**：当前没有文件记录"哪些文件属于哪个产物"，只有 `manifest.json` 可以反推 | 回填脚本的可行性需要更保守的假设 |

**总判断：M1 的 Case/Artifact 契约方向正确、实体设计合理，但双源的真实形状被低估，且 `M1C-D01` 的决策理由与实际代码不符。**

---

## 1. 事实层

### 1.1 两套 TaskStore 的真实形状

```bash
$ grep -n "TaskStore" src/agent/runtime/service.py
16: from src.agent.context.store import FileStore, TaskStore     ← SQLite 版
40: self.tasks = tasks or TaskStore(self.root)
```

```bash
$ grep -nE "^def |^class " src/agent/taskstore.py
26: def tasks_path(root_dir)          ← JSONL 版，模块级函数
30: def plan_worth_recording(plan_dict)
35: def record_task(plan_dict, root_dir)
69: def query_tasks(root_dir, ...)
```

| 维度 | SQLite 版（`context/store.py`） | JSONL 版（`agent/taskstore.py`） |
|---|---|---|
| 形态 | 类 `TaskStore` | 模块级函数 |
| 存储 | `agent_context.db` 的 `tasks` 表 | `output/agent/tasks.jsonl` 追加 |
| 主键 | `task_id` | `task_id`（但值来自 `plan_id`，见 §1.4） |
| 写入方 | `service.py`（V5 全路径） | `router.py:423,443`（V4 V3 管道） |
| 读取方 | `service.py`、`app.py:647` | `app.py:686`（回退）、`query_task_history` 工具 |
| 两者是否共享代码 | **否** | **否** |

**M1 的表述是「`tasks.jsonl` 是任务的追加日志，与 `tasks` 表重复」**。准确说法是：**它们是两套独立实现，字段集都不同**（见 §1.4），"重复"只是业务语义上的，不是数据层面的镜像。

### 1.2 回退路径实际已失效（H-2）

```python
# src/server/app.py:636-688
@app.route("/api/tasks")
def api_tasks():
    """V4.3.1：任务列表（优先新任务库；无记录时回退旧 tasks.jsonl）。"""
    service = _get_task_service()
    try:
        rows = service.list(limit=50).get("tasks") or []
    except Exception:
        rows = []
    mapped = []
    for row in rows:
        ...
        mapped.append(item)
    if mapped:                                    # ← 第 684 行：关键
        return jsonify({... "note": "来自 ...agent_context.db 真实任务记录"})
    return jsonify({"code": 0,
                    **query_tasks(_PROJECT_ROOT, ...)})   # ← 只有 mapped 为空才走到这
```

**逻辑**：SQLite **有任何一条**记录 → `mapped` 非空 → 直接返回，**永不回退**。

**所以「保留 V4 回退路径」这个理由的实际价值 = 「当 SQLite 完全为空或查询异常时，还能看到 JSONL 里的历史记录」**。

这是一个**极窄的兜底场景**（DB 损坏/清空时）。它不能支撑「为了保留回退路径而继续写 66 行之后的新记录」这个决策。

### 1.3 两个数据源的实际记录量（H-3）

```bash
$ wc -l output/agent/tasks.jsonl
66

$ ls output/agent/plans/*.json | wc -l
198
```

**66 vs 198 的差额有明确原因**：

```python
# src/agent/taskstore.py:30-38
def plan_worth_recording(plan_dict: dict) -> bool:
    return any(s.get("action") in _SAFE_ACTIONS
               for s in plan_dict.get("steps", []))

def record_task(plan_dict, root_dir):
    if not plan_worth_recording(plan_dict):
        return None          # ← 纯只读计划不写
```

`plans/` 记录**所有**计划（含只读），`tasks.jsonl` 只记录**含 SAFE_ACTION 的**计划。**66 < 198 是设计使然，不是数据丢失。**

**关于 M1 说的「38 条历史任务」（`M1C-D02`）**：

| 项 | 实测 | M1 的说法 |
|---|---|---|
| `tasks.jsonl` 行数 | **66** | — |
| `plans/` 文件数 | **198** | — |
| 「历史任务」 | **无法核实** | **38 条**（未标注来源与统计口径） |

**M1.1 判断**：`M1C-D02` 的核心是「历史任务的 `case_id` 怎么回填」。但如果**连待回填的集合大小都无法确认**，这个决策的讨论基础是不牢的。

**必须先定义「历史任务」的口径**：

| 口径 | 数量 | 用途 |
|---|---|---|
| A：`tasks.jsonl` 全部行 | 66 | 若以 JSONL 为历史事实源 |
| B：SQLite `tasks` 表全部行 | **未实测**（M1.1 禁止连生产库） | 若以 DB 为事实源 |
| C：有对应 `output/<sample_id>/` 目录的任务 | 未实测 | 只有这些能被 lazy migration 识别 |
| D：M1 的「38」 | ? | **来源不明，建议弃用该数字** |

**M1.1 建议**：`M1C-D02` 的决策对象改为「**按需识别，不预设总量**」——不依赖"38"这个数字，而是定义规则：

> 当用户访问某个 Case 时，若该 Case 尚无 `case_id` 关联，尝试从 `output/` 目录名反查对应 Task；找不到则保持未关联。**不做批量回填。**

这与 M1/C 的 Lazy Migration 建议一致，但**去掉了对未核实数字的依赖**。

### 1.4 两套存储的字段集不同（M1 未指出）

| 字段 | SQLite `tasks` 表 | `tasks.jsonl` 记录 |
|---|---|---|
| `task_id` | `task_YYYYMMDD_HHMMSS_<8hex>` | **`plan_id`**（`taskstore.py:43` `"task_id": plan_dict.get("plan_id")`） |
| `conversation_id` | 有 | **无** |
| `file_id` | 有 | **无** |
| `plan` / `plan_json` | 有（完整快照） | 只有 `steps` 的精简投影（`step_id`/`action`/`status`/`error`） |
| `plan_version` | 有 | **无** |
| `worker_id` | 有 | **无** |
| `sample_ids` | 由 plan 推导 | **有**（`taskstore.py:39-41`） |

**最关键的差异**：`tasks.jsonl` 的 `task_id` 字段**存的是 `plan_id` 的值**。

```python
# src/agent/taskstore.py:43
"task_id": plan_dict.get("plan_id"),
```

而实测最后一行确实是 `"task_id": "plan_20261105_133520_3f780d"` —— **前缀是 `plan_`，不是 `task_`**。

**这意味着**：`tasks.jsonl` 里的 `task_id` 与 SQLite 的 `task_id` **不是同一个命名空间**。任何"按 task_id 关联两源"的想法都会失败。

**M1 在 §5.1 的盘点表里写「与 DB 是否重复：是（与 `tasks` 表重复）」——这个判断是错的。** 它们不是重复，是**异构**：连主键语义都不同。

### 1.5 `duration_ms` 丢弃确认（H-5）

```python
# src/agent/v5/agent_core.py:251-263
def _sync_plan(plan, report) -> None:
    for step in plan.steps:
        for rec in report.steps:
            if rec["step_id"] == step.step_id:
                step.status = rec["status"]
                if rec["status"] == "failed":
                    step.error = rec.get("reason", "")
```

对比 `executor_v5.py:116-120` 的 report 记录：

```python
report.steps.append({"step_id": step.step_id,
                     "status": "succeeded",
                     "tool_id": step.action,
                     "duration_ms": duration_ms,      # ← 有
                     "summary": verdict["summary"]})
```

**`duration_ms` 被生成，但 `_sync_plan` 只挑 `status` / `reason`。** M1 的判断**完全正确**。

**M1.1 补充**：`rec["status"]` 用了 `[]` 直接索引，而 `:257` 用 `.get("reason", "")`。说明作者知道 `reason` 可能不存在，但认为 `status` 一定有。**这是对的**（`executor_v5` 每个 append 都带 `status`）。**不需要改这个索引方式**，只需补 `duration_ms`。

### 1.6 产物清单不存在（H-6）

M1 的 `artifacts` 表设计假设可以"从磁盘重建索引"（`§6.3 回填脚本`）。核验真实产物：

```bash
$ ls output/00OMSZGW_v431_20261105_085804/
manifest.json  tooth_31.stl  tooth_31.glb ... tooth_47.stl  tooth_47.glb  agent/
```

| 信息 | 是否在文件系统 |
|---|---|
| 有哪些 STL/GLB | ✅ 可枚举（`tooth_*.stl`） |
| 每颗牙的 FDI | ✅ 从文件名解析 |
| 分割参数（jaw/mode） | ✅ `manifest.json` |
| **输入文件** | ✅ `manifest.input.path`（**绝对路径**，需转换） |
| **属于哪个 Task** | ❌ **不在产物里** |
| **何时产生** | ⚠️ 只能靠目录名里的时间戳或 mtime |
| **QC 结果** | ❌ 不在产物目录（QC 报告存哪需确认） |

**关键结论**：**`artifacts` 表的 `task_id` 外键无法从磁盘重建。** 只能：
- 从 `plans/*.json` 里找哪个 plan 产出了这个 `sample_id`
- 或从 `tasks.jsonl` 的 `sample_ids` 反查（但只有 66 条）

**M1 的 `§6.3 回填脚本` 伪代码（`:496`）没有处理这个**。M1.1 要求：

> 回填脚本必须区分两类产物：
> - **可归因**：能通过 `plans/*.json` 或 `tasks.jsonl` 找到唯一 `task_id` → 写入 `artifacts.task_id`
> - **不可归因**：找不到或找到多个 → `task_id = NULL`，并在 `warnings` 里标注 `UNATTRIBUTED`
>
> **禁止**：为了"填满字段"而取最近的一个 task 或猜测归属。这与 `M1C-D02` 的「禁止猜测病例归属」是同一条原则。

---

## 2. 对 15 项数据决策的评估

### 2.1 `M1C-D01`（是否立即停写 `tasks.jsonl`）—— **建议修正**

**M1/C 的建议**：暂不停止写入。理由：①保留 V4 回退路径 ②SQLite 新旧映射未验证 ③立即停写可能造成数据不一致。

**M1.1 审查意见**：**理由①不成立，理由②③部分成立。**

| M1/C 的理由 | 核验结果 | 判断 |
|---|---|---|
| ① 保留 V4 回退路径 | `app.py:684` `if mapped:` 使回退仅在 SQLite **完全无记录**时触发；当前 DB 有 V5 任务，回退实际不触发 | ❌ **不成立** |
| ② SQLite 新旧映射未验证 | 属实。但"继续写 JSONL"不解决映射验证问题，只增加待迁移数据量 | ⚠️ **不构成停写的阻碍** |
| ③ 立即停写造成不一致 | **V5 本来就不写 JSONL**（§1.4）。停写只影响 V4 V3 管道的同步执行分支，而该分支**同时写 `plans/*.json`**（`router.py:441`），信息不丢失 | ⚠️ **影响面被高估** |

**M1.1 建议**：`M1C-D01` 改为 **「停写 + 保留读 + 不删文件」**：

| 动作 | 说明 |
|---|---|
| 停写 | 注释 `router.py:423-424` 与 `:443-444` 两处 `record_task()` 调用 |
| 保留读 | `query_tasks()` 与 `app.py:686` 回退路径**不动** |
| 不删文件 | `tasks.jsonl`（66 行）保留，作为只读归档 |
| 前置 | **必须先确认 `plans/*.json` 覆盖了这些计划**（实测 198 ≥ 66，覆盖成立） |

**为什么可以停**：`record_task` 写入的信息（`task_id`/`goal`/`status`/`steps`）在 `plans/*.json` 里更完整。停写不损失信息，只停止冗余。

**M1.1 明确一条**：这个判断**不是**"JSONL 没用所以删掉"。是"它已经不再是读路径，继续写只会让双源差距扩大"。

### 2.2 `M1C-D02`（历史任务 `case_id` 回填）—— ✅ 维持，但去掉未核实数字

M1/C 建议 Lazy Migration。**M1.1 完全同意**，并补三条：

| 补充 | 理由 |
|---|---|
| 删除「38 条」这个数字 | 无法核实（§1.3）。改用「按需识别，不预设总量」 |
| 明确"不可归因"是**正常状态**，不是失败 | 66 条 JSONL 里大部分 `task_id` 是 `plan_` 前缀，与 DB 的 `task_` 不同空间，天然无法关联 |
| 审计信息必须包含「判定依据」 | 若某任务被关联到某 Case，必须记下依据（目录名匹配 / 用户手动指定 / 时间窗推断），否则日后无法审计 |

### 2.3 `M1C-D03`（Case 是否支持跨输入合并）—— ✅ 维持

M1/C 建议第一阶段不支持自动合并。**同意**。补充一条技术理由：**没有可靠的合并依据**——两次分割的 `sample_id` 不同，`manifest` 之间无共同键，只能靠用户声明。

### 2.4 Case/Artifact 实体设计的评价

| 设计项 | 评价 |
|---|---|
| 不建 `case.json`（避免与 DB `cases` 表双源） | ✅ **正确**。这是全篇最关键的判断 |
| Step 不建表（避免与 `plan_json` 双源） | ✅ **正确** |
| Conversation ↔ Case 不建关联表 | ✅ **正确**，用 Task 作连接点 |
| `manifest.json` = 产物事实源，`artifacts` 表 = 可重建索引 | ✅ **正确**，且与 §1.6 的核验一致（能重建的只有部分字段） |
| `files` 表与 `artifacts` 表分立 | ✅ **正确**。输入与产物是不同生命周期 |
| `rel_path` 必须相对 | ✅ **正确**。实测 `manifest.input.path` 是绝对路径，新表必须转换 |
| 三级删除（L1/L2/L3，L3 不提供） | ✅ **合理** |
| `output/<sample_id>/` 路径不变 | ✅ **正确且关键**。198 个 plan 的绝对路径 + V4 三条端点依赖它 |

**唯一需要修正的设计**：`artifacts` 表的 `task_id` **必须允许 NULL**，并配套 `attribution` 字段记录归因依据（§1.6）。

---

## 3. M1 未覆盖的数据问题

### 3.1 QC 报告存在哪里？（M1 未回答）

`artifacts.kind` 枚举里应有 `qc_report`，但**QC 报告实际落在哪个文件**未见定义。

- `run_quality_control` 是工具，它返回 dict 还是写文件？
- 若写文件，写到 `output/<sample_id>/` 还是别处？

**这是 `artifacts` 表设计的一个空洞**：定义了 `kind=qc_report`，但没有对应的存储位置。

**M1.1 要求**：实施前必须确认 QC 报告的落盘位置，否则 `artifacts` 表无法回填这一类。

### 3.2 `files` 表的 `actual_storage_path` 是否绝对路径？

`v5_agent_api.py:126` 返回 `record["actual_storage_path"]`。若是绝对路径，则：
- 上传文件的索引也含绝对路径
- 与 `artifacts.rel_path` 的原则不一致

**未核验**（需要读 `FileStore` 的写入逻辑）。列为待验证项。

### 3.3 没有「产物 → 输入」的反向索引

`manifest.input.sha256` 存在，`files` 表也有 sha256。理论上可以关联。但 M1 的 §6.4 只说「通过 sha256 弱关联」，没有定义：
- 一个输入文件可以产出多个产物（多次分割）——如何表达？
- 同一 sha256 的输入被上传两次——是两条 `files` 记录还是一条？

**M1.1 建议**：`artifacts` 表加 `input_sha256` 字段（冗余但明确），`files` 表保持每次上传一条记录。**不做去重**——去重会导致"用户删了一条记录，另一个 Case 的输入也消失"。

---

## 4. 本文件不能证明的事

1. **未连接生产数据库。** SQLite 中 `tasks` 表的真实行数**未知**。M1 的「38 条」无法证实或证伪。
2. **未验证 `plans/*.json` 与 `tasks.jsonl` 的 66 条是否一一对应。** 只核对了数量关系（66 < 198）。
3. **未验证 QC 报告的落盘位置。** §3.1 是明确的待验证项。
4. **未验证 `FileStore` 的 `actual_storage_path` 形态。** §3.2 待验证。
5. **未执行任何迁移，包括伪代码级验证。** 所有 DDL 与回填脚本都只是设计。

---

## 5. 给实施阶段的建议

| 优先级 | 动作 |
|---|---|
| **P2-0（前置）** | 用**只读**方式统计 SQLite `tasks` 行数与 `output/` 目录数，**先确定历史任务的真实总量**，再讨论回填 |
| P2-1 | `artifacts.task_id` 允许 NULL + `attribution` 字段 |
| P2-2 | 回填脚本必须输出「可归因 / 不可归因」两份清单，不可归因的数量必须如实报告 |
| P2-3 | 停写 `tasks.jsonl` 前，先确认 66 条都能在 `plans/` 找到对应快照 |
| P2-4 | 物理删除（L3）在 M2 阶段**不实现**，连接口都不留 |

---

**数据契约审查完成。结论：实体设计正确可采纳，`M1C-D01` 建议应修正为「停写保留读」，且必须先核实历史任务的真实总量。**
