# M2 实施授权申请

- **文档编号**：`V5-M2-AUTH-001`
- **申请对象**：RE.0 V5.0 M2 阶段（安全与数据基础 + 医学影像迁移）
- **当前基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
- **日期**：2026-11-07
- **性质**：**申请。本文件不构成任何授权，在用户明确批准前不得执行其中任何动作。**

---

## 0. 申请摘要

| 项 | 内容 |
|---|---|
| 申请分几段 | **3 段**（环境准备 → 只读验证 → 首批 Step） |
| 首段是否碰代码 | **否**（只创建目录/venv，不写源码） |
| 第二段是否碰代码 | **否**（只读核验，产出报告） |
| 第三段是否碰代码 | **是**（2 个 Step，改动极小） |
| 是否需要下载 | **是**（three.js 4 个文件，~1.24 MB） |
| 是否需要装依赖 | **取决于 `M1P-D01`**（方案 A 是，方案 B 否） |
| 预计首个可验收成果 | 关闭 2 个 P0 漏洞（下载穿越 + 确认绕过路径确认） |

**核心理由**：M1.1 审查发现当前代码**存在一个现成的 P0 漏洞**（`download-to-desktop` 任意文件复制），修复成本约 10 行。**在开始任何架构改造前，先关掉这个洞。**

---

## 1. 申请分三段

### 1.1 第 1 段：环境准备（不碰源码）

| # | 动作 | 风险 | 回滚 |
|---|---|---|---|
| 1 | `git worktree add D:/RE.0_m2_impl -b feature/v5-m2-medical 83c28979` | 低 | `git worktree remove` |
| 2 | 创建 venv（按 `M1P-D01` 裁定的方案） | 低（B）/ 中（A 需下载） | 删目录 |
| 3 | 创建 `output/agent/` 与 `output/` 目录结构 | 低 | 删目录 |
| 4 | 复制测试数据 `00OMSZGW` 副本到 `D:/RE.0_m2_impl/data/` | 低 | 删副本 |
| 5 | 执行隔离自检脚本，产出**三份隔离证明** | 低 | — |
| 6 | （若需要 P1）下载 three.js 4 个文件 + PROVENANCE.md | 低 | 删文件 |

**本段结束不写一行源码。** 完成后提交隔离证明，等第二段授权。

### 1.2 第 2 段：只读验证（不碰源码）

**只做一件事：执行 S-P0-0，确认第五条攻击路径是否存在。**

| 项 | 内容 |
|---|---|
| 目标 | 确认 `dispatcher.run_skill` 的 `confirm_callback` 能否从 HTTP 注入 |
| 方法 | 静态分析 + 追踪 `router.py:163` 的构造参数来源 |
| 产出 | 一段结论 + 证据（行号） |
| 为什么必须先做 | 若存在，票据机制只堵住 3 条路，第 4 条敞开 → A4~A7 的设计需返工 |
| 改动 | **零** |

**同时可并行做的只读项**：

| # | 动作 | 目的 |
|---|---|---|
| 2 | 只读 `SELECT COUNT(*)` 查 SQLite `tasks` 行数 | 落实 `M1C-D02` 的回填范围（`M1.1-N04`） |
| 3 | `grep` 全仓 `Path(` / `os.path.join` 构造点 | 确认 `PathPolicy` 的完整覆盖清单 |
| 4 | `grep` 全仓 `request.form/args/json.get` 的路径类参数 | 确认还有没有第二个 `download-to-desktop` |
| 5 | 读 `FileStore` 的 `actual_storage_path` 写法 | 确认是否为绝对路径（数据审查 §3.2 待验证项） |
| 6 | 读 V4 `teeth_viewer_web.html` 的牙齿装配逻辑 | 确认坐标/尺度约定（医学审查 §3.2） |

**本段全部只读，产出 1 份验证报告。**

### 1.3 第 3 段：首批 2 个 Step

