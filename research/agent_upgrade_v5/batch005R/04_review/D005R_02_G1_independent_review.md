# D005R-02 G1 方案独立审查

**批次**：`V5-BATCH-20261107-005R`｜**任务**：D005R-02
**权限**：R0 只读 + R1 文档｜**审查对象**：`B005R_01`~`B005R_05`（5 份）
**审查立场**：逐条回源码取证；重点找「会让验收结论失真」的判据缺陷
**状态**：`READY_FOR_USER_REVIEW`

---

## 0. 审查结论（先说）

| 项 | 结果 |
|---|---|
| 审查项 | 10 项（按指令） |
| 发现问题 | **11 项**（`G1-J-01`~`G1-J-11`） |
| 其中**高**（会导致验收结论错误） | **2 项**（`G1-J-01/02`） |
| 中 | **6 项**（`G1-J-03/04/05/07/09/11`） |
| 低 | **3 项**（`G1-J-06/08/10`） |
| 已回补修正 | **3 项**（`G1-J-01/02/03`） |
| 待修正 | **6 项**（`G1-J-04/05/06/07/09/11`） |
| 记录即可 | **2 项**（`G1-J-08/10`） |
| G1 第一阶段是否可批 | **可批**，前提是接受 §11 的 6 项待修正项 |

> **口径校验**：严重度 2+6+3 = 11 ✓；处置状态 3+6+2 = 11 ✓。本节与 §11 汇总表逐行对应。

---

## 1. PROJECT_ROOT 真实来源

### 1.1 核对

| 推导点 | 表达式 | 行号 | 实测结论 |
|---|---|---|---|
| `run.py` | `dirname(abspath(__file__))` | `run.py:20` | ✅ 与 `B005R_01` 一致 |
| `app.py` | `dirname³(abspath(__file__))` | `app.py:26-28` | ✅ 一致 |
| `v5_agent_api.py` | `dirname³(abspath(__file__))` | `v5_agent_api.py:85-87` | ✅ 一致 |
| `paths.py` | `dirname²(abspath(__file__))` | `paths.py:15-17` | ✅ 一致 |

**判定：`PASS`**。四个推导点全部基于 `__file__`，与 `cwd` 无关。`B005R_01 §1` 的核心结论成立。

### 1.2 但发现 `G1-J-05`（中，**待修正**）：preflight 会加载 torch

`B005R_04 §3` 的伪代码：

```python
import src.server.app as _app
import src.utils.paths as _paths
```

**问题**：`app.py:31-38` 在**模块级**执行 `from inference.predictor import (...)`，而 `predictor.py:15` 是 `import torch`。

→ `import src.server.app` 会**连带加载 torch**（Windows 上通常 3~10 秒，首次更久）。

**后果**：preflight 变慢 3~10 秒；且若 torch 加载失败（DLL 缺失等），**preflight 会因为与被检查目标无关的原因失败**。

**建议修正**：preflight 不 import `app`，改为**纯路径复算**：

```python
app_file = ISO / "src" / "server" / "app.py"
assert app_file.is_file()
project_root = app_file.parent.parent.parent          # src/server → src → 根
assert project_root.resolve() == ISO.resolve()
```

这与 `app.py:26-28` 的推导**完全同构**，但零 import 开销、零依赖副作用。

> 运行时一致性（`_v5_state["root_dir"]` 是否等于 ISO）应由**服务启动后的 health 响应 + DB 落点**来验证，而不是在 preflight 里 import 整个应用。**静态检查与运行时检查应分工，不要用运行时手段做静态检查。**

---

## 2. TaskService 实际数据库路径

### 2.1 核对

| 项 | 值 | 行号 |
|---|---|---|
| `TaskService.__init__` | `self.root = Path(root_dir).resolve()` | `service.py:37` |
| `tasks` 存储 | `TaskStore(self.root)` | `service.py:40` |
| `TaskStore` 路径 | `Path(root_dir)/"output"/"agent"/"tasks.jsonl"` | `taskstore.py:27` |
| DB 路径 | `self.root/"output"/"agent"/"agent_context.db"` | `store.py:85` |
| 建目录 | `db_path.parent.mkdir(parents=True, exist_ok=True)` | `store.py:86` |

**判定：`PASS`**。`B005R_01` 表第 5 项准确。

