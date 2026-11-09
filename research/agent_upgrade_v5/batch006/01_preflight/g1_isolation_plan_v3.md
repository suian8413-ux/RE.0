# G1 隔离运行方案 v3

**批次**：`V5-BATCH-20261107-006`｜**任务**：第一步（修订 G1 方案）
**权限**：R0 只读 + R1 文档｜**执行状态**：**方案，未执行**
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**取代**：`batch005R/02_g1_line/B005R_04_g1_preflight_guard_design.md`（v2）
**状态**：`READY_FOR_USER_REVIEW`

---

## 0. v3 相对 v2 修了什么

| # | v2 的问题 | 来源 | v3 处置 |
|---|---|---|---|
| 1 | 只有 before / after 两段证据，**没有停止后验证** | 本批次指令 | 新增 **post_stop** 第三段，含端口释放与进程消失判据（§4） |
| 2 | 缺 worktree 目录自身的符号链接/junction 检查 | `G1-J-11` | 新增断言 **E11**（§5.11） |
| 3 | `RE0_OUTPUT_DIR` 的误导性未显式否定 | `G1-J-04` | 新增断言 **E12**（阴性断言），并在 §7 单列「无效配置清单」 |
| 4 | preflight 用 `import app` 验证 root，会加载 torch | `G1-J-05` | 改为**四源文件路径 + 两条可安全执行的推导链**，不 import app（§5.4） |
| 5 | `tasks.jsonl` / `plans/` 断言未分阶段 | `G1-J-06` | E10 拆为 E10a（哈希）与 E10b（存在性，分阶段判据） |
| 6 | 启动用 `python -c` 字符串，引号转义脆弱且不可 diff | `G1-J-07` | 改为**隔离目录内独立启动文件** `_g1_run.py`（§6） |
| 7 | 需新建 venv，存在"鸡生蛋"与依赖安装风险 | `A005_08 X2` | **取消新建 venv**，直接复用主仓解释器（已实测零污染，§3.3） |
| 8 | 未定义启动过程中的副作用序列，验收靶点模糊 | 本批次新增 | 新增 **写盘点序列**（§7），逐点可验 |

> **本方案不修改任何主仓代码、不创建任何 worktree、不启动任何服务。** 全部为设计。

---

## 1. 隔离目标（一句话）

让 V5.0 服务在 `D:\RE.0_v5_g1\` 内完成一次「启动 → 探活 → 停止」的完整生命周期，**期间 `D:\RE.0\` 的生产数据哈希一位不变**。

这是唯一判据。**「服务起来了」不算通过，「生产没被写」才算。**

---

## 2. 隔离拓扑

```
D:\RE.0\                        ← 生产仓（只读，全程哈希监控）
├── .git\                       ← 共享对象库（worktree 机制）
├── .venv\                      ← 复用（只作解释器，不写入）
└── output\agent\               ← 生产数据（绝对禁止触碰）

