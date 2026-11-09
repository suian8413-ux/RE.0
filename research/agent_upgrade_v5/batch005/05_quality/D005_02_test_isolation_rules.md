# D005-02 测试隔离规则

**批次**：`V5-BATCH-20260707-005`｜**任务**：D005（指令 §七）
**权限**：R0 只读 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**指令硬要求**：**构造 `ChatStore`、`TaskService` 等有副作用对象之前，必须验证 `root_dir`**

---

## 1. 为什么必须前置校验（三个真实副作用）

| # | 副作用 | 代码位置 | 触发条件 |
|---|---|---|---|
| **S1** | `ChatStore.__init__` 即 `executescript`（建 `chat_messages` + 3 索引） | `store.py:402-406` | **只要构造就执行** |
| **S2** | `TaskService.__init__` 即 `_recover_stale()`（把遗留 `RUNNING/CREATED/PLANNING` 改 `INTERRUPTED`） | `service.py:44` | **只要构造就执行** |
| **S3** | `TaskStore` 追加写 `tasks.jsonl` | `taskstore.py`（`_SAFE_ACTIONS` 落盘） | 有执行类动作时 |
| **S4** | `AuditLogger` 追加写 `output/_agent/audit.jsonl` | `audit.py:33-36` | 有工具调用且传了 logger |
| **S5** | `V5Agent` 创建任务 | `agent_core.py:_ensure_task` | 每次对话 |

**S1+S2 已在 2026-11-06 17:52:17 真实改过生产库**（`P0-R1`，`247fc0a7…` → `46805f36c421`）。这就是为什么必须强制校验。

## 2. 三道闸门（`ISO-1`，缺一不可）

### 闸门 A：路径白名单断言（构造前）

```python
# 契约要求：任何隔离脚本/测试在构造有副作用对象前必须调用
def assert_isolated(root: Path) -> None:
    r = Path(root).resolve()
    PROD = [Path("D:/RE.0/output").resolve(),
            Path("D:/RE.0_v5_stage05_langgraph").resolve()]   # 历史隔离也不复用
    assert r.is_absolute(), "root 必须绝对路径"
    for p in PROD:
        assert not (r == p or r.is_relative_to(p)), f"禁止使用生产/历史根：{p}"
    assert "output/agent" not in r.as_posix() or "_iso" in r.as_posix() \
        or "fi_data" in r.as_posix() or "tmp" in r.as_posix().lower(), \
        "root 必须位于隔离目录（_iso/fi_data/tmp）"
    r.mkdir(parents=True, exist_ok=True)   # 确保存在
```

**依据**：阶段 0.5 已验证此模式可行（`stage0_5/common.py:26-34 assert_isolated()`）。

### 闸门 B：生产哈希前后校验（运行前 + 运行后）

| 时点 | 动作 |
|---|---|
| 运行前 | 记录 `tasks.jsonl` / `agent_context.db` / `plans` 数量的 sha256 |
| 运行后 | 重新计算并 `assert equal`；不等 → **立即失败并保留现场** |

**基线值（当前）**：`38ea250927a5` / `46805f36c421` / 198 个 plans。

### 闸门 C：对象构造点审计（静态 + 运行时）

| 手段 | 内容 |
|---|---|
| 静态 | CI/Grep 检查：所有 `TaskService(` / `ChatStore(` / `TaskStore(` 调用点，其第一个参数必须来自 `tmp_path` / `isolated_root` / `TemporaryDirectory`，**不得**是 `ROOT` / `PROJECT_ROOT` / 字面量 `"output"` |
| 运行时 | 在 `conftest.py` 中 monkey-patch `Path.cwd` 不必要；改为在 fixture 中 `assert_isolated()` |

## 3. 生产路径黑名单（绝对禁止出现在测试写入路径）

| 路径 | 保护级别 |
|---|---|
| `D:/RE.0/output/agent/agent_context.db` | **R4** |
| `D:/RE.0/output/agent/tasks.jsonl` | **R4** |
| `D:/RE.0/output/agent/plans/**` | **R4** |
| `D:/RE.0/output/_agent/audit.jsonl` | R4（历史 803 行） |
| `D:/RE.0/output/<case>/**`（真实产物） | R4 |
| `D:/RE.0/data/**` | R4（1200+127 OBJ, 38MB STL） |
| `D:/RE.0/src/inference/predictor.py` | R3（受保护） |
| `D:/RE.0/src/ui/teeth_viewer_web.html` | R3（受保护） |
| `D:/RE.0_v5_stage05_langgraph/**` | 历史隔离，**不复用** |

## 4. 测试环境识别（三级）

| 级别 | 标识 | 允许写 | 允许真实工具 |
|---|---|---|---|
| **T0 生产** | `D:/RE.0/output` | ❌ 禁止测试 | ❌ |
| **T1 隔离服务** | `D:/RE.0_v5_g1/output` | ✅ 仅该目录 | ❌ |
| **T2 单元隔离** | `tmp_path` / `TemporaryDirectory` | ✅ 仅该目录 | ❌（mock） |
| **T3 故障注入** | `D:/RE.0_v5_fault_injection/fi_data` | ✅ 仅该目录 | ❌ |

**规则**：测试代码**不得**具备「自动降级到 T0」的路径。若 `root` 校验失败 → **立即 `SystemExit`**，不得 fallback。

## 5. 现有 36 个测试的隔离审计（实测）

| 分类 | 数量 | 结论 |
|---|---|---|
| 构造 `TaskService`/`ChatStore`/`TaskStore` | **2**（`test_v431_recovery.py`、`test_v431_execution.py`） | ✅ **都用 `tempfile.TemporaryDirectory()`**（`:92`、`:167`）→ 已隔离 |
| 其余 34 个 | 34 | 不构造有副作用对象；多数为纯函数/工具 schema/AGENT 逻辑 |
| 存在写生产风险的实例 | **0**（本批次实测未发现） | ✅ |

**但有隐患**：36 个测试**全部**有 `ROOT = ...` 推导用于 `sys.path`，若未来有人把 `ROOT` 传给 `TaskService` → 立即污染。**闸门 C 静态检查即为防此。**

## 6. 失败现场保留（指令要求）

| 项 | 要求 |
|---|---|
| 失败时 | **不清理**测试目录；打印路径 |
| 保存内容 | 控制台日志、隔离 DB 副本、`task_events` 导出、断言差异 |
| 生产保护 | 失败时若发现生产哈希变化 → **立即中止整轮**，登记 `B005-R16` |
| 禁止 | 失败后自行 `rmtree` 掩盖 |

## 7. 与 R2 的一致性

- E1-E4（`A005_09`）方案已含三闸门（`assert_isolated` + 生产哈希 + 独立目录）
- 本规则与 `A005_09 §3` **一致，不冲突**
- **本批次未运行任何隔离测试**

## 8. 结论

| 项 | 结果 |
|---|---|
| 隔离规则是否成文 | ✅ 本文件 |
| 是否已实现为代码 | ❌ **否**（无 `conftest.py`、无 `assert_isolated` 在 `tests/`） |
| 现有测试是否安全 | ✅ 2/2 有副作用测试已隔离；0 实例风险 |
| 运行时防护是否生效 | ❌ **无**（`B004-I10` 仍未解决） |
| 本批次动作 | **零执行** |
