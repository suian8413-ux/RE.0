# B005-04 G1 隔离运行方案

**批次**：`V5-BATCH-20260707-005`｜**任务**：B005-02 子项（指令 §五 B005-02）
**权限**：R0/R1（**本批次未启动任何服务**）｜**状态**：`READY_FOR_REVIEW`
**核心结论**：**当前直接启动服务 = 写生产库**。G1 必须先建隔离运行环境，否则一次验收就会重演 `P0-R1`。

---

## 1. 为什么不能「直接起服务验收」（P0 级发现）

| 事实 | 证据 |
|---|---|
| `TaskService` 的 root 由 `PROJECT_ROOT` 硬编码推导 | `v5_agent_api.py:31-34`：`root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))` |
| **无任何环境变量可重定向 root** | `src/` Grep `RE0_OUTPUT_DIR` 仅命中 `audit.py:47`（审计日志默认根，非 TaskService root） |
| `ChatStore.__init__` 实例化即 `executescript` 建表 | `store.py:402-406`（`CREATE TABLE IF NOT EXISTS chat_messages` + 3 索引） |
| `TaskService` 启动即 `_recover_stale()` | `service.py:44` 把遗留 `RUNNING/CREATED/PLANNING` 标 `INTERRUPTED` |
| **这已在 2026-11-06 17:52:17 真实发生过** | 生产 `agent_context.db` `247fc0a7…` → `46805f36c421`（`P0-R1`，已登记） |

**推论**：只要在 `D:\RE.0` 里 `python run.py`，就会：
1. 打开 `D:\RE.0\output\agent\agent_context.db`（生产）
2. 执行 `executescript`（可能新增表）
3. 执行 `_recover_stale()`（可能改任务状态）
4. 用户任何上传/对话 → 写生产 `tasks.jsonl` / `tasks` 表

→ **违反 R4**。因此 **G1 验收必须在不含生产 `output/` 的独立工作目录内运行**。

## 2. 隔离运行方案（`G1-ISO-1`）

### 2.1 环境构成

| 项 | 值 | 理由 |
|---|---|---|
| 隔离运行目录 | `D:\RE.0_v5_g1`（git worktree，新分支 `feature/v5-g1`，自 `main@83c2897`） | worktree 的工作目录独立，`output/` 天然不存在 |
| 生产 `output/` | **不复制、不软链** | 复制会把生产 DB 一并带过去 |
| 运行端口 | **8031**（避开 8000/8021） | 防与生产服务混淆 |
| Python | **主仓 venv**（`D:/RE.0/.venv/Scripts/python.exe`）只读调用 | 不装新依赖；G1 不需要 langgraph |
| 环境变量 | `RE0_ENTRY_URL=http://localhost:8031/v5/pages/workbench.html` | `run.py` 已支持（`grep RE0_ENTRY_URL run.py`） |
| 数据准备 | 从生产 `output/` **只读复制 2~3 个病例目录**（见 B005-07）到 `D:\RE.0_v5_g1\output\` | 供 3D/产物展示；复制后生产哈希不变（只读源） |
| 数据库 | `D:\RE.0_v5_g1\output\agent\agent_context.db`（**首次启动自动新建空库**） | 与生产物理隔离 |

### 2.2 启动前四道校验（缺一不可）

```bash
# ① 确认运行目录不是主仓
pwd  →  必须是 D:/RE.0_v5_g1

# ② 确认无生产库路径泄漏（Grep 运行目录内）
find . -name "agent_context.db" -o -name "tasks.jsonl"
# 预期：首次为空；复制病例后不得出现 output/agent/*.db 来自生产

# ③ 登记生产四文件哈希（before）
sha256: tasks.jsonl / agent_context.db / teeth_viewer_web.html / predictor.py

