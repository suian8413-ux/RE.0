# D17 · tasks.jsonl 迁移计划

**文档编号**：D17
**所属工作包**：WP-E（任务系统与数据契约修订）
**对应计划书条款**：§8.4（`tasks.jsonl` 迁移）
**证据等级**：除 §9 标注者，全部 `CODE_CONFIRMED`
**核验时间**：基线 `HEAD 83c2897`

---

## §0 结论摘要

计划书 §8.4 要求八项内容。本文的核心结论是：

1. **`tasks.jsonl` 只有 2 个写入点、2 个读取点，总共 4 处代码接触**。这是全仓耦合度最低的子系统之一，停写的技术成本极低（删 4 行）。

2. **但「停写」与「可回退」是两件事**。代码可以回滚（恢复 4 行），**数据缺口不能回滚**——停写期间产生的任务永久缺失，且**没有任何机制能检测到「这段历史有洞」**。这是本文最重要的结论，也是「回退机制真实性分析」的答案：**回退是单向可逆的，数据是不可逆的**。

3. **停写不会破坏任何现有测试**。`tests/test_task_store.py` 的 10 条断言全部直接调 `record_task()` 函数、不经过 `router.route()`，因此删除 `router.py` 的两个调用点后测试仍全绿。**但这恰恰是最危险的地方**：测试全绿会被误读为「功能正常」，而真实情况是「生产路径已断、测试只测了函数本身」。

4. **字段映射存在 6 处「无处可放」**：JSONL 的 14 个字段中，`task_type`（对应 SQLite `kind`）、`recorded_at`（对应 `updated_at`）可映射，`sample_ids`、`steps`、`error_message`、`output_paths` 在 SQLite 里**没有对应列**（需从 `plan_json` 解析）。**因此「把 JSONL 迁移进 SQLite」不是一次 INSERT，而是一次 JSON 重建**。

5. **`conversation_id`、`file_id`、`plan_version` 在 JSONL 侧完全缺失**，无法从 JSONL 反推。**这意味着 JSONL 的历史无法无损迁移到 SQLite**——迁移后这些字段只能是空值。

6. **停写后 `/api/tasks` 的遮蔽问题会恶化**：主路径（SQLite）覆盖 V4 重任务 + V5 全部，回退路径（JSONL）只剩停写前的历史。两者**永远不可能合并成完整视图**。

---

## §1 读写路径完整清单

### 1.1 写入点（2 处）

| 编号 | 位置 | 上下文 | 触发条件 |
|---|---|---|---|
| W-1 | `router.py:423-424` | `defer_plan=True` + `needs_task=False`（分支 A） | 只读计划同步执行完毕 |
| W-2 | `router.py:443-444` | `defer_plan=False`（非延期分支） | 任何计划执行完毕 |

**W-1 完整代码**（`router.py:418-431`）：

```python
if not needs_task:
    # 只读计划（病例检查/网格检查）同步执行，保持原有查询体验
    if self.tool_registry is not None:
        plan = execute_plan(plan, self.tool_registry, self.confirm_callback,
                            root_dir=self.root_dir)
        save_plan(plan, self.root_dir)
        from src.agent.taskstore import record_task
        record_task(plan.to_dict(), self.root_dir)
        mapped = ("completed" if plan.status == "completed" else "failed")
        return RouteResult(status=mapped, query=query, steps=steps,
                           fallback={"plan": plan.to_dict()})
```

**W-2 完整代码**（`router.py:438-444`）：

```python
if self.tool_registry is not None:
    plan = execute_plan(plan, self.tool_registry, self.confirm_callback,
                        root_dir=self.root_dir)
    saved = save_plan(plan, self.root_dir)
    # V3.0 阶段五：执行类计划写入任务记录（tasks.jsonl）
    from src.agent.taskstore import record_task
    record_task(plan.to_dict(), self.root_dir)
```

**两处的差异**：

| 维度 | W-1 | W-2 |
|---|---|---|
| 可达条件 | `defer_plan=True` 且计划无重任务 | `defer_plan=False` |
| `defer_plan=False` 的调用方 | — | `/agent/chat`（`app.py:491` 传 `task_service`？需核验）、`tests/`、MCP、CLI |
| 是否 `save_plan` | ✅ | ✅ |
| 状态映射 | `completed`→`completed`，其余→`failed`（**只有两分支**） | 四分支（completed/needs_confirmation/cancelled/failed） |

