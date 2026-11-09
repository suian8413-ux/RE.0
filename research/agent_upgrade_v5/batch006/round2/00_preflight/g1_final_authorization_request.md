# G1 第一阶段最终授权申请

**批次：** `V5-BATCH-20261107-006` 第二轮
**申请类型：** G1 隔离运行第一阶段（安全验证）
**申请状态：** `READY_FOR_USER_REVIEW`
**技术依据：** `g1_runtime_path_review.md`（本目录）、`batch006/01_preflight/g1_isolation_plan_v3.md`（第一轮）

---

## 1. 一句话

**用 5 分钟、5 个动作，证明"在隔离 worktree 里启动，所有写入都落在隔离目录，生产四文件哈希不变"。**

不测产品功能，不碰浏览器，不上传，不分割。

---

## 2. 申请的五项操作（必须整批）

| 编号 | 操作 | 精确命令/动作 | 风险 |
|---|---|---|---|
| `G1R-A1` | 创建隔离 worktree | `git worktree add D:/RE.0_v5_g1 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` | 只新增目录，不改主仓 |
| `G1R-A2a` | 创建隔离运行目录 | `mkdir -p D:/RE.0_v5_g1/output/agent` | 只写隔离目录 |
| `G1R-A2` | 启动隔离服务（8031） | 见 §4 | **唯一可能写生产的动作** |
| `G1R-A2b` | 调用 health | `curl http://127.0.0.1:8031/api/v5/health` | 会触发建库（**这是靶点**） |
| `G1R-A2c` | 停止服务 + post_stop 核验 | 按 PID kill + 哈希复检 + 端口复检 | 关闭进程 |

**为什么必须整批**：批 A1/A2a 而不批 A2，等于只建目录不验证，价值接近零；批 A2 而不批 A2c，等于起了服务关不掉，是**最坏组合**。

---

## 3. 三阶段证据（before / after / post_stop）

### 3.1 before —— 任何动作之前

在 `D:\RE.0` 执行，记录：

```bash
sha256sum output/agent/tasks.jsonl output/agent/agent_context.db \
          src/ui/teeth_viewer_web.html src/inference/predictor.py
find output/agent/plans -type f | wc -l
git rev-parse HEAD
git status --short -- src/
netstat -ano | grep -E ":(8000|8021|8031)\s"
```

**基线期望值**（本轮实测）：

| 项 | 期望 |
|---|---|
| `tasks.jsonl` | `38ea250927a5…`（48,167 B） |
| `agent_context.db` | `46805f36c421…`（503,808 B） |
| `teeth_viewer_web.html` | `c223d521f649…`（170,454 B） |
| `predictor.py` | `f8d6fd2997c1…`（97,803 B） |
| plans | 198 |
| HEAD | `83c28979…` |
| 端口 8031 | 未监听 |

**任一项不符 → 立即终止，不执行后续任何动作。**

### 3.2 after —— 服务启动且 health 返回之后

```bash
# ① 隔离目录内是否真的建了库
ls -l D:/RE.0_v5_g1/output/agent/agent_context.db
# ② 表数量（期望 4 表，不含 chat_messages）
<ISO>/.venv? 无 → 用主仓解释器：
"D:/RE.0/.venv/Scripts/python.exe" -c "import sqlite3;c=sqlite3.connect('D:/RE.0_v5_g1/output/agent/agent_context.db');print([r[0] for r in c.execute(\"select name from sqlite_master where type='table'\")])"
# ③ 进程真实打开的 DB（决定性证据）
#    → health 响应体里加不了，改用启动日志 + 文件时间戳
ls -l --time-style=full-iso D:/RE.0_v5_g1/output/agent/
# ④ 生产四文件哈希（核心）
sha256sum output/agent/tasks.jsonl output/agent/agent_context.db \
          src/ui/teeth_viewer_web.html src/inference/predictor.py
```

**通过判据（全部满足）**：

| # | 判据 | 期望 |
|---|---|---|
| A1 | health HTTP 状态码 | `200` |
| A2 | **`layers.agent_core.status`** | **`ok`**（不是 `degraded`） |
| A3 | `layers.tools_registered.count` | `14` |
| A4 | 隔离 DB 文件**存在** | `D:/RE.0_v5_g1/output/agent/agent_context.db` |
| A5 | 隔离 DB 表数量 | **4**（`tasks`、`task_events`、`files`、`sessions` 类；**不含 `chat_messages`**） |
| A6 | **生产四文件哈希** | **与 before 完全一致** |
| A7 | 生产 plans 数量 | **198** |
| A8 | `git status -- src/` | **空** |
| A9 | 主仓 `output/agent/` 目录 mtime | **未变**（证明没被写） |

