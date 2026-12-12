# R3-S 独立运行申请：8032 运行时安全核查

**批次：** `V5-BATCH-20261107-006` 第三轮
**申请类型：** 单次运行时视觉验证（`R3-S`）
**状态：** `READY_FOR_USER_REVIEW` —— **本轮未启动任何服务**
**前置事实：** 本轮 265 项自动化测试已通过、代码已提交、生产零变化

---

## 0. 必须先说的结论

**原定的"1 张截图证明 12 条历史任务显示正确"这一验收方式，在当前 v5 前端上不可达。**

两条硬事实：

| # | 事实 | 依据 |
|---|---|---|
| 1 | **`tasks.html` 是 12 行纯占位页**，不加载任何任务，页面写"阶段 2 接入" | `src/ui/v5/pages/tasks.html` 全文（本轮实测 `cat`） |
| 2 | **`workbench.html` 不读数据库渲染**。`renderPlan(plan, taskId, taskStatus)` 只在 `handleAgentReply(d)` 内部被调用，而 `d` 来自 `/api/v5/chat` 的响应 | `workbench.html:374-378`（唯一调用点） |

**推论**：即使 8032 服务连着有 12 条 `WAITING_FOR_CONFIRMATION` 任务的数据库，**页面上也不会显示它们**。要看到"等待确认"徽标，必须让后端在一次 `/api/v5/chat` 响应里返回 `task_status = "WAITING_FOR_CONFIRMATION"` 且带 `plan`。

**所以 R3-S 的"验证目标"需要重新定义**（见 §7 的三个方案）。若坚持原目标，就必须先做一个"任务列表页"（不在本轮范围）。

---

## 1. 8032 服务使用哪个 worktree 代码

| 项 | 值 |
|---|---|
| worktree 绝对路径 | `D:\RE.0_v5_impl` |
| 分支 | `feature/v5-r3-impl` |
| HEAD | `cb535b0e066708b85dc5d8d29f1c56cd830c3280` |
| 为什么不复用 `_g1` | `_g1` **至今不存在**（G1 未批准）。且 `_g1` 若创建，是 `main@83c28979` 的干净基线，**不含本轮修复**——用它会看到未修复的 UI |

**注意**：8032 用 `_impl`，意味着它会加载 `_impl` 里的 `src/character/`。但 `src/character` **不被 `app.py` 导入**（已由静态守卫 `C3` 断言 `src/server` 零 `character` 引用），因此对服务行为无影响。

---

## 2. 解释器与导入路径

### 2.1 解释器

| 项 | 值 |
|---|---|
| 路径 | `D:\RE.0\.venv\Scripts\python.exe` |
| 版本 | Python 3.11.3 |
| 为什么复用主仓 venv | `_impl` 无 `.venv`；主仓 venv 的 `.pth` 已验证无 `RE.0` 路径注入（`00_preflight/round3_isolation_record.md` §4） |
| 是否安装新依赖 | **否** |

### 2.2 导入路径（两种方案不同）

**方案 A（纯静态）**：

```
不 import 任何 Python 模块（只用标准库 http.server）
sys.path 无关
```

**方案 B（Flask）**：

```python
sys.path.insert(0, 'D:/RE.0_v5_impl')
sys.path.insert(0, 'D:/RE.0_v5_impl/src')
# 启动前断言
for p in sys.path:
    low = p.replace('\\','/').lower().rstrip('/')
    assert low not in ('d:/re.0', 'd:/re.0/src'), f'[ABORT] {p}'
from server.app import create_app
```

### 2.3 已知导入事实（来自 G1 核对）

- `app.py:29-31` 会把 `_PROJECT_ROOT` 与 `_SRC_DIR` 插入 `sys.path`
- `app.py:33` 用 `from utils.paths`（无 `src.` 前缀），共 1 处；其余 20 处用 `from src.*`
- 两种名字**指向同一个 `__file__`**，路径常量结果相同（`00_preflight/round3_isolation_record.md` §5）

---

## 3. 数据库落点

