# R3 测试隔离方案

**批次：** `V5-BATCH-20261107-006` 第二轮
**权限：** R1 方案编制，**未执行任何测试**
**目标：** 保证 R3 的所有测试**不可能写生产**

---

## 1. 隔离的三条硬线

| # | 硬线 | 机制 | 违规后果 |
|---|---|---|---|
| 1 | **代码在独立 worktree** | `D:/RE.0_v5_impl`，`file://` 路径不可能是主仓 | 若在 `D:/RE.0` 跑 → 直接失败 |
| 2 | **数据在临时目录** | `tempfile.TemporaryDirectory()` | 若用主仓 `output/` → 立即断言失败 |
| 3 | **端口不冲突** | 测试**不启服务**；仅 `R3-S` 视觉验证用 8032 | 若绑 8000 → 与生产抢端口 |

**测试全程不启动 HTTP 服务。** 唯一需要服务的场景是 `R3-S` 视觉验证，单独授权。

---

## 2. 一个必须点名的高危陷阱：无参 `ProjectToolbox()`

`project_tools.py:118-121`：

```python
self.root_dir = Path(root_dir or Path(__file__).resolve().parents[3]).resolve()
self.output_root = Path(output_root or self.root_dir / "output").resolve()
```

**`root_dir` 默认值是 `parents[3]` —— 也就是模块所在仓库的根。**

如果在主仓里 `import` 后写 `ProjectToolbox()`（不传参），`root_dir` = `D:\RE.0`，`output_root` = `D:\RE.0\output`。

**好消息**：`AuditLogger.__init__`（`audit.py:15-16`）只算路径、**不 mkdir、不写文件**。真正写入在 `log()`（`audit.py:33-36`）。

**坏消息**：任何一次工具调用只要触发 `log()`，就会在 `<root>/output/_agent/audit.jsonl` 追加一行。**如果 root 是主仓，就是写生产。**

**所以本方案规定**：

> **R3 测试中禁止出现 `ProjectToolbox()`（无参）。** 必须写 `ProjectToolbox(root_dir=tmpdir)`。

**并且加一条静态检查**（可自动化）：

```python
# tests/test_v5_state_source_guard.py 里加一条
import re, pathlib
pat = re.compile(r"ProjectToolbox\(\s*\)")   # 无参调用
for p in pathlib.Path("tests").glob("test_character*.py"):
    assert not pat.search(p.read_text(encoding="utf-8")), \
        f"{p} 存在无参 ProjectToolbox()，会指向主仓"
```

同样的陷阱存在于 `TaskService(root_dir)`——但它**没有默认值**（`service.py:35` 是必填位置参数），所以不会误用。**只有 `ProjectToolbox` 有 `or parents[3]` 兜底。**

---

## 3. 测试数据方案

### 3.1 Character 纯模型测试（T1~T14）

**零数据库、零文件。**

```python
from src.character.manager import CharacterManager
from src.character.models import CharacterEvent

mgr = CharacterManager()
assert mgr.current().state == CharacterState.IDLE
```

**隔离级别：最高**（纯内存）。

### 3.2 Adapter 测试（A1~D1）

需要真实 `TaskStore`。**用临时根**：

```python
import tempfile
from pathlib import Path
from src.agent.context.store import TaskStore

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    store = TaskStore(root)          # → <td>/output/agent/agent_context.db
    store.create(task_id="t1", conversation_id="c1", goal="g",
                 kind="segmentation", status="CREATED", plan={})
    store.add_event("t1", "task_started", status="RUNNING")

    adapter = AgentEventAdapter(store, task_id="t1")
    events = adapter.poll()
    assert len(events) == 1
```

**这会产生什么文件**：

```
<td>/output/agent/agent_context.db
<td>/output/agent/agent_context.db-wal   （可能）
<td>/output/agent/agent_context.db-shm   （可能）
```

**`tempfile.TemporaryDirectory()` 退出时整目录删除。零残留。**

**这是仓库既有模式**：`tests/test_v431_recovery.py:92`、`tests/test_v431_execution.py:167` 均如此（Batch005 已核）。

### 3.3 前端测试（T1~T10）

`tests/test_v5_state_alias.mjs` **只读** `src/ui/v5/js/states.js`，内存 import。**零文件写入。**

### 3.4 静态守卫测试