**W-2 是否在生产可达？** `/agent/v3/chat` 恒传 `task_service` → `defer_plan=True` → **W-2 不可达**。`/agent/chat` 是否传 `task_service`？

**核验结论**：`app.py:491` 的 `pipeline.answer(...)` 在 `/agent/v3/chat` 内（`:426` 开始）。`/agent/chat`（`:254`）**不调 `pipeline.answer`**（它自己处理上传，走 VLM/规则路径）。

因此：

| 入口 | 是否走 `router.route` | `defer_plan` | 是否触发 W-2 |
|---|---|---|---|
| `/agent/chat` | ❌ 不走 | — | ❌ |
| `/agent/v3/chat` | ✅ | True | ❌（只有 W-1） |
| `tests/` | ✅（直接构造 AgentRouter） | 默认 False | ✅ |
| MCP `run_quality_control` 等 | 不经过 router | — | ❌ |

**结论：W-2 在生产环境不可达，只有 W-1 是活的。**

**这是 D16 §5.2 的进一步强化**：JSONL 的**全部**生产写入都来自 W-1，而 W-1 的条件是 `needs_task=False`（无 `run_segmentation`/`render_sample`）+ `plan_worth_recording=True`（含 4 个 SAFE_ACTION 之一）。

**两个条件同时成立的唯一组合**：含 `prepare_report` 和/或 `export_report`，且不含 `run_segmentation`/`render_sample`。

→ **只有计划模板 2（`report_and_export`）和模板 3 的变体能写 JSONL**（模板 3 含 `render_sample`，`needs_task=True`，写 SQLite）。

**所以 `tasks.jsonl` 在生产环境的实际内容是「报告导出类计划」的历史**，不是「全部任务历史」。

**这彻底改变了停写的影响评估**：停写不是「丢掉全部历史」，是「停止记录报告导出类计划」。

### 1.2 读取点（2 处）

| 编号 | 位置 | 上下文 | 用途 |
|---|---|---|---|
| R-1 | `project_tools.py:352-356` | `query_task_history` 工具（`TaskQueryArgs`） | Agent 回答「历史任务」类问题 |
| R-2 | `app.py:684-691` | `/api/tasks` 回退路径 | 前端任务列表 |

**R-1 完整代码**：

```python
def _query_task_history(self, args: "TaskQueryArgs") -> dict:
    """V3.0 阶段五：查询真实任务记录（不编造历史）。"""
    from src.agent.taskstore import query_tasks
    return query_tasks(self.root_dir, status=args.status,
                       sample_id=args.sample_id or None, limit=args.limit)
```

`TaskQueryArgs`（`project_tools.py:48-51`）：
```python
class TaskQueryArgs(BaseModel):
    status: str = ""
    sample_id: str = ""
    limit: int = 10
```

**R-2 完整代码**：

```python
if mapped:
    return jsonify({"code": 0, "available": True, "total": len(mapped),
                    "tasks": mapped[:limit],
                    "note": "来自 output/agent/agent_context.db 真实任务记录"})
return jsonify({"code": 0,
                **query_tasks(_PROJECT_ROOT, status=status,
                              sample_id=sample_id, limit=limit)})
```

### 1.3 函数级清单（`taskstore.py` 内部）

| 函数 | 行号 | 角色 | 停写后是否保留 |
|---|---|---|---|
| `tasks_path()` | `:27` | 路径构造 | ✅ 保留（读取需要） |
| `plan_worth_recording()` | `:30-32` | 写入判据 | ⚠️ 仅测试使用 |
| `record_task()` | `:35-68` | **写入** | ⚠️ 保留但标废弃 |
| `query_tasks()` | `:71-91` | **读取** | ✅ 保留 |

**`_SAFE_ACTIONS`（`:21-22`）与 `_STATUS_MAP`（`:22-23`）**：`_SAFE_ACTIONS` 停写后无消费者（除 `plan_worth_recording`，而它除测试外无调用），`_STATUS_MAP` 仍被 `query_tasks` 的**读侧**需要（理解旧记录的状态词）。

---

## §2 字段级映射表

### 2.1 JSONL 记录结构（全文 14 字段）

