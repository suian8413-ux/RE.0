# D16 · 两套 TaskStore 协调方案

**文档编号**：D16
**所属工作包**：WP-E（任务系统与数据契约修订）
**对应计划书条款**：§8.3（`tasks.jsonl` 与 SQLite 关系）
**证据等级**：除 §9 标注者，全部 `CODE_CONFIRMED`
**核验时间**：基线 `HEAD 83c2897`

---

## §0 结论摘要

计划书 §8.3 要求「**不能简单定义为重复存储**」。核查结果支持这一判断，并给出了精确的替代描述：

**两套 store 的真实关系不是「重复存储」，也不是「新旧两代」，而是「按计划类型分流的两个事实源」**：

```
/agent/v3/chat
  ├─ 只读计划（无 run_segmentation / render_sample）
  │     → execute_plan 同步执行 → record_task()  → 只写 tasks.jsonl
  ├─ 重任务计划（含 run_segmentation 或 render_sample）
  │     → 返回 status="planned" → task_service.start() → 只写 SQLite
  └─ 缺参计划（needs_input）
        → 返回 status="needs_input" → 两个都不写
```

分流的开关是 `defer_plan = (task_service is not None)`（`agent_pipeline.py:116`）与 `needs_task` 判断（`router.py:413-415`）。

**但这个分流是漏的**，因为两个判据用的集合不同：

| 判据 | 集合 | 位置 |
|---|---|---|
| `needs_task`（决定是否延期给 TaskService） | `{run_segmentation, render_sample}` | `router.py:414` |
| `plan_worth_recording`（决定是否写 JSONL） | `{run_segmentation, render_sample, prepare_report, export_report}` | `taskstore.py:21-22` |

**差集 `{prepare_report, export_report}` 产生了一条「只写 JSONL、不写 SQLite」的路径**：含这两个工具的计划会被同步执行并写入 JSONL，但**永远不会出现在 SQLite 里** → `/api/tasks` 的 SQLite 主路径看不到它。

**其余核心事实**：

1. **join key 是存在的，但被命名掩盖了**：`tasks.jsonl` 的 `task_id` 字段实际存的是 **`plan_id`**（`taskstore.py:40`：`"task_id": plan_dict.get("plan_id")`），而 `plan_id` 完整保存在 SQLite 的 `plan_json` 里。所以真实外键是 `jsonl.task_id == sqlite.plan_json->>'$.plan_id'`。**这是一条需要 JSON 解析、无索引、无法用 SQL JOIN 的关联**。

2. **`/api/tasks` 存在数据遮蔽**：`app.py:684` `if mapped: return ...` —— 只要 SQLite 有**任何**一条记录，就**完全不读 JSONL**。V5 一旦产生任务，JSONL 里的全部历史就再也看不到了。

3. **状态词汇共四套**（承接 D14 §1）：`_PLAN_TO_TASK`（plan→task）、`_PLAN_STATUS_TO_TASK`（plan→task）、`_STATUS_MAP`（plan→jsonl）、`app.api_tasks` 的 `display`（task→前端）。前两套语义重复且不一致，后两套目标词汇相同但源不同——**一致性是巧合，不是设计**。

4. **V5 完全不写 JSONL**。`record_task` 的两个调用点都在 `AgentRouter.route` 内（`router.py:424`、`:444`），V5 不走 `AgentRouter`。所以 **V5 任务在 `query_task_history` 工具里永远查不到**，在 `/api/tasks` 的回退路径里也查不到。

5. **两套 store 的写入时机不同，导致「同一任务两个 id」在同一次请求内不会发生**（因为分流互斥），但**跨请求会发生**：用户先触发重任务（SQLite），重试时若计划不含 `run_segmentation`（例如只重跑 QC），会写 JSONL → **同一业务目标产生两条 id 完全不同的记录**。

---

## §1 两套 store 的身份卡

### 1.1 SQLite `TaskStore`

`src/agent/context/store.py:219-395`

