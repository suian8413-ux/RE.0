# M1.2 D10 · 确认机制验收矩阵

**文档编号：** V5-M1.2-D10
**所属工作包：** WP-C
**配套：** D08（架构）、D09（入口矩阵）
**执行环境：** 隔离测试环境（D20）。M1.2 阶段不执行。

---

## 0. 本矩阵的三条硬规则

### 规则 1：断言 handler 调用次数，不是断言状态码

**「返回 403」不等于「没执行」。** 一个错误的实现完全可能是「先执行，再返回 403」。

因此每条负向用例必须同时断言：

```python
assert response.status_code == 403
assert spy_handler.call_count == 0        # ← 这条才是核心
```

**`spy_handler` 的构造**：在隔离环境中把目标工具注册为一个计数桩：

```python
class SpyTool:
    def __init__(self):
        self.call_count = 0
        self.calls = []
    def __call__(self, args):
        self.call_count += 1
        self.calls.append(args)
        return {"ok": True, "spy": True}
```

**这条规则排除的假测试**：任何「只检查 `if` 分支」的验收。

### 规则 2：每条用例必须能失败

**检验方法**：在实施前，用当前（未修复）代码跑一遍。**当前代码必须让它失败。**

若当前代码就能通过，说明这条用例测的不是本次修复的内容，删掉或重写。

### 规则 3：不使用「代码中存在某函数」作为通过条件

`grep -n "def issue_grant"` 存在 ≠ 机制生效。

**只有行为断言算通过。**

---

## 1. 测试夹具

```python
# tests/conftest_v5_grant.py（设计，不实施）
@pytest.fixture
def spy_registry():
    """带计数桩的注册表。"""
    spy = SpyTool()
    registry = build_registry(root_dir=TMP)
    registry.register(ToolSpec(
        "spy_write", "测试用写工具", PermissionLevel.SAFE_ACTION,
        SpyArgs, spy, requires_confirmation=True,
        side_effects=("write:test",)))
    registry.register(ToolSpec(
        "spy_read", "测试用读工具", PermissionLevel.READ,
        SpyArgs, spy, requires_confirmation=False))
    return registry, spy

@pytest.fixture
def task_with_pending_step(service):
    """创建一个停在 needs_confirmation 的任务。"""
    ...
```

**`spy_write` 与 `spy_read` 共用同一个 `SpyTool` 实例**，因此可以通过 `spy.calls` 区分是哪个工具被调。

---

## 2. GM 组：Grant 机制（24 条）

### 2.1 正向基线（必须先通过）

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| GM-01 | 合法 Grant 执行 `spy_write` | 成功 | `result.ok == True`；`spy.call_count == 1` |
| GM-02 | 无 Grant 执行 `spy_read` | 成功 | `ok == True`；`spy.call_count == 1`（只读不需要 Grant） |
| GM-03 | Grant 执行后，`task_events` 有 `grant_consumed` | 记录存在 | `SELECT count(*) WHERE event_type='grant_consumed' AND detail=<jti>` == 1 |

### 2.2 缺失与伪造

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| GM-04 | 无 Grant 执行 `spy_write` | 403 | `error.code == "grant_required"`；**`spy.call_count == 0`** |
| GM-05 | Grant 签名错误（改 1 字节） | 403 | `error.code == "grant_bad_signature"`；`spy.call_count == 0` |
| GM-06 | Grant 格式错误（非 base64url） | 403 | `error.code == "grant_malformed"`；`spy.call_count == 0` |
| GM-07 | Grant 用**另一个进程的 SECRET** 签发 | 403 | `grant_bad_signature`；`spy.call_count == 0` |
| GM-08 | 空的 `confirmation_token` 字符串 | 403 | 同上 |

**GM-07 的实现**：测试中启动两个 `ConfirmGate` 实例（模拟两个进程），用 A 签发的 Grant 交给 B 校验。