```json
{
  "task_id": "plan_20260214_103000_a1b2c3",
  "task_type": "report_and_export",
  "goal": "生成报告并打包",
  "sample_ids": ["scan_v431_20260214_102900"],
  "status": "succeeded",
  "created_at": "2026-02-14 10:30:00",
  "recorded_at": "2026-02-14 10:30:12",
  "steps": [{"step_id": "s1", "action": "prepare_report", "status": "succeeded", "error": ""}],
  "error_message": "",
  "output_paths": ["scan_v431_20260214_102900"]
}
```

### 2.2 映射表

| JSONL 字段 | SQLite 目标 | 可映射？ | 说明 |
|---|---|---|---|
| `task_id`（实为 `plan_id`） | `plan_json->>'$.plan_id'` | ⚠️ **需 JSON 解析** | 不是主键，无索引 |
| `task_type` | `kind` | ✅ 直接 | 命名不同，语义相同 |
| `goal` | `goal` | ✅ 直接 | — |
| `sample_ids` | （无列） | ❌ **需从 `plan_json` 重建** | `plan_json.steps[].args.sample_id` 去重 |
| `status` | `status` | ⚠️ **需逆向映射** | `succeeded`→`COMPLETED`（见 §2.3） |
| `created_at` | `created_at` | ✅ 直接 | 格式相同（`%Y-%m-%d %H:%M:%S`） |
| `recorded_at` | `updated_at` | ⚠️ 语义不同 | `recorded_at` 是**写 JSONL 的时刻**，`updated_at` 是**最后更新时刻** |
| `steps` | `plan_json->>'$.steps'` | ⚠️ **结构不同** | JSONL 的 step 只有 4 字段，plan_json 的 step 有 8+ 字段 |
| `error_message` | `error` | ✅ 直接 | 但 JSONL 是「第一个非空 error」，SQLite 是任务级 error |
| `output_paths` | （无列） | ❌ **需从 `plan_json` 重建** | 且内容实为 `sample_id` 列表 |
| （无） | `task_id` | ❌ **无法回填** | JSONL 没有 SQLite 的 `task_id` |
| （无） | `conversation_id` | ❌ **永久缺失** | JSONL 未存 |
| （无） | `file_id` | ❌ **永久缺失** | JSONL 未存 |
| （无） | `plan_version` | ❌ **永久缺失** | JSONL 未存 |
| （无） | `worker_id` | ❌ 不用回填 | 对历史无意义 |
| （无） | `plan_json` | ⚠️ **只能重建简化版** | 无法还原完整参数 |

### 2.3 `status` 的逆向映射

JSONL 侧状态词经 `_STATUS_MAP`（plan→jsonl）正向转换，逆向映射**不唯一**：

| JSONL status | 可能的 plan.status |
|---|---|
| `succeeded` | `completed`（唯一） |
| `failed` | `failed`（唯一） |
| `needs_review` | `needs_confirmation`（唯一） |
| `pending` | `pending`（唯一，但 SQLite 无此状态） |
| `running` | `running`（唯一） |
| `cancelled` | `cancelled`（唯一） |
| `interrupted` | `interrupted`（唯一） |
| `needs_input` | `needs_input`（唯一，但 SQLite 无此状态） |

**逆向是唯一的**（因为正向是单射）。但转换后还需经 `_PLAN_TO_TASK` 或 `_PLAN_STATUS_TO_TASK` 才能得到 SQLite 的 task.status：

| JSONL status | → plan.status | → task.status（表 A） |
|---|---|---|
| `succeeded` | `completed` | `COMPLETED` |
| `failed` | `failed` | `FAILED` |
| `needs_review` | `needs_confirmation` | `WAITING_FOR_CONFIRMATION` |
| `pending` | `pending` | `READY`（死状态） |
| `running` | `running` | `RUNNING` |
| `cancelled` | `cancelled` | `CANCELLED` |
| `interrupted` | `interrupted` | `INTERRUPTED` |
| `needs_input` | `needs_input` | `WAITING_FOR_INPUT`（实际不可达） |

**注意 `pending` 一行**：迁移后会产生 `READY` 状态，而 `READY` 是死状态（D14 §1.3）。**迁移脚本必须把它映射成 `CREATED`**，否则会引入一个全仓唯一的状态值。

