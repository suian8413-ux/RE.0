# M2 隔离测试环境准备方案

- **文档编号**：`V5-M2-ENV-001`
- **对应要求**：M1.1 计划书 §6（十项材料）、决策 D06
- **日期**：2026-11-07
- **状态**：**方案设计，未创建任何目录、未安装任何依赖、未启动任何服务**

---

## 0. 一条必须先说的发现

**主仓 `.venv` 用的是 Python 3.11.3，而系统默认 `python` 是 3.13.14。**

```
$ cat .venv/pyvenv.cfg
home = C:\Users\岁安\AppData\Local\Programs\Python\Python311
version = 3.11.3

$ python --version
Python 3.13.14
```

**后果**：若按常规写 `python -m venv .venv` 新建环境，会得到 **3.13** 的 venv，而 `torch` 等医学依赖在 3.13 上很可能**没有可用 wheel**，导致安装失败或被迫从源码编译（数小时）。

**所以新建 venv 必须显式指定解释器**：

```bash
C:/Users/岁安/AppData/Local/Programs/Python/Python311/python.exe -m venv D:/RE.0_m2_impl/.venv
```

**这是 `M1P-D01` 决策的关键技术输入，M1 与计划书均未提及。**

---

## 1. 环境现状实测

在提方案前，先把"现在是什么样"钉死。

| 项 | 实测值 | 命令 |
|---|---|---|
| 主仓 worktree | `D:/RE.0` @ `83c2897 [main]` | `git worktree list` |
| 主仓 venv | 存在，`Python 3.11.3` | `cat .venv/pyvenv.cfg` |
| venv 依赖数 | **80 个包** | `.venv/Scripts/python.exe -m pip list \| wc -l` |
| 系统 python | **3.13.14** | `python --version` |
| 已有 worktree | **5 个**（`_v5_impl` / `_v5_phase1_1` / `_v5_phase1_2` / `_v5_stage05_langgraph` + 主仓） | `git worktree list` |
| 磁盘可用 | **469 G**（D 盘，已用 184 G / 653 G） | `df -h /d` |
| plans 数量 | 198 | `ls output/agent/plans/*.json \| wc -l` |
| tasks.jsonl | 66 行 | `wc -l output/agent/tasks.jsonl` |
| 端口 8000/8021/8031/8032/8041 | 全部 FREE | `netstat -ano` |

### 1.1 关于「venv 无路径污染」的口径澄清

M0 曾结论「主仓 `.venv` 无 `RE.0` 路径污染」。本轮核验发现需要**精确化口径**：

| 检查对象 | 结果 | 是否算污染 |
|---|---|---|
| `pyvenv.cfg` | **含** `command = ... -m venv D:\RE.0\.venv` | ❌ **不算**。这是 venv 记录自己的创建命令，必然含自身路径 |
| `.pth` 文件（2 个） | `distutils-precedence.pth` / `pywin32.pth`，**均不含 `RE.0`** | ✅ **确认无污染** |

**结论**：M0 的「无污染」是对的，但**正确的检查对象是 `.pth` 文件，不是 `pyvenv.cfg`**。

**M2 的隔离证明必须用这个口径**，否则会误报：

```bash
# 正确的检查
grep -l "RE\.0" .venv/Lib/site-packages/*.pth 2>/dev/null    # 必须为空

# 错误的检查（会误报）
grep -l "RE.0" .venv/pyvenv.cfg    # 一定命中，但无意义
```

---

## 2. 十项材料（决策 §3.3 要求）

以下为**建议值**，待授权后按实际调整。