### 2.3 生命周期

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| GM-09 | 未过期 Grant（`exp = now + 60`） | 通过 | `ok == True`；`spy.call_count == 1` |
| GM-10 | 已过期 Grant（`exp = now - 1`） | 403 | `error.code == "grant_expired"`；`spy.call_count == 0` |
| GM-11 | 边界：`exp == now` | 403（严格小于） | 同上 |
| GM-12 | `iat` 在未来（时钟回拨） | 403 | `error.code == "grant_not_yet_valid"` |
| GM-13 | 第一次消费 | 成功 | `consume_event_once` 返回 True |
| GM-14 | **第二次消费同一 jti** | 403 | `error.code == "grant_replayed"`；`spy.call_count == 1`（只有第一次执行） |

**GM-14 是最重要的一条**：`call_count == 1` 而不是 `0`，因为第一次是合法的。

### 2.4 绑定（五元组）

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| GM-15 | Grant 的 `task_id` ≠ 实际任务 | 403 | `grant_task_mismatch`；`call_count == 0` |
| GM-16 | Grant 的 `step_id` ≠ 实际步骤 | 403 | `grant_step_mismatch`；`call_count == 0` |
| GM-17 | Grant 的 `plan_version` ≠ 当前版本 | 403 | `grant_version_mismatch`；`call_count == 0` |
| GM-18 | Grant 的 `tool_id` ≠ 实际工具 | 403 | `grant_tool_mismatch`；`call_count == 0` |
| GM-19 | 用 A 任务的 Grant 执行 B 任务 | 403 | `grant_task_mismatch` |

**GM-19 是 M1 文档里「防跨任务重放」的直接验证。**

### 2.5 并发

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| GM-20 | 同一 Grant 并发 10 次 | 恰好 1 次成功 | 成功数 == 1；`spy.call_count == 1`；其余 9 次 `grant_replayed` |
| GM-21 | 10 个不同 Grant 并发 | 全部成功 | 成功数 == 10；`call_count == 10` |
| GM-22 | 消费时数据库被锁（模拟） | 重试后成功或明确失败 | 不出现「部分写入」 |

**GM-20 验证 D08 Q5 的单语句原子性。** 若实现用了「先 SELECT 再 INSERT」，这条会失败（可能成功 2~10 次）。

### 2.6 重启

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| GM-23 | 签发 Grant → 重启 gate → 用旧 Grant | 403 | `grant_bad_signature`；`call_count == 0` |
| GM-24 | 重启后，任务状态 | `INTERRUPTED` | `task["status"] == "INTERRUPTED"`；plan 内 running 步骤变为 `interrupted` |

**GM-24 验证 `_recover_stale`（`service.py:46-83`）**，同时推翻 M1.1 的「永久卡住」结论。

---

## 3. EM 组：入口覆盖（18 条）

**每条入口都必须验证「改前能打穿、改后打不穿」。**

