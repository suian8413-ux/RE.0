# A005R-04 三库隔离与全路径安全规范

**批次**：`V5-BATCH-20261107-005R`｜**任务**：A005R-04
**权限**：R1 文档｜**本文件只定义规范，不创建、不运行**
**修订对象**：Batch005 `A005_09 §3` 的三道硬校验（只覆盖 3 个 SQLite + 2 条路径黑名单）
**核心问题**：**不能只检查三个 SQLite 文件**——日志、证据、CSV、临时文件、工作流中间产物同样可写
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 三个 SQLite 的完整规格

### 1.1 规格表（获批后按此表建库）

| 项 | Checkpoint DB | TaskService DB | 幂等台账 DB |
|---|---|---|---|
| **绝对路径** | `<ISO>/fi_data/checkpoints.sqlite` | `<ISO>/fi_data/task_root/output/agent/agent_context.db` | `<ISO>/fi_data/operation_ledger.sqlite` |
| **创建责任** | `e2_common.py::make_saver()` | `TaskService.__init__`（`store.py:86` mkdir + `:110` executescript） | `e3_driver.py::ensure_ledger()` |
| **写入责任** | `SqliteSaver.put()` | `TaskService`（`create_task`/`update_task_plan`/`finish_task`） | `record_operation()`（E3b 被测对象） |
| **表结构来源** | 库自带（`langgraph-checkpoint-sqlite`） | `store.py::_SCHEMA`（生产同一份） | 本批次设计（3 列：`operation_id` PK / `created_at` / `task_id`） |
| **测试前状态** | **文件不存在**（必须是新建） | **文件不存在** | **文件不存在** |
| **测试后状态** | 存在、`PRAGMA integrity_check=ok` | 存在、含 `tasks`/`task_events` 等表 | 存在、行数按场景期望 |
| **哈希（before）** | `ABSENT`（不存在，记为哨兵值） | `ABSENT` | `ABSENT` |
| **哈希（after）** | SHA256（记录） | SHA256 | SHA256 |
| **文件大小（after）** | 记录字节数 | 记录字节数 | 记录字节数 |
| **记录数量（after）** | `SELECT COUNT(*) FROM checkpoints` | `SELECT COUNT(*) FROM tasks` + `task_events` | `SELECT COUNT(*) FROM operation_ledger` |
| **连接关闭状态** | 必须：`with` 退出 + `gc` 后 `PRAGMA` 可重开 | 必须：`TaskService.close()` 或进程退出 | 必须：显式 `close()` |
| **WAL 残留** | 允许 `.db-wal`/`.db-shm` 存在（正常），但须记录 | 同 | 同 |

> `<ISO>` = `D:/RE.0_v5_fault_injection`。**必须在所有文档中写全绝对路径，不使用相对引用。**

### 1.2 为什么 TaskService DB 要放在 `task_root/output/agent/` 而不是 `fi_data/` 根下

因为 `TaskService(root_dir)` 的 DB 路径是**代码写死的相对结构**（`store.py:85`：`root/output/agent/agent_context.db`）。若强行指到 `fi_data/xxx.db`，就必须 monkey-patch `_BaseStore.__init__` —— 那等于**改了被测代码**，测试无效。

**正确做法**：给 `TaskService` 一个 `root_dir = <ISO>/fi_data/task_root`，让它自己算出 `.../output/agent/agent_context.db`。**不改一行代码**。

---

## 2. 全路径清单（不止三个 SQLite）

### 2.1 可写资源总表