| # | 项目 | 建议值 | 说明 |
|---|---|---|---|
| 1 | **Worktree 路径** | `D:\RE.0_m2_impl` | **不复用** `_v5_impl`（停在 `6732625`）/ `_v5_phase1_1` / `_v5_phase1_2` / `_v5_stage05_langgraph` |
| 2 | **分支名** | `feature/v5-m2-medical` | 从 `main@83c28979` 切出 |
| 3 | **基线 commit** | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` | 与 M0/M1/M1.1 完全一致 |
| 4 | **venv 路径** | `D:\RE.0_m2_impl\.venv` | **必须用 Python 3.11.3 创建**（见 §0） |
| 5 | **数据库路径** | `D:\RE.0_m2_impl\output\agent\agent_context.db` | 新建空库，由代码自动初始化 4 表 |
| 6 | **产物输出路径** | `D:\RE.0_m2_impl\output\` | 与主仓 `D:\RE.0\output\` 物理隔离 |
| 7 | **端口** | `8041` | 避开 8000（V4 常用）/ 8021 / 8031 / 8032 |
| 8 | **启动入口** | `D:\RE.0_m2_impl\run.py --port 8041 --host 127.0.0.1` | 显式传参，不用默认值 |
| 9 | **隔离证明** | 见 §4（三份证据） | — |
| 10 | **测试数据来源** | `00OMSZGW` 的**副本**复制到 `D:\RE.0_m2_impl\data\`；或合成小网格 | **禁止直接读主仓 `data/`** |

---

## 3. venv 方案对比（`M1P-D01`）

### 3.1 方案 A：新建独立 venv

| 项 | 内容 |
|---|---|
| 命令 | `C:/Users/岁安/AppData/Local/Programs/Python/Python311/python.exe -m venv D:/RE.0_m2_impl/.venv` |
| 然后 | `D:/RE.0_m2_impl/.venv/Scripts/python.exe -m pip install -r requirements.txt` |
| 优点 | 物理隔离，`sys.path` 天然不含主仓 |
| 缺点 | **需下载 80 个包**（含 `torch`，数 GB）；耗时可能 30 分钟以上；需外网 |
| 磁盘 | 469 G 可用，**空间不是问题** |
| 授权 | **需「安装依赖」单独授权** |

### 3.2 方案 B：复用主仓 venv + 严格 `sys.path` 检查

| 项 | 内容 |
|---|---|
| 做法 | 用 `D:/RE.0/.venv/Scripts/python.exe` 运行 `D:/RE.0_m2_impl/run.py` |
| 优点 | 零安装、零下载、Python 版本天然正确（3.11.3） |
| 缺点 | **隔离靠约束不靠物理**；若某模块写死 `D:\RE.0` 路径会读到主仓 |
| 授权 | 需「接受较弱隔离」的书面确认 |

**具体风险（方案 B）**：

| 风险 | 是否可控 |
|---|---|
| `sys.path[0]` 是脚本所在目录（`D:\RE.0_m2_impl`）→ **正确** | ✅ |
| 某模块 `sys.path.insert(0, "D:/RE.0")` | 需 `grep` 确认无此写法 |
| 相对路径读写落在 `D:\RE.0_m2_impl` | ✅ 由 cwd 决定 |
| 硬编码 `_PROJECT_ROOT` 指向主仓 | ⚠️ **需核验**。`app.py` 有 `_PROJECT_ROOT` 变量 |

### 3.3 M1.1 建议

**推荐方案 B，但必须加三道硬检查**：

```bash
# ① 启动后立即自检 sys.path
.venv/Scripts/python.exe -c "import sys; print([p for p in sys.path if 'RE.0' in p])"
# 期望输出：['D:\\RE.0\\_m2_impl'] 或空，绝不能是 'D:\\RE.0'

# ② 核验无硬编码主仓路径
grep -rn "D:\\\\RE\.0\|D:/RE\.0" src/ --include=*.py | grep -v "RE.0_m2_impl"
# 期望：仅出现在注释/文档字符串中，不在可执行路径

