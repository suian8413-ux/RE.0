# D20 · 隔离环境与测试计划

**文档编号**：D20
**所属工作包**：WP-H（隔离环境与测试计划）
**对应计划书条款**：§11（隔离环境）、§12.2 第 12 条（「隔离环境含全部十项材料」）
**核验时间**：基线 `HEAD 83c2897`

---

## §0 结论摘要

1. **`RE0_OUTPUT_DIR` 是一个陷阱变量**。它看起来能把输出目录指向隔离位置，但全仓**只有 1 个使用点**：`src/agent/io/audit.py:47`（审计日志路径）。**它不影响 `OUTPUT_DIR`**（`paths.py:62` 硬编码为 `ROOT_DIR/output`），**也不影响 `db_path`**（`store.py:85` 硬编码为 `root/output/agent/agent_context.db`）。

2. **`ROOT_DIR` 由文件位置动态推算**（`paths.py:16-18`：从 `src/utils/` 向上两级）。**这意味着隔离的唯一可靠方式是「换目录」，即 worktree**，而不是「换环境变量」。

3. **`requirements.txt` 无版本锁定**：33 行全部使用 `>=`，无一处 `==`。**隔离环境无法复现生产的依赖组合**。这是本轮发现的环境一致性问题，等级 P2。

4. **`.venv-1` 只有 4 个包**（`.venv` 有 80 个）。按 `M1P-D01` 的裁定要建「独立 V5 venv」，**不能复用 `.venv-1`**——它是个未完成的空壳。

5. **12 个 `RE0_` 环境变量**中，只有 3 个与隔离相关（`RE0_SEG_TIMEOUT`、`RE0_VLM_PORT`、`RE0_AGENT_PYTHON`），其余要么影响 VLM（隔离时应禁用），要么是**陷阱**（`RE0_OUTPUT_DIR`）。

6. **端口只有两个**：8000（Flask）、8010（VLM）。隔离环境应用 18000/18010，并在启动前断言原端口无监听（防止误连生产）。

7. **生产数据的唯一权威位置是 `D:/RE.0/output/`**（含 `agent_context.db`、`plans/*.json`、`tasks.jsonl`、全部病例目录）。隔离环境下这些路径**必须全部落在 worktree 内**，且必须能证明「生产目录的文件哈希未变」。

---

## §1 十项材料清单

| # | 材料 | 内容 | 本项目的具体值 | 状态 |
|---|---|---|---|---|
| 1 | 独立工作目录 | git worktree | `D:/RE.0_v5_m2`（**新建**，基于 `83c2897`） | 待建 |
| 2 | 独立 Python 解释器 | 独立 venv | `D:/RE.0_v5_m2/.venv-v5`（**新建**） | 待建 |
| 3 | 依赖清单与锁定 | `requirements.txt` + 锁定文件 | 现有 `requirements.txt`（33 行，**全 `>=`**）→ 需生成 `requirements.lock` | **缺失** |
| 4 | 独立输出目录 | `output/` 落在 worktree 内 | `<worktree>/output/`（`ROOT_DIR` 自动跟随） | ✅ 自动 |
| 5 | 独立数据库 | `agent_context.db` 落在 worktree 内 | `<worktree>/output/agent/agent_context.db` | ✅ 自动 |
| 6 | 独立端口 | Flask / VLM | 18000 / 18010（原 8000 / 8010） | 待配置 |
| 7 | 环境变量清单 | 12 个 `RE0_*` 的隔离值 | 见 §2.2 | 待配置 |
| 8 | `sys.path` 隔离 | 只导入 worktree 内的模块 | 见 §2.1 | 待验证 |
| 9 | 配置隔离 | 不引用生产配置 | 见 §2.7 | 待验证 |
| 10 | 测试数据与夹具 | 合成 fixture，不读生产病例 | 见 §3.3 | 待建 |

**缺失项 2 项**：材料 3（版本锁定）、材料 10（测试夹具）。**这两项必须在隔离环境搭建时补齐。**

