# B005R-01 运行时路径隔离审计

**批次**：`V5-BATCH-20261107-005R`｜**任务**：B005R-01
**权限**：R0 只读｜**本文件未启动任何服务、未创建任何目录**
**目标**：证明（或否证）「在隔离 worktree 内启动时，所有可写路径都指向隔离目录」
**方法**：逐模块读代码 + 反推路径表达式 + 标注决定因素
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 核心结论（先说结果）

> **决定运行时路径的是「加载了哪一份 `src/` 下的源码」，不是「当前工作目录」。**

四个独立的根路径推导点，全部基于 `__file__`，与 `cwd` 无关：

| 推导点 | 表达式 | 行号 | 结果 |
|---|---|---|---|
| `run.py` | `dirname(abspath(__file__))` | `run.py:20` | `<run.py 所在目录>` |
| `app.py` | `dirname³(abspath(__file__))` | `app.py:26-28` | `<app.py 上溯 3 级>` = 项目根 |
| `v5_agent_api.py` | `dirname³(abspath(__file__))` | `v5_agent_api.py:85-87` | 同上 |
| `paths.py` | `dirname²(abspath(__file__))` | `paths.py:15-17` | 同上 |

**推论（双向）**：

- ✅ 在 `D:/RE.0_v5_g1` 内执行 **该目录的** `run.py` → 全部路径落在 `D:/RE.0_v5_g1` → **隔离成立**
- ❌ 在 `D:/RE.0_v5_g1` 内执行 **`D:/RE.0/run.py`** → 全部路径落在 `D:/RE.0` → **写生产**

**因此「cd 到隔离目录」既不是充分条件，也不是必要条件。** 唯一判据是**被执行脚本的真实位置**。

---

## 2. 完整运行时路径表（12 类资源）

| # | 资源 | 代码中的路径表达式 | 行号 | 决定因素 | 可写 | 隔离时落点 |
|---|---|---|---|---|---|---|
| 1 | `PROJECT_ROOT` | `dirname(abspath(__file__))` @ run.py | `run.py:20` | run.py 位置 | — | `D:/RE.0_v5_g1` |
| 2 | `_PROJECT_ROOT` | `dirname³(abspath(__file__))` | `app.py:26-28` | app.py 位置 | — | 同上 |
| 3 | `_v5_state["root_dir"]` | 同 ② | `v5_agent_api.py:85-87` | v5_agent_api.py 位置 | — | 同上 |
| 4 | `ROOT_DIR` / `OUTPUT_DIR` | `dirname²(abspath(__file__))` + `/output` | `paths.py:15-17,62` | paths.py 位置 | **是** | `<ISO>/output/` |
| 5 | TaskService DB | `root/output/agent/agent_context.db` | `store.py:85` | `root_dir` 参数 | **是** | `<ISO>/output/agent/agent_context.db` |
| 6 | ChatStore DB | **同 ⑤（同一文件）** | `store.py:85`（`:402` 用同一 `self.db_path`） | 同上 | **是** | 同上 |
| 7 | `tasks.jsonl` | `root/output/agent/tasks.jsonl` | `taskstore.py:27` | `root_dir` 参数 | **是** | `<ISO>/output/agent/tasks.jsonl` |
| 8 | `plans/` | `root/output/agent/plans` | `planner.py:396-397` | `root_dir` 参数 | **是** | `<ISO>/output/agent/plans/` |
| 9 | `audit.jsonl` | `output_root/_agent/audit.jsonl`，其中 `output_root = root/output` | `audit.py:16`；`project_tools.py:120-121,129` | `ProjectToolbox.output_root` | **是** | `<ISO>/output/_agent/audit.jsonl` |
| 10 | 上传目录（V5） | `_PROJECT_ROOT/data/processed/agent_uploads` | `app.py:274-277` | `_PROJECT_ROOT` | **是** | `<ISO>/data/processed/agent_uploads/` |
| 11 | 上传目录（V4.3.1） | `root/data/processed/agent_uploads/v431/<token>/` | `upload.py:78-81` | `root_dir` 参数 | **是** | 同上 |
| 12 | 产物目录 | `OUTPUT_DIR/<sample>/` | `app.py:985,1007,1291`；`predictor.py:1711,1942` | `ROOT_DIR` | **是** | `<ISO>/output/<sample>/` |
| 13 | renders | `<sample_dir>/agent/renders/` | `render.py:442-444,569-571` | `manifest_dir` | **是** | `<ISO>/output/<sample>/agent/renders/` |
| 14 | reports | `<sample_dir>/agent/reports/` | `project_tools.py:565-567` | `sample_dir` | **是** | `<ISO>/output/<sample>/agent/reports/` |
| 15 | RAG 索引 | `root/data/processed/agent_rag/index.json` | `rag/index.py:31` | `root_dir` 参数 | **是** | `<ISO>/data/processed/agent_rag/` |
| 16 | 检索索引 | `root/data/processed/project_retrieval/index.json` | `retrieval/index.py:18` | `root_dir` 参数 | **是** | `<ISO>/data/processed/project_retrieval/` |
| 17 | 模型权重 | `ROOT_DIR/models/**` | `paths.py:55-57` | `ROOT_DIR` | **否（只读）** | `<ISO>/models/`（git 已含 3 个 `.pth`） |
| 18 | VLM 子进程 cwd | `PROJECT_ROOT` | `run.py:131-133` | run.py 位置 | 间接 | `<ISO>` |
| 19 | VLM 解释器 | **硬编码** `D:\RE.0_vlm_spike\.venv\Scripts\python.exe` | `run.py:82-84` | 硬编码 | — | **仍指向主仓外**（见 §4.3） |
| 20 | Agent 解释器默认值 | **硬编码** `D:\RE.0_agent\.venv\Scripts\python.exe` | `project_tools.py:123-124` | 硬编码（可被 `RE0_AGENT_PYTHON` 覆盖） | — | **仍指向主仓外**（见 §4.3） |

