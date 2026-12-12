# G1 五项申请：执行前核对

**批次：** `V5-BATCH-20261107-006` 第三轮
**核对对象：** `round2/00_preflight/g1_final_authorization_request.md`（G1R-A1/A2/A2a/A2b/A2c）
**性质：** **只读核对，未执行任何一项**
**结论：** 路径可确认，**建议带 3 项增补后执行**（见 §7）

---

## 1. 核对项一览

| # | 用户要求核对的内容 | 核对结果 | 依据 |
|---|---|---|---|
| 1 | 路径清单 | ✅ 可确认（8 类可写路径全锚定 root） | §2 |
| 2 | 启动命令 | ✅ 可执行，但存在 1 处需知悉的导入混用 | §3 |
| 3 | health 调用链 | ✅ 可确认（含一处第二轮未记录的早期写入点） | §4 |
| 4 | 停止方式 | ✅ 可确认（端口 → PID → kill → 三项复检） | §5 |
| 5 | 范围不扩大 | ✅ 已逐项排除浏览器/上传/工具调用/分割 | §6 |

---

## 2. 路径清单核对（8 类可写路径）

### 2.1 锚定链（源码实测，非引用文档）

```
src/utils/paths.py:15  _this_dir = dirname(abspath(__file__))      → <Wt>/src/utils
src/utils/paths.py:16  SRC_DIR   = normpath(join(_this_dir, "..")) → <Wt>/src
src/utils/paths.py:17  ROOT_DIR  = normpath(join(SRC_DIR, ".."))   → <Wt>
src/utils/paths.py:57  OUTPUT_DIR = join(ROOT_DIR, "output")       → <Wt>/output
```

```
src/server/app.py:26  _THIS_DIR      = dirname(abspath(__file__))  → <Wt>/src/server
src/server/app.py:27  _SRC_DIR       = dirname(_THIS_DIR)          → <Wt>/src
src/server/app.py:28  _PROJECT_ROOT  = dirname(_SRC_DIR)           → <Wt>
```

`<Wt>` = `D:\RE.0_v5_g1`（worktree 绝对路径）。

### 2.2 逐类落点

| # | 可写路径 | 由谁创建 | 落点（隔离时） |
|---|---|---|---|
| 1 | `output/` | `create_app()` 的 `os.makedirs(OUTPUT_DIR)` | `<Wt>/output` |
| 2 | `output/agent/` | `_BaseStore.__init__` 的 `db_path.parent.mkdir(parents=True)` | `<Wt>/output/agent` |
| 3 | `output/agent/agent_context.db` | `TaskStore._ensure_schema()` → `executescript(_SCHEMA)` | `<Wt>/output/agent/...` |
| 4 | `output/agent/agent_context.db-wal` | SQLite `PRAGMA journal_mode=WAL` | 同上 |
| 5 | `output/agent/agent_context.db-shm` | SQLite 共享内存索引 | 同上 |
| 6 | `output/agent/tasks.jsonl` | **本轮 G1 不会创建**（无任务写入路径） | — |
| 7 | `output/agent/plans/` | **本轮 G1 不会创建**（无规划写入路径） | — |
| 8 | `output/_agent/audit.jsonl` | `AuditLogger.log()`；`__init__` 只算路径不 mkdir（`audit.py:15-16`）。G1 无工具调用 → **不会创建** | — |

### 2.3 全仓 cwd 依赖复核

`grep -rn "os.getcwd()" src/` 在本轮未新增命中（第二轮已核为 0）。**8 类路径无一依赖 cwd。**

---

## 3. 启动命令核对

### 3.1 申请中的命令（round2 §4）

```bash
cd D:/RE.0_v5_g1 && "D:/RE.0/.venv/Scripts/python.exe" -c "
import sys, os
sys.path.insert(0, 'D:/RE.0_v5_g1')
sys.path.insert(0, 'D:/RE.0_v5_g1/src')
from server.app import create_app
app = create_app()
app.run(host='127.0.0.1', port=8031, debug=False, use_reloader=False)
"
```

### 3.2 逐条验证