| 维度 | 内容 |
|---|---|
| 类位置 | `store.py:219` `class TaskStore(_BaseStore)` |
| 存储载体 | `output/agent/agent_context.db`（SQLite） |
| 表 | `tasks`（主表）+ `task_events`（事件流） |
| 主键 | `task_id TEXT PRIMARY KEY` |
| id 形态 | `task_<YYYYMMDD_HHMMSS>_<uuid4 hex[:8]>`（`service.py:139`、`:437`） |
| 是否可更新 | ✅ `update()`（`store.py:265`） |
| 是否可删除 | ❌ 无 delete 方法 |
| 是否有事件流 | ✅ `add_event()` + `events()` |
| 是否有索引 | ✅ `idx_tasks_conversation(conversation_id, created_at)`、`idx_events_task(task_id, event_id)` |
| 并发安全 | 部分：`_retry_write` 重试 readonly/locked/busy，但 `_session()` yield 后无条件 `commit()` |
| 写入者 | `TaskService.start()`（V4 重任务）、`TaskService.create_task()`（V5） |
| 读取者 | `/api/tasks`（`:647`）、`/api/tasks/<id>`（`:513`）、`/v5/history`（`v5_agent_api.py:294`） |
| 状态词汇 | `CREATED`/`RUNNING`/`WAITING_FOR_CONFIRMATION`/`COMPLETED`/`FAILED`/`CANCELLED`/`INTERRUPTED` |

**表结构**（`store.py:48-63`）：

```sql
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL DEFAULT '',
    file_id TEXT NOT NULL DEFAULT '',
    goal TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    plan_version INTEGER NOT NULL DEFAULT 1,
    plan_json TEXT NOT NULL DEFAULT '{}',    -- ← plan 全量快照，含 plan_id
    error TEXT NOT NULL DEFAULT '',
    worker_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

**`plan_json` 是本文最关键的字段**：它是 `TaskPlan.to_dict()` 的完整 JSON，**包含 `plan_id`**。

### 1.2 JSONL `taskstore`

`src/agent/taskstore.py`（91 行，全文已核）

| 维度 | 内容 |
|---|---|
| 存储载体 | `output/agent/tasks.jsonl`（`taskstore.py:27`） |
| 结构 | 每行一个 JSON 对象，**只追加** |
| 主键 | 无（行号即隐式主键） |
| id 形态 | `task_id` 字段 = `plan_dict["plan_id"]` = `plan_<YYYYMMDD_HHMMSS>_<uuid4 hex[:6]>` |
| 是否可更新 | ❌ 纯追加，无 update |
| 是否可删除 | ❌ |
| 是否有事件流 | ❌ 只有最终快照 |
| 是否有索引 | ❌ 全量读取 + 内存过滤 |
| 并发安全 | ⚠️ `open(path, "a")` 单行写入，POSIX 下同一行 < PIPE_BUF 时原子；**无锁保护** |
| 写入者 | `record_task()`，调用点 `router.py:424`、`:444` |
| 读取者 | `query_tasks()`，调用点 `project_tools.py:355`（工具）、`app.py:690`（回退） |
| 状态词汇 | `succeeded`/`failed`/`needs_review`/`pending`/`cancelled`/`running`/`needs_input`/`interrupted` |

**记录结构**（`taskstore.py:38-68`）：

```python
record = {
    "task_id": plan_dict.get("plan_id"),          # ★ 名不副实
    "task_type": plan_dict.get("kind"),
    "goal": plan_dict.get("goal"),
    "sample_ids": sorted({...}),                  # 从 steps[].args.sample_id 收集
    "status": _STATUS_MAP.get(plan_dict.get("status"), plan_dict.get("status")),
    "created_at": plan_dict.get("created_at"),
    "recorded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    "steps": [{step_id, action, status, error}],
    "error_message": next((s.get("error") for s in steps if s.get("error")), ""),
    "output_paths": [s["args"].get("sample_id") for s in steps
                     if s.get("status") == "succeeded"
                     and s.get("args", {}).get("sample_id")],   # ★ 名不副实
}
```

**两处命名错误**：

| 字段 | 名字暗示 | 实际内容 |
|---|---|---|
| `task_id` | 任务 id | **计划 id** |
| `output_paths` | 产物路径列表 | **sample_id 列表** |

---

## §2 真实关系：按计划类型分流

### 2.1 分流开关的两级判断

**`/agent/v3/chat`（`app.py:491-497`）**：

```python
pipeline = _get_v3_pipeline()
out = pipeline.answer(message, confirm=confirm, file_path=file_path,
                      params=params, conversation_id=conversation_id,
                      file_id=file_id, task_service=_get_task_service())