**只申请 2 个 Step，不打包。**

---

## 2. 首批 Step 任务书

### Step A：`S-P0-2b`｜修复 V4 下载端点路径穿越

| 项 | 内容 |
|---|---|
| **Step 编号** | `S-P0-2b` |
| **目标** | 关闭 `POST /api/download-to-desktop` 与 `/api/download-all-to-desktop` 的任意文件复制/任意位置写入 |
| **文件修改范围** | `src/server/app.py`：`:1267`（`src_path` 构造）、`:1272`（`dest_dir`）、`:1274`（`dest_path`）、`:1291`（`sample_dir`）、`:1296`（`dest_dir`） |
| **禁止修改范围** | 其余全部。**不得动 `/output/<path>`（`:1233`，已安全）**；不得动 `_get_desktop_path()` |
| **前置条件** | ① 第 1 段完成 ② `PathPolicy` 模块可用（`S-P0-1`）或先用内联校验 |
| **实施步骤** | 1. 对 `sample_name` 应用 `_validate_sample_id()`（**已有，复用**）<br>2. 对 `tooth_name` 校验：只允许 `tooth_<digits>.(stl\|glb)` 正则<br>3. 对最终 `src_path` 加 `is_relative_to(OUTPUT_DIR)` 断言<br>4. 对 `dest_dir` 加 `is_relative_to(desktop)` 断言 |
| **验证命令** | 见下 |
| **负向测试** | `sample_name=../../..` → 4xx；`tooth_name=..\..\evil` → 4xx |
| **正向测试** | `sample_name=00OMSZGW_v431_20261105_085804` + `tooth_name=tooth_31.stl` → 200，桌面出现文件 |
| **预期产物** | 两个端点拒绝穿越；正常下载仍可用 |
| **回滚方案** | `git checkout -- src/server/app.py`（本 Step 只改这一个文件） |
| **停止条件** | 若正向测试失败（正常下载不工作），立即停止并回滚 |

**验证命令**：

```bash
# 负向 ①
curl -s -o /dev/null -w "%{http_code}\n" -X POST localhost:8041/api/download-to-desktop \
  -d "sample_name=../../..&tooth_name=Windows/win.ini"
# 期望：4xx

# 负向 ②
curl -s -o /dev/null -w "%{http_code}\n" -X POST localhost:8041/api/download-to-desktop \
  -d "sample_name=x&tooth_name=../../evil.stl"
# 期望：4xx

# 正向
curl -s -X POST localhost:8041/api/download-to-desktop \
  -d "sample_name=00OMSZGW_v431_20261105_085804&tooth_name=tooth_31.stl"
# 期望：{"code":0,...}，且 ~/Desktop/牙齿分割结果/... 下有文件

# 不变量
sha256sum D:/RE.0/src/inference/predictor.py   # 必须与基线一致
```

**为什么这是第一个 Step**：

| 理由 | 说明 |
|---|---|
| 现成的 P0 | 不是"设计出来的风险"，是能立刻用 curl 复现的漏洞 |
| 改动极小 | 约 10 行，集中在 5 个行号 |
| 风险极低 | 只影响两个下载端点，不影响主业务 |
| 验证明确 | 负向 curl 能一眼看出结果 |
| 不依赖架构 | 不需要 `ConfirmGate`、不需要票据、不需要 worker |

---

### Step B：`S-P0-0`｜验证 `confirm_callback` 注入源