| 检查 | 结果 |
|---|---|
| `run.py` 是否可用于 8031 | **不能**。`run.py:74` `PORT = 8000` 硬编码；`RE0_ENTRY_URL` 只改浏览器地址 |
| `from server.app import create_app` 是否需要 `sys.path` 含 `src` | **需要**。故申请中的两次 insert 是必要的 |
| `app.py` 导入时是否自行插入路径 | **会**。`app.py:29-31` `for _p in (_PROJECT_ROOT, _SRC_DIR): sys.path.insert(0, _p)`。此时 `<Wt>` 已是 `_PROJECT_ROOT`，重复插入被 `if _p not in sys.path` 挡住 |
| `create_app()` 是否启动 VLM / 模型预加载 / 浏览器 | **不会**。这三件在 `if __name__ == "__main__"` 块（`app.py:1321-1340`），只有直接运行 app.py 才触发 |
| `host='127.0.0.1'` 是否对外 | 否 |

### 3.3 **本轮核对新增发现：导入名混用**

`app.py` 的导入有两套风格：

| 风格 | 处数 | 例子 |
|---|---|---|
| `from src.*` | **20** | `app.py:96` `from src.agent.context.store import FileStore` |
| `from utils.*`（无 `src.` 前缀） | **1** | `app.py:33` `from utils.paths import (...)` |

**后果**：`utils.paths` 与 `src.utils.paths` 会是两个模块对象。

**是否影响隔离**：**不影响**。因为两者 `__file__` 相同 → `SRC_DIR`/`ROOT_DIR`/`OUTPUT_DIR` 计算结果完全相同。这是"对象不同、值相同"。

**是否影响 G1 判据**：不影响任何一条。但需在报告中登记，因为它说明"双模块名"在启动链路上真实存在（第二轮只在 `utils.paths` 单点上记录过）。

---

## 4. health 调用链核对

### 4.1 完整链路（源码实测）

```
GET /api/v5/health
  └─ src/server/v5_agent_api.py:311  @bp.route("/api/v5/health")
       └─ :312 def v5_health()
            └─ :316 service = _get_task_service()
                 │
                 │  ┌─ 注入路径（正常）──────────────────────────┐
                 └──┤ v5_agent_api.py:26  def _get_task_service() │
                    │   provider = _v5_state["task_service_provider"]
                    │   return provider()      # ← app.py:115 注入
                    └────────────────────────────────────────────┘
                              ↓
                    src/server/app.py:101  def _get_task_service()
                      └─ ProjectToolbox(root_dir=_PROJECT_ROOT)      # :107
                           └─ AuditLogger(output_root)  ← 只算路径不 mkdir
                      └─ TaskService(_PROJECT_ROOT, toolbox.registry) # :108
                           ├─ FileStore(root)   → mkdir output/agent + executescript
                           ├─ TaskStore(root)   → mkdir output/agent + executescript（幂等）
                           └─ _recover_stale()  → tasks.list(500) → 空库返回 []，无写入
            └─ :318 registry = service.registry
            └─ :322 layers["agent_core"] = {"status": "ok"}
            └─ :331 return jsonify({"ok": True, "layers": layers})   ← 恒 200
```

### 4.2 **本轮核对新增发现：create_app 就是第一个写入点**

`app.py:1315-1318`：

```python
def create_app():
    """工厂函数：创建并返回 Flask 应用。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)   # ← 这里就写盘
    return app
```

**这意味着**：

- 第二轮把 "health 会触发建库" 当作唯一靶点，**不完整**。`create_app()` 已经创建了 `<Wt>/output/`。
- `TaskService` 构造（由 health 触发）才创建 `<Wt>/output/agent/` 与 DB。
- 因此隔离证据可以在**更早的时间点**采集：只要 `from server.app import create_app` + `create_app()` 成功而生产未变，就已经证明 `OUTPUT_DIR` 落点正确。

### 4.3 `agent_core.status == "ok"` 的判定条件

`v5_health` 的 `try` 块只要 `_get_task_service()` 不抛异常就是 `ok`。`TaskService.__init__` 不加载模型、不调用工具，因此**大概率 ok**。

**若为 degraded**：说明 `TaskService` 构造失败，`reason` 会带异常文本。按停止条件 #4 立即停服。

### 4.4 表数判据（A5）复核

`_SCHEMA`（`store.py:20-76`）建 4 张业务表：`files` / `conversations` / `tasks` / `task_events`。
`ChatStore._CHAT_SCHEMA` 才建 `chat_messages`，`v5_health` 路径不构造 `ChatStore`。