| 方案 | 数据库 |
|---|---|
| **A（纯静态 `http.server`）** | **完全不涉及**。不起 Flask、不构造 `TaskService`、不打开任何 SQLite 文件 |
| **B（Flask）** | `<Wt>/output/agent/agent_context.db`（`<Wt>` = `D:/RE.0_v5_impl`）<br>链路：`create_app()` → `os.makedirs(<Wt>/output)` → health → `TaskService` → `TaskStore` → `<Wt>/output/agent/agent_context.db` |

**生产库 `D:\RE.0\output\agent\agent_context.db` 在两种方案下都不会被打开。**

**方案 B 的库是空的**（新建），所以 `_recover_stale` 空转，`tasks` 表 0 条。

---

## 4. 日志与输出落点

| 方案 | stdout / 日志 | 产物 |
|---|---|---|
| **A** | 终端 stdout（`http.server` 的访问日志），不写文件 | 截图 `round3/evidence/r3s_*.png`（写到**研究目录**，不是代码库） |
| **B** | 终端 stdout，不写文件（`app.logger` 默认输出 stdout，`debug=False` 不写文件） | 同上；另加 `<Wt>/output/`（空目录树） |

**不会写入**：`D:\RE.0\output\`、`tasks.jsonl`、`plans/`、`output/_agent/audit.jsonl`。

---

## 5. health 调用链

### 方案 A：**无 health 端点**

`http.server` 只有静态文件。`/api/v5/health` 会返回 404。这是**方案 A 的已知局限**，不是缺陷。

### 方案 B：与 G1 完全相同

```
GET /api/v5/health
  → v5_agent_api.py:311 v5_health()
  → :316 _get_task_service()
  → app.py:101 _get_task_service()  [经 app.py:115 注入的 provider]
  → ProjectToolbox(root_dir=<Wt>)   ← 只算路径，不 mkdir
  → TaskService(<Wt>, registry)     ← FileStore/TaskStore mkdir + executescript
  → _recover_stale()                ← 空库，0 条，无写入
  → 返回 {"ok": true, "layers": {...}}，HTTP 恒 200
```

判据同 G1：`layers.agent_core.status == "ok"`（不能只看 200）。

---

## 6. 服务停止方法

| 方案 | 启动 | 停止 |
|---|---|---|
| **A** | `python -m http.server 8032 --bind 127.0.0.1 --directory D:/RE.0_v5_impl/src/ui`（后台） | `netstat -ano \| grep :8032` → `taskkill //PID <pid> //F` |
| **B** | `app.run(host='127.0.0.1', port=8032, debug=False, use_reloader=False)`（后台） | 同上 |

**停止后必检**：
1. `netstat -ano | grep :8032` → 空
2. `tasklist | grep -i python` → 无新增残留进程
3. 生产四文件哈希 → 与基线一致
4. （方案 B）`_impl` 库 `PRAGMA integrity_check` → `ok`

---

## 7. 三个可选方案（请裁定）

### 方案 A：纯静态 harness 截图（推荐，风险最低）

**做什么**：

1. 在 `_impl/src/ui/v5/pages/` 下新增 `state-badges.html`（**仅研究用，不进产品导航**）
   - 用真实 `import { taskState, TASK_STATES } from '/v5/js/states.js'`
   - 把 12 个契约状态 + `WAITING_FOR_CONFIRMATION` + `READY` + `WAITING_FOR_INPUT` + 1 个未知态，逐行渲染成徽标 + label + actions
   - 样式用真实 `/v5/css/components.css`
2. `python -m http.server 8032 --bind 127.0.0.1 --directory D:/RE.0_v5_impl/src/ui`（后台）
3. `msedge --headless --disable-gpu --screenshot=<out>.png --window-size=1400,1000 http://127.0.0.1:8032/v5/pages/state-badges.html`
4. 停服 + 三项复检

**能证明**：

- ✅ 真实 `states.js` 在**真实浏览器**里的输出
- ✅ `b-warning` CSS 类**确实呈现为黄色**（这是 node 测不出来的）
- ✅ "等待确认"中文标签确实渲染
- ✅ 未知状态确实灰色兜底

**不能证明**：

- ❌ `workbench.html` 的调用链（`renderPlan` → `canConfirm`）
- ❌ 真实任务的数据流