| 项 | 内容 |
|---|---|
| **Step 编号** | `S-P0-0` |
| **目标** | 确认 `dispatcher.run_skill` 的 `confirm_callback` 是否存在 HTTP 注入路径 |
| **文件修改范围** | **无。纯只读。** |
| **前置条件** | 无（可与 Step A 并行） |
| **实施步骤** | 1. 读 `router.py:150-180` 的 `__init__`，确认 `confirm_callback` 参数<br>2. `grep -rn "AgentRouter(" src/` 找全部构造点<br>3. 逐个检查构造时是否传了 `confirm_callback`<br>4. 若传了，追溯到 HTTP 层<br>5. 检查 `planner.py:335` 的 `confirm_callback` 来源 |
| **验证命令** | 见下 |
| **预期产物** | 一份报告：`S-P0-0` 结论 + 证据行号 + 影响判断 |
| **回滚方案** | 不适用（只读） |
| **停止条件** | 若发现可从 HTTP 注入 → **立即停止后续 Step**，回到设计阶段 |

**验证命令**：

```bash
# ① 找 AgentRouter 的全部构造点
grep -rn "AgentRouter(" src/ --include=*.py

# ② 检查是否传 confirm_callback
grep -rn "confirm_callback" src/ --include=*.py

# ③ 检查 HTTP 层有无构造 callback
grep -rn "lambda.*skill\|def.*confirm.*->.*bool" src/server/ --include=*.py
```

**两种结论的处理**：

| 结论 | 后续动作 |
|---|---|
| **不存在注入路径** | 票据改造范围维持 4 个入口；`S-P0-7b` 按原计划 |
| **存在注入路径** | **停止 M2**，回到 M1.2 设计阶段，重新设计 Skill 层收口 |

---

## 3. 明确不申请的事项

**以下事项本轮明确不申请，需在首批验收后另议。**

| # | 事项 | 原因 |
|---|---|---|
| 1 | 创建 `ConfirmGate` / 票据模块 | 依赖 `S-P0-0` 结论 |
| 2 | 修改 `executor.py` 门禁 | 高风险，需先有 `PathPolicy` 与票据 |
| 3 | 修改 `agent_core.py` / `executor_v5.py` | 涉及 `sample_id` 回填与异步化，需设计冻结 |
| 4 | 任何数据库迁移（`cases`/`artifacts`） | `M1C-D02` 未裁定 |
| 5 | 停写 `tasks.jsonl` | `M1C-D01` 未裁定 |
| 6 | 三维视口实现（P1-1~P1-6） | 依赖 three.js vendor 与坐标约定确认 |
| 7 | 异步任务改造（P3-1） | 依赖状态机冻结（`M1B-D02`） |
| 8 | 任何前端页面改动 | 无前端需求被批准 |
| 9 | 合并 `feature/v5-r3-impl`（`6732625`） | D07 明确暂不合并 |
| 10 | 触碰 Character System | D07 |

---

## 4. 环境材料（决策 §3.3 十项）

