# V4.3.1 服务重启与中断任务专项报告

- 日期：2026-11-05
- 环境：`D:/RE.0/.venv`；测试服务端口 8022（专项）/ 8021（常规）
- 代码：结项修复提交 `fafad56` 之前的候选代码（修复本身随该提交入库）
- 证据：`docs/notes/v431_restart_recovery.json`

---

## 1. 结论

**VERIFIED（单进程部署）**：真实创建任务 → 进入 `RUNNING` → 强制终止服务 → 重启 → 原任务被标记为 `INTERRUPTED`，未盲目重跑；产物状态被记录；无重复输出目录；无残留 worker。

---

## 2. 受控中断测试

### 2.1 时间线

| 时间 | 事件 | 状态 |
|---|---|---|
| 13:05:37 | 服务启动（PID 40388） | - |
| 13:05:43 | 上传 + 生成计划 | `needs_confirmation` |
| 13:05:43 | 按 task_id 确认 | `RUNNING` |
| 13:05:43 | `run_segmentation` 进入 `running` | `RUNNING` |
| 13:05:47 | 杀进程前查询 | `RUNNING` |
| 13:05:48 | `taskkill /F /T` 终止 PID 40388 | 进程退出 |
| 13:05:48 | 停服后直接读 DB | `RUNNING`（未假完成） |
| 13:05:52 | 服务重启（PID 8800） | - |
| 13:05:53 | 查询原任务 | `INTERRUPTED` |

### 2.2 任务与产物

```
task_id   = task_20261105_130540_bd244320
file_id   = file_e179f1ec2dd24f87
output_dir= D:\RE.0\output\00OMSZGW_v431_20261105_130543
```

恢复后的 `artifact_state`：

```json
{
  "exists": true,
  "manifest": false,
  "manifest_ok": false,
  "stl": 0,
  "glb": 0,
  "fdi": 0,
  "summary": "输出目录存在；STL=0 GLB=0 manifest_fdi=0；manifest 与产物不一致或不完整"
}
```

任务错误信息：

> 服务重启导致任务中断；输出目录存在但产物不完整，未自动重跑，需人工处理。

### 2.3 重复输出与残留 worker

| 检查 | 结果 |
|---|---|
| 中断前输出目录快照 | `['00OMSZGW_v431_20261105_130543']` |
| 重启后输出目录快照 | `['00OMSZGW_v431_20261105_130543']` |
| 是否新增目录 | 否 |
| 8022 监听进程数 | 1 |
| 是否重新执行 | 否（无新事件、无新输出） |

### 2.4 事件

- 中断前 10 条事件；
- 重启后新增 `task_interrupted`，共 11 条；
- 没有第二次 `step_started run_segmentation`，证明未自动重跑。

---

## 3. 真实异常任务（非受控）

结项检查过程中发现一次真实异常：

- 任务：`task_20261105_131622_ae479e1b`
- 现象：确认后状态 `RUNNING`，但执行线程在写 `task_started` 事件时遇到
  `sqlite3.OperationalError: attempt to write a readonly database`；
  `TaskExecutor` 吞掉异常，任务停在 `RUNNING`。
- 处理：
  1. 服务重启后，`worker_id` 与当前进程不同，任务被标记 `INTERRUPTED`；
  2. 产物检查：输出目录不存在，提示"未自动重跑，需人工处理"；
  3. 代码修复：SQLite 瞬时 `readonly/locked/busy` 写重试；`_run` 全流程异常兜底为 `FAILED`，不再假 `RUNNING`。
- 回归：`tests/test_v431_recovery.py` 注入一次 `readonly` 异常，断言任务落库 `FAILED` 并写 `task_failed` 事件（13/13 通过）。

该任务当前状态：

```
INTERRUPTED
服务重启导致任务中断；未检测到输出产物，未自动重跑，需人工处理。
```

---

## 4. 恢复策略

### 4.1 状态区分

| 场景 | 处理 |
|---|---|
| 尚未开始（`CREATED/PLANNING`） | 标记 `INTERRUPTED`（未产生写入） |
| 已开始、结果未知（`RUNNING`） | 检查输出目录 / manifest / STL / GLB，标记 `INTERRUPTED` |
| 已完成（`COMPLETED`） | 不处理 |
| 已失败/取消（`FAILED/CANCELLED`） | 不处理 |

### 4.2 为什么不自动重跑

- 分割属于 SAFE_ACTION，可能已产生部分文件；
- 盲目重跑会与残留产物冲突，甚至覆盖/重复；
- 当前策略：记录产物状态，交人工确认；V5 再实现"安全检查点 + 可恢复执行"。

### 4.3 识别方式

- 每个 `TaskService` 进程启动时生成 `worker_id`；
- 任务创建时写入 `worker_id`；
- 重启后，`worker_id` 与当前进程不同的 `RUNNING/CREATED/PLANNING` 任务立即判定为上个进程遗留；
- 旧库无 `worker_id` 的任务：保守处理，仅超过 30 分钟无更新才标记。

---

## 5. 验收项

| 要求 | 结果 |
|---|---|
| 中断前任务状态 | `RUNNING` |
| 服务停止时间 | 13:05:48 |
| 重启后任务状态 | `INTERRUPTED` |
| 状态变化记录 | `task_interrupted` 事件 |
| 是否重新执行 | 否 |
| 是否产生重复输出 | 否 |
| 是否存在残留 worker | 否（监听进程 1 个） |
| 是否区分未知结果 | 是（artifact_state + 人工复核提示） |

---

## 6. 限制

1. **单进程假设**：`worker_id` 方案假设同一 DB 只有一个 TaskService 进程。多进程部署需改为心跳/租约，否则会把另一个进程的活跃任务误判为中断。
2. **无法强杀分割线程**：进程被 `taskkill /F` 时 GPU/CPU 计算随进程终止；若只是调用方超时，后台线程可能继续写盘（见 `known_issues.md`）。
3. **未实现自动恢复**：本轮只做"识别 + 标记 + 产物检查"，不做断点续跑；符合 V4 边界，恢复执行属于 V5。
4. **旧库兼容**：无 `worker_id` 的历史任务仍按 30 分钟阈值处理，可能在重启后短暂显示 `RUNNING`。

---

*本报告所有状态均来自真实进程终止/重启与数据库记录，不是模拟。*
