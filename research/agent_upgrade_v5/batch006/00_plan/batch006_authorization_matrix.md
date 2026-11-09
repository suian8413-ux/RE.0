# Batch006 授权与文件所有权矩阵

**批次**：`V5-BATCH-20261107-006`
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 五级权限定义

| 等级 | 名称 | 允许 | 典型操作 |
|---|---|---|---|
| **R0** | 只读审查 | 读取任何文件、运行只读命令、静态分析 | `git status`、`grep`、只读 SQL |
| **R1** | 文档与台账 | 新增/修改 `research/**`、`docs/**` 下的 `.md` | 写设计文档、更新任务板 |
| **R2** | 隔离测试 | 在隔离目录编写/运行测试代码 | E1-E4 异常注入、单元测试 |
| **R3** | 主仓业务代码 | 修改 `src/**`、`tests/**` 的代码 | 新功能、修 bug |
| **R4** | 生产数据 | 读写出 `output/agent/**`、迁移生产数据 | 备份、修复、迁移 |

### 1.1 R2 与 R3 的区别是「代码在哪」

| | R2 | R3 |
|---|---|---|
| 代码位置 | 隔离目录（`D:\RE.0_v5_*`） | 主仓 `D:\RE.0\src\` |
| 影响生产 | 否（若隔离正确） | 是（下次启动即生效） |
| 需要 G1 先行 | ✅ | ✅ |
| 可回滚 | 删目录即可 | 需 `git revert` |

**批准 R2 不代表批准 R3。** 反之亦然——R3 可以只改代码不跑测试。

---

## 2. 禁止连带授权（10 条铁律）

| # | 规则 | 常见误解 |
|---|---|---|
| **1** | 批准 `R2` **不**含 `R3` | "既然能测了，顺手改了吧" |
| **2** | 批准 `R3` **不**含 `R4` | "代码改完了，把生产数据也迁一下" |
| **3** | 批准 `G1R-A1` **不**含 `A2` | "worktree 建都建了，起个服务看看" |
| **4** | 批准 `G1R-A2` **不**含 `A3~A5` | "服务起来了，打开浏览器看看" |
| **5** | 批准 `G1` **不**含 `R2` | "隔离验证过了，跑一下异常注入" |
| **6** | 批准 `G1` **不**含 `R3` | "环境验证过了，开始写代码" |
| **7** | 批准某一项 **不**含清理/删除 | "顺便清理临时文件" |
| **8** | 批准某一项 **不**含回滚 | "既然出错了，恢复一下" |
| **9** | 批准某一项 **不**含安装依赖 | "缺个包，装一下" |
| **10** | 批准某一项 **不**含新建 worktree / venv | "再建一个对比测试" |

**第 7、8 条尤其重要**：清理与回滚**都是破坏性操作**，即使目的是"恢复原状"也必须单独批准。理由是——**你不知道"原状"是什么，只有用户知道。**

---

## 3. 文件所有权（一个文件只有一个所有者）

### 3.1 A 线（Agent 与后端核心）

| 路径 | 说明 |
|---|---|
| `src/agent/tools/**` | Registry、Executor、UnifiedToolService、Adapter |
| `src/agent/runtime/**` | TaskService、TaskStore、幂等台账 |
| `src/agent/v5/**` | executors、agent_core |
| `src/agent/context/**` | store（含 `_SCHEMA`）、audit |
| `src/agent/chat/**` | 会话 |
| `src/server/app.py` | Flask 应用与所有旧端点 |
| `src/server/v5_agent_api.py` | V5 蓝图 |
| `src/utils/paths.py` | 路径常量（**极高风险，改动需单独说明**） |
| `run.py` | 启动入口（**含硬编码端口**） |

### 3.2 B 线（UI 与三维工作台）

| 路径 | 说明 |
|---|---|
| `src/ui/v5/pages/**` | 9 个页面 |
| `src/ui/v5/js/**`（**除 `character/`**） | `api_client.js`、`states.js`、页面脚本 |
| `src/ui/v5/css/**` | 样式 |

### 3.3 C 线（旧功能迁移）

| 路径 | 说明 |
|---|---|
| `src/migration/**`（新增） | 旧功能 Adapter |
| `src/ucp/**`（若存在） | — |

**C 线只读**：`src/agent/tools/project_tools.py`、`src/server/app.py` 的 `/segment` 端点、`src/inference/predictor.py`

> **C 线不得修改**这三个文件。需要改 → 向所有者（A 线）提变更请求。

### 3.4 D 线（测试与质量）

| 路径 | 说明 |
|---|---|
| `tests/**` | 全部测试 |
| `pytest.ini` / `conftest.py`（新增） | 测试配置 |
| `research/agent_upgrade_v5/batch*/0*_test*` | 测试文档 |

### 3.5 E 线（Character System）

| 路径 | 说明 |
|---|---|
| `src/character/**`（**全新**） | Manager、State、Event、Adapters |
| `src/ui/v5/js/character/**`（**全新**） | store、bridge、view |
| `src/ui/v5/css/character.css`（**全新**） | 样式 |

### 3.6 受保护文件（**所有权：用户**）

| 文件 | 基线哈希 | 规则 |
|---|---|---|
| `src/ui/teeth_viewer_web.html` | `c223d521f649` | **任何线不得修改** |
| `src/inference/predictor.py` | `f8d6fd2997c1` | **任何线不得修改** |
| `output/agent/tasks.jsonl` | `38ea250927a5` | 需 R4 |
| `output/agent/agent_context.db` | `46805f36c421` | 需 R4 |
| `output/agent/plans/`（198 个） | — | 需 R4 |

---

## 4. 共享文件的协调机制

### 4.1 三个高冲突文件

| 文件 | 所有者 | 谁需要它 |
|---|---|---|
| `src/server/app.py` | **A** | B（新端点）、C（复用 `/segment`）、E（角色端点，若需要） |
| `src/ui/v5/js/api_client.js` | **B** | A（SSE 客户端契约）、E（`character_bridge` 想复用） |
| `src/ui/v5/js/states.js` | **B** | E（角色状态**不得**复用，见下） |

### 4.2 变更请求流程

```
非所有者需要改共享文件
        ↓
提交「变更请求」：文件、行号、为什么、改什么、影响谁
        ↓
记录到 batch006_task_board.md 的「变更请求」表
        ↓
所有者实施（或用户裁定）
        ↓
非所有者验证
```

**没有记录在案的变更 = 未授权的修改。**

### 4.3 两个具体的冲突预判

#### 冲突 1：`api_client.js` 的 `taskEvents`

| 现状 | `taskEvents()` 用 JSON 解析，SSE 端点永不返回完整 JSON |
|---|---|
| A 线主张 | 删掉或重写它（它从来不可能工作） |
| B 线主张 | 保留供轮询降级用 |
| **裁定建议** | **重写为 SSE 订阅函数**，保留同名（`taskEvents(taskId, onEvent)`）。轮询降级由新函数 `pollTaskEvents()` 承担 |

**需用户确认**：改函数签名是破坏性变更（调用方需同步改）。但当前调用方只有 1 处（`states.js` 未调用，页面脚本可能调用）。

#### 冲突 2：E 线是否可以用 `states.js`

| 结论 | **不可以** |
|---|---|
| 理由 1 | `TASK_STATES` 有 12 键，其中 4 个是死键（`PAUSED`/`QUEUED`/`WAITING_USER`/`NEEDS_REVIEW`），角色会继承无意义状态 |
| 理由 2 | 复用会导致"角色状态 = 任务状态"，违反"不得替代" |
| 理由 3 | 一旦 B 线给 `TASK_STATES` 加键，角色自动跟着变，失去独立性 |

**E 线必须有自己的 `character/states.js`（10 态）。** 这是架构约束，不是偏好。

---

## 5. 本批次权限使用明细

| 操作 | 等级 | 次数 | 说明 |
|---|---|---|---|
| 读取源码 | R0 | 大量 | 逐行核对 |
| 读取生产库（`mode=ro`） | R0 | 3 次查询 | 状态分布、事件分布、事件数/时长 |
| 写文档 | R1 | **11 份新增 + 4 份勘误** | — |
| 建目录 | R1 | 8 个 | `batch006/*` |
| **R2** | — | **0** | 未申请 |
| **R3** | — | **0** | 未申请 |
| **R4** | — | **0** | 未申请 |

### 5.1 关于"只读 SQL 是否算 R4"

**本批次判定：不算。**

| 理由 | 说明 |
|---|---|
| `mode=ro` 不创建 `-wal`/`-shm` | SQLite 只读模式的保证 |
| 查询后哈希未变 | §1.1 已核（`46805f36c421` 不变） |
| 无 `INSERT`/`UPDATE`/`DELETE`/`CREATE` | 仅 `SELECT` |

**但这是一个需要明确的边界**。若用户认为"任何对生产库的连接都算 R4"，则应登记为越权。**本批次主动披露此判断，供裁定。**

---

## 6. G1 五项的授权状态

| ID | 操作 | 状态 | 依赖 |
|---|---|---|---|
| `G1R-A1` | 创建 worktree | **`PENDING_USER`** | — |
| `G1R-A2` | 创建脚本 + 启动 | **`PENDING_USER`** | A1 |
| `G1R-A2a` | 创建运行目录 | **`PENDING_USER`** | A2 |
| `G1R-A2b` | 调 health 一次 | **`PENDING_USER`** | A2 |
| `G1R-A2c` | 停止服务 | **`PENDING_USER`** | A2 |
| `G1R-A3` | 浏览器截图 | **`NOT_REQUESTED`** | A1~A2c 通过 |
| `G1R-A4` | 复制病例产物 | **`NOT_REQUESTED`** | 数据授权 |
| `G1R-A5` | 上传真实样本 | **`NOT_REQUESTED`** | 上传 + 业务授权 |

---

## 7. R3 的分阶段授权建议

R3 覆盖范围极大（整个 `src/**`）。**建议分批批准**，而不是一次性放开：

| 批次 | 范围 | 理由 | 建议 |
|---|---|---|---|
| **R3-a** | `src/character/**` + `src/ui/v5/js/character/**`（**全新增文件**） | 不触碰任何现有文件，风险最低 | **优先批准** |
| **R3-b** | `src/agent/tools/iso_adapter.py`、`iso_types.py`、`runtime/idempotency.py`（全新增） | 同上 | 批准 |
| **R3-c** | `src/server/app.py` SSE 端点重写 + `store.py` 加 `after_id` | 修改现有文件，需回归 | 谨慎 |
| **R3-d** | `src/agent/runtime/service.py`（状态词统一） | 影响生产库已有数据 | **需单独评估** |
| **R3-e** | `src/ui/v5/**` 工作台重写 | 影响面大 | 最后 |

**`R3-a` 与 `R3-b` 是"纯新增"，可安全先行。** 它们足以让 E 线 7/9 文件和 A 线 Adapter 落地。

### 7.1 为什么 `R3-d` 要单独评估

`service.py` 的状态词一旦从 `WAITING_FOR_CONFIRMATION` 改为 `WAITING_CONFIRMATION`：

- 生产库已有 **12 条**记录的 `status` 是这个旧词
- 改代码后，这 12 条会被新代码判为"未知状态"
- 需要**数据迁移**（`UPDATE tasks SET status=...`）→ **那是 R4**

**所以 `R3-d` 必然连带 `R4`。** 这就是铁律 #2 的实例。

**替代方案（不改库）**：在 `states.js` 加一个别名映射，前端同时认两个词。**这是纯前端改动，R3-b/c 级别，零 R4。**

**建议采用替代方案**，把数据迁移推后。

---

## 8. 状态

| 项 | 值 |
|---|---|
| 矩阵状态 | `READY_FOR_USER_REVIEW` |
| 已授权（用户明确） | **R0 + R1** |
| 待批准 | `G1R-A1~A2c`（5 项）、`R3-a/b/c`（建议分批） |
| 明确不授权 | `R2`、`R4`、`G1R-A3~A5` |
| 本批次是否越权 | **否**（除只读 SQL 的判断需用户确认，见 §5.1） |