**判据 A5 = 业务表恰好 4 张（不含 `sqlite_sequence`）。** 与第二轮一致。

---

## 5. 停止方式核对

申请中的方式：**按 PID kill + 哈希复检 + 端口复检**。

| 步骤 | 命令 | 可确认性 |
|---|---|---|
| 找 PID | `netstat -ano \| grep ":8031"` | ✅ Windows 下可用（Git Bash 环境实测 `netstat -ano` 有输出） |
| kill | `taskkill //PID <pid> //F`（Git Bash 下双斜杠） | ✅ |
| 端口释放 | `netstat -ano \| grep ":8031"` 期望空 | ✅ |
| 生产哈希 | `sha256sum` 四文件 | ✅ |
| 隔离库完整性 | `PRAGMA integrity_check` | ✅ |
| WAL 残留 | `ls -l <Wt>/output/agent/*.db*`；`-wal` 应为 0 B 或不存在；`-shm` **允许存在** | ✅（P4b 已在第二轮修正） |

**额外需要**：`app.run()` 是前台阻塞，需在后台启动（本轮若执行会用 `run_in_background`），停止时必须确认**进程树**中没有遗留 python 子进程。

**核对结论：停止方式可确认，但需补一条"停止后 `tasklist | grep python` 无新增 8031 进程"。**

---

## 6. 范围不扩大（逐项确认）

| 禁止项 | 本轮是否触碰 |
|---|---|
| 浏览器操作 / 截图 | **0 次** |
| 病例上传 | **0 次** |
| 工具调用（`run_segmentation` 等） | **0 次** |
| 真实分割执行 | **0 次** |
| 复制生产病例 / 产物到隔离目录 | **0 次** |
| 修改任何源代码（供 G1 用） | **0 行** |
| 启动任何服务 | **0 次** |

**本轮完全没有执行 G1。** 本文件是核对，不是执行记录。

---

## 7. 核对结论与 3 项增补建议

### 7.1 结论

**五项申请的路径、命令、调用链、停止方式全部可确认，隔离机制成立，建议执行。**

无一项"无法确认"——因此不触发"暂停 G1"。

### 7.2 增补建议（不改变隔离性质，只增强证据）

| # | 建议 | 理由 | 是否影响原五项 |
|---|---|---|---|
| **S1** | 在 `create_app()` 之后、`app.run()` 之前插一次**目录存在性断言**：打印 `<Wt>/output` 是否已创建 | §4.2 发现 `create_app` 是第一个写入点，此处采样能证明落点正确且**早于任何 HTTP 请求** | 不改变 A2，只是增加一行 print |
| **S2** | after 阶段额外记录**主仓 `output/` 目录 mtime**（不只是 `output/agent/`） | 因为 `create_app` 写的是 `output/` 层级 | 扩展 A9，不替换 |
| **S3** | post_stop 增加 `tasklist \| grep -i python` 与执行前快照对比 | 防止 `app.run` 遗留子进程 | 扩展 P1，不替换 |

### 7.3 可以简化的一项

| # | 简化 | 理由 |
|---|---|---|
| **S4** | `G1R-A2a`（手工 `mkdir -p <Wt>/output/agent`）**可以省略** | `create_app()` 建 `output/`，`TaskService` 建 `output/agent/`，两者都会自动发生。手工 mkdir 是幂等的，保留也无害，但**不是必需** |

### 7.4 需用户确认的裁定

| ID | 事项 | 选项 |
|---|---|---|
| `R3-D01` | 是否接受 S1/S2/S3 三项增补 | A：接受（推荐，证据更强）／B：严格按原五项执行 |
| `R3-D02` | `G1R-A2a` 是否保留 | A：保留（幂等无害）／B：省略（S4 简化） |

---

## 8. 执行前置状态快照（若批准，执行前需复核）

| 项 | 当前值（2026-11-07 19:20） |
|---|---|
| `D:/RE.0_v5_g1` | **不存在** |
| 端口 8031 | **未监听** |
| 主仓 HEAD | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| 主仓 `src/` | 干净 |
| 四文件哈希 | 与 §2.1 基线一致（见 `production_integrity_report.md`） |
| worktree 数 | 5（含新增 `_impl`） |

---

**文件状态：`READY_FOR_USER_REVIEW`**
**本轮未执行 G1 任何一项。未创建 `D:/RE.0_v5_g1`。未启动 8031。**
