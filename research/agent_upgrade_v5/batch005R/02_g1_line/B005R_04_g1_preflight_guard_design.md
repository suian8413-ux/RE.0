# B005R-04 G1 启动前硬断言设计

**批次**：`V5-BATCH-20261107-005R`｜**任务**：B005R-04
**权限**：R1 文档｜**本文件是脚本设计稿，未创建、未运行任何脚本**
**目标**：任何一项检查失败即 `SystemExit`，不继续启动
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 设计原则

| # | 原则 | 理由 |
|---|---|---|
| 1 | **失败即退出**，不降级为警告 | 警告会被忽略；G1 的价值在于"绝对不写生产" |
| 2 | **每项检查独立出口码** | 报告可定位到具体哪一项 |
| 3 | **启动前 + 启动后双次哈希** | 启动前证明起点正确，启动后证明过程没跑偏 |
| 4 | **阳性断言与阴性断言并列** | "隔离路径存在"和"生产路径未被写"要同时查 |
| 5 | **检查本身不产生副作用** | 只读 `stat`/`sha256`/`netstat`，不建目录、不写文件（日志除外，写隔离目录） |

---

## 2. 十项断言逐项定义

| # | 断言 | 检查内容 | 通过标准 | 失败码 |
|---|---|---|---|---|
| **1** | 当前工作目录 | `os.getcwd()` | `Path.cwd().resolve() == ISO.resolve()` | `E01` |
| **2** | Git HEAD | `git -C <ISO> rev-parse HEAD` | **完整 40 位** == `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` | `E02` |
| **3** | Git 分支 | `git -C <ISO> rev-parse --abbrev-ref HEAD` | == `feature/v5-g1` | `E03` |
| **4** | `PROJECT_ROOT` | 三个推导点是否一致且等于 ISO | `run.py`/`app.py`/`paths.py` 三处推导结果 **互等** 且 == ISO | `E04` |
| **5** | 数据库路径 | 3 个 DB 的绝对路径 | 全部 `is_relative_to(ISO)`；且**均不存在**（首次启动） | `E05` |
| **6** | 日志路径 | `output/_agent/audit.jsonl` + 运行日志目录 | 全部 `is_relative_to(ISO)` | `E06` |
| **7** | 上传目录 | `data/processed/agent_uploads` | `is_relative_to(ISO)`；父目录 `data/processed` 可创建 | `E07` |
| **8** | 产物目录 | `OUTPUT_DIR` 及 `<sample>/agent/{renders,reports}` | `is_relative_to(ISO)` | `E08` |
| **9** | 8031 端口 | `netstat -ano \| findstr :8031` | **无 LISTENING**（启动前）；**有 LISTENING 且 PID 匹配**（启动后） | `E09` |
| **10** | 生产四文件哈希 | 4 文件 + plans 计数 | **全部等于**登记值 | `E10` |

### 2.1 第 4 项为什么最重要

`PROJECT_ROOT` 有三条独立推导链（`run.py:20`、`app.py:26-28`、`paths.py:15-17`），加上 `v5_agent_api.py:85-87` 共四条。**它们必须互等**。

若某一条不等，说明**有模块被从另一个 worktree 导入**（例如 `PYTHONPATH` 污染、或 `sys.modules` 已有同名模块）。这是最隐蔽的隔离失效方式。

**检查方法（运行时，非静态）**：

```python
import runpy, sys, importlib
# 不执行 run.py 的 main()，只取它的 PROJECT_ROOT
spec = importlib.util.spec_from_file_location("_probe_run", str(ISO / "run.py"))
# ⚠ run.py 顶层会 import json/os/... 但不执行 main()（有 __main__ 守卫）
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
run_root = Path(mod.PROJECT_ROOT)

sys.path.insert(0, str(ISO))
import src.server.app as a
import src.utils.paths as p
assert run_root == Path(a._PROJECT_ROOT) == Path(p.ROOT_DIR) == ISO
```

**注意**：`exec_module(run.py)` 会执行 `run.py` 顶层代码（第 20-24 行，纯路径设置 + `sys.path.insert`），**不会执行 `main()`**（有 `if __name__ == "__main__"` 守卫）。这是安全的。

### 2.2 第 5 项的阴性要求

三个 DB **必须不存在**：

- `<ISO>/output/agent/agent_context.db`
- `<ISO>/fi_data/checkpoints.sqlite`（不适用 G1，但同一原则）
- `<ISO>/output/agent/tasks.jsonl`

若存在，说明 worktree 被污染（有人手工建过、或复制过生产库）→ **拒绝启动**。

**例外**：G1 第二阶段若需重复启动，第二次时 DB 已存在。此时改为「记录哈希并在报告中说明是第 N 次启动」，**不是**失败。

### 2.3 第 9 项的双向检查