只读源码做正则断言。**零写入。**

---

## 4. 六层路径断言（沿用 A005R_04，简化为三层）

完整六层（L0~L5）是为 R2 异常注入设计的，R3 测试场景更简单。**采用三层足够**：

```python
def assert_isolated(path: Path, iso: Path) -> None:
    # L1 必须绝对路径
    assert path.is_absolute(), f"[L1] 非绝对: {path}"
    resolved = path.resolve()
    # L2 必须在临时根内
    assert resolved.is_relative_to(iso.resolve()), f"[L2] 越界: {resolved}"
    # L3 生产黑名单（字符串双保险）
    s = str(resolved).replace("\\", "/").lower()
    for bad in ("d:/re.0/output", "d:/re.0/data"):
        assert not (s == bad or s.startswith(bad + "/")), f"[L3] 命中生产: {resolved}"
```

**用在哪**：Adapter 测试的 `setUp` 里断言 `store.db_path` 落在 `td` 内：

```python
assert_isolated(store.db_path, root)
```

**这是把"我以为它在临时目录"变成"机器验证它在"。**

---

## 5. 测试运行方式（环境约束下的唯一选择）

| 项 | 实测 | 结论 |
|---|---|---|
| `pytest` | **不存在**（`No module named pytest`） | 不能用 |
| `unittest discover` | **发现 0 用例** | 不能用（测试非 unittest 风格） |
| `run_all.py` | **不存在** | 不能用 |
| `node` | **v22.22.2 存在** | ✅ 可用于 `.mjs` 测试 |

**所以两种运行方式并存**：

```bash
# Python 侧（自执行脚本，与仓库现有 36 个测试一致）
# 注意：_impl worktree 无 .venv，复用主仓解释器（Batch006 R1 已确认 .pth 无路径污染）
"D:/RE.0/.venv/Scripts/python.exe" tests/test_character_system.py
"D:/RE.0/.venv/Scripts/python.exe" tests/test_character_adapters.py
"D:/RE.0/.venv/Scripts/python.exe" tests/test_v5_state_source_guard.py

# JS 侧
node tests/test_v5_state_alias.mjs
```

**工作目录必须是 `D:/RE.0_v5_impl`**（不是主仓），否则 `sys.path[0]` 可能指向主仓。

**每个脚本的退出码语义**：

```python
if __name__ == "__main__":
    sys.exit(0 if failed == 0 else 1)
```

**这是唯一的机器可判读信号**。人工看 `print` 不算证据。

---

## 6. 测试证据模板（用户 §8.3 八项，逐项对应）

每个模块完成后**必须**按此模板提交，缺项视为未完成：

```markdown
## 模块：<名称>

### 1. 测试命令
  <完整命令行，可直接复制执行>

### 2. 原始输出
  ```
  <完整 stdout，不裁剪、不省略>
  ```
  （若超过 100 行，附文件路径 + 首尾各 20 行）

### 3. 通过 / 失败数量
  passed: N   failed: M

### 4. 未覆盖项
  | 项 | 为什么没覆盖 | 后续计划 |
  |---|---|---|
  | ... | ... | ... |

### 5. 测试数据位置
  临时目录（已删除）／具体路径（若保留）
  DB 路径：<td>/output/agent/agent_context.db（临时，已清理）

### 6. Git 提交
  branch: feature/v5-r3-character
  commit: <sha>
  files: <git show --stat 输出>

### 7. 生产基线对比
  before: tasks.jsonl=38ea250927a5  db=46805f36c421  plans=198
  after : tasks.jsonl=<值>           db=<值>            plans=<值>
  结论：ALL_UNCHANGED / CHANGED（若 changed 则本条不通过）

### 8. 隔离证据
  - 测试内 assert_isolated 通过
  - 测试后 <td> 已删除（ls 确认）
  - 生产 output/agent/ mtime 未变
```

**第 8 项是本方案特有的要求**，因为 R3 涉及数据库读，必须证明"读的是临时库"。

---

## 7. 禁止清单（与用户 §8.1 逐条对应）