| # | 项目 | 值 |
|---|---|---|
| 1 | Worktree 路径 | `D:\RE.0_m2_impl` |
| 2 | 分支名 | `feature/v5-m2-medical` |
| 3 | 基线 commit | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| 4 | venv 路径 | `D:\RE.0_m2_impl\.venv`（**Python 3.11.3**，见下） |
| 5 | 数据库路径 | `D:\RE.0_m2_impl\output\agent\agent_context.db` |
| 6 | 输出路径 | `D:\RE.0_m2_impl\output\` |
| 7 | 端口 | `8041` |
| 8 | 启动入口 | `D:\RE.0_m2_impl\run.py --port 8041 --host 127.0.0.1` |
| 9 | 隔离证明 | 三份（进程级 / 数据级 / 写入落点），见 `m2_isolated_environment_plan.md §4` |
| 10 | 测试数据来源 | `00OMSZGW` 的**副本**（复制到 `_m2_impl/data/`），或合成小网格 |

**关于第 4 项的关键提示**：系统默认 `python` 是 **3.13.14**，主仓 venv 是 **3.11.3**。新建 venv 必须显式用：

```
C:/Users/岁安/AppData/Local/Programs/Python/Python311/python.exe -m venv D:/RE.0_m2_impl/.venv
```

否则会得到 3.13 环境，`torch` 等依赖可能无 wheel。

---

## 5. 生产环境保护承诺

| 项 | 承诺 |
|---|---|
| `src/inference/predictor.py` | 只读，哈希每 Step 核验 |
| `src/ui/teeth_viewer_web.html` | 只读 |
| `output/agent/agent_context.db` | **隔离环境不连接** |
| `output/agent/tasks.jsonl` | **不写入** |
| `output/agent/plans/` | **不新增、不删除** |
| 主仓 `src/` | **零改动**（`git status --short -- src/` 必须为空） |
| 主仓服务 | **不启动** |
| 生产端口 | **不占用** |

**违规处置**：任何一项变化 → 立即停止批次 → 记录原因 → 不许继续。

---

## 6. 授权后的执行纪律

1. **一段一授权。** 第 1 段完成后停下来交隔离证明，不自动进入第 2 段。
2. **一个 Step 一验收。** Step A 完成并验收后，才申请 Step B（或反之）。
3. **不连续执行。** 例外：若用户明确批准「批次内连续执行」，仍要求每 Step 有独立验证与停止条件。
4. **验收必须贴命令 + 贴输出。** 不接受「已验证通过」。
5. **发现新问题立即停。** 不在同一批次里"顺手修"。

---

## 7. 预期时间

| 段 | 内容 | 预估 |
|---|---|---|
| 1 | 环境准备 | 30 分钟（方案 B）/ 1~2 小时（方案 A 含下载） |
| 2 | 只读验证 | 1~2 小时 |
| 3 | 2 个 Step + 验收 | 2~3 小时 |

**总计约半天到一天。** 这不是"完成 M2"，是"完成 M2 的第一步并证明流程可跑通"。

**M2 全量（31+ Step）不在本次申请范围。**

---

## 8. 需要用户明确回答的问题

申请批准前，需先得到以下 5 项答复（摘自 `m1_1_decision_register.md`）：

| # | 编号 | 问题 | 若不答复的影响 |
|---|---|---|---|
| 1 | `M1P-D01` | venv 方案 A 还是 B？ | 第 1 段无法开始 |
| 2 | `M1.1-N02` | 是否允许修 V4 路由的漏洞？ | Step A 无法执行（它改的是 V4 文件） |
| 3 | `M1.1-N05` | three.js 下载算哪类授权？ | 不影响首批（首批不需要），但影响 P1 |
| 4 | `M1.1-N04` | 是否授权只读 COUNT 查询？ | 第 2 段少一项，不影响首批 |
| 5 | `M1P-D02` | 是否允许 Step A 与 Step B 连续执行？ | 若否，需分两次申请 |

**第 2 项最关键**：Step A 修的是 `src/server/app.py`，这是 V4 的文件。M1 的原则是「V4 不改」，但这是**安全修复**。**需要用户明确"安全修复可以碰 V4 路由"**，否则这个 P0 漏洞将继续存在。

---

## 9. 一份诚实的风险说明

| 风险 | 说明 |
|---|---|
| Step A 可能破坏正常下载 | 已用正向测试覆盖（正常 sample + 正常 tooth 必须 200） |
| Step A 修完仍有其他穿越点 | 第 1 段的只读扫描（动作 4）会找出全部路径类入参；若发现更多，**单独申请**，不顺手改 |
| Step B 可能得出"存在注入"的结论 | 那是最好的结果——它避免了在错误设计上写代码 |
| 隔离证明可能不通过 | 若不通过，先修环境再申请 Step，不硬上 |
| 首批完成后仍不可用 | **是的**。首批只关 2 个洞，不产生任何用户可见的新功能 |

**最后一条必须说清楚**：本次申请**不会让 V5 变得更好用**，只会让它的**已知漏洞少两个**。真正的功能迁移（三维视口、异步分割、Case 管理）需要后续分批申请。

---

**申请结束。等待用户对 §8 五个问题的答复，以及对本文档的批准。**