### 2.2 但发现 `G1-J-03`（中，**已回补**）：`_ensure_schema` 对旧库会 ALTER

```python
# store.py:106-116
connection.executescript(_SCHEMA)                       # 4 表（IF NOT EXISTS）
columns = {...PRAGMA table_info(tasks)...}
if "worker_id" not in columns:
    connection.execute("ALTER TABLE tasks ADD COLUMN worker_id ...")
```

**这是 `P0-R1` 的机制之一**：即使只是"打开看看"，V4.3.1 旧库也会被 `ALTER`。

**B 线 5 份文档均未提及此点**——`B005R_01` 只说 `executescript`，没说 `ALTER`。

**已回补**：`B005R_05 §1.3.2`。

**为什么这条重要**：它把「不能连生产库只读打开」从「经验建议」升级为「代码事实」——SQLite 没有"只读打开但不迁移"的安全模式，任何 `TaskService(PROJECT_ROOT)` 都会写。

---

## 3. ChatStore 实际数据库路径

### 3.1 核对

| 项 | 值 | 行号 |
|---|---|---|
| DB 路径 | `self.root/"output"/"agent"/"agent_context.db"`（**与 TaskService 同一文件**） | `store.py:85` |
| 建表 | `executescript(_CHAT_SCHEMA)` → `chat_messages` | `store.py:402-406` |
| root 来源 | `_v5_state["root_dir"]` ← `register_v5_blueprint` | `v5_agent_api.py:41,85-87` |
| 触发时机 | `_get_chats()`，需 `/api/v5/sessions` 等接口 | `v5_agent_api.py:38-43` |

**判定：`PASS`**。`B005R_01` 表第 6 项准确（同文件、不同 schema）。

### 3.2 发现 `G1-J-02`（高，**已回补**）：表数量判据错误

`B005R_05 §1.4` P-08 原文：

> DB 结构正确 | `sqlite3 <db> ".tables"` | 含 `tasks`、`task_events` 等（**≥5 表**）

**错误**：`_SCHEMA` 只有 **4 张表**：

| schema | 表 | 谁执行 |
|---|---|---|
| `_SCHEMA`（`store.py:22-75`） | `files`、`conversations`、`tasks`、`task_events` | `_BaseStore._ensure_schema()` |
| `_CHAT_SCHEMA`（`store.py:360-378`） | `chat_messages` | **仅** `ChatStore.__init__` |

health 只触发 `_get_task_service()` → `TaskService` → **只建 4 表**。
`chat_messages` **不会存在**，因为 `ChatStore` 未被构造。

**后果**：若按「≥5 表」断言，第一阶段**必然误判失败**，然后被误读为「隔离有问题」。

**已回补**：P-08 改为「**恰好 4 表**，且 `chat_messages` 不存在」。

**这个修正反而让判据更强**：`chat_messages` 不存在 = 「ChatStore 未被误构造」的正面证据，比"表数量够"更有信息量。

---

## 4. tasks.jsonl 路径

### 4.1 核对

| 项 | 值 | 行号 |
|---|---|---|
| 路径 | `Path(root_dir)/"output"/"agent"/"tasks.jsonl"` | `taskstore.py:27` |
| 建目录 | `path.parent.mkdir(parents=True, exist_ok=True)` | `taskstore.py:63` |
| 写入时机 | `TaskStore.create()` / `update()` | `taskstore.py:63` 附近 |

**判定：`PASS`**。

**补充**：`tasks.jsonl` **只在 `create_task` 时才有内容**。第一阶段只调 health（不建任务）→ `tasks.jsonl` **可能根本不存在**。

`B005R_04` 的 E05 断言「`<ISO>/output/agent/tasks.jsonl` 必须不存在」——**这在 `before` 阶段成立，在 `after` 阶段也成立**（因为没建任务）。但如果后续加了 `/api/v5/chat` 探测，就会存在。

**记录：`G1-J-06`（低）**——建议在 `after` 阶段改为「若存在则记录行数，不判失败」。

---

## 5. plans 路径

### 5.1 核对

| 项 | 值 | 行号 |
|---|---|---|
| 路径 | `Path(root_dir)/"output"/"agent"/"plans"` | `planner.py:396` |
| 建目录 | `out_dir.mkdir(parents=True, exist_ok=True)` | `planner.py:397` |