| # | 资源 | 隔离路径 | 谁写 | 检查方式 |
|---|---|---|---|---|
| 1 | Checkpoint DB | `<ISO>/fi_data/checkpoints.sqlite` | `SqliteSaver` | 存在性 + `is_relative_to` |
| 2 | TaskService DB | `<ISO>/fi_data/task_root/output/agent/agent_context.db` | `TaskService` | 同上 |
| 3 | 幂等台账 DB | `<ISO>/fi_data/operation_ledger.sqlite` | `record_operation` | 同上 |
| 4 | `tasks.jsonl` | `<ISO>/fi_data/task_root/output/agent/tasks.jsonl` | `TaskStore.append`（`taskstore.py:27,63`） | 同上 |
| 5 | `plans/` | `<ISO>/fi_data/task_root/output/agent/plans/` | `planner.py:396-397` | 目录存在 + 内容 |
| 6 | `audit.jsonl` | `<ISO>/fi_data/task_root/output/_agent/audit.jsonl` | `AuditLogger`（`audit.py:16,33`） | 同上 |
| 7 | 日志 | `<ISO>/fi_data/logs/` | driver / `logging.FileHandler` | 目录 + 每个文件 |
| 8 | JSON 证据 | `<ISO>/fi_data/evidence/` | driver | 同上 |
| 9 | CSV 导出 | `<ISO>/fi_data/evidence/*.csv` | driver（台账 dump） | 同上 |
| 10 | 临时文件 | `<ISO>/fi_data/tmp/` | `tempfile`（需 `TMPDIR`/`TEMP`/`TMP` 重定向） | **环境变量 + 实际文件位置** |
| 11 | 工作流中间产物 | `<ISO>/fi_data/artifacts/` | mock 工具 | 目录 |
| 12 | rendered / reports | `<ISO>/fi_data/task_root/output/<sample>/agent/{renders,reports}` | `render.py:443`、`project_tools.py:565` | 目录 |

### 2.2 为什么第 10 项（临时文件）最容易被漏

`app.py:16` `import tempfile`，`/segment` 用 `tempfile.mkdtemp()`（`app.py:866` finally 清理）。E1-E4 虽不启动 Web，但**任何使用 `tempfile` 的库代码都会写系统 TEMP**（如 `C:\Users\<user>\AppData\Local\Temp`）。

这不属于「污染生产项目」，但属于「污染宿主」。规范要求：

```python
os.environ["TMPDIR"] = str(ISO / "fi_data" / "tmp")
os.environ["TEMP"]   = str(ISO / "fi_data" / "tmp")
os.environ["TMP"]    = str(ISO / "fi_data" / "tmp")
tempfile.tempdir = str(ISO / "fi_data" / "tmp")   # 覆盖已缓存的默认值
```

**注意**：`tempfile.tempdir` 是模块级缓存，仅设环境变量不够（若 `tempfile` 已被 import 且用过）。**两者都要设**。

---

## 3. 路径检查算法（六层：L0~L5）

### 3.1 六层检查

```python
def assert_isolated(path: Path, iso: Path, *, write: bool = True) -> None:
    # L0 隔离根自身不得是符号链接（否则 L2 会被"合法地"骗过）
    if iso.is_symlink():
        raise SystemExit(f"[L0] 隔离根是符号链接: {iso}")

    # L1 绝对路径
    if not path.is_absolute():
        raise SystemExit(f"[L1] 非绝对路径: {path}")

    # L2 解析符号链接后再判断
    resolved = path.resolve(strict=False)
    if not resolved.is_relative_to(iso.resolve()):
        raise SystemExit(f"[L2] 越界: {resolved} 不在 {iso}")

    # L3 未解析的原始路径链上不得有符号链接
    #    ⚠ 必须用「原始 path」而非 resolved：resolve() 已展开 symlink，
    #      对 resolved 的祖先做 is_symlink() 永远不会命中（这是无效检查）
    probe = path.absolute()
    for parent in [probe, *probe.parents]:
        if parent.is_symlink():
            raise SystemExit(f"[L3] 路径含符号链接: {parent}")
        if parent == iso:
            break

    # L4 生产黑名单（字符串级双保险）
    s = str(resolved).replace("\\", "/").lower()
    for bad in ("d:/re.0/output", "d:/re.0/data", "d:/re.0_v5_stage05_langgraph",
                "d:/re.0_v5_phase1_1", "d:/re.0_v5_phase1_2"):
        if s == bad or s.startswith(bad + "/"):
            raise SystemExit(f"[L4] 命中生产黑名单: {resolved}")

    # L5 最近存在的祖先必须在 ISO 内
    #    ⚠ 不能要求「父目录必须已存在」：store.py:86 / upload.py:81 会
    #      mkdir(parents=True)，首次启动时 output/agent/ 本就不存在。
    #      要求父目录存在会把合法写入判成失败。
    if write:
        anchor = resolved.parent
        while not anchor.exists() and anchor != anchor.parent:
            anchor = anchor.parent
        if not anchor.resolve().is_relative_to(iso.resolve()):
            raise SystemExit(f"[L5] 最近存在祖先越界: {anchor}")
```