**结论**：**18/20 项跟随隔离目录；2 项（#19、#20）是外部 venv 硬编码，属「跨环境执行」而非「写生产数据」。**

---

## 3. 逐模块证据

### 3.1 `run.py`

```python
# run.py:20
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
# run.py:22-24
for _p in (PROJECT_ROOT, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)
```

→ `sys.path[0]` = 隔离目录 → 后续 `from server.app import ...` 加载**隔离目录的** `app.py`。

**关键**：`sys.path.insert(0, ...)` 是**插入**不是追加，所以即使主仓也在 `sys.path` 里（如通过 `PYTHONPATH`），**隔离目录优先**。

⚠ 但反过来：若 `PYTHONPATH` 含主仓且**先于** `run.py` 生效，`sys.modules` 里可能已有 `server.app`。这是**理论上**的污染路径，需在启动断言中检查 `PYTHONPATH`。

### 3.2 `app.py`

```python
# app.py:26-28
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))       # src/server
_SRC_DIR = os.path.dirname(_THIS_DIR)                        # src
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)                    # 项目根
```

→ 与 `run.py` 的 `PROJECT_ROOT` 在**同一 worktree 内必然相等**，但**推导路径不同**（一个从 run.py，一个从 app.py）。若两者不等，说明 `server.app` 被从**另一个 worktree** 导入——这是一个可用的自检点。

### 3.3 `v5_agent_api.py`

```python
# v5_agent_api.py:85-87（register_v5_blueprint 内）
root = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
_v5_state["root_dir"] = root
```

→ `ChatStore(root)`（`:42`）、`V5Agent(root_dir=...)`（`:51`）、`WorkspaceContext(root_dir=...)`（`:62`）全部用此 root。

**这是 ChatStore 的唯一 root 来源**，与 `app.py` 的 `_get_task_service` 无关——两条 root 链**独立推导**，若不一致会产生「TaskService 在 A、ChatStore 在 B」。

### 3.4 `paths.py`

```python
# paths.py:15-17
_this_dir = os.path.dirname(os.path.abspath(__file__))   # src/utils
SRC_DIR = os.path.normpath(os.path.join(_this_dir, ".."))  # src
ROOT_DIR = os.path.normpath(os.path.join(SRC_DIR, ".."))   # 项目根
# paths.py:62
OUTPUT_DIR = os.path.join(ROOT_DIR, "output")
```

→ `OUTPUT_DIR` 被 `app.py:1317`（`create_app` 的 `makedirs`）与 `predictor.py` 使用。

### 3.5 唯一使用相对路径的位置（不在 Web 链路）

```python
# cli.py:28
default=os.path.join("data", "processed", "agent_chat", "memory.json")
```

→ **相对 cwd**。但 `cli.py` 是命令行入口（`python -m src.agent.cli chat`），**不在 Flask 服务链路**。G1 不涉及。

```python
# audit.py:45-47
def default_output_root() -> Path:
    return Path(os.environ.get("RE0_OUTPUT_DIR", "output"))
```

→ 也返回相对路径，但 **`default_output_root()` 全仓零调用**（实测 `grep -rn "default_output_root" src/` 仅定义处 1 命中）。**实际不生效**。

> `RE0_OUTPUT_DIR` 因此是**死配置**：文档里写着可重定向审计目录，实际代码从不读它。

---

## 4. 三个必须写进 G1 前置的风险

### 4.1 `TaskService` 与 `ChatStore` 的 root 来自两条独立链

| 组件 | root 来源 | 构造时机 |
|---|---|---|
| `TaskService` | `app.py:108-110` `_PROJECT_ROOT` | `_get_task_service()` 首次调用 |
| `ChatStore` | `v5_agent_api.py:85-87` `_v5_state["root_dir"]` | `_get_chats()` 首次调用 |