**判定：`PASS`**。`B005R_01` 表第 8 项准确。

**补充**：`plans/` 只在**生成计划**时创建。第一阶段不生成计划 → 不存在。同 `G1-J-06` 的处理。

---

## 6. 日志路径

### 6.1 核对

| 项 | 值 | 行号 |
|---|---|---|
| `AuditLogger.__init__` | `self.path = Path(output_root)/"_agent"/"audit.jsonl"` | `audit.py:16` |
| `output_root` 来源 | `ProjectToolbox.output_root = Path(output_root or root_dir/"output").resolve()` | `project_tools.py:120-121` |
| 实例化点 | `ToolRegistry(audit_logger=AuditLogger(self.output_root))` | `project_tools.py:129` |
| 建目录 | `self.path.parent.mkdir(parents=True, exist_ok=True)` | `audit.py:33` |

→ 实际路径 `<ISO>/output/_agent/audit.jsonl`。**判定：`PASS`**。

### 6.2 发现 `G1-J-04`（中，**待修正**）：`RE0_OUTPUT_DIR` 的误导性仍然存在

`B005R_01 §3.5` 已正确指出 `default_output_root()` **零调用**。但：

`audit.py:45-47` 的函数仍在，且名字叫 `default_output_root`，会让人以为"审计目录可配置"。

**建议**：在 `B005R_04` 的 preflight 中增加一条**阴性断言**：

```python
# 确认 RE0_OUTPUT_DIR 未设置（设了也没用，但设了说明有人误以为它能生效）
if "RE0_OUTPUT_DIR" in os.environ:
    print("[WARN] RE0_OUTPUT_DIR 已设置但代码零调用，本值无效")
```

这不是失败条件，是**防止有人用错配置项**的提示。

---

## 7. 产物路径

### 7.1 核对

| 项 | 值 | 行号 |
|---|---|---|
| `OUTPUT_DIR` | `ROOT_DIR/output` | `paths.py:62` |
| `create_app` 建目录 | `os.makedirs(OUTPUT_DIR, exist_ok=True)` | `app.py:1317` |
| 病例目录 | `OUTPUT_DIR/<sample>/` | `app.py:985,1007,1291` |
| renders | `<sample_dir>/agent/renders` | `render.py:442-444` |
| reports | `<sample_dir>/agent/reports` | `project_tools.py:565-567` |

**判定：`PASS`**。

### 7.2 但发现 `G1-J-09`（中，**待修正**）：第二阶段的基线不能复用第一阶段

`B005R_05 §1.4` 的 N-03：

> `<ISO>/data/raw/` **不存在** | 证明未复制病例

这是**第一阶段**的断言。第二阶段 `G1R-A4` 会复制病例到 `output/<case>/`，但**不复制 `data/raw/`**（指令明确"不含 output/agent/"，而 raw 是另一回事）。

**问题**：`B005R_05` 未定义第二阶段的 preflight 基线。若第二阶段直接复用 `P-05`（DB 必须不存在），会**必然失败**（第一阶段已创建）。

**建议修正**：为第二阶段定义独立基线：

| 断言 | 第一阶段 | 第二阶段 |
|---|---|---|
| DB 必须不存在 | ✅ | ❌ 应改为「DB 哈希与第一阶段结束后一致」 |
| `data/raw/` 不存在 | ✅ | ⚠ 取决于 `G1R-A4` 的复制范围 |
| `output/agent/` 表数 | 恰好 4 | 恰好 4（不变） |
| 生产哈希 | 不变 | 不变 |

---

## 8. 8031 真实监听配置

### 8.1 核对

| 项 | 实测 | 判定 |
|---|---|---|
| `run.py:74` `PORT = 8000` | ✅ 硬编码 | `B005R_02` 结论正确 |
| `run.py:200` `app.run(port=PORT)` | ✅ | — |
| `app.py:1339` `app.run(port=8000)` | ✅ 另一处硬编码 | B 线已指出 |
| `RE0_*` 全集无 `PORT` | ✅ 实测 12 个变量 | 结论正确 |
| `RE0_ENTRY_URL` 只影响 `open_browser` | ✅ | 结论正确 |
| 前端用 `window.location.origin` | ✅ `api_client.js:7` | 结论正确 |

**判定：`PASS`**。`B005R_02` 的因果链完全成立。