> **两处修正说明**（相对本文件初稿）：
> 1. **L3 原写法无效**：`resolved` 是 `resolve()` 的结果，其路径链已被完全展开，对其祖先调 `is_symlink()` 永不命中。必须回到**未解析**的 `path.absolute()` 上检查。
> 2. **L5 原写法与代码冲突**：`store.py:86` 与 `upload.py:81` 都用 `mkdir(parents=True, exist_ok=True)`，首次启动时父目录**必然不存在**。原「父目录必须已存在」会把合法写入判为失败。改为「最近存在的祖先必须落在 ISO 内」。
> 3. **新增 L0**：`iso` 本身若是符号链接（junction），`resolve()` 后 L2 比较的是同一个解析结果，**判定会通过**。必须在入口处显式拒绝。

### 3.2 为什么需要 L0 与 L3 双层符号链接检查

| 攻击/误配方式 | 被哪层拦住 |
|---|---|
| `D:/RE.0_v5_g1` 本身是 junction → `D:/RE.0` | **L0** |
| `fi_data` 是指向 `D:/RE.0/output` 的 junction | **L3**（原始路径链检查） |
| 路径含 `..` 穿越 | L2（`resolve` 规范化后越界） |
| 大小写差异绕过 | L4（字符串规范化） |

### 3.3 为什么需要 L4（字符串黑名单）

若 `resolve()` 因为文件不存在（`strict=False`）而保留了 `..` 或大小写差异，L2 可能漏判。L4 用规范化的字符串前缀做第二道，成本近乎零。

**注意**：L4 是**补充**不是**替代**。只有 L4 没有 L2 时，`D:/RE.0/output/../output` 这类路径会绕过。

---

## 4. 禁止事项（硬规则）

| # | 禁止 | 原因 |
|---|---|---|
| 1 | 默认参数回退到主仓路径 | `TaskService(root_dir=None)` 之类若回退到 `PROJECT_ROOT`，隔离瞬间失效 |
| 2 | 写入 `D:/RE.0_v5_stage05_langgraph` | 该 worktree 存有阶段 0.5 历史证据，写入即破坏证据 |
| 3 | 写入 `D:/RE.0_v5_phase1_1` / `_phase1_2` | 其他阶段 worktree，不得污染 |
| 4 | 使用相对路径构造写入点 | 依赖 cwd，`cd` 一下就跑偏 |
| 5 | 用 `os.path.join` 拼接后不 `resolve` | Windows 下 `..` 与大小写问题 |
| 6 | 复制生产 `agent_context.db` / `tasks.jsonl` 到隔离目录 | 会带入真实任务历史，污染断言 |
| 7 | 在隔离目录内软链到 `D:/RE.0/models` | 权重可只读引用，但**必须显式声明为只读**，且不得在路径检查中放行写 |

### 4.1 关于第 7 项的特殊处理

模型权重（45MB，3 个 `.pth`）在隔离 worktree 中**已由 git 检出**（实测 `git ls-files models/` = 3 个文件），因此 **E1-E4 不需要软链、不需要复制**。