**风险**：最低。不碰 Flask、不碰 SQLite、不碰生产。新增 1 个纯静态 HTML（可随时删除）。

**需要批准**：起 8032（`http.server`）+ 启动 Edge headless 截图 + 新增 1 个研究用 HTML。

---

### 方案 B：完整 Flask 服务 + 用户手测

**做什么**：

1. 按 §2.2 方案 B 起 8032（`_impl` 代码）
2. 用户在**自己的浏览器**打开 `http://127.0.0.1:8032/v5/pages/workbench.html`
3. 用户手工走一次规划流程，直到出现"等待确认"
4. 用户截图

**能证明**：真实工作台的完整视觉。

**不能证明**：12 条历史任务（原因见 §0）。

**风险**：中。会建 `<Wt>/output/agent/agent_context.db`（空），且如果用户走了规划流程，可能触发**真实工具执行**（分割）——**这需要额外授权，且本轮明确禁止**。

**所以方案 B 的"走一次规划流程"这一步，在"禁止工具调用/真实分割"的约束下不可执行。**

**除非**用户只做"打开页面看一眼"（不输入任何消息），那只能看到空状态，看不到确认按钮。

---

### 方案 C：放弃视觉验证，如实标注 `NOT_VERIFIED`

**做什么**：不做任何浏览器操作。

**结果**：

- `B006-R01` 状态记为 `IMPLEMENTED + UNIT_TESTED + VISUAL_NOT_VERIFIED`
- 在验收报告里明确写"CSS 呈现未经浏览器验证"

**风险**：零。

**代价**：用户仍无法直观确认"徽标是不是黄的"。

---

## 8. 截图能力核查（本轮实测）

| 工具 | 可用性 | 备注 |
|---|---|---|
| `puppeteer` | ❌ 未安装（`node_modules` 不存在） | 安装违反零安装原则 |
| `playwright`（Python） | ❌ `ModuleNotFoundError`（主仓 venv 与系统 Python 均无） | 同上 |
| **Microsoft Edge** | ✅ `/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe` | 支持 Chromium `--headless --screenshot`，**零安装** |

**所以截图在技术上是可行的，但需要用户批准"启动外部浏览器进程"这一动作。**

**若用户不批准启动浏览器**，则方案 C 是唯一选择。

---

## 9. 请裁定的 6 项

| ID | 事项 | 选项 |
|---|---|---|
| `R3-D03` | R3-S 采用哪个方案 | **A（静态 harness，推荐）** / B（Flask + 手测）/ C（不验证） |
| `R3-D04` | 是否批准启动 8032 端口（方案 A 为 `http.server`，方案 B 为 Flask） | A：批准 / B：不批准（转 C） |
| `R3-D05` | 是否批准启动 Microsoft Edge headless 截图 | A：批准 / B：不批准（转 C） |
| `R3-D06` | 是否批准新增 `_impl/src/ui/v5/pages/state-badges.html`（仅研究用、不进导航、可删除） | A：批准 / B：改用 `file://` 内联脚本（ESM 会被 CORS 拦，可能失败） |
| `R3-D07` | 是否接受"12 条历史任务显示"这一验收项**在当前 UI 无法验证**，需先做任务列表页（另立批次） | A：接受，改为"新任务路径验证" / B：先做任务列表页 |
| `R3-D08` | 视觉验证结论是否影响 `B006-R01` 的验收等级 | A：不接受视觉未验证就通过（保持 `UNIT_TESTED`）/ B：接受 `UNIT_TESTED` 即通过 |

---

## 10. 本轮的执行状态声明

| 项 | 状态 |
|---|---|
| 是否创建 `D:/RE.0_v5_g1` | **否** |
| 是否在 8032 起过任何服务 | **否** |
| 是否启动过 Edge / 任何浏览器 | **否** |
| 是否打开过任何页面 | **否** |
| 是否新增 `state-badges.html` | **否** |
| 是否连过生产库 | **否**（本轮无任何 SQLite 访问） |

**全部等待批准。**

---

**文件状态：`READY_FOR_USER_REVIEW`**
**未获批准前不执行 §7 的任何方案。**