### 2.4 映射的净结论

**14 个 JSONL 字段中**：
- 可直接映射：4 个（`task_type`→`kind`、`goal`、`created_at`、`error_message`→`error`）
- 需转换：3 个（`task_id`、`status`、`recorded_at`）
- 需重建：3 个（`sample_ids`、`steps`、`output_paths`）
- 永远缺失：4 个 SQLite 字段（`task_id`、`conversation_id`、`file_id`、`plan_version`）

**「需重建」的三项都可从 `plan_json` 推导**——但 `plan_json` 本身就是待迁移对象，形成了循环依赖。**实际可行的方式是用 `plans/<plan_id>.json`**（W-1/W-2 都调了 `save_plan`，所以每个写进 JSONL 的计划都有对应文件）。

**这是一个关键发现**：**`plans/*.json` 是 JSONL 迁移的唯一可用数据源**，不是 SQLite。基线有 198 个 plan 文件，足以覆盖 JSONL 的历史。

---

## §3 现有读路径有效性

### 3.1 R-1（`query_task_history` 工具）

**有效性验证**：

| 检查项 | 结论 |
|---|---|
| 是否被注册 | ✅ `project_tools.py:174-178`，`PermissionLevel.READ`，`tags=["project","read"]` |
| 是否被 Agent 调用 | ⚠️ 需核验 `capability_resolver` 的 `_ACTION_ALIASES` 是否含它（已知 8 个别名不含 `query_task_history`） |
| 停写后是否仍有效 | ✅ 能读历史，但**读不到新任务** |
| 返回值是否诚实 | ⚠️ `note` 固定为「来自 output/agent/tasks.jsonl 真实任务记录」，**停写后会误导** |

**`_ACTION_ALIASES`**（`capability_resolver.py:15-24`）：
```python
{"inspect": "get_sample_info", "jaw": "detect_jaw", "segment": "run_segmentation",
 "qc": "run_quality_control", "export": "export_report", "search": "search_docs",
 "render": "render_sample", "report": "prepare_report"}
```

**无 `query_task_history`** → V5 的 `capability_resolver` **无法解析到它** → V5 **永不调用**这个工具。

**V4 呢？** `AgentRouter` 有 `_detect_sample_query` 之类的旁路（`router.py:457`），可能有专门分支。需核验（§9 U-1）。

### 3.2 R-2（`/api/tasks` 回退）

**有效性验证**：

| 检查项 | 结论 |
|---|---|
| 可达条件 | SQLite 查询结果 `mapped` 为空 |
| 停写后可达性 | **更低**（因为 SQLite 会持续有数据） |
| 根目录一致性 | ⚠️ 用 `_PROJECT_ROOT`，非 `service.root` |

**关键**：R-2 是**回退路径**，而回退条件（`not mapped`）在系统正常运行时**几乎不成立**。所以 R-2 **在生产环境基本不可达**。

**这意味着**：JSONL 的历史**几乎不会被任何用户看到**。

**结论**：`tasks.jsonl` 是**写多读少的死数据**。停写的**实际影响接近于零**。

**这个结论必须谨慎表述**：不是「不重要」，而是「当前架构下它的读取路径几乎没有生效过」。这解释了为什么它长期没被清理——**没人发现它有问题**。

---

## §4 停写影响分析

### 4.1 逐个影响面

| 影响面 | 停写前 | 停写后 | 严重度 |
|---|---|---|---|
| W-1 写入 | 每次报告导出类计划写一行 | 不写 | 数据缺失 |
| R-1 工具查询 | 能查到报告导出历史 | 只查得到旧记录 | P2 |
| R-2 回退路径 | 基本不可达 | 仍不可达 | 无变化 |
| 测试 | 10 条断言全绿 | **仍全绿**（直接调函数） | 无变化 |
| `plans/*.json` | 每计划一个文件 | **不变**（`save_plan` 独立） | 无变化 |
| SQLite | 不受影响 | 不受影响 | 无变化 |
| 磁盘占用 | 每行 300-800 字节 | 停止增长 | ✅ 改善 |

### 4.2 测试影响的具体分析

`tests/test_task_store.py` 的 10 条断言：