正常情况二者相等（同一 worktree 推导）。但**若 `server.app` 与 `src.server.app` 被同时导入**（模块名不同 → 两个模块对象 → 两个 `app`、两套 `_v5_state`），则可能出现一个用隔离 root、一个用主仓 root。

**触发条件**：`run.py` 用 `from server.app import ...`（模块名 `server.app`）；若另有代码 `from src.server.app import ...`（模块名 `src.server.app`），两者**并存**。

**处置**：G1 启动断言中增加「`server.app.__file__` 与 `src.server.app.__file__`（若两者皆在 `sys.modules`）必须相同」检查。

### 4.2 `run.py` 的 venv 回落是硬编码

```python
# run.py:35-40
def _project_venv_python() -> str:
    local = os.path.join(PROJECT_ROOT, ".venv", "Scripts", "python.exe")
    if os.path.isfile(local):
        return local
    return r"D:\RE.0\.venv\Scripts\python.exe"     # ← 硬编码主仓
```

隔离 worktree **没有 `.venv`**（`.gitignore:21`）→ 一定回落到 `D:\RE.0\.venv`。

**影响**：G1 会用**主仓的解释器**运行隔离代码。这本身不写生产数据（路径由 `__file__` 决定），但意味着：

- 依赖版本与主仓一致（好事）；
- 若主仓 venv 里装了会「按 cwd 找文件」的库，存在间接风险（低）。

**处置**：接受此行为，但在启动断言中**记录实际 `sys.executable`**，并在报告中明示「G1 使用主仓 venv，非独立 venv」。

### 4.3 两个外部 venv 硬编码

```python
# run.py:82-84
VLM_PYTHON = os.environ.get("RE0_VLM_PYTHON",
                            r"D:\RE.0_vlm_spike\.venv\Scripts\python.exe")
# project_tools.py:123-124
default_python = os.environ.get("RE0_AGENT_PYTHON",
                                r"D:\RE.0_agent\.venv\Scripts\python.exe")
```

**后果**：

| 项 | 若该 venv 存在 | 若不存在 |
|---|---|---|
| VLM 服务 | `subprocess.Popen(cwd=PROJECT_ROOT)` 启动**外部进程** | `[WARN] VLM 环境不存在`，回退规则版 |
| Agent 工具子进程 | 用**外部解释器**执行工具代码 | 相应工具报错 |

**处置**：G1 启动前**必须设 `RE0_VLM_AUTOSTART=0`**，避免拉起外部 VLM 进程（该进程会写 `data/processed/` 下的缓存，且其路径行为未审计）。`RE0_AGENT_PYTHON` 在 G1 不触发（不调用工具）。

---

## 5. 是否「所有可写路径都指向隔离目录」——结论

| 判据 | 结论 |
|---|---|
| 18 项派生路径 | ✅ 全部跟随 `__file__` |
| 2 项外部 venv | ⚠ 不写项目数据，但跨环境执行 |
| 唯一 cwd 依赖（`cli.py:28`） | ✅ 不在 Web 链路 |
| 死配置 `RE0_OUTPUT_DIR` | ✅ 无实际影响 |
| 符号链接 | ⚠ **未检查**——worktree 目录本身可能是链接（需启动断言 L3） |

**结论：代码层面「路径跟随 `__file__`」成立，因此隔离方案在技术上可行；但必须满足三个附加条件：**

1. 执行**隔离 worktree 内的** `run.py`（不是主仓的）；
2. 启动前设 `RE0_VLM_AUTOSTART=0`；
3. 启动断言覆盖：`sys.executable` 记录、`server.app` vs `src.server.app` 一致性、`PYTHONPATH` 检查、路径链符号链接检查。

---

## 6. 本文件不能证明的事

| 事项 | 为什么不能 |
|---|---|
| 隔离启动后**实际**没有写生产 | 需真实启动 + 前后哈希比对（G1-A2） |
| `server.app` / `src.server.app` 是否真会重复 | 需实际 `sys.modules` 检查（运行时） |
| worktree 目录是否为符号链接 | 需 `os.path.islink` 实测（G1-A1 后） |
| `TaskService` 首次构造是否真的只在请求时 | 静态读码推断，需运行时确认 |

**因此本文件是「静态可行性证明」，不是「隔离有效性证明」。后者只能由 G1 第一阶段给出。**

---

## 7. 状态

| 项 | 状态 |
|---|---|
| 审计方式 | 逐模块读码 + 行号标注 |
| 覆盖资源 | 20 项（12 类可写 + 2 项外部 venv + 6 项只读/派生） |
| 是否已启动服务 | **否** |
| 是否已创建目录 | **否** |
| 是否构成 G1 通过 | **否** |
| 当前 | `READY_FOR_USER_REVIEW` |
