# G1 执行方案（含 S1/S2/S3 增补）—— 待批执行

**批次：** `V5-BATCH-20261107-006` 第四轮
**依据裁定：** `R3-D01` = A（接受 S1/S2/S3）、`R3-D02` = A（保留 `G1R-A2a`）
**状态：** `READY_TO_EXECUTE` —— **本轮未执行，未创建 worktree，未启动 8031**

---

## 0. 一句话

五项申请（`A1 / A2a / A2 / A2b / A2c`）路径、命令、调用链、停止方式在第三轮已逐条核对可确认；本轮把 S1/S2/S3 三个观测点嵌入执行序列，形成**一次可执行、可判据、可回滚**的清单。等你一句"执行 G1"。

---

## 1. 五项 + 三项增补的对应关系

| ID | 动作 | 增补 | 增补要证明什么 |
|---|---|---|---|
| `G1R-A1` | 创建 `D:/RE.0_v5_g1` @ `83c28979` | — | 只增目录，不改主仓 |
| `G1R-A2a` | `mkdir -p <Wt>/output/agent` | **保留**（D02=A） | 幂等无害；同时作为 A2 失败时的对照（若 A2 未建库但 A2a 建了目录，说明落点逻辑未被触发） |
| `G1R-A2` | 8031 启动隔离服务 | **S1** | `create_app()` 之后立即断言 `<Wt>/output` 存在 + `sys.path` 无主仓路径 |
| `G1R-A2b` | `curl /api/v5/health` | — | 触发建库（靶点）；判据含 `layers.agent_core.status == "ok"` |
| `G1R-A2c` | 停服 + post_stop 核验 | **S2 / S3** | S2 记录主仓 `output/` 层级 mtime（不只 `output/agent/`）；S3 `tasklist` 进程快照对比 |

---

## 2. P0 前置快照（执行前必须先落盘）

```bash
cd /d/RE.0
date '+%Y-%m-%d %H:%M:%S'
# 1) worktree 必须不存在
ls -d /d/RE.0_v5_g1 2>/dev/null && echo "ABORT: _g1 已存在" || echo "P0_OK _g1 不存在"
# 2) 端口必须空闲
netstat -ano | grep -E ":(8031)\s" && echo "ABORT: 8031 被占用" || echo "P0_OK 8031 空闲"
# 3) 主仓状态
git rev-parse HEAD                       # 期望 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3
git status --short -- src/               # 期望空
# 4) 生产四文件 + plans + 目录 mtime（S2 基线）
sha256sum output/agent/tasks.jsonl output/agent/agent_context.db \
          src/ui/teeth_viewer_web.html src/inference/predictor.py
ls -ld --time-style=full-iso output output/agent        # ← S2 基线（含 output 层级）
find output/agent/plans -type f | wc -l                 # 期望 198
# 5) python 进程快照（S3 基线）
tasklist //FI "IMAGENAME eq python.exe" | sort > /tmp/p0_python_before.txt
tasklist //FI "IMAGENAME eq python3.exe" | sort >> /tmp/p0_python_before.txt
wc -l /tmp/p0_python_before.txt
```

**任一项不符 → 不执行，回报后停止。**

---

## 3. 执行序列

### Step 1 · `G1R-A1` 创建隔离 worktree

```bash
cd /d/RE.0
git worktree add D:/RE.0_v5_g1 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3
git worktree list
```

判据：`_g1` 出现在列表且指向 `83c28979`；主仓 `git status` 无变化。

---

### Step 2 · `G1R-A2a` 创建隔离运行目录（保留项）

```bash
mkdir -p /d/RE.0_v5_g1/output/agent
ls -ld /d/RE.0_v5_g1/output/agent
```

判据：目录存在，且 `<Wt>/output/agent` 内为空（无 DB）。

---

### Step 3 · `G1R-A2 + S1` 启动 8031（含落点断言）

**后台启动**，脚本把 S1 断言插在 `create_app()` 与 `app.run()` 之间：

```bash
cd /d/RE.0_v5_g1 && "D:/RE.0/.venv/Scripts/python.exe" -c "
import os, sys
W = r'D:/RE.0_v5_g1'
sys.path.insert(0, W)
sys.path.insert(0, os.path.join(W, 'src'))

# S1-a：sys.path 不得含主仓
bad = [p for p in sys.path
       if p.replace('\\\\','/').lower().rstrip('/') in ('d:/re.0', 'd:/re.0/src')]
print('S1_SYSPATH_BAD =', bad, flush=True)
assert not bad, '[ABORT] sys.path 含主仓路径'

from server.app import create_app
app = create_app()

# S1-b：create_app 之后立即采样（早于任何 HTTP 请求）
out = os.path.join(W, 'output')
print('S1_OUTPUT_EXISTS =', os.path.isdir(out), flush=True)
print('S1_OUTPUT_LIST =', sorted(os.listdir(out)) if os.path.isdir(out) else None, flush=True)
assert os.path.isdir(out), '[ABORT] create_app 未在 worktree 下建 output'

# S1-c：确认常量确实锚定 worktree（防双模块名导致漂移）
from utils.paths import OUTPUT_DIR as P1
from src.utils.paths import OUTPUT_DIR as P2
print('S1_OUTPUT_DIR_utils =', P1, flush=True)
print('S1_OUTPUT_DIR_srcutils =', P2, flush=True)
assert P1 == P2 == out, '[ABORT] OUTPUT_DIR 未锚定 worktree'

app.run(host='127.0.0.1', port=8031, debug=False, use_reloader=False)
"
```

判据（S1 三项）：