| 用户禁止项 | 本方案如何保证 |
|---|---|
| 用生产 SQLite 作测试写入目标 | 全部 `tempfile.TemporaryDirectory()`；`assert_isolated` 机器断言 |
| 用生产 `tasks.jsonl` 作写入目标 | 同上（同 `root` 推导） |
| 用生产 `plans/` 作写入目标 | 同上（`planner.py:396` 也用 `root`） |
| **备份后恢复掩盖污染** | **禁止任何 `cp`/`copy` 生产文件到测试目录**；测试只写 tempdir |
| 测试日志写入生产审计目录 | 禁止无参 `ProjectToolbox()`（§2）；Adapter 测试传入 `tmpdir` |

**额外一条（本方案自加）**：

| 禁止 | 原因 |
|---|---|
| 在 `D:/RE.0`（主仓）内运行 R3 测试 | `__file__` 推导会指向主仓，即使 root 传 tmpdir，`sys.path` 仍可能加载主仓模块 |

**所以所有 R3 测试必须在 `D:/RE.0_v5_impl` 内执行**，工作目录也是 `_impl`。

---

## 8. 测试与生产库的只读核对（允许，但要声明）

R3 执行期间**允许**做一次只读生产查询作为"基线对比"：

```python
sqlite3.connect('file:D:/RE.0/output/agent/agent_context.db?mode=ro', uri=True)
```

**但这不属于"测试"，属于"证据采集"**，必须：

- 用 `mode=ro`（不是"我保证不写"）
- 查询后立即核对哈希
- 记录在 `production_baseline_report.md`

**禁止**在测试脚本内部连生产库（哪怕是只读）。测试与证据采集必须分开。

---

## 9. 测试覆盖率的最低要求（诚实版）

| 模块 | 最低覆盖 | 说明 |
|---|---|---|
| `models.py` | 全部 5 个类的构造 + 字段 | 数据结构，易测 |
| `event_protocol.py` | 15 个事件词的 `normalize` + `dedup_key` 3 种缺失场景 | 表驱动测试 |
| `state_mapper.py` | §4.2 映射表 **20 行全覆盖** | 表驱动 |
| `manager.py` | T1~T14 | 用户指定 |
| `interfaces.py` | `issubclass` 断言 | 契约 |
| `adapters/workbench.py` | `snapshot()` 字段完整 | 快照测试 |
| `adapters/desktop.py` | `probe_result == "NONE"` | 一行 |
| `adapters/agent_event.py` | A1~A5 | 临时库 |
| `adapters/task_state.py` | B1~B4 | 临时库 |

**不承诺行覆盖率百分比**——因为无 pytest-cov，无法测。**承诺"每个公开方法至少 1 条用例"**，这是可人工核对的。

**这是一处必须承认的能力缺失**：没有覆盖率工具，就只能靠"方法清单 vs 用例清单"人工比对。登记为 `B006R2-R21`。

---

## 10. 已知无法自动化验证的部分

| 项 | 为什么不能 | 替代 |
|---|---|---|
| `workbench.html` 的实际渲染 | 需要浏览器 | `R3-S` 单次视觉验证 + 截图 |
| CSS 颜色是否真的变黄 | 同上 | 截图目视 |
| 12 条历史任务在 UI 上的显示 | 需要真实数据 + 浏览器 | `R3-S` 时人工核对 1 条即可 |
| Character 状态在真实 SSE 流下的更新 | SSE 未实现 | 后续阶段 |

**这四项在验收报告中必须标 `NOT_VERIFIED`，不得含糊为"应该没问题"。**

---

## 11. 本单新增风险

| ID | 风险 | 等级 |
|---|---|---|
| `B006R2-R21` | 无 pytest-cov，无法给出行覆盖率，只能人工核对方法覆盖 | 低 |
| `B006R2-R22` | 无参 `ProjectToolbox()` 陷阱若被误用会写主仓审计日志 | **中**（已加静态守卫） |
| `B006R2-R23` | 前端渲染只能靠 `R3-S` 单次人工验证，无回归保护 | 中 |

---

## 12. 待裁定

| ID | 事项 | 选项 |
|---|---|---|
| `R2-D10` | 是否接受"无覆盖率工具、靠方法清单人工核对" | A：接受（推荐，零安装）／B：授权 `pip install pytest pytest-cov`（违反零安装原则） |
| `R2-D11` | 是否接受 `R3-S` 作为唯一视觉验证手段 | 同 `R2-D08` |

---

**文件状态：`READY_FOR_REVIEW`**
**本文件未执行任何测试。**