---

## §2 七项检查

### 2.1 `sys.path` 检查

**为什么重要**：`app.py:29` 显式插入了两个路径：

```python
for _p in (_PROJECT_ROOT, _SRC_DIR):
```

若 `_PROJECT_ROOT` 解析到生产目录，即使从 worktree 启动，也会导入生产的模块。

**`_PROJECT_ROOT` 的推算方式**（`app.py:28`）：

```python
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
```

`_SRC_DIR` 来自 `app.py` 自身位置（`src/server/app.py` → `src`）。**因此从 worktree 运行时，`_PROJECT_ROOT` 自动指向 worktree。** ✅

**但 `paths.py` 的推算方式不同**（`paths.py:16-18`）：

```python
_this_dir = os.path.dirname(os.path.abspath(__file__))   # <root>/src/utils
SRC_DIR = os.path.normpath(os.path.join(_this_dir, ".."))  # <root>/src
ROOT_DIR = os.path.normpath(os.path.join(SRC_DIR, ".."))   # <root>
```

**同样自动跟随**。✅

**唯一风险**：若 `sys.path` 里**同时存在**生产和 worktree 的路径（例如从生产目录启动但 `cd` 到 worktree），Python 会按 `sys.path` 顺序选第一个。**必须用以下命令验证**：

```bash
# 检查 1：导入的模块来自 worktree
cd D:/RE.0_v5_m2 && .venv-v5/Scripts/python.exe -c "
import src.utils.paths as p, src.server.app as a
print('paths.ROOT_DIR =', p.ROOT_DIR)
print('app.__file__  =', a.__file__)
assert 'RE.0_v5_m2' in p.ROOT_DIR, 'ROOT_DIR 未指向 worktree'
assert 'RE.0_v5_m2' in a.__file__, 'app 模块未从 worktree 导入'
print('OK')
"
```

**预期输出**：
```
paths.ROOT_DIR = D:\RE.0_v5_m2
app.__file__  = D:\RE.0_v5_m2\src\server\app.py
OK
```

**若断言失败，隔离环境不成立，测试结果无效。**

### 2.2 环境变量清单（12 个 `RE0_*`）

| 变量 | 生产值 | 隔离值 | 作用 | 隔离要点 |
|---|---|---|---|---|
| `RE0_OUTPUT_DIR` | 未设置（默认 `output`） | **不要设置** | **只影响审计日志**（`audit.py:47`） | ⚠️ **陷阱**：设置它不会隔离 `output/`，只会让审计日志跑到别处 |
| `RE0_AGENT_PYTHON` | `D:\RE.0_agent\.venv\Scripts\python.exe` | **必须设置**为 worktree 的 venv | 渲染脚本的解释器（`project_tools.py:124`） | 否则渲染会用生产环境 |
| `RE0_SEG_TIMEOUT` | 未设置（默认 900） | **建议设 60**（测试用） | 分割超时 | 缩短以加快失败测试 |
| `RE0_VLM_PORT` | 未设置（默认 8010） | **设 18010** | VLM 服务端口 | 避免与生产冲突 |
| `RE0_VLM_URL` | 未设置 | **留空**（禁用 VLM） | 外部 VLM 地址 | 隔离测试不应调 VLM |
| `RE0_VLM_AUTOSTART` | 未设置 | **设 0**（禁用） | 自动启动 VLM | 避免拉起子进程 |
| `RE0_VLM_MODEL` | 未设置 | **不设置** | VLM 模型路径 | — |
| `RE0_VLM_PYTHON` | 未设置 | **不设置** | VLM 解释器 | — |
| `RE0_VLM_QUANTIZE` | 未设置 | **不设置** | 量化方式 | — |
| `RE0_VLM_MAX_PIXELS` | 未设置 | **不设置** | 图像上限 | — |
| `RE0_CHAT_VLM` | 未设置 | **不设置** | 聊天是否用 VLM | — |
| `RE0_ENTRY_URL` | 未设置 | 可设 `http://localhost:18000/viewer` | 查看器地址 | 便于测试跳转 |