若未来某场景必须引用主仓权重，规范要求：以**只读**模式打开，且在 `assert_isolated(..., write=False)` 中显式白名单该路径，**不得**放宽全局检查。

---

## 5. 检查时机（三个必须点）

| 时机 | 检查内容 | 失败动作 |
|---|---|---|
| **进程启动** | 全部 12 项路径的**父目录**存在性 + L1~L5 | `SystemExit(10)` |
| **每次写操作前** | 该次目标的 L1~L5（写模式） | `SystemExit(11)` |
| **进程结束** | ① 生产四文件哈希 == 登记值；② 隔离目录内文件清单符合预期（无越界）；③ 每个 SQLite `integrity_check` | `SystemExit(12)` + 保留现场 |

**为什么结束也要查**：启动检查只能证明「起点正确」，不能证明「过程中没有跑偏」。中间某处若用了硬编码绝对路径，只有结束时的清单核对能发现。

---

## 6. 生产哈希核对规范

| 文件 | 登记值（前 12） | 检查时机 |
|---|---|---|
| `D:/RE.0/output/agent/tasks.jsonl` | `38ea250927a5` | 启动前、结束后 |
| `D:/RE.0/output/agent/agent_context.db` | `46805f36c421` | 启动前、结束后 |
| `D:/RE.0/src/ui/teeth_viewer_web.html` | `c223d521f649` | 启动前、结束后 |
| `D:/RE.0/src/inference/predictor.py` | `f8d6fd2997c1` | 启动前、结束后 |
| `D:/RE.0/output/agent/plans/` | 198 个文件 | 启动前、结束后 |

**差异处理**：
1. **立即中止**整轮（不是继续跑完再报告）；
2. 不尝试恢复；
3. 保留现场（含 `fi_data/` 全目录）；
4. 报告实际变化 + 可能原因。

---

## 7. 目录预建清单（获批后建，**不是本批次**）

```
D:/RE.0_v5_fault_injection/fi_data/
├── checkpoints.sqlite            # 由 SqliteSaver 创建
├── operation_ledger.sqlite       # 由 driver 创建
├── task_root/
│   └── output/agent/             # 由 TaskService/ChatStore 创建
│       ├── agent_context.db
│       ├── tasks.jsonl
│       └── plans/
├── logs/
├── evidence/
├── tmp/
└── artifacts/
```

**只有 `fi_data/` 及其子目录允许被预建；三个 `.sqlite`/`.db` 必须由被测代码创建**（否则无法证明「创建责任」落在正确位置）。

---

## 8. 与 Batch005 原设计的三道校验对比

| 项 | Batch005 原设计 | 本规范 | 差异 |
|---|---|---|---|
| 路径范围 | 只 3 个 SQLite + 2 条黑名单 | **12 类资源** | +9 类 |
| 检查层次 | `resolve` + `is_relative_to` | **6 层（L0 隔离根符号链接 / L1 绝对路径 / L2 越界 / L3 原始链符号链接 / L4 字符串黑名单 / L5 最近存在祖先）** | +4 层 |
| 符号链接 | 未提 | **L3 显式拒绝** | 新增 |
| 临时文件 | 未提 | **环境变量 + `tempfile.tempdir` 双设** | 新增 |
| 检查时机 | 启动时 | **启动 / 每次写 / 结束** | +2 个时点 |
| 结束清单核对 | 未提 | **要求文件清单符合预期** | 新增 |
| TaskService DB 位置 | `fi_data/task_root/output/agent/agent_context.db` | 同（正确，无需改） | — |

---

## 9. 状态

| 项 | 状态 |
|---|---|
| 本规范是否已实施 | **否**（未创建任何目录、未写任何脚本） |
| 是否可作为 R2 执行依据 | 需 `R2-1` 批准 |
| 是否覆盖「不只三个 SQLite」 | **是**，12 类资源 |
| 是否引入对主仓的改动 | **否** |
| 当前 | `READY_FOR_USER_REVIEW` |