| 断言 | 依赖 | 停写后 |
|---|---|---|
| 纯只读计划不入库 | `record_task` 返回 None | ✅ 通过（函数仍在） |
| 执行类计划入库 | `record_task` 返回 record | ✅ 通过 |
| `tasks.jsonl` 共 3 条 | `query_tasks` | ✅ 通过 |
| 按状态过滤 failed → 1 条 | `query_tasks` | ✅ 通过 |
| `needs_confirmation` → `needs_review` | `_STATUS_MAP` | ✅ 通过 |
| 按病例过滤 | `query_tasks` | ✅ 通过 |
| 不存在的病例 → 0 条 | `query_tasks` | ✅ 通过 |
| `note` 声明来源 | `query_tasks` | ⚠️ **若改了 note 会失败** |
| 无记录时 total=0 | `query_tasks` | ✅ 通过 |

**只有第 8 条会因 `note` 改动而失败**。这告诉我们：

> **测试覆盖的是「函数契约」，不是「生产行为」。**
>
> 一个函数在测试里被调用 100 次，在生产里被调用 0 次，测试全绿。**这是「测试通过」与「功能正常」之间最大的鸿沟。**

**这条观察值得写进 D20 的测试原则**。

### 4.3 停写是否会破坏「不编造历史」的承诺

`taskstore.py` 的设计意图（`:12-14` 注释）：

> 查询：`query_tasks(status/sample_id/limit)`，回答历史问题必须来自真实记录。

停写后，`query_task_history` 查到的是**真实但不完整**的记录。**是否违反「不编造」？**

**不违反**（没有编造），但**违反「完整性」**。用户问「上周我导出过几次报告」，答案是「3 次」，但实际可能是 5 次（后 2 次在停写之后）。

**这是「沉默的错误答案」**——比「查不到」更危险。

**因此停写必须配套**：`query_tasks` 的 `note` 必须明确说明时间边界。**这是硬要求，不是可选项。**

---

## §5 保留读取的兼容方案

### 5.1 三个保留层级

| 层级 | 内容 | 保留期限 | 理由 |
|---|---|---|---|
| L1 函数保留 | `tasks_path`、`query_tasks`、`_STATUS_MAP` | **永久** | 删了历史就不可读 |
| L2 写入函数保留 | `record_task`、`plan_worth_recording`、`_SAFE_ACTIONS` | 1 个版本（标 `@deprecated`） | 可能有外部调用/测试依赖 |
| L3 文件保留 | `output/agent/tasks.jsonl` | **永久** | 唯一历史副本 |

**L2 的「1 个版本」如何定义**？建议：**保留到 M2 结束**，M3 开始时评估是否删除。删除前必须确认：
```bash
grep -rn "record_task" --include=*.py . | grep -v "def record_task"
# 预期 0（除 tests/ 与 taskstore.py 自身）
```

### 5.2 `note` 的修改方案

**当前**（`taskstore.py:90-91`）：

```python
return {"available": True, "total": len(rows), "tasks": rows,
        "note": "来自 output/agent/tasks.jsonl 真实任务记录"}
```

**改为**：

```python
return {"available": True, "total": len(rows), "tasks": rows,
        "note": "来自 output/agent/tasks.jsonl 历史任务记录"
                "（该存储自 M2 起停止写入，仅含报告导出类计划的历史；"
                "新任务请查询 agent_context.db）"}
```

**注意措辞的三个要点**：

1. 「历史」而非「真实」——避免暗示完整性
2. 「仅含报告导出类计划」——说明数据范围（§1.1 的结论）
3. 「新任务请查询 agent_context.db」——给出正确路径

**空结果的 `note` 也要改**（`taskstore.py:76-78`）：

```python
if not path.is_file():
    return {"available": True, "total": 0, "tasks": [],
            "note": "尚无任务记录（只有执行类任务会入库）"}
```

→ 改为：「尚无历史任务记录（该存储自 M2 起停止写入）」

### 5.3 兼容性风险

| 风险 | 说明 | 缓解 |
|---|---|---|
| 前端解析 `note` 做判断 | 需核验（§9 U-2） | 保留「来自」开头 |
| 测试断言 `"tasks.jsonl" in note` | `test_task_store.py:69` | 新 note 仍含 `tasks.jsonl` ✅ |
| MCP 客户端依赖字段结构 | 字段未变，只改 note 值 | ✅ 安全 |