**关键发现**：**`RE0_OUTPUT_DIR` 不能用于隔离输出目录**。全仓核验：

```bash
$ grep -rn "RE0_OUTPUT_DIR" src/ scripts/ --include=*.py
src/agent/io/audit.py:47:    return Path(os.environ.get("RE0_OUTPUT_DIR", "output"))
```

**仅 1 处，且是审计日志**。而 `OUTPUT_DIR` 是硬编码的（`paths.py:62`）：

```python
OUTPUT_DIR = os.path.join(ROOT_DIR, "output")
```

**没有任何环境变量能覆盖它。**

→ **隔离只能靠 worktree**（`ROOT_DIR` 自动跟随文件位置）。

**这是一个必须写进隔离环境文档的结论**：否则测试人员会设置 `RE0_OUTPUT_DIR=D:/tmp/test_output` 然后以为隔离了，实际生产 `output/` 照样被写。

### 2.3 数据库连接串检查

**数据库路径的构造**（`store.py:84-86`）：

```python
def __init__(self, root_dir: str | Path) -> None:
    self.root = Path(root_dir).resolve()
    self.db_path = self.root / "output" / "agent" / "agent_context.db"
    self.db_path.parent.mkdir(parents=True, exist_ok=True)
```

**注意 `mkdir(parents=True, exist_ok=True)`**：`FileStore` / `TaskStore` / `MessageStore` 的构造函数**会创建目录**。若 `root_dir` 误传生产路径，会**静默创建**（虽然已存在）。

**隔离验证命令**：

```bash
# 断言 db_path 落在 worktree 内
cd D:/RE.0_v5_m2 && .venv-v5/Scripts/python.exe -c "
import sys; sys.path.insert(0,'.')
from src.agent.context.store import TaskStore
s = TaskStore('.')
print('db_path =', s.db_path)
assert 'RE.0_v5_m2' in str(s.db_path), '数据库未隔离'
assert 'RE.0\\\\output' not in str(s.db_path), '数据库指向生产'
print('OK')
"
```

**预期**：`db_path = D:\RE.0_v5_m2\output\agent\agent_context.db`

**额外禁令**：**隔离测试期间不得对生产库做任何连接**（含只读）。验证方式见 §5.2。

### 2.4 文件系统访问范围

**必须能证明「生产目录未被写入」**。三种检查：

| 检查 | 命令 | 判定 |
|---|---|---|
| 哈希快照 | 见 §5.1 | 全部一致 |
| `mtime` 快照 | `find D:/RE.0/output -newer /tmp/marker` | 空 |
| 进程级 | `strace`/`procmon` | 无写操作（Windows 用 Procmon） |

**推荐 §5.1 的哈希快照**（最可靠，且不需额外工具）。

### 2.5 输出目录

已由 §2.2 的结论覆盖：**`output/` 跟随 `ROOT_DIR`，无环境变量可覆盖。**

**验证方式**：

```bash
cd D:/RE.0_v5_m2 && .venv-v5/Scripts/python.exe -c "
import sys; sys.path.insert(0,'.')
from src.utils.paths import OUTPUT_DIR, ROOT_DIR
print('ROOT_DIR   =', ROOT_DIR)
print('OUTPUT_DIR =', OUTPUT_DIR)
assert 'RE.0_v5_m2' in OUTPUT_DIR, 'OUTPUT_DIR 未隔离'
print('OK')
"
```

### 2.6 端口占用

| 服务 | 生产端口 | 隔离端口 |
|---|---|---|
| Flask | 8000 | **18000** |
| VLM | 8010 | **18010** |

**启动前检查**：

```bash
# Windows: 检查端口是否被占用
netstat -ano | findstr ":8000 " | findstr LISTENING   # 生产在跑 → 说明不能连它
netstat -ano | findstr ":18000 " | findstr LISTENING  # 必须为空（隔离端口未被占）
```