> **A5 说明（本轮已实证，非推断）**：
>
> `_SCHEMA`（`store.py:20-76`）恰好建 **4 张表**：`files`、`conversations`、`tasks`、`task_events`。`chat_messages` 由 `ChatStore._CHAT_SCHEMA`（`store.py:360-379`）单独建，health 不触发 `ChatStore`。
>
> **实验验证**（本轮执行，`tempfile.TemporaryDirectory()` 内，零副作用）：
>
> ```
> TaskStore 单构造后表: ['files', 'conversations', 'tasks', 'task_events', 'sqlite_sequence']
> 业务表数: 4
> ```
>
> **判据因此改为"业务表恰好 4 张（不含 `sqlite_sequence`）"。**
>
> **若实测为 5 张（多出 `chat_messages`），说明 `ChatStore` 被意外构造** —— 这不是失败，而是**有价值的信号**：说明 health 的调用链比静态分析更长，需追查。

> **A2 是上一轮修正的关键**：`v5_agent_api.py:331` 恒返回 `{"ok": true}` 且 HTTP 200，构造失败只是把 `agent_core` 标成 `degraded`。**只看 200 会把失败当成功。**

### 3.3 post_stop —— 服务停止之后

```bash
# ① 端口释放
netstat -ano | grep -E ":8031\s"        # 期望：空
# ② 进程消失
tasklist | grep -i python                # 期望：无 8031 对应进程
# ③ 生产哈希第三次确认
sha256sum output/agent/tasks.jsonl output/agent/agent_context.db
# ④ 隔离库完整性（stop 时不能损坏）
"D:/RE.0/.venv/Scripts/python.exe" -c "import sqlite3;c=sqlite3.connect('D:/RE.0_v5_g1/output/agent/agent_context.db');print(c.execute('PRAGMA integrity_check').fetchone())"
# ⑤ WAL 文件是否残留（正常关闭应已 checkpoint）
ls -l D:/RE.0_v5_g1/output/agent/*.db*
```

**通过判据**：

| # | 判据 | 期望 |
|---|---|---|
| P1 | 8031 端口 | **未监听** |
| P2 | 生产四文件哈希 | **与 before 一致**（第三次） |
| P3 | 隔离库 `PRAGMA integrity_check` | `ok` |
| P4 | 隔离库 `-wal` | **不存在或大小为 0**（正常关闭已 checkpoint） |
| P4b | 隔离库 `-shm` | **允许存在**（见下方说明） |
| P5 | 隔离目录文件清单 | 已记录（作为第二阶段对比基线） |

> **P4b 说明（本轮实测修正）**：SQLite 在 WAL 模式下，只要有任何连接（**包括只读连接**）打开过库，就可能留下 `-shm`（共享内存索引），且 mtime 会更新。**因此不能把"`-shm` 存在"判为失败**——那不是数据残留。
>
> 真正的判据是两条：**`-wal` 大小为 0（无未提交事务）** + **`PRAGMA integrity_check` 为 `ok`**。
>
> 主仓现状可作参照：`agent_context.db-shm` 32,768 B 存在，`agent_context.db-wal` **0 B**，主库哈希稳定。

---

## 4. 启动方式（关键：必须这样启，否则不隔离）

**不能** `cd D:/RE.0_v5_g1 && python run.py`。原因：

- `run.py:74` `PORT = 8000` **硬编码**，无法配置为 8031
- `run.py:77-79` `RE0_ENTRY_URL` 只改**浏览器打开地址**，不改监听端口
- `run.py:190` 会**自动启动 VLM 子进程**（8010），引入额外不确定性
- `run.py:174-187` 会预加载上下颌模型（torch），提高启动失败概率

**推荐启动方式**（零代码修改，一行命令）：

```bash
cd D:/RE.0_v5_g1 && "D:/RE.0/.venv/Scripts/python.exe" -c "
import sys, os
sys.path.insert(0, 'D:/RE.0_v5_g1')
sys.path.insert(0, 'D:/RE.0_v5_g1/src')
from server.app import create_app
app = create_app()
app.run(host='127.0.0.1', port=8031, debug=False, use_reloader=False)
"
```

**四条安全理由**：

1. `sys.path` 前两位是 **worktree 路径**，`paths.py` 的棘轮插入的也是 worktree 的 `src` → 不会命中主仓
2. `from server.app import` 走 worktree 的 `src/server/app.py`（`__file__` = worktree）→ `_PROJECT_ROOT` = worktree
3. **不启动 VLM 子进程**、**不预加载模型**、**不自动开浏览器** → 副作用的表面积最小
4. `host='127.0.0.1'` 不对外暴露