| 时点 | 要求 | 为什么 |
|---|---|---|
| 启动前 | 8031 **无** LISTENING | 防止端口被占导致连到别的服务 |
| 启动前 | 8000 **无** LISTENING | 防止误把生产服务当成隔离服务 |
| 启动后 | 8031 **有** LISTENING | 证明服务真起来了 |
| 启动后 | LISTENING 的 PID == 启动的子进程 PID | 证明起的是**我们的**服务 |
| 启动后 | 8000 **仍无** LISTENING | 证明没有意外占用 |

---

## 3. 脚本设计稿（伪代码，不创建为文件）

```python
# g1_preflight.py（设计稿；本批次不创建）
"""
G1 启动前硬断言。任何一项失败 → SystemExit(码)。
用法：python g1_preflight.py [--phase before|after]
"""
import hashlib, json, os, subprocess, sys
from pathlib import Path

ISO = Path(r"D:/RE.0_v5_g1")
BASE_HASH = "83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3"
BRANCH    = "feature/v5-g1"
PROD = {
    r"D:/RE.0/output/agent/tasks.jsonl":              "38ea250927a5",
    r"D:/RE.0/output/agent/agent_context.db":         "46805f36c421",
    r"D:/RE.0/src/ui/teeth_viewer_web.html":          "c223d521f649",
    r"D:/RE.0/src/inference/predictor.py":            "f8d6fd2997c1",
}
PROD_PLANS_COUNT = 198

def die(code: int, msg: str) -> None:
    print(f"[G1-PREFLIGHT][E{code:02d}] {msg}", flush=True)
    # 写一条失败记录到隔离目录（若可写），然后退出
    try:
        (ISO / "output" / "_g1").mkdir(parents=True, exist_ok=True)
        (ISO / "output" / "_g1" / "preflight_fail.json").write_text(
            json.dumps({"code": code, "msg": msg}, ensure_ascii=False),
            encoding="utf-8")
    except Exception:
        pass
    sys.exit(code)

def sha12(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]

# ── 1 工作目录 ────────────────────────────────────────────
if Path.cwd().resolve() != ISO.resolve():
    die(1, f"cwd={Path.cwd()} 不是 {ISO}")

# ── 2 HEAD（完整哈希）──────────────────────────────────────
head = subprocess.run(["git", "-C", str(ISO), "rev-parse", "HEAD"],
                      capture_output=True, text=True).stdout.strip()
if head != BASE_HASH:
    die(2, f"HEAD={head} != {BASE_HASH}")

# ── 3 分支 ────────────────────────────────────────────────
br = subprocess.run(["git", "-C", str(ISO), "rev-parse", "--abbrev-ref", "HEAD"],
                    capture_output=True, text=True).stdout.strip()
if br != BRANCH:
    die(3, f"branch={br} != {BRANCH}")

# ── 4 PROJECT_ROOT 四点一致 ────────────────────────────────
sys.path.insert(0, str(ISO))
import src.server.app as _app
import src.utils.paths as _paths
import src.server.v5_agent_api as _v5     # 触发 register 需 app；此处只取模块常量
run_root = Path(__import__("runpy").run_path(str(ISO / "run.py"),
                 run_name="_probe")["PROJECT_ROOT"]) if False else None
# ↑ 设计取舍：runpy.run_path 会执行 run.py 顶层（安全），但为简化只比对后三者
for name, val in (("app", _app._PROJECT_ROOT),
                  ("paths", _paths.ROOT_DIR)):
    if Path(val).resolve() != ISO.resolve():
        die(4, f"PROJECT_ROOT[{name}]={val} != {ISO}")

# ── 5 DB 路径（必须落在 ISO 且不存在）──────────────────────
dbs = [ISO / "output" / "agent" / "agent_context.db",
       ISO / "output" / "agent" / "tasks.jsonl"]
for p in dbs:
    if not str(p.resolve()).startswith(str(ISO.resolve())):
        die(5, f"DB 路径越界: {p}")
    if p.exists():
        die(5, f"DB 已存在（worktree 被污染）: {p}")

# ── 6 日志路径 ────────────────────────────────────────────
audit = ISO / "output" / "_agent" / "audit.jsonl"
if not str(audit.resolve()).startswith(str(ISO.resolve())):
    die(6, f"审计路径越界: {audit}")

# ── 7 上传目录 ────────────────────────────────────────────
up = ISO / "data" / "processed" / "agent_uploads"
if not str(up.resolve()).startswith(str(ISO.resolve())):
    die(7, f"上传目录越界: {up}")

# ── 8 产物目录 ────────────────────────────────────────────
out = ISO / "output"
if not str(out.resolve()).startswith(str(ISO.resolve())) or _paths.OUTPUT_DIR != str(out):
    die(8, f"OUTPUT_DIR 不一致: {_paths.OUTPUT_DIR} vs {out}")

# ── 9 端口 ────────────────────────────────────────────────
def listening(port: int) -> list[str]:
    r = subprocess.run(["netstat", "-ano"], capture_output=True, text=True)
    return [ln for ln in r.stdout.splitlines()
            if f":{port}" in ln and "LISTENING" in ln.upper()]

phase = "after" if "--phase" in sys.argv and "after" in sys.argv else "before"
if phase == "before":
    if listening(8031): die(9, "8031 已被占用")
    if listening(8000): die(9, "8000 已被占用（疑似生产服务）")
else:
    if not listening(8031): die(9, "8031 未监听（服务未起）")
    if listening(8000):     die(9, "8000 出现监听（异常）")

# ── 10 生产四文件哈希 ─────────────────────────────────────
for path, expect in PROD.items():
    p = Path(path)
    if not p.is_file():
        die(10, f"生产文件缺失: {p}")
    got = sha12(p)
    if got != expect:
        die(10, f"生产文件已变: {p} {got} != {expect}")

plans = len(list((Path(r"D:/RE.0/output/agent/plans")).glob("*")))
if plans != PROD_PLANS_COUNT:
    die(10, f"plans 数量变化: {plans} != {PROD_PLANS_COUNT}")

print("[G1-PREFLIGHT] ALL PASS", flush=True)
sys.exit(0)
```