**注意 `S-P0-9` 会把 `host` 改为 `127.0.0.1`**，但不改 `port`。**端口隔离必须在启动命令里显式指定**：

```bash
RE0_PORT=18000 .venv-v5/Scripts/python.exe run.py
```

**但需核验 `run.py` 是否支持 `RE0_PORT`**（§6 U-3）。若不支持，只能改 `run.py:74` 的常量（**这会污染 worktree 的 git 状态**）或直接用 Flask CLI 启动。

**建议**：在隔离环境的 `README` 里写明「启动方式为 `python -c "from src.server.app import app; app.run(port=18000)"`」，**不改任何源码**。

### 2.7 是否引用生产配置

**配置类文件清单**：

| 文件 | 是否含硬编码生产路径 | 隔离影响 |
|---|---|---|
| `src/agent/config/assistant_identity.py` | 需核验（§6 U-4） | 若含绝对路径，需覆盖 |
| `src/utils/paths.py` | ✅ 动态推算 | 自动隔离 |
| `src/agent/tools/project_tools.py:124` | ✅ 硬编码 `D:\RE.0_agent\.venv\Scripts\python.exe` | **必须用 `RE0_AGENT_PYTHON` 覆盖** |
| `src/agent/tools/project_tools.py:157-158` | `FINETUNED_DIR`（模型权重路径） | 模型权重只读，**可以共享**（不写入） |

**`project_tools.py:124` 的硬编码**是隔离环境的最大障碍：

```python
default_python = os.environ.get(
    "RE0_AGENT_PYTHON",
    r"D:\RE.0_agent\.venv\Scripts\python.exe")
```

**默认值指向 `D:\RE.0_agent\`**（一个**不在当前工作区**的路径）。若该路径存在，渲染会用那个环境的 Python；若不存在，`_run_render_script` 会抛 `render_env_missing`（`project_tools.py:458-462`）。

**隔离环境的处置**：

```bash
export RE0_AGENT_PYTHON=D:/RE.0_v5_m2/.venv-v5/Scripts/python.exe
```

**但需确认**：隔离 venv 是否装了 `pyvista`（渲染依赖）。若没装，渲染测试会失败。**这是材料 3（依赖锁定）缺失的直接后果**。

---

## §3 测试原则

### 3.1 每条新测试必须有负向对照

**这不是建议，是验收门槛。** 具体含义：

| 测试类型 | 正向对照 | 负向对照（必须） |
|---|---|---|
| 路径校验 | 合法路径通过 | **非法路径被拒**，且**拒绝原因不是「文件不存在」**（要证明是路径校验拦截的） |
| 授权门禁 | 有 Grant 通过 | **无 Grant 被拒**，且**工具 handler 未被调用**（用 `SpyTool` 计数） |
| 状态流转 | 状态正确变更 | **不该变时不变**（例如终态不再变） |
| 数据隔离 | 写入 worktree | **生产目录 mtime 未变** |

**反例（不合格的测试）**：

```python
# ❌ 这条测试永远通过，因为没有负向对照
def test_safe_join():
    assert safe_join(root, "a.stl") is not None
```

```python
# ✅ 合格：有负向对照，且验证拒绝原因是「路径校验」
def test_safe_join():
    assert safe_join(root, "a.stl") is not None          # 正向
    assert safe_join(root, "../x") is None                # 负向
    assert safe_join(root, "a/b") is None                 # 负向（分隔符）
```

### 3.2 断言「副作用」而非「返回值」

**D10 §0 的硬规则**，此处复述并给出隔离环境的具体做法：

```python
# ❌ 断言返回值（handler 可能未被调用却返回了拒绝）
resp = client.post("/v5/chat", json={"message": "分割"})
assert resp.status_code == 403

# ✅ 断言 handler 未被调用
def test_no_grant_no_execution(spy_tool, client):
    client.post("/v5/chat", json={"message": "分割"})
    assert spy_tool.call_count == 0        # 关键断言