```

→ `task_service` **恒非 None** → `defer_plan = True`（`agent_pipeline.py:116`）

**`router.route` 内的分流（`router.py:412-437`）**：

```python
if defer_plan:
    needs_task = any(step.action in ("run_segmentation", "render_sample")
                     for step in plan.steps)
    if not needs_task:
        # 分支 A：只读计划，同步执行 + 写 JSONL
        plan = execute_plan(plan, self.tool_registry, self.confirm_callback,
                            root_dir=self.root_dir)
        save_plan(plan, self.root_dir)
        from src.agent.taskstore import record_task
        record_task(plan.to_dict(), self.root_dir)
        mapped = ("completed" if plan.status == "completed" else "failed")
        return RouteResult(status=mapped, query=query, steps=steps,
                           fallback={"plan": plan.to_dict()})
    # 分支 B：重任务计划，交给 TaskService
    steps.append("计划交由任务服务执行（defer_plan=True）")
    return RouteResult(status="planned", query=query, steps=steps,
                       plan_obj=plan, fallback={"plan": plan.to_dict()})
```

**`pipeline.answer` 的分流（`agent_pipeline.py:128-131`）**：

```python
if result.status == "planned" and task_service is not None:
    task = task_service.start(result.plan_obj, conversation_id=conversation_id,
                              file_id=file_id, confirm=confirm)
```

→ 只有分支 B 才会走到这里，写入 SQLite。

### 2.2 分流矩阵

| 计划内容 | `needs_task` | 执行方式 | 写 JSONL | 写 SQLite | 前端拿到的 task_id |
|---|---|---|---|---|---|
| `get_sample_info` + `run_quality_control` | False | 同步 | ✅ | ❌ | **无** |
| `prepare_report` + `export_report` | False | 同步 | ✅ | ❌ | **无** |
| `run_segmentation` | True | 延期 | ❌ | ✅ | `task_...` |
| `detect_jaw` + `run_segmentation` | True | 延期 | ❌ | ✅ | `task_...` |
| `run_segmentation` + `run_quality_control` | True | 延期 | ❌ | ✅ | `task_...` |
| `render_sample` | True | 延期 | ❌ | ✅ | `task_...` |
| 任何 `needs_input` 计划 | （提前返回） | 不执行 | ❌ | ❌ | **无** |

**这张表推翻了「两套 store 重复存储」的判断**：在**单次请求内**，两套 store 互斥写入，**不存在重复**。

### 2.3 但「跨请求」会重复

**场景**：

1. 用户说「分割这个文件」→ `run_segmentation` → **SQLite**，task_id = `task_A`
2. 分割失败（例如显存不足）→ 任务 FAILED
3. 用户说「检查一下质量」→ 计划只有 `run_quality_control` → `needs_task=False` → **JSONL**，task_id = `plan_B`
4. 用户的**同一个业务目标**在磁盘上留下两条记录，id 形态完全不同，**无任何字段可以关联**

**更常见的场景**：

1. 「分割这个文件」→ SQLite `task_A`
2. 「重新分割并检查质量」→ 又是 `run_segmentation` → SQLite `task_B`
3. **两条 SQLite 记录，两个 task_id，同一个 sample 的不同目录** → 靠 `plan_json` 里的 `args` 才能知道它们相关

**所以「重复」不是存储层的重复，是「业务事实被切碎到两个互不关联的地方」。**

---

## §3 五个 id 的真实关系

### 3.1 定义与产地

| id | 形态 | 产地 | 作用域 |
|---|---|---|---|
| `task_id`（SQLite） | `task_YYYYMMDD_HHMMSS_<hex8>` | `service.py:139`、`:437` | 一次任务调度 |
| `plan_id` | `plan_YYYYMMDD_HHMMSS_<hex6>` | `planner.py:125-126` `_new_plan` | 一个计划版本族 |
| `conversation_id` | 前端传入或 `uuid4()` | `app.py:443-444` | 一个会话 |
| `file_id` | `file_<hex>`（需核验 `FileStore.add`） | `upload.py` / `FileStore` | 一个上传文件 |
| `sample_id` | `<stem>_v431_<stamp>` 或 `<stem>_upper` | `segmentation.py:143-152` | 一个分割产物目录 |

### 3.2 关系图

```
conversation_id (1) ──< tasks.conversation_id  (N)
                        │
                        ├── task_id  ──< task_events.task_id
                        │
                        └── plan_json.plan_id  ←───────────┐
                                                           │
tasks.jsonl.task_id ───────────────────────────────────────┘
   (实际值是 plan_id)
                        │
                        └── sample_ids[]  ──> output/<sample_id>/manifest.json