---

## §6 历史数据迁移建议

### 6.1 三个方案

| 方案 | 做法 | 工作量 | 风险 | 推荐 |
|---|---|---|---|---|
| **A. 不迁移** | JSONL 保留为只读历史，SQLite 只管新数据 | 0 | 低 | ✅ **推荐** |
| B. 一次性迁移 | 写脚本把 JSONL 全部转成 SQLite 行 | 200+ 行 + 连库 | 高（不可逆） | ❌ |
| C. 惰性迁移 | 读取时若 SQLite 无则该条从 JSONL 转 | 60 行 | 中 | ❌ |

### 6.2 推荐 A 的理由（四条，按强度排序）

**理由 1：数据无法无损迁移（技术硬约束）**

如 §2.2 所述，`conversation_id`、`file_id`、`plan_version` 三项 JSONL **完全没存**。迁移后只能是空值或默认值。**一个「迁移了但字段是空的」的记录，比「留在原地的完整记录」更糟。**

**理由 2：迁移需要连库，违反 M1.2 §13.2**

计划书明令禁止「连接 SQLite 数据库（包括只读连接）」和「迁移数据库」。**M1.2 阶段连方案都不能执行**，只能登记。

**理由 3：价值低**

`tasks.jsonl` 的实际内容是「报告导出类计划」（§1.1 结论），这类任务在业务上价值低于分割任务。且读取路径几乎不可达（§3.2）。**为一条死数据做迁移，投入产出比不合理。**

**理由 4：不可逆**

迁移会**修改 SQLite**。一旦写入 198 条来源可疑的记录，回滚需要删除——而「删除哪些」本身就是个判断问题。**不做，就不需要回滚。**

### 6.3 如果将来必须迁移（M3 备选）

**前置条件**（缺一不可）：

1. 用户明确授权连库
2. 有 SQLite 完整备份（`.db` 文件 + `-wal`/`-shm`）
3. 迁移脚本**只做 INSERT，不做 UPDATE**
4. 有 `--dry-run` 模式，输出将写入的行数与内容摘要
5. 迁移后的任务 `worker_id` 置为特殊值 `"migrated_from_jsonl"`，**可一键识别与回滚**

**数据源选择**：如 §2.4 所述，**用 `plans/*.json` 而非 JSONL** 作为主数据源，JSONL 只用于校核 `recorded_at`。

**迁移脚本骨架**（仅示意，不执行）：

```python
# 只读 plans/*.json → 生成 INSERT 语句 → --dry-run 打印
for plan_file in sorted((root / "output/agent/plans").glob("plan_*.json")):
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    if not plan_worth_recording(plan):
        continue
    task_id = f"task_migrated_{plan['plan_id']}"     # 可识别前缀
    yield dict(task_id=task_id, conversation_id="",  # 已知缺失
               file_id=plan.get("file_id", ""),
               goal=plan.get("goal", ""), kind=plan.get("kind", ""),
               status=_PLAN_TO_TASK[plan["status"]],
               plan_version=plan.get("plan_version", 1),
               plan_json=json.dumps(plan, ensure_ascii=False),
               worker_id="migrated_from_jsonl")
```

**回滚方式**：`DELETE FROM tasks WHERE worker_id='migrated_from_jsonl'` —— **一条 SQL，精确可逆**。

**这是迁移方案能成立的唯一前提**：`worker_id` 标记。**没有这个标记，迁移就是不可逆的。**

---

## §7 回退机制真实性分析

计划书 §8.4 特别要求「**回退机制真实性分析**」。这一节回答：**如果停写后想回退（恢复写入），回得去吗？**

### 7.1 逐层分析

| 层面 | 能否回退 | 方式 | 真实性 |
|---|---|---|---|
| **代码** | ✅ **完全可回退** | `git revert` 恢复 `router.py` 的 4 行 | **真实**（改动极小，无依赖变化） |
| **测试** | ✅ 不受影响 | 无需改动 | **真实** |
| **数据：停写期间的缺口** | ❌ **不可回退** | 无 | **虚假**（无任何机制可补） |
| **数据：`note` 的修改** | ✅ 可回退 | 改回原字符串 | **真实** |
| **数据：文件本身** | ✅ 未修改 | 哈希不变 | **真实** |