# ③ 启动后核验主仓四文件哈希不变
```

**若 ① 或 ② 不通过，必须退回方案 A。**

**理由**：方案 A 的数 GB 下载成本是一次性的，而方案 B 的隔离失效是**隐性的**（可能跑了几周才发现改的是主仓数据）。**但 469 G 可用空间 + 已有 requirements.txt，使方案 A 的成本比通常情况低**——若用户倾向强隔离，A 完全可行。

---

## 4. 隔离证明（第 9 项材料）

需提交**三份证据**，缺一不可。

### 4.1 证据一：进程级隔离

```bash
# 在隔离环境启动后，记录进程的 cwd 与 sys.path
.venv/Scripts/python.exe -c "
import os, sys
print('CWD:', os.getcwd())
print('SYSPATH:', [p for p in sys.path if p])
"
```

**通过标准**：
- `CWD` = `D:\RE.0_m2_impl`
- `SYSPATH` 中**不含** `D:\RE.0`（不含 `_m2_impl` 的精确主仓路径）
- `SYSPATH` 中含 `D:\RE.0_m2_impl`

### 4.2 证据二：数据级隔离

```bash
# 启动前记录主仓数据指纹
sha256sum D:/RE.0/output/agent/agent_context.db
sha256sum D:/RE.0/output/agent/tasks.jsonl
ls D:/RE.0/output/agent/plans/*.json | wc -l

# 在隔离环境完成一次完整操作后，再次记录
```

**通过标准**：三项全部不变。

### 4.3 证据三：写入落点验证

在隔离环境执行一次**会产生写入**的操作（如上传一个测试文件），然后：

```bash
# 确认文件落在隔离目录
ls D:/RE.0_m2_impl/output/

# 确认主仓 output/ 没有新增
ls D:/RE.0/output/ | wc -l    # 与操作前一致
```

**通过标准**：新文件在 `_m2_impl`，主仓 `output/` 目录数不变。

### 4.4 一份可复制的检查脚本

建议存放在 `D:\RE.0_m2_impl\scripts\verify_isolation.sh`：

```bash
#!/usr/bin/env bash
# M2 隔离自检。任何一项不通过则退出码非 0。
set -u
FAIL=0
MAIN="D:/RE.0"
IMPL="D:/RE.0_m2_impl"

echo "[1] worktree 基线"
git -C "$IMPL" rev-parse HEAD | grep -q "^83c28979" || { echo "  FAIL: HEAD 不是 83c28979"; FAIL=1; }

echo "[2] sys.path 不含主仓"
"$IMPL/.venv/Scripts/python.exe" -c "
import sys
bad=[p for p in sys.path if p.replace('\\\\','/').rstrip('/')=='$MAIN']
sys.exit(1 if bad else 0)
" || { echo "  FAIL: sys.path 含主仓"; FAIL=1; }

echo "[3] 主仓四文件哈希"
for f in "src/inference/predictor.py:$(sha256sum $MAIN/src/inference/predictor.py | cut -d' ' -f1)" \
         "src/ui/teeth_viewer_web.html:$(sha256sum $MAIN/src/ui/teeth_viewer_web.html | cut -d' ' -f1)"; do
  echo "  $(basename ${f%%:*}) = ${f##*:}"
done

echo "[4] 端口仅监听 127.0.0.1"
netstat -ano | grep ":8041" | grep -q "0.0.0.0:8041" && { echo "  FAIL: 监听了 0.0.0.0"; FAIL=1; }

echo "[5] venv 无 .pth 污染"
grep -l "RE\.0[^_]" "$IMPL/.venv/Lib/site-packages/"*.pth 2>/dev/null && { echo "  FAIL: .pth 含主仓路径"; FAIL=1; }

[ $FAIL -eq 0 ] && echo "=== 隔离自检通过 ===" || echo "=== 隔离自检失败 ==="
exit $FAIL
```

> **注**：脚本中的哈希值是**占位**，实际执行时由 `sha256sum` 现场生成并写入基线文件。不要在脚本里硬编码预期的哈希（会因为换行/编码差异误报）。

---

## 5. 生产文件保护机制

### 5.1 保护清单（决策 §6.2）

| 文件 | 基线哈希（当前实测） | 检查时机 |
|---|---|---|
| `src/inference/predictor.py` | `f8d6fd2997c14d09…` | 每个 Step 前后 |
| `src/ui/teeth_viewer_web.html` | `c223d521f6492a2e…` | 每个 Step 前后 |
| `output/agent/agent_context.db` | `46805f36c421cd7a…` | 每个 Step 前后 |
| `output/agent/tasks.jsonl` | `38ea250927a58e1c…` | 每个 Step 前后 |

> **路径修正**：`predictor.py` 的真实位置是 `src/inference/predictor.py`，**不是** `src/agent/predictor.py`。M1 的部分文档若写作 `src/agent/` 需修正。

### 5.2 检查方式

**不能只看文件名，必须比对 SHA256。** 建议：

```bash
# 一次性生成基线快照
sha256sum "$MAIN"/src/inference/predictor.py \
          "$MAIN"/src/ui/teeth_viewer_web.html \
          "$MAIN"/output/agent/agent_context.db \
          "$MAIN"/output/agent/tasks.jsonl > "$IMPL/baseline_hashes.txt"

# 每个 Step 后比对
sha256sum -c "$IMPL/baseline_hashes.txt"
```

### 5.3 异常处置（决策 §6.2 原文要求）

> 如果任何受保护文件发生非预期变化：**立即停止当前批次，记录原因，禁止继续执行。**

**M1.1 补充：三条判断细则**

| 情形 | 判定 | 动作 |
|---|---|---|
| 哈希变化，但本次 Step **不应**触碰该文件 | **违规** | 停止批次，回溯哪个 Step 改的 |
| 哈希变化，且本次 Step **明确允许**改（如无） | 不应存在此类 Step | — |
| `agent_context.db` 哈希变化（因隔离环境误连主仓） | **严重违规** | 停止，检查 sys.path 与 DB 路径配置 |
| `tasks.jsonl` 哈希变化 | **严重违规** | 同上；且说明有代码在写主仓 JSONL |

**特别注意 `agent_context.db`**：它是一个 SQLite 文件，**任何连接（哪怕只读）都可能改变文件 mtime 甚至内容**（WAL/journal）。**所以"主仓 DB 哈希不变"是比"不改代码"更强的约束**——它证明隔离环境没有连过主仓库。

---

## 6. 需要单独授权的动作清单

以下动作**均不在 M1.1 授权范围内**，必须逐项申请：

| # | 动作 | 授权类别 | 风险 |
|---|---|---|---|
| 1 | 创建 `D:\RE.0_m2_impl` worktree | 环境准备 | 低（磁盘占用） |
| 2 | `git worktree add -b feature/v5-m2-medical` | 环境准备 | 低 |
| 3 | 创建 venv（方案 A）或声明复用（方案 B） | 环境准备 | A 需下载数 GB |
| 4 | `pip install -r requirements.txt`（若方案 A） | **安装依赖** | 网络 + 时间 |
| 5 | **下载 three.js 4 个文件** | 环境准备（`M1.1-N05`） | 需外网；需记录 sha256 |
| 6 | 复制测试数据 `00OMSZGW` 副本 | 数据准备 | 需确认数据合规性 |
| 7 | 启动服务在 `127.0.0.1:8041` | 环境准备 | 低（仅本机） |
| 8 | 执行首个业务 Step | **Step 授权** | 视 Step |

**第 5 项需要特别说明**：three.js 下载是 **M2 的第一个物理前置条件**。若环境无外网，P1/P3/P4 全部阻塞，但 **P0（安全）与 P2（数据）不受影响**——它们不依赖任何前端资源。

**所以「无外网」不等于「M2 无法启动」**：可以先做 P0 + P2，等有网时再补 P1-0。

---

## 7. 本文件不能证明的事

1. **未创建任何目录。** 所有路径都是建议值，实际创建需授权。
2. **未验证 `requirements.txt` 是否存在且完整。** 若不存在，方案 A 需要先解决依赖清单问题。
3. **未验证 `torch` 在本机是否已装（GPU/CPU 版本）。** 方案 A 重装可能拿不到同样的版本。
4. **未验证 `_PROJECT_ROOT` 是否硬编码。** §3.2 的风险项需实际 `grep`。
5. **未验证方案 B 的实际可行性。** §3.3 的三道检查是设计，未执行。

---

## 8. 建议的执行顺序

```
① 授权环境准备（§6 的 1/2/3/6/7）
② 创建 worktree + venv（按裁定的方案）
③ 执行 §4.4 的自检脚本 → 生成隔离证明
④ 若方案 A：pip install（单独授权）
⑤ 若需要 P1：下载 three.js（单独授权，M1.1-N05）
⑥ 提交隔离证明三份材料
⑦ 申请首个 Step 授权
```

**③ 必须在 ④/⑤ 之前**：先证明隔离有效，再往里装东西。若先装依赖再验证隔离，无法排除"装到了主仓环境"。

---

**隔离环境方案完成。核心提示：新建 venv 必须用 Python 3.11.3（系统默认是 3.13.14）；隔离证明的正确口径是 `.pth` 文件而非 `pyvenv.cfg`。**