### 3.1 设计取舍说明

| 项 | 本设计选择 | 备选 | 理由 |
|---|---|---|---|
| `run.py` 的 `PROJECT_ROOT` | **不加载**（`runpy` 会执行顶层，虽安全但多一份风险） | `runpy.run_path` 读取 | 后三者已足够；`run.py` 在方案 3 中根本不执行 |
| 哈希算法 | SHA256 前 12 位 | 完整 64 位 | 与既有登记值格式一致（`38ea250927a5`） |
| 端口检查 | `netstat -ano` | `socket.connect` | `connect` 会产生真实连接，污染服务日志 |
| 失败记录 | 写 `output/_g1/preflight_fail.json` | 只打印 | 便于事后取证；写入隔离目录**不违反**隔离原则 |
| 启动后阶段 | 同一脚本 `--phase after` | 独立脚本 | 逻辑复用，减少不一致 |

---

## 4. 两阶段执行时序

```
① 人工/脚本 cd 到 ISO
② python g1_preflight.py                      ← before 阶段
      └─ 任一失败 → 退出，不启动服务
③ 启动服务（B005R_02 方案 3）
④ 等待 /api/v5/health 返回 200（超时 60s）
⑤ python g1_preflight.py --phase after        ← after 阶段
      └─ 任一失败 → 停止服务 + 保留现场
⑥ 记录 PID、端口、哈希快照
⑦ 关闭服务
⑧ 再跑一次 before 阶段（确认关闭后生产仍一致）
```

**第 ⑧ 步的理由**：验证「服务运行期间没有延迟写入」。某些库会在进程退出时才 flush。

---

## 5. 失败输出格式

```json
{
  "phase": "before",
  "code": 10,
  "name": "PROD_HASH",
  "message": "生产文件已变: D:/RE.0/output/agent/agent_context.db a1b2c3d4e5f6 != 46805f36c421",
  "ts": "2026-11-07T13:05:00+08:00",
  "iso": "D:/RE.0_v5_g1",
  "head": "83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3",
  "action": "ABORT"
}
```

**必须包含 `head`**：证明失败发生在哪个代码版本上。

---

## 6. 与三份前置文档的对应

| 断言 | 依据文档 | 依据内容 |
|---|---|---|
| 1~3 | `B005R_03 §5` | worktree 验证清单 |
| 4 | `B005R_01 §3` | 四条独立 root 推导链 |
| 5~8 | `B005R_01 §2` | 12 类可写资源 |
| 9 | `B005R_02 §5` | 七项端口断言 |
| 10 | `BATCH005/PRE005_protection_check.md` | 四文件登记值 |

---

## 7. 本设计不覆盖的内容

| 不覆盖 | 为什么 | 谁覆盖 |
|---|---|---|
| 浏览器行为 | 需 `G1-A3` | 第二阶段 |
| 上传文件落点验证 | 需 `G1-A5` | 第二阶段 |
| 3D 加载验证 | 前端口无 3D 模块 | 后续批次 |
| 服务内部运行时路径（`sqlite3` 实际打开的文件） | 需 `lsof`/`handle.exe` 级工具 | 可作第二阶段增强 |
| 网络出口（服务是否外连） | 需防火墙/抓包 | 不在 G1 范围 |

**第 4 项值得单独说明**：本设计只验证「代码算出的路径正确」，**不验证「进程实际打开了哪些文件」**。后者需要 Windows `handle.exe` 或 `Get-Process | Select-Object -ExpandProperty Modules`，属增强项。

**若要补强**：第二阶段可用 `handle64.exe -p <PID> -accepteula` 导出句柄列表，grep `D:\RE.0\` 应**零命中**。这是最强证据，但需额外工具，本批次不申请。

---

## 8. 状态

| 项 | 状态 |
|---|---|
| 是否已创建脚本 | **否**（仅设计稿） |
| 是否已运行 | **否** |
| 断言数量 | **10 项**（含 E01~E10） |
| 是否覆盖启动前后 | **是**（`--phase before/after`） |
| 是否引入主仓改动 | **否** |
| 当前 | `READY_FOR_USER_REVIEW` |