D:\RE.0_v5_g1\                  ← 隔离 worktree（新建，可写）
├── .git                        ← 文件指针，指回主仓
├── src\                        ← git 检出（只读使用）
├── data\                       ← git 检出（读）
├── models\                     ← git 检出（读，3 个 .pth 真实文件）
├── output\                     ← **运行期生成**（00 起步为空）
│   ├── agent\
│   │   ├── agent_context.db    ← TaskService + ChatStore
│   │   ├── tasks.jsonl         ← 任务日志（若启用）
│   │   └── plans\              ← 计划快照
│   ├── _agent\audit.jsonl      ← 审计
│   └── <sample>\               ← 产物
├── _g1_run.py                  ← 启动包装（A2 内新建，未跟踪）
└── _g1_guard.py                ← 断言脚本（A2 内新建，未跟踪）
```

---

## 3. 关键决策

### 3.1 端口 8031 的实现方式

**不得**通过 `RE0_ENTRY_URL` 实现。已实测：

| 事实 | 位置 | 后果 |
|---|---|---|
| `PORT = 8000` 是**模块级常量** | `run.py:74` | 无法被环境变量覆盖 |
| `RE0_ENTRY_URL` 只被 `open_browser()` 消费 | `run.py:76-78` | 设成 8031 只会让浏览器打开一个**没人监听**的端口 |
| 无 `RE0_PORT` 变量 | `RE0_*` 全集 12 个 | 不存在端口配置入口 |

**结论**：8031 只能由**调用方**指定，即不经过 `run.py` 的 `main()`，而是直接 `create_app().run(port=8031)`。这是零改动方案。

### 3.2 不复用 `run.py`

`run.py` 的 `main()` 会：预加载上下颌模型（`torch`）、启动 VLM 子进程探测、`open_browser()`。这些都不是 G1 第一阶段的必要动作，且模型加载会显著拉长启动时间、引入无关失败面。

**G1 第一阶段只验证隔离，不验证推理。** 因此走 `create_app()` + `.run()`。

### 3.3 不新建 venv（v3 的重大简化）

v2 方案要求 `<ISO>/.venv_fi`，并因此产生「用隔离 venv 的 python 去创建隔离 venv」的鸡生蛋问题（`A005_08 X2`）。

**实测结论：主仓 venv 可直接复用，无需新建。**

| 检查项 | 实测值 |
|---|---|
| 解释器 | `D:\RE.0\.venv\Scripts\python.exe` → **Python 3.11.3** |
| `.pth` 文件数 | **2 个**：`distutils-precedence.pth`、`pywin32.pth` |
| `.pth` 中是否含 `RE.0` 路径 | **0 个命中** |
| sys.path 污染风险 | **无** |

**为什么隔离仍然成立**：隔离对象是**代码与数据**，不是解释器。以 `ISO\_g1_run.py` 为入口启动时：

- `sys.path[0]` = `ISO`（脚本所在目录）→ `import src.server.app` 解析到 **ISO 的 src**
- `os.chdir(ISO)` → 所有相对路径落 ISO
- `paths.py:15-17` 与 `app.py:26-28` 的 root 均由 `__file__` 派生 → 落在 **ISO**

**代价**：若未来需要安装额外依赖，会写进主仓 venv。因此本方案追加一条硬约束：**G1 第一阶段禁止安装任何依赖**（`pip` 调用 0 次）。

### 3.4 启动文件必须落在隔离目录内

`_g1_run.py`、`_g1_guard.py` 均创建在 `D:\RE.0_v5_g1\` 根下，**不进入版本控制**（`git status` 中为 untracked）。它们不是主仓代码，不受 R3 约束，但**必须在申请中列明**（见 §10）。

---

## 4. 三段证据模型

v2 只有 before / after，遗漏了一个关键问题：**服务停止后，端口有没有真的释放、进程有没有真的退出、隔离目录的数据有没有被意外清理。** v3 补齐。

| 阶段 | 时机 | 核心问题 | 证据文件 |
|---|---|---|---|
| **before** | 创建 worktree 后、启动服务前 | 隔离是否**就位** | `02_g1_isolation/before_report.md` |
| **after** | 服务运行中、`health` 返回后 | 隔离是否**生效** | `02_g1_isolation/after_report.md` |
| **post_stop** | 进程终止后 | 隔离是否**干净收尾** | `02_g1_isolation/post_stop_report.md` |

### 4.1 三段的判据差异

| 断言 | before | after | post_stop |
|---|---|---|---|
| E05 三库路径 | 落 ISO **且均不存在** | 落 ISO **且已创建** | 落 ISO 且**保留**（不清空） |
| E09 端口 | **无** LISTENING | **有** LISTENING + PID 匹配 | **无** LISTENING |
| E10a 生产哈希 | == 基线 | == 基线 | == 基线 |
| E10b `tasks.jsonl` | **不存在**（ISO 内） | 若存在则记录行数，**不判失败** | 同 after |
| E10b `plans/` | **不存在**（ISO 内） | 若存在则记录文件数，**不判失败** | 同 after |

> **E10b 的设计理由**（`G1-J-06`）：第一阶段只调 `health`，不创建任务，`tasks.jsonl` 与 `plans/` 很可能**根本不产生**。若按 v2 那样硬断言「必须存在」，第一阶段会**必然误判失败**。改为「存在则记录、不存在不算失败」，把判据让位给真正有意义的 E10a。

### 4.2 进程标识

不以「窗口关闭」判定停止。判据是：

1. 记录启动返回的 PID（`_g1_run.py` 写出 `_g1.pid`）
2. 停止时 `taskkill /PID <pid>` 或等价方式
3. post_stop 验证：`tasklist /FI "PID eq <pid>"` **无输出**
4. post_stop 验证：`netstat -ano` 中 **8031 无 LISTENING**

---

## 5. 十二项硬断言

任何一项失败 → `SystemExit(非 0)` → **不得启动服务**（before 阶段）或**必须记录为 G1 FAIL**（after / post_stop）。

| # | 断言 | 检查内容 | 通过标准 | 失败码 |
|---|---|---|---|---|
| **E01** | 当前工作目录 | `Path.cwd().resolve()` | `== ISO.resolve()` | `E01` |
| **E02** | Git HEAD | `git -C <ISO> rev-parse HEAD` | **完整 40 位** `== 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` | `E02` |
| **E03** | Git 分支 | `git -C <ISO> rev-parse --abbrev-ref HEAD` | `== feature/v5-g1` | `E03` |
| **E04** | PROJECT_ROOT | 见 §5.4 三级检查 | 三级全通过 | `E04` |
| **E05** | 三库路径 | 见 §5.5 | 全部落 ISO；存在性分阶段 | `E05` |
| **E06** | 日志路径 | `output\_agent\audit.jsonl` + 运行日志目录 | 落 ISO | `E06` |
| **E07** | 上传目录 | `data\processed\agent_uploads` | 落 ISO；父目录可创建 | `E07` |
| **E08** | 产物目录 | `OUTPUT_DIR` 及 `<sample>\agent\{renders,reports}` | 落 ISO | `E08` |
| **E09** | 8031 端口 | `netstat -ano` | before: 无；after: 有且 PID 匹配；post_stop: 无 | `E09` |
| **E10a** | 生产四文件哈希 | 4 文件 + `plans/` 计数 | **全部 == 基线** | `E10a` |
| **E10b** | 隔离侧产物存在性 | `tasks.jsonl` / `plans/` | **存在则记录，不存在不判失败** | 不适用（记录项） |
| **E11** | worktree 自身不是链接 | 见 §5.11 | ISO 不是 symlink / junction | `E11` |
| **E12** | `RE0_OUTPUT_DIR` 阴性断言 | 见 §5.12 | 环境变量**未设置**，或设置后经证明无效 | `E12` |

### 5.1 E01：为什么先查 cwd

`os.chdir()` 之前若已有模块被 import，其 root 可能已按旧 cwd 定格。E01 是**时序守卫**：先确认 cwd 正确，再做任何 import。`_g1_guard.py` 的第 1 行逻辑必须是 `os.chdir(ISO)`，第 2 行才是 E01。

### 5.2 E02：为什么必须是完整 40 位

短引用（`83c2897`）在存在同名分支或 tag 时可能歧义。且 `git rev-parse --short` 的位数随对象数增长而变，**今天的 7 位不等于明天的 7 位**。用完整哈希，不存在歧义空间。

### 5.3 E03：分支名的作用

HEAD 相同不代表在 worktree 上。若误在 `main` 上启动，任何一次意外 `git add` 都可能污染主分支。分支名是**第二道身份确认**。

### 5.4 E04：三级检查（v3 重写，不再 `import app`）

v2 用 `import src.server.app` 验证 root，这会拉起 `flask` + `torch` 依赖链（`G1-J-05`），启动慢且引入无关失败面。v3 改为三级：

**E04-L1（强制）：四源文件路径都在 ISO 内**

```python
for rel in ("run.py", "src/server/app.py", "src/server/v5_agent_api.py",
            "src/utils/paths.py"):
    p = (ISO / rel).resolve()
    assert p.is_file(), f"[E04-L1] 缺失: {p}"
    assert p.is_relative_to(ISO), f"[E04-L1] 越界: {p}"