### 7.2 核心结论：单向可逆

```
代码：A ←→ B        （双向可逆）
数据：A ──→ A' ──→ A''  （单向，缺口不可补）
```

**停写是一个「代码可逆、数据不可逆」的操作。** 这与「删除文件」不同（删除是数据丢失），也与「加日志」不同（加日志是可逆且无副作用的）。**停写恰好落在中间**：它不破坏已有数据，但**永久停止产生新数据**。

### 7.3 缺口是否可检测

**这是「回退真实性」的关键**。如果缺口可检测，用户可以知道「这段历史不完整」；如果不可检测，用户会把不完整的当成完整的。

**三种检测方式**：

| 方式 | 是否可行 | 分析 |
|---|---|---|
| 看文件修改时间 | ❌ **不可靠** | `mtime` 会被任何 `touch` 改变；且不记录「最后一条业务记录」与「停写时刻」的差异 |
| 看最后一条记录的 `recorded_at` | ⚠️ **部分可行** | 能看到「最后写入是 X 时刻」，但**无法区分**「X 之后没任务」与「X 之后停写了」 |
| 看代码/文档 | ✅ **可行** | 在 `taskstore.py` 头注释写停写日期 |

**结论：缺口在数据层不可检测，只能靠文档告知。**

**这是必须承认的**：任何依赖 `tasks.jsonl` 的自动化分析（例如「统计历史任务总数」）在停写后都会**静默给出错误的、偏小的数字**，且**无法自我发现**。

### 7.4 唯一的硬证据：哈希快照

停写是否真的生效，**唯一可检验的证据是文件哈希不变**：

```bash
# 停写前
sha256sum output/agent/tasks.jsonl > /tmp/tasks_jsonl_before.sha
wc -l output/agent/tasks.jsonl > /tmp/tasks_jsonl_before.count

# ... 执行若干任务（含报告导出类）...

# 停写后
sha256sum -c /tmp/tasks_jsonl_before.sha    # 必须 OK
diff <(wc -l < output/agent/tasks.jsonl) <(cut -d' ' -f1 /tmp/tasks_jsonl_before.count)  # 必须无差异
```

**这个验证必须写进 D19 的验收命令**，否则「停写」只是代码层面的声明，无法证伪。

### 7.5 回退决策点

**若用户日后要求回退**，必须回答三个问题：

1. **停写期间有多少任务未被记录？**
   → 只能从 SQLite 反推：`SELECT COUNT(*) FROM tasks WHERE kind IN ('report_and_export') AND created_at > '<停写日期>'`
   → **需要连库**，M1.2 阶段不可执行

2. **回退后新旧数据是否会混在一起？**
   → **会**。JSONL 是纯追加，回退后新记录会**紧接在停写前的最后一条之后**，中间无任何分界标记。
   → 除非在回退时**手动写入一条哨兵记录**（例如 `{"task_id":"plan_SENTINEL_RESUME","goal":"<恢复写入标记>"}`）

3. **回退后 `query_tasks` 的结果是否可信？**
   → **不可信**。它会返回「停写前后都有，中间有洞」的混合数据，且**无法区分**。

**这三条是「回退真实性」的完整答案：代码可回退，数据不可回退，缺口不可检测，回退后历史不可信。**

### 7.6 因此的建议

**停写应视为单向决策，而非可试错的开关。**

若用户希望保留「随时可回退」的能力，**替代方案是「写入 SQLite 时同时写一行到 JSONL」**（D16 方案 B），代价是双写不一致风险。**二者必选其一，不能既停写又保留可回退的数据完整性。**

**记入 D18 由用户裁定。**

---

## §8 验收与回滚

### 8.1 验收命令（6 条，全部可执行且可失败）