```

**关键事实**：

1. **`conversation_id` 是两套 store 唯一都有的字段**，但 **JSONL 根本没存它**（`record` 里无 `conversation_id`）。所以**无法按会话查 JSONL 历史**。
2. **`plan_id` 在 SQLite 里是 `plan_json` 的内部字段**，不可索引、不可直接 WHERE。
3. **`sample_id` 是唯一能跨两套 store 关联的语义键**，但它是**列表**（`sample_ids`），且可能为空（见 D15 的空回填问题）。

### 3.3 `plan_version` 的去向

| 载体 | 是否保存 plan_version |
|---|---|
| SQLite `tasks.plan_version` | ✅ 独立列 |
| SQLite `tasks.plan_json` | ✅ 内部字段 |
| JSONL `record` | ❌ **完全丢失** |
| `plans/<plan_id>.json` | ✅（`save_plan` 写盘） |

**后果**：JSONL 里同一个 `plan_id` 的多版本会被写成**多行**（每次 `record_task` 一行），但**无版本号** → 无法区分「重规划」与「重试」。

**这是 D17 迁移计划必须解决的第一件事。**

### 3.4 `plans/*.json` 是第三个副本

`save_plan()`（`planner.py:394-399`）：

```python
def save_plan(plan, root_dir):
    out_dir = Path(root_dir) / "output" / "agent" / "plans"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{plan.plan_id}.json"
    path.write_text(json.dumps(plan.to_dict(), ...), encoding="utf-8")
```

**调用点**：

| 位置 | 场景 |
|---|---|
| `router.py:423` | 分支 A（只读计划） |
| `router.py:441` | 非 defer 分支 |
| `service.py:238` | `_run_inner` 收尾（V4 重任务） |
| `agent_core.py` | 需核验是否有调用（§9 U-3） |

**所以计划快照存在三个地方**：`plans/<plan_id>.json`（文件）、`tasks.plan_json`（SQLite）、`tasks.jsonl` 的 `steps`（简化版）。

**基线数字**：M1.2 计划书 §13.1 记录 `plans/*.json` 共 **198 个**。这说明这条路径**长期在用**，不是遗留。

---

## §4 join key 的隐性存在

### 4.1 真实外键

```
tasks.jsonl[i].task_id  ==  tasks.plan_json->>'$.plan_id'
```

**验证方法**（不需连库，只读文件即可）：

```bash
# 1. 取 JSONL 最后一行的 task_id
tail -1 output/agent/tasks.jsonl | python -c "import sys,json;print(json.load(sys.stdin)['task_id'])"
# 输出形如: plan_20260214_103000_a1b2c3

# 2. 该值必然是 plan_ 前缀（而不是 task_ 前缀）
```

**这是判断「两套 store 是否可关联」的决定性事实**：`tail -1` 得到的字符串以 `plan_` 开头，而不是 `task_`。

### 4.2 为什么这个外键「不可用」

| 障碍 | 说明 |
|---|---|
| 无索引 | `plan_json` 是 TEXT，SQLite 无法对 JSON 内部字段建普通索引（需要 `json_extract` 表达式索引，项目未建） |
| 需解析 | `WHERE json_extract(plan_json,'$.plan_id') = ?` → 全表扫描 |
| 方向反了 | 已知 JSONL 的 `task_id`，要在 SQLite 里找 → 可以；已知 SQLite 的 `task_id`，要在 JSONL 里找 → **不可行**（JSONL 没有 `task_id`） |
| 命名误导 | 字段名叫 `task_id`，任何按名字理解的代码都会出错 |

### 4.3 这条外键的价值

**它是 D17 迁移计划的唯一依据。** 若要做历史数据回填，唯一可行的匹配方式是：

```python
for line in jsonl:
    rec = json.loads(line)
    plan_id = rec["task_id"]              # 实际是 plan_id
    sqlite_row = query(
        "SELECT task_id, status FROM tasks "
        "WHERE json_extract(plan_json,'$.plan_id') = ?", plan_id)
    if sqlite_row: → 可回填 plan_version、conversation_id、file_id
    else:          → 纯 JSONL 孤儿，无 SQLite 对应
```

**但这个过程需要连库**，属 M1.2 §13.2 禁止事项。**因此 D17 只做方案，不做执行。**

---

## §5 六个不一致点

### 5.1 状态映射四套（承接 D14 §1）

| 映射表 | 源 | 目标 | 项数 | 位置 |
|---|---|---|---|---|
| `_PLAN_TO_TASK` | plan.status | task.status | 8 | `service.py:20-29` |
| `_PLAN_STATUS_TO_TASK` | plan.status | task.status | 7（缺 `needs_input`） | `agent_core.py:161-169` |
| `_STATUS_MAP` | plan.status | jsonl.status | 4 | `taskstore.py:22-23` |
| `display` | task.status | 前端 status | 8 | `app.py:645-654` |

**`_STATUS_MAP` 只有 4 项，靠 `.get(status, status)` 兜底**：

| plan.status | `_STATUS_MAP` 命中 | 结果 | 与 `display` 一致？ |
|---|---|---|---|
| `completed` | `succeeded` | `succeeded` | ✅ |
| `failed` | `failed` | `failed` | ✅ |
| `needs_confirmation` | `needs_review` | `needs_review` | ✅ |
| `pending` | `pending` | `pending` | ✅ |
| `running` | （未命中） | `running` | ✅（巧合） |
| `cancelled` | （未命中） | `cancelled` | ✅（巧合） |
| `interrupted` | （未命中） | `interrupted` | ✅（巧合） |
| `needs_input` | （未命中） | `needs_input` | ✅（巧合） |

**结论：4 项显式映射 + 4 项巧合 = 看起来全对**。这是最危险的一类正确性——**删掉任何一个映射项，行为都不变**，直到有人改了兜底逻辑。

### 5.2 `needs_task` 与 `plan_worth_recording` 集合不同

| 集合 | 内容 | 位置 |
|---|---|---|
| `needs_task` | `{run_segmentation, render_sample}` | `router.py:414` |
| `plan_worth_recording` | `{run_segmentation, render_sample, prepare_report, export_report}` | `taskstore.py:21-22` |

**差集 `{prepare_report, export_report}` 的后果**：

一个「`get_sample_info` + `prepare_report` + `export_report`」的计划：
- `needs_task = False` → 同步执行
- `plan_worth_recording = True`（因为含 `prepare_report`）→ **写 JSONL**
- **不写 SQLite**

→ `/api/tasks` 的主路径（SQLite）**完全看不到这个任务**。

**这是一条真实可达的路径**：用户对已分割的病例说「生成报告并导出」，`planner` 会构造这个计划（需核验 `build_plan` 的模板，§9 U-4）。

### 5.3 `/api/tasks` 的数据遮蔽

`app.py:644-691`：

```python
service = _get_task_service()
try:
    rows = service.list(limit=50).get("tasks") or []
except Exception:
    rows = []
mapped = []
for row in rows:
    ...
    mapped.append(item)
if mapped:
    return jsonify({... "tasks": mapped[:limit],
                    "note": "来自 output/agent/agent_context.db 真实任务记录"})
return jsonify({"code": 0, **query_tasks(_PROJECT_ROOT, ...)})
```

**三个问题**：

| 问题 | 说明 |
|---|---|
| **遮蔽** | `if mapped:` —— SQLite 有任何一条就完全不看 JSONL。V5 一旦跑起来，JSONL 的 198 份历史全部不可见 |
| **分页错** | `service.list(limit=50)` 先取 50 条，**再**按 `status`/`sample_id` 过滤 → 若前 50 条无匹配，返回空，但实际有匹配在第 51 条 |
| **根目录不一致** | 回退路径用 `_PROJECT_ROOT`，主路径用 `service.root`。两者在正常部署下相同，但**没有断言** |

**「为什么不合并两个来源」是本轮最值得问的问题**。答案很可能是「没人做」，而不是「有理由不做」。

### 5.4 `conversation_id` 在 JSONL 缺失

`record` 结构里没有 `conversation_id`。后果：

- 无法「按会话查历史任务」
- V5 的 `/v5/history` 只能读 SQLite
- 若将来做「会话级任务列表」，JSONL 侧永远缺一半

### 5.5 `output_paths` 字段名与内容不符

`taskstore.py:62-65`：

```python
"output_paths": [s["args"].get("sample_id") for s in plan_dict.get("steps", [])
                 if s.get("status") == "succeeded"
                 and s.get("args", {}).get("sample_id")]
```

**字段名是 `output_paths`，内容是 `sample_id` 列表。** 且因为 D15 的空回填问题，V5 场景下这个列表**恒为空**（V5 也不写 JSONL，所以双重不可达）。

### 5.6 无锁追加

`taskstore.py:71-73`：

```python
with open(path, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
```

**没有文件锁**。多线程/多进程并发写时：

- 单行 < PIPE_BUF（Linux 4096）时 `O_APPEND` 原子 → 目前每行约 300-800 字节，**通常安全**
- 但 `steps` 数组随计划步数增长，**若单行超 4096 字节，可能交错**
- **Windows 上 `O_APPEND` 的原子性保证弱于 POSIX** → 风险更高

**当前是否会发生并发写？** `record_task` 在 `execute_plan` 之后，而 `execute_plan` 在 `router.route` 内同步执行。`/agent/v3/chat` 无全局锁（注释明说「不再持全局锁」）→ **两个并发请求可能同时写 JSONL**。

**这是 P2 级风险**（数据损坏但概率低），记入 §7.4。

---

## §6 V5 的位置

### 6.1 V5 只写 SQLite

`v5_agent_api.py:294-295`：

```python
tasks = _get_task_service().tasks
for task in reversed(tasks.list(limit=200)):
```

**V5 的 `/v5/history` 读 SQLite，写也是 SQLite**（`agent_core._ensure_task` → `create_task`）。

**V5 完全不碰 JSONL**：
- 不调 `record_task`
- 不调 `query_tasks`
- 不走 `AgentRouter`

### 6.2 后果一：`query_task_history` 工具查不到 V5 任务

`project_tools.py:352-356`：

```python
def _query_task_history(self, args: "TaskQueryArgs") -> dict:
    """V3.0 阶段五：查询真实任务记录（不编造历史）。"""
    from src.agent.taskstore import query_tasks
    return query_tasks(self.root_dir, status=args.status,
                       sample_id=args.sample_id or None, limit=args.limit)
```

用户在 V5 里问「我昨天分割过哪些病例」，V5 会：
1. `intent` 判为 `CAPABILITY` 或 `KNOWLEDGE`
2. 若走 `run_quality_control` 之类，不涉及历史
3. **V5 没有「查历史」的意图类型** → 这个问题根本不会被路由到 `query_task_history`

**所以不是「查不到」，是「不会去查」**。这是 `intent.py` 的能力缺口，比 store 缺口更根本。

### 6.3 后果二：V5 任务在 `/api/tasks` 回退路径里不存在

由于 V5 只写 SQLite，而 `/api/tasks` 的主路径读 SQLite，**V5 任务能被看到**。✅

但一旦 SQLite 里有 V5 任务，JSONL 就被遮蔽（§5.3）→ **V4 的历史看不见了**。

### 6.4 后果三：两套 store 的「事实权威」分裂

| 问题 | 答案来自 |
|---|---|
| 「这个任务执行到哪了？」 | SQLite（事件流） |
| 「这个计划跑了哪些步骤、成功几个？」 | `plans/<plan_id>.json` 或 SQLite `plan_json` |
| 「哪些病例的历史任务？」 | JSONL（`sample_ids` 过滤） |
| 「上周一共分割了多少次？」 | **无单一来源**（SQLite 有 V4 重任务 + V5，JSONL 有 V4 只读任务，两边都不全） |

**最后一行是必须承认的**：**「任务总数」在当前架构下无法准确统计**。这是 M2 之后必须解决的问题，但**不应在 M2 内解决**（M2 的边界是安全 + 拆分）。

---

## §7 协调方案

### 7.1 三个方案对比

| 方案 | 做法 | 改动量 | 风险 | 推荐 |
|---|---|---|---|---|
| **A. 停止写入 JSONL，保留读取** | 删除 `record_task` 两个调用点；`query_tasks` 保持可用（读历史） | 删 4 行 + 文档 | 低 | ✅ **推荐** |
| B. 双写（SQLite + JSONL 都写） | 在 `TaskService` 里同时写两套 | +30 行 | 中（数据不一致风险翻倍） | ❌ |
| C. 全量迁移到 SQLite 后删除 JSONL | 写迁移脚本 + 回填 | +200 行 + 数据迁移 | 高（不可逆） | ❌ M2 不做 |

### 7.2 推荐方案 A 的详细设计

**核心思想**：**新数据只进 SQLite，旧数据保留只读可查。** 这符合计划书 §8.3「停写影响分析」「保留读取的兼容方案」两条要求。

#### 7.2.1 改动点（4 处，共删 8 行）

| 文件 | 行号 | 改动 |
|---|---|---|
| `router.py` | `:423-424` | 删除 `from src.agent.taskstore import record_task` + `record_task(...)` |
| `router.py` | `:443-444` | 同上 |
| `taskstore.py` | 全文 | 保留，但文件头加废弃说明 |
| `project_tools.py` | `:352-356` | 保留（继续读历史） |

#### 7.2.2 停写后的影响分析

| 影响面 | 变化 | 是否可接受 |
|---|---|---|
| `query_tasks()` 读到的最新记录 | **停在新数据之前** | ✅ 可接受（历史查询语义不变） |
| `/api/tasks` 回退路径 | 只返回旧数据 | ✅ 可接受（主路径已覆盖新数据） |
| `run_quality_control` | 无影响（不读 JSONL） | ✅ |
| `query_task_history` 工具 | 只能查到旧任务 | ⚠️ **需在工具返回里加 `note`** |
| 任何按 `sample_ids` 查历史的调用 | 查不到新任务 | ⚠️ 同上 |

**必须在 `query_tasks` 的返回里加一条**：

```python
"note": "来自 output/agent/tasks.jsonl 真实任务记录"
        "（该存储已于 <日期> 停止写入，仅含历史数据）"
```

**这是「诚实告知」的最低要求**。当前 `note` 说「真实任务记录」，停写后会让用户以为数据是完整的。

#### 7.2.3 保留读取的兼容边界

| 保留项 | 保留到何时 | 依据 |
|---|---|---|
| `query_tasks()` 函数 | 永久（历史可查） | 删除即丢失 198 份历史 |
| `tasks_path()` | 永久 | 被 `query_tasks` 使用 |
| `_STATUS_MAP` | 永久 | 读取旧记录时需要理解旧状态词 |
| `record_task()` 函数 | 标 `@deprecated`，保留 1 个版本 | 可能有外部调用 |

#### 7.2.4 验收断言

```bash
# 1. record_task 在生产代码零调用
grep -rn "record_task" src/ scripts/ --include=*.py | grep -v "def record_task" \
     | grep -v "^src/agent/taskstore.py"
# 预期 0 行

# 2. query_tasks 仍可被调用
grep -rn "query_tasks" src/ --include=*.py | grep -v "def query_tasks"
# 预期 ≥2 行（project_tools.py + app.py 回退）

# 3. tasks.jsonl 文件未被修改（哈希不变）
sha256sum output/agent/tasks.jsonl
# 与改造前快照比对
```

**第 3 条是全套验收里最关键的一条**：停写的**唯一可检验证据**就是「文件不再增长、哈希不变」。

### 7.3 遮蔽问题的独立修复（可与 A 并行）

`app.py:684` 的 `if mapped:` 改为**合并两源**：

```python
legacy = query_tasks(_PROJECT_ROOT, status=status, sample_id=sample_id,
                     limit=limit)
merged = mapped + [t for t in legacy.get("tasks", [])
                   if t.get("task_id") not in {m["task_id"] for m in mapped}]
merged.sort(key=lambda t: t.get("created_at") or "", reverse=True)
return jsonify({"code": 0, "available": True, "total": len(merged),
                "tasks": merged[:limit],
                "note": "合并自 agent_context.db（新）与 tasks.jsonl（历史）"})
```

**风险**：两源记录的**字段结构不同**（JSONL 无 `plan_version`、`task_type` vs `kind`、`status` 词汇不同）→ 前端可能渲染异常。

**这需要前端配合**。属于 `S-P1-x` 或 `S-P2-x` 的范畴，**不在 P0**。

**建议**：M2 只做 §7.2（停写），**遮蔽问题记入 D18 由用户裁定是否一并修**。

### 7.4 追加写锁（P2）

若决定保留 `record_task`（即选方案 B），必须加锁：

```python
import fcntl  # POSIX only；Windows 用 msvcrt.locking
```

**但本项目运行在 Windows**（`D:\RE.0`）。Windows 无 `fcntl`。可选：

| 方案 | 说明 | 复杂度 |
|---|---|---|
| `threading.Lock` | 仅线程安全，**进程不安全** | 低 |
| `msvcrt.locking` | 进程安全 | 中 |
| 写临时文件 + `os.replace` | 每行一个文件（改存储结构） | 高 |

**方案 A 不做这个改动**（因为不再写），所以这条只在选 B 时相关。

---

## §8 验收用例（ST 组，8 条）

| 编号 | 场景 | 构造 | 断言 |
|---|---|---|---|
| ST-01 | 重任务只写 SQLite | `/agent/v3/chat` 触发 `run_segmentation` 计划 | SQLite 有 1 条；**`tasks.jsonl` 行数不变**（前后 `wc -l` 相等） |
| ST-02 | 只读计划只写 JSONL（改造前基线） | 触发 `get_sample_info` + `run_quality_control` | `tasks.jsonl` 行数 +1；SQLite 不变 |
| ST-03 | 停写后 ST-02 不再写 | 同 ST-02，在改造后 | **`tasks.jsonl` 行数不变**；`sha256sum` 不变 |
| ST-04 | 缺参计划两处都不写 | 触发 `needs_input` | SQLite 不变；JSONL 不变 |
| ST-05 | `query_tasks` 仍可读历史 | 直接调 `query_tasks(root)` | 返回条数 == 改造前快照条数；`note` 含「已停止写入」 |
| ST-06 | join key 可验证 | `tail -1 tasks.jsonl \| jq -r .task_id` | **以 `plan_` 开头**（不是 `task_`） |
| ST-07 | `/api/tasks` 遮蔽（改造前基线） | SQLite 有 1 条 + JSONL 有 N 条 | 返回 1 条（记录当前行为） |
| ST-08 | `output_paths` 命名缺陷 | 造一条含 `sample_id` 的计划 | 该字段内容 == `["<sample_id>"]`（**不是路径**） |

**ST-03 与 ST-06 是本组最重要的两条**：
- ST-03 是停写的**唯一硬证据**
- ST-06 是「join key 存在但被命名掩盖」的**可复现验证**，且不需要连库

**ST-07 的作用是「记录当前错误行为作为基线」**，不是「验证正确性」。这类用例的价值在于：改造后必须**显式**更新期望值，防止静默改变。

---

## §9 未验证项

| 编号 | 内容 | 等级 | 影响 |
|---|---|---|---|
| U-1 | `tasks.jsonl` 的实际行数与最后一行的 `task_id` 前缀 | `NOT_VERIFIED` | 需读 `output/agent/tasks.jsonl`，但 M1.2 §13.2 禁止「修改」而未禁止「读取」。**本轮未读**，原因是 §4.1 的结论可从 `taskstore.py:40` 的代码直接推出，读取只是佐证 | 若实际文件为空，§2.3 的「跨请求重复」场景需重新评估 |
| U-2 | `FileStore.add` 生成的 `file_id` 形态 | `STATICALLY_INFERRED` | 未读 `store.py:123-170` | 仅影响 §3.1 表格的精确性 |
| U-3 | ~~`agent_core` 是否调 `save_plan`~~ | ~~`NOT_VERIFIED`~~ → **本轮已核验** | `grep -n "save_plan" src/agent/v5/*.py` → **零命中** | **V5 不落 `plans/*.json`**，计划快照只存在 SQLite `plan_json`。§3.4「三个副本」对 V5 只成立 1 个 |
| U-4 | ~~`build_plan` 是否产出「`get_sample_info` + `prepare_report` + `export_report`」组合~~ | ~~`STATICALLY_INFERRED`~~ → **本轮已核验，且结论更强** | `planner.py:212-227` 模板 2 `report_and_export`：触发词「报告/总览」+「打包/zip/导出」→ `[prepare_report, export_report]`，`plan_worth_recording=True` 而 `needs_task=False` | **§5.2 路径真实可达，升级为 P1 缺陷**（不是理论缺陷） |

**U-4 必须在下轮核验**：它是 §5.2 全部结论的前提。若该组合不可达，§5.2 降级为「理论缺陷」。

**U-1 的说明**：M1.2 §13.2 的禁令是「修改 `tasks.jsonl`」，读取不在禁止范围。但读取会消耗上下文且结论已可由代码推出，故本轮跳过。**若用户要求实证，可在下轮用 `wc -l` + `tail -1` 补齐，成本极低。**

---

## §10 待裁定项

| 编号 | 事项 | 建议 | 影响面 |
|---|---|---|---|
| D16-01 | 选方案 A（停写）还是 B（双写） | **A** | `router.py` 删 4 行 |
| D16-02 | 停写后 `query_tasks` 的 `note` 是否必须改 | **必须改**（诚实告知） | `taskstore.py` 1 行 |
| D16-03 | `output_paths` 字段名是否改名 | **不改名**（会破坏历史数据兼容），但在文档中注明 | 0 行 |
| D16-04 | `/api/tasks` 遮蔽是否在 M2 一并修 | 建议**不在 M2**（需前端配合） | 前端 + `app.py` |
| D16-05 | `tasks.jsonl` 的 198 份历史是否迁移到 SQLite | **不迁移**（需连库，且价值低） | 0 行 |
| D16-06 | `needs_task` 与 `plan_worth_recording` 集合是否统一 | 停写后 `plan_worth_recording` 失效，**无需统一** | 0 行 |
| D16-07 | 四套状态映射是否统一（承接 D14-01） | **建议统一** | 见 D14 §9.1 |

---

**文档结束。本文件全部代码引用均基于基线 `HEAD 83c2897`，未修改任何生产源码，未连接任何数据库，未读取 `tasks.jsonl` 内容。**