```

**理由**：这四条 root 推导链**全部**以 `__file__` 为起点（已逐行核对）：

| 来源 | 行号 | 表达式 |
|---|---|---|
| `run.py` | 20 | `os.path.dirname(os.path.abspath(__file__))` |
| `app.py` | 26-28 | `dirname(dirname(dirname(abspath(__file__))))` |
| `paths.py` | 15-17 | `dirname(abspath(__file__))` → `..` → `..` |
| `v5_agent_api.py` | 31-34 | `dirname(dirname(dirname(abspath(__file__))))` |

**只要四个文件本身在 ISO 内，四条推导必然落在 ISO 内。** 这是比"import 后读变量"更强的证明——它不依赖模块能否成功导入。

**E04-L2（强制）：两条可安全执行的链，运行时互等**

```python
import importlib.util, sys
spec = importlib.util.spec_from_file_location("_probe_run", ISO / "run.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)          # 只跑顶层路径设置，有 __main__ 守卫
run_root = Path(mod.PROJECT_ROOT)

sys.path.insert(0, str(ISO))
import src.utils.paths as paths_mod   # 纯标准库，无重依赖
assert run_root == Path(paths_mod.ROOT_DIR) == ISO, "[E04-L2]"
```

**E04-L3（记录级，不阻断）：AST 提取另外两条链**

对 `app.py`、`v5_agent_api.py` 用 `ast` 解析，定位 `_PROJECT_ROOT` / `root` 的赋值表达式，判定是否由 `dirname` 链包裹 `__file__`。**解析失败仅记 warning**，不阻断——因为 L1 已经给出了充分证明，L3 是冗余校验。

### 5.5 E05：三库路径与分阶段存在性

| 库 | 路径 | 创建者 | before | after |
|---|---|---|---|---|
| TaskService / ChatStore | `output\agent\agent_context.db` | `ChatStore.__init__` (`store.py:402-406`) | **不存在** | **已创建** |
| 幂等台账 | 第一阶段**不产生**（无工具调用） | — | 不存在 | 不检查 |
| Checkpoint | 第一阶段**不产生**（无 LangGraph 运行） | — | 不存在 | 不检查 |

> **关键**：`agent_context.db` 一个文件内含**两套 schema**（`_SCHEMA` 4 表 + `_CHAT_SCHEMA` 的 `chat_messages`）。v2 的「≥5 表」判据是错的（`G1-J-02`）。**正确判据见 §5.5.1**。

#### 5.5.1 `agent_context.db` 的表数判据

| 触发路径 | 创建的表 | 表数 |
|---|---|---|
| 仅 `health`（`TaskService` 经 provider 注入或兜底构造） | `_SCHEMA`：`tasks`、`task_events`、`sessions`、`tool_calls`（**以实际 `_SCHEMA` 为准**） | **恰好 4** |
| 额外访问会话接口（`ChatStore`） | 追加 `chat_messages` | 5 |

**第一阶段只调 `health`，因此应恰好 4 表。** 若实测出现 5 表，说明有额外路径被触发——记入报告，**不判失败**，但要能解释来源。

> 注：`_SCHEMA` 的第 4 张表名以 `store.py` 实际定义为准，`_g1_guard.py` **不得硬编码表名清单**，应比对「表数 == 4」并 dump 实际 `sqlite_master` 供报告引用。

### 5.6 E06：日志路径

| 资源 | 路径 | 依据 |
|---|---|---|
| 审计日志 | `output\_agent\audit.jsonl` | `audit.py` 的 `default_output_root()` → `paths.OUTPUT_DIR` |
| 运行日志 | `output\_agent\` 下按需生成 | 同上 |

**阴性要求**：`output\_agent\` 在 before 阶段**不得存在**，否则说明有前置写盘。

### 5.7 E07：上传目录

`data\processed\agent_uploads`。第一阶段**不上传**，因此只验证「父目录可创建 + 目标路径落 ISO」，不验证目录存在。

### 5.8 E08：产物目录

`OUTPUT_DIR = paths.ROOT_DIR / "output"`（`paths.py:62`）。`create_app()` 会 `os.makedirs(OUTPUT_DIR, exist_ok=True)`（`app.py:1317`）——**这是启动后的第一处写盘**。

因此 E08 有两个层次：
- before：`OUTPUT_DIR` 落 ISO，且**不存在**
- after：`OUTPUT_DIR` 落 ISO，且**已存在**（被 `create_app()` 创建）← **这是最强的一条隔离证据：目录出现在 ISO 而非生产**

### 5.9 E09：端口双向

```
before    : netstat -ano | findstr :8031  →  必须为空
after     : 必须有一条 LISTENING，且 PID == _g1.pid
post_stop : 必须为空
```

**只查「有监听」不够**——可能监听的不是我们的进程（端口被别的程序占用后启动失败，但 netstat 有输出）。**PID 必须匹配**。

### 5.10 E10a：生产四文件哈希

| 文件 | 基线 SHA256 前缀 | 大小/数量 |
|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` | 48,167 B |
| `output/agent/agent_context.db` | `46805f36c421` | 503,808 B |
| `src/ui/teeth_viewer_web.html` | `c223d521f649` | 170,454 B |
| `src/inference/predictor.py` | `f8d6fd2997c1` | 97,803 B |
| `output/agent/plans/` | — | **198 个文件** |

**三段各查一次。任何一段不等 → 立即停止、保留现场、报 FAIL。**

### 5.11 E11：worktree 自身不是符号链接/junction（v3 新增）

**为什么必须单列**：如果 `D:\RE.0_v5_g1` 本身是一个指向 `D:\RE.0` 的 junction，那么**所有 `is_relative_to(ISO)` 判定都会通过，但实际写入的是生产目录**。这是隔离方案里最致命、也最容易被忽略的失效模式。

**检测方法**（Windows）：

```python
def is_link_like(p: Path) -> bool:
    if p.is_symlink():
        return True
    # Windows junction / 目录重解析点
    st = os.lstat(p)
    attrs = getattr(st, "st_file_attributes", 0)
    FILE_ATTRIBUTE_REPARSE_POINT = 0x400
    return bool(attrs & FILE_ATTRIBUTE_REPARSE_POINT)
```

**断言**：`is_link_like(ISO) == False`。

**补充**：ISO 的**父目录**不做递归检查（`D:\` 本身正常），但 `ISO` 的**直接路径链**（`ISO`、`ISO.parent`）各查一次即可，避免走上 `C:\` 全盘扫描。

### 5.12 E12：`RE0_OUTPUT_DIR` 阴性断言（v3 新增）

**事实**：全仓 `RE0_*` 环境变量共 12 个，**不含 `RE0_OUTPUT_DIR`**。`default_output_root()` 在全仓**零调用**。

**危险在于**：这个名字看起来像能重定向输出，会诱导执行者「设一下更保险」。实际设了**完全无效**，却会让人误以为已加固。

**断言**：

```python
assert "RE0_OUTPUT_DIR" not in os.environ, \
    "[E12] RE0_OUTPUT_DIR 已设置但代码不读取它——这是假加固，请移除"
```

**并在报告中明确写**：输出路径只能由「代码所在目录」决定，**没有任何环境变量能重定向它**。这反过来也说明：**只要代码在 ISO，输出必在 ISO；代码在主仓，输出必在生产。**

---

## 6. 启动方式（v3 重写）

### 6.1 文件：`D:\RE.0_v5_g1\_g1_run.py`

```python
"""G1 第一阶段启动包装。非主仓代码，不纳入版本控制。"""
import os
import sys
from pathlib import Path

ISO = Path(__file__).resolve().parent
os.chdir(ISO)                       # 必须最先执行
sys.path.insert(0, str(ISO))

PID_FILE = ISO / "_g1.pid"
PID_FILE.write_text(str(os.getpid()), encoding="utf-8")

from src.server.app import create_app   # noqa: E402

if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=8031, threaded=True, use_reloader=False)
```

**四点设计说明**：

| 设计 | 理由 |
|---|---|
| `os.chdir` 在 import 之前 | 防任何模块在 import 期按错误 cwd 计算路径 |
| 写 `_g1.pid` 在 `create_app()` 之前 | 即使 `create_app()` 抛异常，PID 也已落盘，可追溯 |
| `use_reloader=False` | reloader 会 fork 子进程，PID 判定失效，且重复执行 `create_app()` |
| `host="127.0.0.1"` | 不对外暴露；本机验收足够 |

### 6.2 为什么不用 `python -c "..."`（`G1-J-07`）

| 问题 | `-c` | 独立 `.py` |
|---|---|---|
| 引号转义（Windows cmd） | 需要多层转义，易错 | 无 |
| 可 diff / 可审阅 | 不能 | 能 |
| 可复现 | 命令行历史易失真 | 文件哈希可登记 |
| 多行逻辑 | 只能 `;` 拼接 | 正常缩进 |

**不修改任何被 git 跟踪的文件**，只是新增两个 untracked 文件。

### 6.3 断言脚本：`D:\RE.0_v5_g1\_g1_guard.py`

- 参数：`--phase before|after|post_stop`
- 输出：JSON 到 stdout + 人读摘要到 stderr
- 任一强制断言失败 → `sys.exit(1)`
- **不 import `src.server.app`**（遵守 E04-L3 的降级设计）

---

## 7. 写盘点序列（v3 新增）

这是本方案最有价值的部分：**精确知道哪一步会写哪里**，因此每一步都可验证。

| 序 | 动作 | 触发的写入 | 落点（应在 ISO） | 若落在生产的后果 |
|---|---|---|---|---|
| 1 | `python _g1_run.py` | 写 `_g1.pid` | `ISO\_g1.pid` | — |
| 2 | `import src.server.app` | **无 I/O**（`app = Flask(...)` 仅内存） | — | — |
| 3 | `create_app()` | `os.makedirs(OUTPUT_DIR)` | `ISO\output\` | 生产多出空目录（轻） |
| 4 | `GET /api/v5/health` | `TaskService.__init__` → `mkdir` + `executescript` | `ISO\output\agent\agent_context.db` | **生产库被建表/ALTER（重）** |
| 5 | 同上 | `_recover_stale()` → `UPDATE tasks` | 同库 | **生产 38 条任务状态被改（极重）** |
| 6 | `taskkill` | 无 | — | — |

> **第 5 步是本方案存在的根本原因。** 一旦代码在主仓而只是「改了 cwd」，第 5 步会把生产库里所有 `RUNNING`/`CREATED`/`PLANNING` 的僵尸任务改成 `INTERRUPTED`——而 `tasks.jsonl` 的哈希**不会变**（它是另一份存储）。这是「哈希没变所以没事」这个判断最危险的反例。

### 7.1 无效配置清单（`G1-J-04` 的正式答复）

以下环境变量**看起来能重定向，实际不能**，**禁止**在 G1 中使用：

| 变量 | 真实作用 | 误用后果 |
|---|---|---|
| `RE0_OUTPUT_DIR` | **不存在于代码中** | 假加固 |
| `RE0_ENTRY_URL` | 仅 `open_browser()` 的目标地址 | 浏览器打开 8031，服务仍在 8000 |
| `RE0_PORT` | **不存在** | 无效果 |
| `FLASK_RUN_PORT` | 仅对 `flask run` CLI 生效，本项目用 `app.run()` | 无效果 |

**唯一有效的重定向手段是「让代码文件本身位于目标目录」。**

---

## 8. 两阶段时序（v3 补充 post_stop）

```
[P0] 生产基线登记（E10a 第 1 次）
      ↓