| # | 入口 | 输入 | 期望 | 断言 |
|---|---|---|---|---|
| EM-01 | E-A V5 confirm | `step_id=segment`（正确） | 执行 | `ok`；`call_count == 1` |
| EM-02 | E-A | `step_id=inspect`（错误步骤） | 403 | `call_count == 0` |
| EM-03 | E-A | 5 个词全试一轮（盲打） | **全部 403** | 5 次全 403；`call_count == 0` |
| EM-04 | E-A | 正确 `step_id` + 错误 `fingerprint` | 403 | `grant_fingerprint_mismatch`；`call_count == 0` |
| EM-05 | E-B task confirm | 正常 | 执行 | `ok`；`call_count == 1` |
| EM-06 | E-B | 任务状态为 `RUNNING` 时确认 | 400 | `call_count == 0` |
| EM-07 | E-B | 已 `COMPLETED` 的任务再确认 | 400 | `call_count == 0` |
| EM-08 | E-C v3 confirm | 有 waiting 任务 | 执行 | `ok`；`call_count == 1` |
| EM-09 | E-C | **无** waiting 任务时 `confirm=true` | 400 | `call_count == 0` |
| EM-10 | E-C | waiting 任务的 `plan_version` 已变（重规划） | 400 或 403 | `call_count == 0` |
| EM-11 | E-D 聊天 | 发「好」且有 pending 分割 | 不执行 | `call_count == 0`；回复含「任务流程」 |
| EM-12 | E-D | 发「确认」且有 pending | 不执行 | `call_count == 0` |
| EM-13 | E-E Skill | `ctx.confirm=True` 但无 Grant | 不执行 | `call_count == 0` |
| EM-14 | E-E | `ctx.grant=<valid>` | 执行 | `call_count == 1` |
| EM-15 | E-F V5Executor | 直接构造 `ToolCallRequest(confirm=True)` | 不执行 | `call_count == 0` |
| EM-16 | E-G MCP | 调用 `prepare_sample_report` | 工具不存在 | `not_found`；`call_count == 0` |
| EM-17 | E-H CLI | `--confirm` 跑 `run_segmentation` | 拒绝 | 退出码非 0；`call_count == 0` |
| EM-18 | E-I 复合工具 | `model.inspect` with `include_mesh_check` | 正常 | `check_mesh` 被调用（READ 无需 Grant） |

**EM-03 是 D04 A-5 的直接验证**：盲打 5 个词，改前必中，改后全拒。

**EM-15 验证 `executor_v5.py:109` 的硬编码已被删除**：即使传 `confirm=True` 也不生效。

---

## 4. RM 组：Replan 与版本（6 条）

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| RM-01 | 计划 v1 等待确认 → 用户确认 → 执行 | 成功 | `call_count == 1` |
| RM-02 | 计划 v1 等待 → 重规划为 v2 → 用 v1 的 Grant | 403 | `grant_version_mismatch`；`call_count == 0` |
| RM-03 | 计划 v1 等待 → 重规划为 v2 → 用户在 v2 上确认 | 成功 | `call_count == 1`；`plan_version == 2` |
| RM-04 | `resume=True` 跳过已成功步骤 | 不重跑 | 已完成步骤的 `call_count == 0` |
| RM-05 | `resume=True` 时 `needs_confirmation` 步骤重置为 pending | 需要新 Grant | 无 Grant → 403 |
| RM-06 | 连续两次重规划（v1→v2→v3） | 只有 v3 的 Grant 有效 | v1/v2 均 403 |

**RM-02 是 D08 Q4 的直接验证**：「用户确认的是旧计划，执行的是新计划」必须被阻止。

**RM-05 是 M1 遗留的一个风险点**：`execute_plan(resume=True)` 会把 `needs_confirmation` 重置为 `pending`（`planner.py:265-266` 注释）。重置后如果不重新校验 Grant，就会「用旧授权执行重置后的步骤」。

---

## 5. SM 组：sample_id 数据链（8 条，与 WP-E 共享）

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| SM-01 | 上传新文件 → 分割 | 任务 `COMPLETED` | 不是 `FAILED` |
| SM-02 | 同上，`sample_id` 被回填到 qc 步骤 | 是 | `task["plan"]["steps"][qc]["args"]["sample_id"] != ""` |
| SM-03 | 同上，QC 使用正确 sample_id | 是 | QC 报告的 `target == sample_id` |
| SM-04 | 同上，产物真实落盘 | 是 | `output/<sample_id>/manifest.json` 存在 |
| SM-05 | 缺 sample_id（人为清空） | QC 明确失败 | `Check("manifest", FAIL)`；任务 `FAILED` 且 error 指明 manifest |
| SM-06 | 分割失败（坏输入） | 任务 `FAILED`，QC 不标「分割失败」 | error 区分「分割」与「质检」 |
| SM-07 | 任务与产物可互查 | 是 | 由 `task.plan` 能找到 `output/<sample_id>` |
| SM-08 | 两个任务串行（单 worker） | 不互相干扰 | 各自产物目录独立 |