### 8.2 但发现 `G1-J-07`（中，**待修正**）：方案 3 的 `sys.path` 用法不够稳

`B005R_02 §3` 方案 3：

```bash
python -c "
import os, sys
sys.path.insert(0, os.getcwd())
from src.server.app import create_app
..."
```

**问题**：`os.getcwd()` 依赖 cwd。虽然 preflight 已检查 cwd == ISO，但**启动脚本自身应自证**，不应依赖外部检查。

**建议修正**：

```python
import sys
sys.path.insert(0, r"D:/RE0_v5_g1")   # 显式绝对路径，与 cwd 无关
import os
os.chdir(r"D:/RE0_v5_g1")             # 若确有 cwd 依赖，显式切换
from src.server.app import create_app
create_app().run(host="127.0.0.1", port=8031, debug=False, use_reloader=False)
```

**更好的做法**：写成一个小 `.py` 文件放在隔离目录（如 `<ISO>/g1_start.py`），而不是 `python -c`。理由：`-c` 的参数在 Windows cmd/PowerShell 下有引号转义问题，且不可 diff、不可版本化。

> 这属于「执行脚本形态」建议，不改任何主仓代码，仍在 R2 范围内。

### 8.3 发现 `G1-J-08`（低，记录）：`--host 127.0.0.1` 与 headless 验收

若第二阶段用 headless 浏览器（同一台机器），`127.0.0.1` 足够。
若用远程/容器访问，则需 `0.0.0.0`。当前场景是本机，`127.0.0.1` 正确且更安全。

---

## 9. worktree 资源完整性

### 9.1 核对

| 项 | `B005R_03` 声称 | 实测 | 判定 |
|---|---|---|---|
| `src/` tracked | 112 | ✅ 112 | 一致 |
| `scripts/` tracked | 29 | ✅ 29 | 一致 |
| `models/` tracked | 3 | ✅ 3（1.2M + 22M + 22M） | 一致 |
| `data/llm_sft` tracked | 5 | ✅ 5 | 一致 |
| `src/ui/` tracked | 11 | ✅ 11 | 一致 |
| `.venv` tracked | 0 | ✅ 0 | 一致 |
| `.gitignore` 排除 `output/` / `data/raw` / `data/processed` | — | ✅ 第 2/4/6 行 | 一致 |

**判定：`PASS`**。`B005R_03` 的「资源自足」结论成立。

### 9.2 但发现 `G1-J-10`（低，记录）：`data/llm_sft` 只有 5 文件

`git ls-files data/` 共 11 个，其中 `data/llm_sft` 5 个、其余 6 个在其他子目录。

若某代码路径要构建 RAG 索引（`rag/index.py:31` → `data/processed/agent_rag/index.json`），可能需要更多语料。但：
- RAG 是 lazy 的；
- G1 第一阶段只调 health，不触发 RAG；
- 第二阶段若不调工具，也不触发。

**记录即可，不影响 G1。**

---

## 10. 生产数据保护

### 10.1 核对

| 保护项 | `B005R_04` 断言 | 是否充分 |
|---|---|---|
| 四文件哈希 | E10（启动前 + 启动后） | ✅ |
| plans 计数 | E10 | ✅ |
| 端口 8000 无监听 | E09 | ✅（防误连） |
| 路径越界 | E04~E08 | ✅ |
| 符号链接 | 未提 | ⚠ 见 §11 |

**判定：`CONDITIONAL`**。

### 10.2 发现 `G1-J-11`（中，记录）：preflight 未含符号链接检查

`B005R_04` 的 E01~E10 中，**没有一项检查 worktree 目录本身是否为符号链接/junction**。

而 `A005R_04` 的 L0（本批次新增）正是为此设计的。

**建议**：在 `B005R_04` 增加 E11：

```python
if ISO.is_symlink():
    die(11, f"隔离根是符号链接: {ISO}")
# 且检查 ISO 的每一级祖先
```

**为什么重要**：若 `D:/RE.0_v5_g1` 是 junction 指向 `D:/RE.0`，则：
- E01（cwd）通过（cwd 就是那个路径）
- E04（PROJECT_ROOT）通过（`__file__` 解析后是 `D:/RE.0`，与 ISO.resolve() 相同）
- E05~E08（路径）通过（都在 `D:/RE.0` 下，也在 `ISO.resolve()` == `D:/RE.0` 下）
- **E10 会失败**（生产哈希会变）—— 但这是**事后**才发现