[P1] before 阶段：E01~E08、E10a(2)、E11、E12
      ↓ 任一失败 → SystemExit，不启动
[P2] 启动服务（PID 落盘）
      ↓
[P3] after 阶段：health + E05/E08/E09、E10a(3)
      ↓ 任一失败 → 立即停止，记 FAIL
[P4] post_stop 阶段：进程消失 + 端口释放 + E10a(4)
      ↓
[P5] 汇总三段报告 → g1_stage1_report.md
```

**注意 P0 与 P1 的 E10a 是两次独立采集**（P0 在 guard 之外，P1 在 guard 之内），用于排除「guard 自身污染」。

---

## 9. 失败处置

| 失败位置 | 处置 |
|---|---|
| P1 任一断言 | `SystemExit`，**不启动服务**，保留 guard 输出 |
| P2 启动异常 | 保留 stdout/stderr 全文，不重试 |
| P3 health 非 200 或 `agent_core.status != "ok"` | 记 FAIL，**先停止服务**再做 post_stop |
| P3 生产哈希变化 | **立即停止服务**，不做任何恢复，保留现场，报告差异 |
| P4 端口未释放 | 记 FAIL，保留进程信息，**不杀未知进程** |

**共同规则：不重试、不修复、不清理。** 失败现场是下一批次的输入，不是需要打扫的垃圾。

---

## 10. 本方案申请的操作清单

| ID | 操作 | 边界 |
|---|---|---|
| `G1R-A1` | `git worktree add D:\RE.0_v5_g1 -b feature/v5-g1 83c28979...` | 仅创建，不修改主仓跟踪文件 |
| `G1R-A2` | 在 ISO 内创建 `_g1_run.py`、`_g1_guard.py` 并启动服务 | 不修改任何被跟踪文件；不安装依赖 |
| `G1R-A2a` | 在 ISO 内创建 `output\`、`output\_agent\` 等运行目录 | 仅在 ISO 内 |
| `G1R-A2b` | 调用 `GET /api/v5/health` 一次 | 只读语义但**会建库**（已披露） |
| `G1R-A2c` | 停止服务（`taskkill /PID`） | 仅终止本方案启动的 PID |

> `A2c` 是 v3 新增——**没有它，服务起来后无法合法停止**。v2 遗漏了这一项。

---

## 11. 本方案不覆盖的内容

| 不覆盖 | 原因 | 归属 |
|---|---|---|
| 真实分割 | 需业务执行授权 | 后续独立授权 |
| 上传真实病例 | 需数据授权 | `G1R-A5` |
| 浏览器截图验收 | 需浏览器操作授权 | `G1R-A3` |
| 3D 视口渲染 | 模块尚未实现 | B 线 |
| SSE 事件流 | 前端解析尚未实现 | A 线 |
| 模型推理正确性 | 非隔离验证目标 | 不在 G1 |
| `run.py` 直启路径 | 会预加载模型，成本高且非必要 | 后续 |

---

## 12. 状态

| 项 | 值 |
|---|---|
| 方案状态 | `READY_FOR_USER_REVIEW` |
| 已执行的操作 | **0**（无 worktree、无 venv、无服务、无脚本创建） |
| 生产影响 | **无** |
| 待用户裁定 | `G1R-A1`/`A2`/`A2a`/`A2b`/`A2c` 是否批准 |

**本方案不宣布 G1 通过。执行完成后需另出 `g1_stage1_report.md`。**