```

### 3.3 测试夹具（合成数据，不读生产）

**材料 10 的具体内容**：隔离环境必须自带一套**最小合成病例**，不依赖 `D:/RE.0/output/` 的任何真实数据。

| 夹具 | 内容 | 生成方式 |
|---|---|---|
| `F-1` 最小合法 STL | 单个立方体（12 三角面） | `trimesh.creation.box()` |
| `F-2` 缺 manifest 的病例目录 | `output/test_case_a/tooth_11.stl` 无 manifest | 脚本创建 |
| `F-3` 完整病例 | manifest + metrics + renders 齐全 | `run_segmentation` 真实跑一次（**在隔离环境内**） |
| `F-4` 中文名病例 | `output/牙齿模型_v431_20260214/` | 脚本创建 |
| `F-5` 越界样本 | 符号链接指向 `output/` 外 | `os.symlink` |

**`F-3` 的说明**：它必须在隔离环境内**真实跑一次分割**（而不是复制生产产物），因为：

1. 复制生产产物会引入「生产数据依赖」
2. 真实跑一次才能验证「隔离环境能否完成完整流程」

**成本**：一次分割约 1-5 分钟（CPU）。**可接受**。

### 3.4 测试不得修改生产

```bash
# 每个测试套件运行前后各做一次
find D:/RE.0/output -type f -newer /tmp/m2_marker | head -20
# 预期：空
```

`/tmp/m2_marker` 在测试开始前 `touch`，测试结束后 `find -newer` 必须为空。

---

## §4 隔离环境搭建步骤

### 4.1 完整命令序列

```bash
# ── 步骤 1：创建 worktree（需用户授权）──
cd D:/RE.0
git worktree add D:/RE.0_v5_m2 -b feature/v5-m2-impl 83c2897

# ── 步骤 2：创建独立 venv ──
cd D:/RE.0_v5_m2
python -m venv .venv-v5

# ── 步骤 3：安装依赖（含版本锁定，材料 3）──
.venv-v5/Scripts/python.exe -m pip install --upgrade pip
.venv-v5/Scripts/python.exe -m pip install -r requirements.txt
.venv-v5/Scripts/python.exe -m pip freeze > requirements.lock

# ── 步骤 4：验证隔离 ──
.venv-v5/Scripts/python.exe -c "
import sys; sys.path.insert(0,'.')
from src.utils.paths import ROOT_DIR, OUTPUT_DIR
from src.agent.context.store import TaskStore
assert 'RE.0_v5_m2' in ROOT_DIR
assert 'RE.0_v5_m2' in OUTPUT_DIR
assert 'RE.0_v5_m2' in str(TaskStore('.').db_path)
print('隔离验证通过')
"

# ── 步骤 5：设置环境变量 ──
export RE0_AGENT_PYTHON=D:/RE.0_v5_m2/.venv-v5/Scripts/python.exe
export RE0_SEG_TIMEOUT=60
export RE0_VLM_PORT=18010
export RE0_VLM_AUTOSTART=0
# 注意：不要设置 RE0_OUTPUT_DIR（陷阱，见 §2.2）

# ── 步骤 6：记录生产基线哈希（关键）──
cd D:/RE.0
find output -type f -name "*.json" -o -name "*.jsonl" -o -name "*.db" \
  | sort | xargs sha256sum > /tmp/prod_baseline.sha
wc -l /tmp/prod_baseline.sha     # 记录条数

# ── 步骤 7：建立测试夹具 ──
cd D:/RE.0_v5_m2
.venv-v5/Scripts/python.exe scripts/make_test_fixtures.py   # 需新建