```bash
# V-1 停写生效：record_task 在生产代码零调用
grep -rn "record_task" src/ scripts/ --include=*.py \
  | grep -v "def record_task" | grep -v "^src/agent/taskstore.py"
# 预期：0 行

# V-2 读取仍可用：query_tasks 至少 2 处调用
grep -rn "query_tasks" src/ --include=*.py | grep -v "def query_tasks" | wc -l
# 预期：>= 2

# V-3 文件未被修改
sha256sum -c /tmp/tasks_jsonl_before.sha
# 预期：OK

# V-4 note 已更新
grep -n "停止写入\|停止写入\|历史任务记录" src/agent/taskstore.py
# 预期：>= 1 行

# V-5 测试仍全绿（证明「函数保留」）
python tests/test_task_store.py
# 预期：全部 [ok]

# V-6 真实行为验证：跑一个报告导出类计划，文件不增长
wc -l output/agent/tasks.jsonl   # 执行前
# ... 触发 plan 模板 2 ...
wc -l output/agent/tasks.jsonl   # 执行后，必须相等
```

**V-6 是唯一验证「真实行为」的用例**，V-1~V-5 都只是代码层检查。

**V-5 的价值是反向的**：它证明「测试全绿」不等于「功能正常」。

### 8.2 回滚步骤

| 步骤 | 命令 | 影响 |
|---|---|---|
| 1. 恢复代码 | `git checkout <改造前 commit> -- src/agent/router/router.py` | 恢复 2 个写入点 |
| 2. 恢复 note | `git checkout <改造前 commit> -- src/agent/taskstore.py` | 恢复原字符串 |
| 3. 验证 | 跑 V-6，文件应**增长** | 确认回退生效 |
| 4. 数据 | **无操作**（文件未被修改） | — |

**回滚的成功判据**：V-6 从「不增长」变回「增长 1 行」。

**回滚无法弥补的**：停写期间未记录的 `report_and_export` 计划（§7.3）。

---

## §9 未验证项

| 编号 | 内容 | 等级 | 影响 |
|---|---|---|---|
| U-1 | `AgentRouter` 是否有专门路由到 `query_task_history` 的分支 | `NOT_VERIFIED` | 未读 `router.py:450-500` 的 `_detect_sample_query` 与能力路由 | 若 V4 也不调，则 R-1 在生产**完全不可达**，停写影响为零（结论更强） |
| U-2 | 前端是否解析 `/api/tasks` 的 `note` 字段 | `NOT_VERIFIED` | 未读 `teeth_viewer_web.html` 的任务列表渲染 | 若解析，改 note 可能破坏显示 |
| U-3 | `tasks.jsonl` 实际行数 | `NOT_VERIFIED` | M1.2 §13.2 未禁止读取，但本轮未读 | 影响「历史规模」的量化，不影响任何结论 |
| U-4 | ~~`/agent/chat`（`:254`）是否最终也走 `router.route`~~ | ~~`STATICALLY_INFERRED`~~ → **本轮已核验，结论成立** | `app.py:291-294`：`agent = _get_chat_agent(session_id, agent_mode)` → `agent.respond(...)` → **`ChatAgent`**，完全不经 `AgentRouter` | **W-2 生产不可达确认**。追加发现：`/agent/chat` 的工具执行**不写任何 store**（既不写 SQLite 也不写 JSONL），是「无任务记录的第三条执行路径」 |

**U-4 优先级最高**：它是 §1.1「W-2 不可达」结论的前提。若 U-4 反向成立，JSONL 的内容范围会比本文判断的更广，停写影响更大。

---

## §10 待裁定项

| 编号 | 事项 | 建议 | 依据 |
|---|---|---|---|
| D17-01 | 停写还是双写（承接 D16-01） | **停写** | §7.6：不能既停写又保留数据完整性 |
| D17-02 | `record_task` 函数是否保留 | **保留 1 个版本**，标 `@deprecated` | §5.1 L2 |
| D17-03 | `note` 是否必须改 | **必须改**（诚实性硬要求） | §4.3 |
| D17-04 | 历史数据是否迁移 | **不迁移** | §6.2 四条理由 |
| D17-05 | 若将来迁移，是否用 `worker_id` 标记 | **必须用** | §6.3：唯一可精确回滚的方式 |
| D17-06 | 是否在停写时写入哨兵记录备将来回退 | **不写**（增加复杂度且无消费者） | §7.5 第 2 点 |
| D17-07 | 停写日期是否写入 `taskstore.py` 头注释 | **必须写** | §7.3：缺口唯一可检测方式 |

---

**文档结束。本文件全部代码引用均基于基线 `HEAD 83c2897`，未修改任何生产源码，未连接任何数据库，未读取 `tasks.jsonl` 内容，未创建哨兵记录。**