| # | 输出行 | 期望 |
|---|---|---|
| S1-a | `S1_SYSPATH_BAD = []` | 空列表 |
| S1-b | `S1_OUTPUT_EXISTS = True` | True，且 `S1_OUTPUT_LIST` 含 `agent`（A2a 建的） |
| S1-c | `S1_OUTPUT_DIR_utils` / `_srcutils` | 两者相等且以 `D:/RE.0_v5_g1/output` 结尾 |

**任一 `[ABORT]` → 立即停服（见 Step 5），不再往下。**

---

### Step 4 · `G1R-A2b` 调用 health（唯一靶点）

```bash
sleep 2
curl -s -w '\nHTTP=%{http_code}\n' http://127.0.0.1:8031/api/v5/health
```

判据：

| # | 判据 | 期望 |
|---|---|---|
| A2-1 | HTTP 状态 | 200 |
| **A2-2** | `layers.agent_core.status` | **`"ok"`**（不能只看 200 —— 外层 try/except 会让构造失败也返 200） |
| A2-3 | `ok` 字段 | `true` |
| A5 | 隔离库业务表数 | 恰好 **4** 张（`files`/`conversations`/`tasks`/`task_events`，不含 `sqlite_sequence`） |

A5 用只读方式核对（**只打开隔离库**）：

```bash
"D:/RE.0/.venv/Scripts/python.exe" -c "
import sqlite3
c = sqlite3.connect('file:D:/RE.0_v5_g1/output/agent/agent_context.db?mode=ro', uri=True)
rows = [r[0] for r in c.execute(\"select name from sqlite_master where type='table' order by name\")]
print('TABLES =', rows)
print('BUSINESS_TABLES =', [r for r in rows if not r.startswith('sqlite_')])
c.close()
"
```

---

### Step 5 · `G1R-A2c + S2 + S3` 停服与 post_stop 核验

```bash
# 5.1 找 PID 并 kill
netstat -ano | grep ":8031" | head -3
taskkill //PID <pid> //F
# 5.2 端口释放
netstat -ano | grep -E ":8031\s" && echo "FAIL: 端口未释放" || echo "OK: 8031 已释放"
# 5.3 S3：进程快照对比
tasklist //FI "IMAGENAME eq python.exe" | sort > /tmp/p0_python_after.txt
tasklist //FI "IMAGENAME eq python3.exe" | sort >> /tmp/p0_python_after.txt
diff /tmp/p0_python_before.txt /tmp/p0_python_after.txt && echo "S3_OK 无新增 python 进程"
# 5.4 S2：主仓目录 mtime（含 output 层级）
ls -ld --time-style=full-iso /d/RE.0/output /d/RE.0/output/agent
# 5.5 生产四文件 + plans
sha256sum /d/RE.0/output/agent/tasks.jsonl /d/RE.0/output/agent/agent_context.db \
          /d/RE.0/src/ui/teeth_viewer_web.html /d/RE.0/src/inference/predictor.py
find /d/RE.0/output/agent/plans -type f | wc -l
# 5.6 隔离库完整性 + WAL 残留
"D:/RE.0/.venv/Scripts/python.exe" -c "
import sqlite3
c = sqlite3.connect('file:D:/RE.0_v5_g1/output/agent/agent_context.db?mode=ro', uri=True)
print('INTEGRITY =', c.execute('PRAGMA integrity_check').fetchone()[0])
c.close()"
ls -l /d/RE.0_v5_g1/output/agent/
```

| # | 判据 | 期望 |
|---|---|---|
| P1 | 8031 端口 | 空 |
| **S3** | python 进程 | 与 P0 快照**完全一致**（`diff` 无输出） |
| **S2** | 主仓 `output/` 与 `output/agent/` 的 mtime | **与 P0 完全相同**（这是新增判据：第二轮只看 `output/agent`） |
| A9 | 生产四文件哈希 | 与 P0 一致 |
| A9b | plans 数量 | 仍 198 |
| A6 | 隔离库 `integrity_check` | `ok` |
| A6b | `-wal` | 0 B 或不存在；`-shm` **允许存在**（第二轮 P4b 已修正） |

---

## 4. 三条"立即停"红线

| # | 触发 | 处理 |
|---|---|---|
| 1 | 任一 S1 断言 `[ABORT]` | 立即 kill，不调 health |
| 2 | `layers.agent_core.status != "ok"` | 立即 kill，记录 `reason` |
| 3 | 生产四文件任一哈希变化，或主仓 `output/` mtime 变化 | 立即 kill + 全量复检 + 停止一切后续动作 |

---

## 5. 证据落盘

| 文件 | 内容 |
|---|---|
| `round4/g1/g1_execution_log.md` | 时间戳、每步命令、原始输出、判据逐条 ✅/❌ |
| `round4/g1/g1_health_response.json` | health 原始 JSON |
| `round4/g1/g1_post_stop.txt` | P1/S2/S3/A9/A6 的原始命令输出 |

---

## 6. 本次执行会写什么（完整清单）

| 落点 | 由谁创建 | 是否可接受 |
|---|---|---|
| `D:/RE.0_v5_g1/`（整个 worktree） | `git worktree add` | 是（A1 已批） |
| `<Wt>/output/agent/` | `mkdir`（A2a） | 是 |
| `<Wt>/output/agent/agent_context.db` (+ `-wal`/`-shm`) | `create_app`→`TaskService`→`TaskStore` | 是（A2b 靶点） |
| 主仓 | **无任何写入** | 判据 S2 会证明这一点 |

---

## 7. 与"不启动 8032"的关系

`R3-D04` 不批准的是 **8032**（实施 worktree 的视觉验证）。G1 用的是 **8031** 与 `_g1` worktree，属于另一条已批准的隔离线，两者互不影响。

**本轮：8031 与 8032 均未监听（已核）。**

---

**文件状态：`READY_TO_EXECUTE`**
**未执行。等"执行 G1"指令。**