加上 E11 就能**在启动前拦截**。

---

## 11. 发现汇总

| ID | 发现 | 严重度 | 状态 |
|---|---|---|---|
| `G1-J-01` | P-06 只看 200 不够，需校验 `agent_core.status == "ok"` | **高** | ✅ 已回补 |
| `G1-J-02` | P-08 表数 ≥5 错误，实际恰好 4 表 | **高** | ✅ 已回补 |
| `G1-J-03` | `_ensure_schema` 对旧库会 ALTER（P0-R1 机制） | 中 | ✅ 已回补 |
| `G1-J-04` | `RE0_OUTPUT_DIR` 误导性仍在，建议加阴性提示 | 中 | **待修正** |
| `G1-J-05` | preflight import `app` 会加载 torch（慢 + 无关失败风险） | 中 | **待修正** |
| `G1-J-06` | `tasks.jsonl`/`plans/` 在 after 阶段可能不存在，断言需分阶段 | 低 | **待修正** |
| `G1-J-07` | 方案 3 用 `os.getcwd()` 不稳，建议改独立 `.py` | 中 | **待修正** |
| `G1-J-08` | `127.0.0.1` 与 headless 的适配 | 低 | 记录（当前正确） |
| `G1-J-09` | 第二阶段不能复用第一阶段基线 | 中 | **待修正** |
| `G1-J-10` | `data/llm_sft` 仅 5 tracked | 低 | 记录（不影响） |
| `G1-J-11` | preflight 缺符号链接检查（E11） | 中 | **待修正** |

**统计：11 项，高 2、中 6、低 3；已回补 3，待修正 6，记录 2。3+6+2 = 11，与表头一致。**

---

## 12. 十项审查结论表

| # | 审查项 | 结论 | 关键问题 |
|---|---|---|---|
| 1 | PROJECT_ROOT 真实来源 | **`PASS`** | 四个推导点全部 `__file__` 派生；但 preflight 不应 import 整个 app（`G1-J-05`） |
| 2 | TaskService DB 路径 | **`PASS`** | 路径准确；`_ensure_schema` 的 ALTER 已补（`G1-J-03`） |
| 3 | ChatStore DB 路径 | **`PASS`** | 同文件不同 schema；表数判据已修正（`G1-J-02`） |
| 4 | tasks.jsonl 路径 | **`PASS`** | 断言需分阶段（`G1-J-06`） |
| 5 | plans 路径 | **`PASS`** | 同上 |
| 6 | 日志路径 | `CONDITIONAL` | `RE0_OUTPUT_DIR` 误导（`G1-J-04`） |
| 7 | 产物路径 | `CONDITIONAL` | 第二阶段基线未定义（`G1-J-09`） |
| 8 | 8031 真实监听 | **`PASS`** | 硬编码结论确证；启动脚本形态待优化（`G1-J-07`） |
| 9 | worktree 资源完整性 | **`PASS`** | 全部实测一致 |
| 10 | 生产数据保护 | `CONDITIONAL` | 缺符号链接前置拦截（`G1-J-11`） |

---

## 13. 审查结论

| 项 | 结论 |
|---|---|
| 隔离在技术上是否可行 | **是**（路径全部 `__file__` 派生，worktree 资源自足） |
| 8031 是否可零改动实现 | **是**（方案 3），但启动脚本形态需改 |
| 是否有「假隔离」风险 | **有 1 处**：worktree 本身是 junction（`G1-J-11`） |
| 判据是否有会导致误判的缺陷 | **有 2 处**（`G1-J-01` 只看 200、`G1-J-02` 表数），**均已回补** |
| 第一阶段是否可批 | **可批**，建议先补 `G1-J-05`/`G1-J-07`/`G1-J-11` 三项再执行 |
| 是否可宣称 G1 通过 | **否**（第一阶段只证隔离，第二阶段 4 项必败） |

**审查人意见：B 线的路径分析是本批次质量最高的部分——四个推导点、12 类资源、行号齐全，且结论（`__file__` 而非 cwd）是决定性的。但它有两处判据错误（表数、只看 200），这两处如果没被拦住，会让第一阶段「假失败」或「假成功」。**