**SM-01 是 M1-R-32 的直接验证**：当前代码会让「分割成功但任务失败」。这条用例在未修复代码上**必须失败**（规则 2）。

---

## 6. TM 组：任务生命周期（10 条）

| # | 用例 | 期望 | 断言 |
|---|---|---|---|
| TM-01 | 创建任务，`confirm=False` | 停在 `WAITING_FOR_CONFIRMATION` | 状态正确 |
| TM-02 | 确认后执行完成 | `COMPLETED` | 状态正确 |
| TM-03 | 执行中取消 | `CANCELLED`，当前步骤后停止 | 后续步骤 `skipped` |
| TM-04 | 执行中重启服务 | `INTERRUPTED` | 不是 `RUNNING`；不是永久卡住 |
| TM-05 | 重启后产物完整 | detail 含「检测到完整 manifest」 | 见 `service.py:67-68` |
| TM-06 | 重启后产物不完整 | detail 含「产物不完整」 | 见 `:70-71` |
| TM-07 | 重启后无产物 | detail 含「未检测到输出产物」 | 见 `:73-74` |
| TM-08 | 同一任务重复提交 | 不重复执行 | `call_count == 1` |
| TM-09 | 单 worker 串行 | 第 2 个任务排队 | 时间戳有序 |
| TM-10 | 任务失败后重试 | 新任务，新 Grant | 旧 Grant 无效 |

**TM-04~TM-07 覆盖 `_recover_stale` 的三个分支**（`service.py:66-74`），这是 M1.1 误判为「不存在」的机制。

---

## 7. 汇总

| 组 | 条数 | 验证目标 |
|---|---|---|
| GM | 24 | Grant 机制本身 |
| EM | 18 | 9 条入口的覆盖 |
| RM | 6 | 版本与重规划 |
| SM | 8 | sample_id 数据链（WP-E） |
| TM | 10 | 任务生命周期（WP-E） |
| **合计** | **66** | |

加上 D07 的 36 条路径用例，**M2 验收总断言 102 条**。

---

## 8. 「必须失败」验证清单

**实施前，在未修复代码上运行这些用例，它们必须失败。若通过，说明用例无效。**

| 用例 | 在当前代码上的预期结果 |
|---|---|
| GM-04 | **通过**（当前无 Grant 概念，`requires_confirmation=True` 且有 `confirm=True` 就执行）→ **说明当前会放行，用例有效** |
| GM-05 | 同上 |
| GM-14 | **失败**（当前无消费机制，可重复执行）→ 用例有效 |
| GM-20 | **失败**（并发全部成功）→ 用例有效 |
| EM-03 | **失败**（5 个词盲打必中）→ 用例有效 |
| EM-11 | **失败**（「好」会执行）→ 用例有效 |
| EM-15 | **失败**（硬编码 `confirm=True`）→ 用例有效 |
| SM-01 | **失败**（分割成功但任务 FAILED）→ 用例有效 |

**「在当前代码上必须失败」是区分「真实验收」与「形式验收」的唯一标准。**

---

## 9. 未验证项

| # | 项 | 说明 |
|---|---|---|
| 1 | GM-20 的并发行为依赖 SQLite 写锁 | 需在真实 SQLite 上跑，不能用内存 mock |
| 2 | EM-09 的 `find_waiting` 需要 `conversation_id` | 已核验列与索引存在 |
| 3 | RM-05 的 `resume=True` 交互 | 需读 `planner.py:265-340` 完整实现 |
| 4 | SM-01~SM-08 依赖 WP-E 的修复 | 与 D15 联动 |

---

## 10. 一句话结论

**66 条用例里，最关键的不是那 24 条 Grant 测试，而是 §8 那张表——它规定了「哪些用例必须在旧代码上失败」，没有这张表，所有验收都可以是自证。**