# ④ 确认端口未被占用
netstat -ano | grep ":8031"  →  无 LISTENING
```

### 2.3 启动

```bash
cd /d/RE.0_v5_g1
"D:/RE.0/.venv/Scripts/python.exe" run.py    # 或 flask 直启
# 预期：自动打开 http://localhost:8031/v5/pages/workbench.html
```

**服务会自动创建** `D:\RE.0_v5_g1\output\agent\agent_context.db`（空库，含 5 表）→ **这是隔离库，不是生产库**。

### 2.4 运行后校验

```bash
# ⑤ 生产哈希不变（after == before）
# ⑥ 隔离库确实被创建且行数很小（conversations≈0）
```

## 3. 与生产隔离的边界（三条硬规则）

| # | 规则 | 违反后果 |
|---|---|---|
| **I1** | **禁止在 `D:\RE.0` 内启动服务做 G1 验收** | 直接写生产 DB（已真实发生过） |
| **I2** | **禁止把生产 `output/agent/*.db`、`tasks.jsonl` 复制到隔离目录** | 隔离验收会污染/依赖生产数据 |
| **I3** | 只允许复制**病例产物目录**（`output/<case>/`，不含 `output/agent/`） | 带入生产任务历史 |

## 4. G1 范围与不做的事

| 项 | 本方案是否覆盖 | 说明 |
|---|---|---|
| 服务真实启动 | ✅ T1 | 隔离 8031 |
| 浏览器真实访问 | ✅ T2 | headless + 截图 |
| 上传真实支持格式 | ✅ T3 | `.obj/.stl/.ply`（真实样本见 B005-07） |
| 真实 3D 加载 + 旋转/缩放/平移 | ❌ **BLOCKED** | 当前 `workbench.html:194` 视口是「待接入」占位，**无 Three.js 初始化**；G1 无法验证 |
| Agent 真实消息 | ⚠ 部分 | `/api/v5/chat` 存在，但会创建真实任务写隔离库（可接受） |
| Plan/Step 真实状态 | ⚠ 部分 | 后端有；前端渲染依赖 SSE（未接）或轮询 |
| 任务事件实时更新 | ❌ **BLOCKED** | `P0-R2-SSE` |
| 真实工具调用（分割） | ❌ **不授权** | 需 R3 + GPU/权重 + 写真 `output/` |
| 真实产物展示 | ⚠ 部分 | 可展示复制来的病例 GLB（只读） |
| QC 结果展示 | ⚠ 部分 | `/api/qc/<sample_id>` 只读可用（若病例有 QC 产物） |
| 错误/空/加载/取消状态 | ⚠ 部分 | 需逐项核对（见 B005-06） |

**结论：G1 即使获授权实跑，也只能验证「服务可起、页面可开、上传可用、消息可发」四类；3D 与实时事件两项核心必然不通过。**

## 5. 需要的授权（本批次只申请，不执行）

| ID | 授权项 | 说明 |
|---|---|---|
| **G1-A1** | 新建 worktree `D:\RE.0_v5_g1` | git 操作，不改主仓代码 |
| **G1-A2** | 在隔离目录启动服务（端口 8031） | 不触碰生产 |
| **G1-A3** | headless 浏览器访问 + 截图 | 需 Chrome/Edge |
| **G1-A4** | 从生产 `output/` **只读复制** 2~3 个病例目录到隔离目录 | 复制后须核验生产哈希不变 |
| **G1-A5** | 上传真实样本（`data/raw/inference/0Y047OQK_lower.stl` 等） | 写隔离库 |

**未获 A1~A5，G1 不得实跑。本批次一条都未做。**

## 6. 风险

| ID | 风险 | 缓解 |
|---|---|---|
| `B005-R08` | 隔离 worktree 内 `output/` 为空 → 病例列表空 → 无法展示真实产物 | 按 A4 复制病例目录 |
| `B005-R09` | `run.py` 在隔离 worktree 内是否可正常导入（`src/` 已在 git 中则可用） | 启动前 `python -c "import src.server.app"` 冒烟 |
| `B005-R10` | 8031 与已有服务/其他工具冲突 | 启动前 `netstat` 检查 |
| — | 复制病例后误以为「隔离库已有历史任务」 | 明确：只复制 `<case>/` 产物，**不复制 `output/agent/`** |
