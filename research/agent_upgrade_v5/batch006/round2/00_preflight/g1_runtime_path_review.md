# G1 运行时路径最终核查报告

**批次：** `V5-BATCH-20261107-006` 第二轮
**执行权限：** R0 只读
**基线：** `main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**核查时间：** 2026-11-07
**方法：** 静态代码核对 + `find_spec` 解析实验 + 只读 SQLite 查询（`mode=ro`）

---

## 0. 一句话结论

**G1 的路径安全可以收敛为一个不变量：**

> 隔离进程内 `sys.path` 不得出现 `D:\RE.0` 或 `D:\RE.0\src`；一旦出现，所有写入自动落到生产。

原因：全仓 **8 类可写路径全部锚定在同一个 `root` 变量上**，而 `root` **一律由 `__file__` 推导，不读 cwd、不读环境变量**。所以只要模块从 worktree 加载，落点必然在 worktree；反过来，只要有一个模块从主仓加载，它的 `root` 就是 `D:\RE.0`。

这不是"检查十个路径"，这是"检查一个入口"。检查项从 10 项收敛为 1 项 + 1 项兜底确认。

---

## 1. A-01 解释器与模块导入路径

### 1.1 解释器

| 项 | 实测值 | 来源 |
|---|---|---|
| 主仓 venv 解释器 | `D:\RE.0\.venv\Scripts\python.exe` | 文件存在 |
| Python 版本 | 3.11 | `python -V` |
| `pytest` | **未安装**（`No module named pytest`） | 实测 |
| `.pth` 文件 | **2 个**：`distutils-precedence.pth`、`pywin32.pth` | 实测 |
| `.pth` 是否注入 RE.0 路径 | **否** | 逐个 `cat` 确认，内容仅 setuptools/win32 |
| `site-packages` 中 RE.0 egg-link | **0 个** | `ls | grep -iE "re0|agent"` 空 |
| `PYTHONPATH`（当前会话） | `D:\简笔画\WorkBuddy\...\cli\vendor\shim` | **不含 RE.0** |

**结论**：解释器本身**不携带任何主仓路径注入**。复用主仓 venv 跑隔离代码是安全的——这一点与 Batch006 第一轮的判断一致，本轮再次实证。

> **但**：`PYTHONPATH` 是**每个终端各自的环境**。当前会话没有 RE.0，不代表用户手动开的终端也没有。这是 G1 必须**硬断言**而非"假定"的原因（见 §5 E-02）。

### 1.2 模块导入路径：双模块名并存——已实证

`run.py:155` 使用 `from server.app import ...`（无 `src.` 前缀），而 `app.py:114` 使用 `from src.server.v5_agent_api import ...`（有 `src.` 前缀）。两侧 `sys.path` 都同时包含 `PROJECT_ROOT` 与 `SRC_DIR`（`run.py:22-24`、`app.py:29-31`）。

实测（`importlib.util.find_spec`，不执行模块体）：

```
server.app             -> D:\RE.0/src\server\app.py
src.server.app         -> D:\RE.0\src\server\app.py
utils.paths            -> D:\RE.0/src\utils\paths.py
src.utils.paths        -> D:\RE.0\src\utils\paths.py
agent                  -> D:\RE.0/src\agent\__init__.py
src.agent              -> D:\RE.0\src\agent\__init__.py
```

**两个名字指向同一个文件。** 再实测同时 import：

```
utils.paths      id=1865283556736   OUTPUT_DIR=D:\RE.0\output
src.utils.paths  id=1865283559376   OUTPUT_DIR=D:\RE.0\output
is same object?  False
```

**`sys.modules` 中两个键并存，是两个不同的模块对象。**

### 1.3 这个双份会不会造成实际危害

分三个层面回答，不能笼统说"有风险"。

**层面一：有状态类被加载两次 → 会危害。但实测不存在。**

逐个核对 `src/agent/**` 内部的 import 前缀：

| 文件 | import 形态 |
|---|---|
| `tools/project_tools.py:26-27` | `from src.agent.io.audit import ...`、`from src.agent.tools.registry import ...` |
| `tools/protocol.py:27` | `from src.agent.io.audit import ...` |
| `tools/executor.py:20-21` | `from src.agent.io.audit import ...`、`from src.agent.tools.protocol import ...` |
| `runtime/service.py:17-19` | `from src.agent.context.store import ...` 等 |

全仓检索 `^from (agent\.tools|agent\.runtime)` → **零命中**。

**所以 `ToolSpec`、`ToolResult`、`TaskService`、`ProjectToolbox` 这些类在进程中只有一份。`isinstance` 不会失效，`except ToolError` 不会漏捕获。**

**层面二：`utils.paths` 被加载两次 → 无功能性危害，但有结构债。**

`paths.py` 只含常量与纯函数，无模块级可变状态。两个副本的 `ROOT_DIR`、`OUTPUT_DIR` 由同一个 `__file__` 推导，**值完全相同**（实测：两者均 `D:\RE.0\output`）。

危害仅限于：`sys.modules` 多一个条目、内存多一份常量对象。**不影响落点判断。**

**层面三：`paths.py:67-68` 的隐式 `sys.path.insert` → 这是真正的危害点。**

```python
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
```

`SRC_DIR` 由 `paths.py` 自己的 `__file__` 推导。这意味着：

- 若加载的是 **worktree 的** `paths.py` → 插入 `D:\RE.0_v5_g1\src` → 安全
- 若加载的是 **主仓的** `paths.py` → 插入 `D:\RE.0\src` 到 `sys.path[0]` → **之后所有 `utils.` / `inference.` / `preprocess.` 无前缀导入全部命中主仓** → `OUTPUT_DIR = D:\RE.0\output` → **写生产**

这是一个**单向棘轮**：一旦主仓 `src` 挤进 `sys.path[0]`，后续所有模块都从主仓加载，且**没有任何机制能纠正回来**。

### 1.4 A-01 结论

| 判断 | 状态 |
|---|---|
| 解释器不含路径污染 | `STATIC_CONFIRMED` |
| `.pth` 不含路径污染 | `STATIC_CONFIRMED` |
| `PYTHONPATH` 当前不含污染 | `STATIC_CONFIRMED`（仅当前会话） |
| 有状态类双份加载 | `NOT_PRESENT`（前缀已统一，实证零命中） |
| `utils.paths` 双份并存 | `PRESENT`（无害，登记为结构债 `B006R2-R01`） |
| `paths.py` 隐式 sys.path 棘轮 | `RISK_CONFIRMED`（G1 必须硬断言） |

---

## 2. A-02 运行时根目录：八类路径全部溯源

### 2.1 根变量定义点（共 5 处，全部等值）

| 位置 | 表达式 | 值（主仓） |
|---|---|---|
| `run.py:20` | `dirname(abspath(__file__))` | `D:\RE.0` |
| `app.py:28` | `dirname(dirname(dirname(abspath(__file__))))` | `D:\RE.0` |
| `paths.py:17` | `normpath(join(dirname(abspath(__file__)), "..", ".."))` | `D:\RE.0` |
| `project_tools.py:118-119` | `Path(root_dir or Path(__file__).resolve().parents[3])` | `D:\RE.0` |
| `v5_agent_api.py:32-33` | `dirname(dirname(dirname(abspath(__file__))))` | `D:\RE.0` |

**五处全部基于 `__file__`。零处基于 `cwd`，零处基于环境变量。**

### 2.2 可写路径总表

| # | 资源 | 路径模板 | 来源行号 | root 来源 | cwd 依赖 | 环境变量 |
|---|---|---|---|---|---|---|
| 1 | `PROJECT_ROOT` | `__file__` 推导 | `run.py:20` / `app.py:28` | — | 否 | 否 |
| 2 | TaskService DB | `<root>/output/agent/agent_context.db` | `store.py:85` | `TaskService(root)` ← `app.py:116` | 否 | 否 |
| 3 | ChatStore DB | 同上（**同一文件**） | `store.py:85` | `ChatStore(root)` ← `v5_agent_api.py:41-42` | 否 | 否 |
| 4 | `tasks.jsonl` | `<root>/output/agent/tasks.jsonl` | `taskstore.py:27` | `root_dir` 参数 | 否 | 否 |
| 5 | `plans/` | `<root>/output/agent/plans/<plan_id>.json` | `planner.py:396-398` | `root_dir` 参数 | 否 | 否 |
| 6 | `audit.jsonl` | `<root>/output/_agent/audit.jsonl` | `audit.py:16` ← `project_tools.py:129` | `ProjectToolbox.output_root` ← `root_dir/"output"`（`project_tools.py:120-121`） | 否 | 否 |
| 7 | 上传文件 | `<root>/data/processed/v5_uploads/<sid>/` | `v5_agent_api.py:243-244` | `_v5_state["root_dir"]` ← `v5_agent_api.py:85-87` | **有死兜底** | 否 |
| 8 | 产物目录 | `<root>/output/<sample_id>/` | `project_tools.py:213` | `ProjectToolbox.output_root` | 否 | 否 |

**八类路径，零 cwd 依赖（除第 7 项的死的兜底分支）。**

### 2.3 两处需要单独说明

**（1）`audit.py:47` 是一个陷阱，但是死代码。**

```python
def default_output_root() -> Path:
    return Path(os.environ.get("RE0_OUTPUT_DIR", "output"))
```

`"output"` 是**相对路径**——如果真被调用，落点由 cwd 决定，`RE0_OUTPUT_DIR` 未设时就是 `./output`。

全仓检索 `default_output_root` 调用点：**仅定义处 1 处，零调用**。

实际审计路径走 `project_tools.py:120-121`：

```python
self.output_root = Path(output_root or self.root_dir / "output").resolve()
```

由 `root_dir` 推导 → **安全**。

**结论**：`default_output_root()` 与 `RE0_OUTPUT_DIR` 均为**死代码/死变量**。它构成一个"看起来危险但从不执行"的误导项，建议后续 R3 删除或加注（登记 `B006R2-R02`）。

**（2）`v5_agent_api.py:231` 的 cwd 兜底。**

```python
root = _v5_state.get("root_dir") or os.getcwd()
```

`register_v5_blueprint()` 在 `:87` 无条件写入 `_v5_state["root_dir"]`，且它在 `app.py:115` 的**模块级**被调用。所以正常运行下 `root_dir` 恒存在，兜底分支**永不触发**。

但若有人**只 import 蓝图而不调 `register_v5_blueprint`**（测试场景常见），`root_dir` 缺失 → 走 `os.getcwd()` → 上传落到 cwd。**登记为 `B006R2-R03`（低危，仅测试场景）。**

### 2.4 A-02 结论

| 判断 | 状态 |
|---|---|
| 8 类可写路径的推导公式 | `STATIC_CONFIRMED`（含行号） |
| 是否依赖 cwd | `NO`（2 处死分支除外） |
| 是否依赖环境变量 | `NO`（`RE0_OUTPUT_DIR` 为死变量） |
| 隔离 worktree 内是否自动隔离 | **`DERIVED_YES`**：`__file__` 变 → `root` 变 → 八类路径全变 |
| 运行时实际落点 | **`RUNTIME_PENDING`**（须 G1 实跑后由文件存在性证明） |

> **必须区分的三件事**（按 §3.2 要求）：
> 1. **配置推导出的路径** —— 已 `STATIC_CONFIRMED`（上表）
> 2. **服务启动后实际打开的路径** —— `RUNTIME_PENDING`，**本批次无任何证据**
> 3. **只能静态确认的路径** —— 第 1/4/5/6/8 项属此类，第 2/3/7 项可由 health 一次调用触发验证

---

## 3. A-03 服务构造副作用与 health 完整调用链

### 3.1 构造即写入的两个类

**`_BaseStore.__init__`（`store.py:83-88`）**：

```python
self.db_path = self.root / "output" / "agent" / "agent_context.db"
self.db_path.parent.mkdir(parents=True, exist_ok=True)   # ← 构造即建目录
self._init_lock = threading.Lock()
self._ensure_schema()                                     # ← 构造即执行 DDL
```

**`TaskService.__init__`（`service.py:35-44`）**：

```python
self.files = files or FileStore(self.root)     # ← 触发 _BaseStore.__init__（mkdir + DDL）
self.tasks = tasks or TaskStore(self.root)     # ← 同上，同一个 db_path
self.executor = executor or TaskExecutor(max_workers=1)
self.worker_id = f"worker_{uuid.uuid4().hex[:12]}"
self._recover_stale()                           # ← 立即扫描并可能 UPDATE
```

**所以"创建 TaskService"这个动作本身就是一次写操作**：建目录 + 建表 + 可能的 UPDATE。

### 3.2 `_recover_stale()` 的实际行为（`service.py:46-84`）

| 项 | 实际逻辑 |
|---|---|
| 触发时机 | `TaskService.__init__` 内，**同步、无条件** |
| 扫描范围 | `self.tasks.list(limit=500)` |
| 候选状态 | `RUNNING` / `CREATED` / `PLANNING` |
| **前置过滤 1** | `worker == self.worker_id` → `continue`（本进程的任务不动） |
| **前置过滤 2** | `worker == ""` 且 `updated_at >= cutoff(now-30min)` → `continue`（可能是别的活进程） |
| 产物感知 | 调 `_artifact_state()`，区分 `manifest_ok` / `exists` / 都无，写不同 detail |
| 动作 | `tasks.update(status="INTERRUPTED", plan=...)` + `add_event("task_interrupted")` |
| **是否重跑工具** | **否**（注释明确"不重新执行任何工具"） |

**这是一个精细的、带进程归属判定的孤儿清理，不是"无条件全部标记"。** 本轮再次确认这一点（Batch005R 已修正过一次）。

### 3.3 `/api/v5/health` 完整调用链

```
GET /api/v5/health                                     v5_agent_api.py:312
 └─ layers = {flask_process, api_reachable}             :314-315
 └─ try:
     ├─ _get_task_service()                             :317
     │   ├─ _v5_state.get("task_service_provider")      :27
     │   │   └─ 由 app.py:115 注入 → 指向 app._get_task_service
     │   ├─ app._get_task_service()                     app.py:100-108
     │   │   └─ ProjectToolbox(root_dir=_PROJECT_ROOT)  app.py:107
     │   │       ├─ AuditLogger(output_root)            project_tools.py:129（仅构造 Path，不写）
     │   │       └─ _register_tools()                   project_tools.py:130（14 个 ToolSpec）
     │   │   └─ TaskService(_PROJECT_ROOT, registry)     app.py:108
     │   │       ├─ FileStore(root)  → mkdir + DDL      store.py:85-88
     │   │       ├─ TaskStore(root)  → mkdir + DDL      同上
     │   │       └─ _recover_stale() → 可能 UPDATE      service.py:44
     │   ├─ registry.specs() → len                      :318-319
     │   └─ layers[agent_core] = "ok"                   :320
 └─ except Exception:
     └─ layers[agent_core] = "degraded", reason=...     :328-330
 └─ return {"ok": True, "layers": layers}                :331   ← 注意：恒 200
```

### 3.4 health 的四个必须知道的事实

| # | 事实 | 依据 | 对 G1 的意义 |
|---|---|---|---|
| 1 | **health 是写操作**，不是只读探活 | 链路里有 `mkdir` + `executescript` + `_recover_stale` | 一次 health 就能证明 DB 落点——**这是第一阶段最有价值的靶点** |
| 2 | **恒返回 HTTP 200 + `ok: true`** | `:331` 在 except 之外 | 只看状态码会把"构造失败"当成功 |
| 3 | 构造失败时 `agent_core.status = "degraded"` | `:328-330` | **必须校验 `layers.agent_core.status == "ok"`，不能只看 200** |
| 4 | `ChatStore` **不被 health 触发** | `_get_chats()` 只在 chat 端点调用 | health 后 `_SCHEMA` 只建 **4 表**，不含 `chat_messages` |

### 3.5 A-03 结论

| 判断 | 状态 |
|---|---|
| health 会写盘 | `STATIC_CONFIRMED` |
| health 会触发 `_recover_stale` | `STATIC_CONFIRMED` |
| health 恒 200 | `STATIC_CONFIRMED` |
| health 触发的表数量 | **4 表**（`_SCHEMA`），不含 `chat_messages` |
| 实际 ORDER：先 mkdir 还是先 DDL | `STATIC_CONFIRMED`：`mkpath → mkdir → executescript` |
| `_recover_stale` 实际改动行数 | `RUNTIME_PENDING`（需真实数据） |

---

## 4. A-04 生产数据保护

### 4.1 本轮开始时的基线（2026-11-07 实测）

| 对象 | 大小 | SHA256 前缀 | 期望值 | 结果 |
|---|---|---|---|---|
| `output/agent/tasks.jsonl` | 48,167 B | `38ea250927a5` | `38ea250927a5` | **一致** |
| `output/agent/agent_context.db` | 503,808 B | `46805f36c421` | `46805f36c421` | **一致** |
| `src/ui/teeth_viewer_web.html` | 170,454 B | `c223d521f649` | `c223d521f649` | **一致** |
| `src/inference/predictor.py` | 97,803 B | `f8d6fd2997c1` | `f8d6fd2997c1` | **一致** |
| `output/agent/plans/*.json` | — | 198 个文件 | 198 | **一致** |

### 4.2 环境状态

| 项 | 实测 |
|---|---|
| `HEAD` | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`（未变） |
| `git status -- src/` | **空**（零改动） |
| worktree 数量 | **4 个**（`RE.0` / `phase1_1` / `phase1_2` / `stage05_langgraph`） |
| 新建隔离目录 | **无**（`D:\RE.0_v5_g1`、`D:\RE.0_v5_fault_injection` 均不存在） |
| 端口 8000/8021/8031 | **全部未监听** |
| 本轮 `pip` 调用 | **0 次** |
| 本轮服务启动 | **0 次** |
| 本轮测试执行 | **0 条** |

### 4.3 本轮唯一触碰生产数据的操作及其安全性

本轮执行了 4 次 SQLite 查询，全部为：

```python
sqlite3.connect('file:output/agent/agent_context.db?mode=ro', uri=True)
```

**`mode=ro` 是 SQLite 的只读打开标志**，任何写操作会直接抛 `OperationalError`，不是"约定不写"而是**引擎层拒绝**。

查询后重新核验哈希：`46805f36c421` **未变**（见 §4.1，该值是查询之后测的）。

> **一个必须说明的边界（本轮实测修正）**：`mode=ro` 无法阻止 SQLite 触碰 WAL 辅助文件。实测 `output/agent/` 目录：
>
> | 文件 | 大小 | mtime |
> |---|---|---|
> | `agent_context.db` | 503,808 B | Nov 6 17:52 |
> | `agent_context.db-shm` | 32,768 B | **Nov 7（本轮查询期间）** |
> | `agent_context.db-wal` | **0 B** | Nov 7 18:35 |
> | `tasks.jsonl` | 48,167 B | Nov 6 10:20 |
>
> **主库内容哈希未变（`46805f36c421`）**，`-wal` 为 0 字节（无未提交事务）。但 `-shm` 的 mtime 落在本轮查询时段，**不能排除只读连接触碰了共享内存索引**。
>
> **这构成对 G1 判据的一条修正**：post_stop 阶段不应要求 `-shm` 不存在（只读访问也会留下），只应要求 **`-wal` 为 0 或不存在**，且**主库内容哈希不变**。见 `g1_final_authorization_request.md` §3.3 P4。

---

## 5. G1 审批条件十项逐条结论

指令 §3.3 要求十项全部明确才可提交 G1 申请。

| # | 条件 | 结论 | 证据 |
|---|---|---|---|
| 1 | 隔离 worktree 路径明确 | **明确** | `D:\RE.0_v5_g1`（待 G1R-A1 创建） |
| 2 | 解释器路径明确 | **明确** | `D:\RE.0\.venv\Scripts\python.exe`，无路径污染（§1.1） |
| 3 | 项目根目录推导明确 | **明确** | 5 处全部 `__file__` 推导（§2.1） |
| 4 | 所有已知写入路径明确 | **明确** | 8 类路径含行号（§2.2） |
| 5 | health 调用链明确 | **明确** | 完整链路含副作用（§3.3） |
| 6 | 数据库实际落点有可验证方法 | **有** | health 后 `ls <ISO>/output/agent/agent_context.db` + `PRAGMA database_list` |
| 7 | before / after / post_stop 三阶段独立 | **是** | 见 `g1_final_authorization_request.md` §3 |
| 8 | Windows junction / reparse point 检查有方案 | **有** | 见下 §5.1 |
| 9 | 生产基线有明确记录 | **有** | §4.1（四文件 + plans 198） |
| 10 | 服务停止方式与端口释放检查明确 | **有** | PID 精确 kill + `netstat` 复检 |

**十项全部具备可执行条件。但第 1 项依赖于授权本身（先建 worktree 才能查它）。**

### 5.1 Windows junction 检查的可执行方案

指令要求"Windows junction / reparse point 检查具备执行方案"。`Path.is_symlink()` 在 Windows 上**对 junction 返回 False**（这是 Batch005R 的 `R2-J-04` 教训）。可行方案有二：

**方案一：`os.path.islink` + `os.stat` 的 reparse tag**

```python
import os, stat
def is_reparse(p: str) -> bool:
    st = os.lstat(p)
    return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
```

`st_file_attributes` 在 Windows 上可用，`FILE_ATTRIBUTE_REPARSE_POINT = 0x400`。**junction、symlink、mount point 全部带此标志。**

**方案二：`fsutil reparsepoint query`（需管理员？实测通常不需要读权限）**

推荐**方案一**（纯 Python，零依赖，无需提权），逐级检查 `<ISO>` 的每一层父目录。

### 5.2 无法静态证明、必须运行时验证的事项（不得伪造 PASS）

| # | 事项 | 为什么静态无法证明 |
|---|---|---|
| 1 | 进程实际打开的 DB 文件路径 | 只能由 `PRAGMA database_list` 或 `lsof` 等价手段运行时读 |
| 2 | `sys.path` 在真实启动后的最终顺序 | 受终端环境（`PYTHONPATH`）、`.pth`、启动方式共同影响 |
| 3 | `_recover_stale` 是否真的改了行 | 需对比 `tasks.status` 前后分布 |
| 4 | worktree 内是否缺资源导致启动失败 | 需真跑 |
| 5 | 端口 8031 能否绑定 | 需真跑 |

**这五项在 G1 报告中必须标 `RUNTIME_PENDING` 直到实跑，不得在申请阶段写"已验证"。**

---

## 6. 本报告新增风险

| ID | 风险 | 等级 | 依据 |
|---|---|---|---|
| `B006R2-R01` | `utils.paths` 双模块名并存（无害但违反单一身份） | 低 | §1.2 实测 `id` 不同 |
| `B006R2-R02` | `default_output_root()` / `RE0_OUTPUT_DIR` 为死代码，含相对路径，具误导性 | 低 | §2.3 |
| `B006R2-R03` | `v5_agent_api.py:231` cwd 兜底（测试场景可触发上传落错位置） | 低 | §2.3 |
| `B006R2-R04` | `paths.py:67-68` 隐式 `sys.path.insert` 构成单向棘轮 | **中** | §1.3 层面三 |
| `B006R2-R05` | health 恒 200，只看状态码会误判为健康 | **中** | §3.4 |

---

## 7. 本报告不证明的事

- **不证明隔离已生效** —— 全部结论是"静态推导 + 实验支撑"，隔离是否真的生效只有 G1R-A2 实跑能证明。
- **不证明 worktree 能启动** —— 见 `b005r03` 资源盘点与 `r3_test_isolation_plan.md`。
- **不证明生产数据在未来不会被写** —— 只证明"当前推理链指向正确落点"。

---

**报告状态：`READY_FOR_REVIEW`**
**核查方式：** 静态 + 实验 + 只读查询；**零服务启动、零代码修改、零测试执行**