**必须在启动前加一道断言**（在 `-c` 脚本内，`create_app()` 之前）：

```python
import sys
for p in sys.path:
    bad = ('d:\\re.0', 'd:/re.0')
    low = p.replace('\\','/').lower().rstrip('/')
    assert low not in ('d:/re.0', 'd:/re.0/src'), f'[ABORT] sys.path 含主仓: {p}'
print('[OK] sys.path 无主仓路径')
print('[OK] sys.path[:2] =', sys.path[:2])
```

> 注意 `D:/RE.0_v5_g1` 的规范化字符串是 `d:/re.0_v5_g1`，**不会**被 `d:/re.0` 误伤（因为比对用全等而非前缀）。

---

## 5. 异常停止条件（任一触发即终止并保留现场）

| # | 条件 | 动作 |
|---|---|---|
| 1 | before 阶段任一哈希与期望不符 | **不执行任何后续动作**，报告实际值 |
| 2 | 启动前断言失败（`sys.path` 含主仓） | 不启动，报告完整 `sys.path` |
| 3 | worktree 缺资源导致 `create_app` 失败 | 记录异常，不复制主仓文件，提交资源缺口清单 |
| 4 | health 返回 `agent_core.status == "degraded"` | **立即停止服务**，记录 `reason` |
| 5 | after 阶段生产任一哈希变化 | **立即 kill**，保留 `output/agent/` 现场，不尝试恢复 |
| 6 | 隔离 DB 未生成 | 停止，检查 `PROJECT_ROOT` 推导，不重试 |
| 7 | 端口 8031 被占用 | 不用 8021/8032 替代，报告占用 PID |
| 8 | 隔离库表数 ≠ 4 | 停止，记录实际表清单（可能是 `ChatStore` 被构造） |

**任何停止都不做"修复后重跑"**。修复需要单独申请。

---

## 6. 本阶段不申请的事（明确排除）

| 排除项 | 原因 |
|---|---|
| 浏览器访问 / 截图 | 属第二阶段 `G1R-A3` |
| 复制生产病例 / 产物 | 属第二阶段 `G1R-A4`，且需独立数据授权 |
| 上传真实样本 | 属第二阶段 `G1R-A5` |
| 真实分割执行 | 需独立业务执行授权 |
| 写任何业务数据 | 本阶段只允许 "系统自动建库" 这一种写入 |
| 修改任何源代码 | 全部禁止 |

**第一阶段通过 ≠ G1 通过。** 它只证明"隔离机制有效"，不证明"产品能用"。

---

## 7. 预期结果与失败价值

| 情形 | 含义 | 后续 |
|---|---|---|
| 全部判据通过 | 隔离机制成立，八类路径推导正确 | 可申请第二阶段 |
| A4/A5 失败（DB 未生成或表数不对） | 推导链有断点 | 定位断点后再申请，**不重试** |
| A6/A9 失败（生产被写） | **P0 事件**，说明存在未识别的写入路径 | 停止全部 G1，重新审计 |
| A2 失败（degraded） | `TaskService` 构造失败 | 记录 reason，多半是缺依赖/缺目录 |
| 启动即失败（缺资源） | worktree 资源不完整 | 输出精确缺口清单 |

**一个有价值的可能性**：如果 worktree **缺 `.venv` 且缺模型权重**但 `create_app()` 仍成功，这恰好证明"模型加载是懒的、health 不需要模型"——这对后续解耦有正面意义。

---

## 8. 授权清单

请逐项勾选。**建议五项同批批准。**

- [ ] `G1R-A1` 创建 worktree `D:/RE.0_v5_g1` @ `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
- [ ] `G1R-A2a` 创建 `D:/RE.0_v5_g1/output/agent/`
- [ ] `G1R-A2` 以 §4 方式在 8031 启动服务
- [ ] `G1R-A2b` 调用 `/api/v5/health` 一次
- [ ] `G1R-A2c` 停止服务并完成 post_stop 五项核验

**附加请求（非必须，但建议一并批准）**：

- [ ] 允许在隔离 worktree 内创建 `output/` 下的空目录（`mkdir -p`），不复制任何主仓内容
- [ ] 允许读取 `D:/RE.0_v5_g1/output/agent/agent_context.db` 的 `sqlite_master`

---

**申请状态：`READY_FOR_USER_REVIEW`**
**未获批准前不执行任何一项。**