# ── 步骤 8：跑冒烟测试 ──
.venv-v5/Scripts/python.exe -m pytest tests/ -q
```

### 4.2 为什么不能复用 `.venv-1`

**核验结果**：

| venv | 包数量 | Python 版本 | 结论 |
|---|---|---|---|
| `.venv` | 80 | 3.11.3 | 生产用，**不能动** |
| `.venv-1` | **4** | 3.11.3 | **空壳**，不能用作 V5 venv |

**`.venv-1` 只有 4 个包**（通常是 `pip`/`setuptools`/`wheel` 级别），说明它是某次 `python -m venv` 后**未安装依赖**的残留。

**按 `M1P-D01` 的裁定「独立 V5 venv」，正确做法是新建 `.venv-v5`，不复用 `.venv-1`。**

**是否删除 `.venv-1`？** 建议**不删**（可能有人工用途），但**在隔离环境文档中明确标注「不可用」**。

### 4.3 为什么不能只改环境变量

**这是本文档最需要强调的一点**：

| 想法 | 为什么不行 |
|---|---|
| 「设 `RE0_OUTPUT_DIR` 指向临时目录」 | 只有 `audit.py:47` 用它，**不影响 `OUTPUT_DIR`** |
| 「设 `PYTHONPATH` 指向 worktree」 | `ROOT_DIR` 由 `paths.py` **文件位置**推算，不看 `PYTHONPATH`；且 `sys.path` 顺序可能导致导入生产模块 |
| 「`cd` 到 worktree 但不建 worktree」 | `ROOT_DIR` 仍是 `D:/RE.0`（因为 `paths.py` 在生产目录） |
| 「改 `paths.py` 的 `ROOT_DIR`」 | 修改生产源码，**违反 M1.2 §13.2** |

**唯一可靠方式**：**git worktree**（文件真的在另一个目录，`ROOT_DIR` 自动跟随）。

---

## §5 生产数据保护

### 5.1 哈希基线（必须）

**在隔离环境第一次运行前**：

```bash
cd D:/RE.0
# 记录全部关键文件的哈希
{
  sha256sum output/agent/agent_context.db 2>/dev/null
  sha256sum output/agent/tasks.jsonl 2>/dev/null
  find output/agent/plans -name "*.json" | sort | xargs sha256sum 2>/dev/null
} > /tmp/prod_baseline.sha

wc -l /tmp/prod_baseline.sha
```

**每次测试后**：

```bash
sha256sum -c /tmp/prod_baseline.sha 2>&1 | grep -v ": OK$"
# 预期：无输出（全部 OK）
```

**任何一行 FAILED 都意味着生产数据被改动，必须立即停止并排查。**

### 5.2 数据库零连接的证明

**M1.2 §13.2 禁止连接 SQLite（含只读）**。隔离测试期间同样适用吗？

**分情况**：
- **隔离环境自己的库**：允许连接（那是 worktree 内的新库）
- **生产库 `D:/RE.0/output/agent/agent_context.db`**：**禁止连接**

**证明方式**（Windows）：

```powershell
# 用 Procmon 过滤 sqlite 文件访问
# 或更简单：测试前后比对 db 的 atime/mtime
stat -c '%n %X %Y %s' output/agent/agent_context.db
```

**注意**：`atime` 在 Windows 上默认可能不更新（`NtfsDisableLastAccessUpdate`）。**因此 atime 不可靠，必须用哈希**（§5.1）。

**哈希不变的语义**：**文件内容未变**。但「只读连接」理论上也可保持内容不变（SQLite 只读打开不会改文件）。

**所以哈希无法证明「未连接」**，只能证明「未写入」。

**要证明「未连接」，只能靠进程监控**（Procmon / `handle.exe`）。**这是本文档必须承认的局限**（§6 U-5）。

**实践建议**：把「未连接生产库」作为**流程约束**（测试人员自查），而非**技术断言**。技术断言只到「内容未变」这一层。

### 5.3 隔离环境的出口检查

```bash
# 测试结束后，worktree 内应只有隔离产生的数据
cd D:/RE.0_v5_m2
git status --porcelain | grep -v "^?? output/" | head -20
# 预期：只有本次 Step 声明的源码修改，output/ 全部是未跟踪的新文件

# 生产目录的 git 状态应与测试前一致
cd D:/RE.0
git status --porcelain src/ scripts/ tests/ | wc -l
# 预期：0（生产源码零改动）
```

---

## §6 未验证项

| 编号 | 内容 | 等级 | 影响 |
|---|---|---|---|
| U-1 | `requirements.txt` 的 33 行实际能否在干净环境装成功 | `NOT_VERIFIED` | 未在隔离环境实测（本轮禁止安装依赖） | 若装不上，材料 3 无法完成 |
| U-2 | `.venv` 的 80 个包与 `requirements.txt` 的差异 | `NOT_VERIFIED` | 未比对 `pip freeze` 与 `requirements.txt` | 可能存在「生产有但清单没有」的隐式依赖 |
| U-3 | `run.py` 是否支持 `RE0_PORT` 环境变量 | `NOT_VERIFIED` | 只见 `PORT = 8000` 硬编码（`run.py:74`），未见 `environ` | 若不支持，隔离启动需用 Flask CLI 而非 `run.py` |
| U-4 | `assistant_identity.py` 是否含硬编码生产路径 | `NOT_VERIFIED` | 未读该文件 | 若含，配置隔离不完整 |
| U-5 | 「未连接生产库」能否技术证明 | `CODE_CONFIRMED`（**不能**） | 哈希只能证明「未写入」；atime 在 Windows 不可靠 | 只能作为流程约束，不能作为技术断言 |
| U-6 | 隔离 venv 是否需要装 `pyvista` 才能跑渲染测试 | `STATICALLY_INFERRED` | `project_tools.py:458-462` 会检查解释器存在，但未检查 `pyvista` | 若未装，`S-P1-*` 的渲染相关测试会失败 |

**U-1 与 U-6 必须在隔离环境搭建时立即验证**（成本低，影响大）。

---

## §7 测试计划的执行顺序

| 阶段 | 测试内容 | 依赖 | 断言数 |
|---|---|---|---|
| T0 冒烟 | `pytest tests/ -q` 全绿 | 隔离环境就绪 | 现有全部 |
| T1 路径安全 | D07 的 36 条 | `S-P0-1`、`S-P0-2` | 36 |
| T2 确认授权 | D10 的 GM 组 24 条 + EM 组 18 条 | `S-P0-4`、`S-P0-5`、`S-P0-7` | 42 |
| T3 版本与重规划 | D10 的 RM 组 6 条 | `S-P0-7` | 6 |
| T4 sample_id 数据链 | D10 的 SM 组 8 条 | `S-P0-7`（回填）、D15 §9 | 8 |
| T5 任务生命周期 | D10 的 TM 组 14 条（D14 §10 扩充） | `S-P0-5`、`S-P0-7`、`S-P3-1` | 14 |
| T6 数据隔离 | §5.1 哈希 + §3.4 mtime | 全程 | 2 类 |

**总计 102 条（D07 36 + D10 66）+ 2 类隔离检查。**

**T6 必须贯穿全程**，不是最后一个阶段——每次测试后都要做哈希比对。

---

## §8 待裁定项

| 编号 | 事项 | 建议 |
|---|---|---|
| `D20-01` | worktree 名称与分支名 | `D:/RE.0_v5_m2` + `feature/v5-m2-impl` |
| `D20-02` | 是否删除 `.venv-1` | **不删**，仅标注不可用 |
| `D20-03` | 是否生成 `requirements.lock` | **必须生成**（材料 3） |
| `D20-04` | 隔离端口 | 18000 / 18010 |
| `D20-05` | 是否在隔离环境跑真实分割（`F-3`） | **跑一次**（验证完整流程） |
| `D20-06` | 生产库「零连接」如何证明 | **降级为流程约束**，技术断言只到「内容未变」 |

---

**文档结束。本文件未创建任何 worktree、未安装任何依赖、未启动任何服务、未连接任何数据库。**
