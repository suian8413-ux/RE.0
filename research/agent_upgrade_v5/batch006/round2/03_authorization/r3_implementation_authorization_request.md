# R3 代码实施授权申请

**批次：** `V5-BATCH-20261107-006` 第二轮
**申请状态：** `READY_FOR_USER_REVIEW`
**性质：** 一页纸就能读完的授权清单；背后依据在 `01_scope/` 五份文档

---

## 1. 申请摘要

| 子授权 | 内容 | 文件数 | 代码量 | 风险 |
|---|---|---|---|---|
| **`R3-F`** | B006-R01 状态兼容修复（B 线） | 修改 2 | **7 行** | 低 |
| **`R3-a`** | Character System 核心（E 线） | 新增 9 | ~600 行 | 低（零侵入） |
| **`R3-b`** | 两个数据 Adapter（E 线） | 新增 2 + 改 1 | ~200 行 | 中（读 DB） |
| **`R3-T`** | 测试文件（D 线） | 新增 4 | ~500 行 | 无 |
| **`R3-E`** | 环境：实施 worktree + 分支 | — | — | 低 |
| **`R3-S`** | 实施 worktree 内 8032 端口单次启动验证 | — | — | 中 |
| **`R3-C`** | 本地 git 提交（不 push、不合并） | — | — | 低 |

**总计：修改 2 个既有文件（7 行）+ 新增 15 个文件。**

**不涉及**：`src/agent/**`、`src/server/**`、`run.py`、`src/utils/paths.py`、`src/inference/**`、`src/preprocess/**`、受保护两文件、生产数据、阶段 0.5 代码。

---

## 2. 建议的批准顺序（三步，可分批）

### 第 1 批（建议先批）：`R3-F` + `R3-E` + `R3-T`(部分) + `R3-S`

**这一批的价值**：用 7 行改动 + 1 个 node 测试，**立刻修好 12 条生产任务的显示**，并拿到视觉证据。

**耗时**：30 分钟内。
**风险**：最低（纯前端展示，零后端、零数据库、零业务）。

完成后即可向用户展示"修复前 / 修复后"两张对比截图。

### 第 2 批：`R3-a` + `R3-T`(剩余)

**价值**：Character System 从设计变成可运行模块（14 条测试全绿）。
**风险**：低（全新目录，不 import 任何现有模块）。

### 第 3 批：`R3-b`

**价值**：Character 能读真实任务/事件数据。
**风险**：中（需读 DB，虽然用临时库测试，但设计上接触 `TaskStore`）。

---

## 3. `R3-F` 精确范围（B006-R01）

### 3.1 改动

| 文件 | 改动 |
|---|---|
| `src/ui/v5/js/states.js` | 新增 `STATUS_ALIASES` 常量；`taskState()` 内先查别名再查 `TASK_STATES` |
| `src/ui/v5/pages/workbench.html` | `const canConfirm = taskStatus === 'WAITING_CONFIRMATION';` → `const canConfirm = taskState(taskStatus).actions.includes('confirm');` |

### 3.2 缺陷已复现（BEFORE 证据）

`node --input-type=module` 动态 import 真实 `states.js`，零代码修改：

| 输入 | `label` | `cls` | `actions` |
|---|---|---|---|
| `WAITING_FOR_CONFIRMATION` | `WAITING_FOR_CONFIRMATION` | `b-muted` | `[]` |
| `WAITING_CONFIRMATION` | `等待确认` | `b-warning` | `["confirm","reject"]` |

**同一语义、两个词、一个正常一个裸奔。**

### 3.3 为什么只改 7 行就够

- 后端 `service.py:24` 映射出的真实词是 `WAITING_FOR_CONFIRMATION`
- 前端 `TASK_STATES` 只有 `WAITING_CONFIRMATION`
- 生产 38 条任务中 **12 条**（31.6%）是前者
- `tasks.html` 是 12 行占位页、`actions` 字段零消费点 → **无连锁影响**

### 3.4 不会误触发历史任务

12 条挂起任务全部属于测试会话（`test-conv` 8 / `conv-order` 2 / `audit-test` 1 / `conv-hijack` 1）。

`canConfirm` 只在 `renderPlan(plan)` 内计算，而 `plan` 来自**当前会话**的 `context.current_plan`。历史任务不进该路径。

---

## 4. `R3-a` 精确范围（Character 核心）

### 4.1 新增文件（9）

```
src/character/__init__.py
src/character/models.py               5 个模型（CharacterState 10 态 等）
src/character/event_protocol.py       15 个真实事件词 + normalize + dedup_key
src/character/state_mapper.py         事件 → 状态（纯函数）
src/character/manager.py              CharacterManager
src/character/interfaces.py           ICharacterAdapter（6 方法 ABC）
src/character/adapters/__init__.py
src/character/adapters/workbench.py   骨架 + snapshot()
src/character/adapters/desktop.py     probe() → "NONE"
```

### 4.2 零侵入保证

| 保证 | 验证方式 |
|---|---|
| 不 import 任何 `src/agent/**` | `grep -rn "from src.agent\|import src.agent" src/character/` 必须为 0 |
| 不 import `torch`/`flask`/`numpy` | 测试内断言新增模块名不含这些前缀 |
| 不连数据库 | `grep -c "sqlite3\|INSERT\|UPDATE\|DELETE"` 必须为 0 |
| 不被 Agent 引用 | `grep -rn "character" src/agent/ src/server/` 必须为 0 |

**四条都是可机器验证的，不是承诺。**

---

## 5. `R3-b` 精确范围（Adapter）

### 5.1 新增 2 + 增量 1

| 文件 | 操作 |
|---|---|
| `src/character/adapters/agent_event.py` | 新增（增量拉取 `task_events`，游标去重） |
| `src/character/adapters/task_state.py` | 新增（只读 `tasks`，反查 `conversation_id`） |
| `src/character/adapters/workbench.py` | 增补 `snapshot()` 的 `nav` / `notifications` 字段 |

### 5.2 复用的既有接口（不新建数据层）

| 需求 | 复用 |
|---|---|
| 读任务 | `TaskService.payload()` / `TaskStore.get()` |
| 读事件 | `TaskStore.events(task_id, limit=300)` |
| 反查会话 | `tasks.conversation_id` 列 |

**不改 `store.py`，不新增 `events_since()`。** 见 `r3b_adapter_scope.md` §4.2 的三方案对比。

### 5.3 明确的能力边界

**R3-b 完成后仍无 HTTP 入口。** `snapshot()` 只有测试能调。

状态记为 `UNIT_TESTED`，**不得写 `INTEGRATED`**。

---

## 6. 请求批准的环境操作

### 6.1 `R3-E`

```bash
git worktree add D:/RE.0_v5_impl -b feature/v5-r3-character 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3
```

| 项 | 值 |
|---|---|
| 路径 | `D:/RE.0_v5_impl` |
| 分支 | `feature/v5-r3-character`（从 `83c28979` 切出） |
| 与 `D:/RE.0_v5_g1` 的关系 | **完全独立**，不共用（见 `r3_file_ownership.md` §1） |
| 是否新建 venv | **否**（复用主仓 `.venv`，无路径污染） |
| 是否复制生产数据 | **否**（绝对禁止） |

### 6.2 `R3-S`（可选但强烈建议）

在 `D:/RE.0_v5_impl` 内启动服务到 **8032**，用于 B006-R01 的视觉验证：

```bash
cd D:/RE.0_v5_impl && "D:/RE.0/.venv/Scripts/python.exe" -c "
import sys
sys.path.insert(0, 'D:/RE.0_v5_impl')
sys.path.insert(0, 'D:/RE.0_v5_impl/src')
# 断言无主仓路径
for p in sys.path:
    low = p.replace('\\','/').lower().rstrip('/')
    assert low not in ('d:/re.0','d:/re.0/src'), f'[ABORT] {p}'
from server.app import create_app
create_app().run(host='127.0.0.1', port=8032, debug=False, use_reloader=False)
"
```

**约束**：

| 项 | 限制 |
|---|---|
| 端口 | 8032（与 8000/8031 区分） |
| 监听 | `127.0.0.1`（不对外） |
| 次数 | 1 次 |
| 时长 | 验完即停 |
| 数据 | **隔离 worktree 自己的空库**（首次启动自动创建） |
| 禁止 | 不上传、不分割、不复制病例 |

**为什么需要它**：`node` 测试能证明 `taskState()` 返回正确，**不能证明 `workbench.html` 渲染出来是黄色的**。用户 §4.4 验收表要求"正常显示"，必须有视觉证据。

### 6.3 `R3-C`

```bash
cd D:/RE.0_v5_impl && git add -A && git commit -m "feat(character): R3-a/R3-b + B006-R01 状态别名"
```

**明确禁止**：`git push`、`git merge`、`git rebase`、删除分支、切到 `main` 提交。

**合并到 `main` 是独立授权（`R3-merge`），不在本申请内。**

---

## 7. 明确不授权的事（本申请边界）

| 类别 | 具体 |
|---|---|
| 后端代码 | `src/agent/**`、`src/server/**` 一个字节都不改 |
| 启动脚本 | `run.py` 不改 |
| 路径 | `src/utils/paths.py` 不改 |
| 推理/预处理 | `src/inference/**`、`src/preprocess/**` 不改 |
| 受保护文件 | `teeth_viewer_web.html`、`predictor.py` 不改 |
| 生产数据 | 不写、不复制、不备份替换 |
| 阶段 0.5 | `D:/RE.0_v5_stage05_langgraph/**` 不改 |
| 历史 worktree | `_phase1_1`、`_phase1_2` 不碰 |
| 依赖安装 | 不 `pip install` 任何包 |
| 异常注入 | 不执行 E1-E4（属 R2） |
| 生产启动 | 不在 `D:/RE.0` 启动服务 |
| 浏览器自动化 | 不用 Playwright（`R3-S` 是人工看，不是自动截图） |

---

## 8. 停止条件（任一触发即停）

| # | 条件 | 动作 |
|---|---|---|
| 1 | `D:/RE.0_v5_impl` 已存在 | 停止，报告实际状态 |
| 2 | 分支 `feature/v5-r3-character` 已存在 | 停止，不覆盖 |
| 3 | `git status -- src/` 在**主仓**非空 | 停止（说明基线下净） |
| 4 | 四文件哈希与 `production_baseline_report.md` §1.1 不符 | 停止 |
| 5 | 任何 `src/agent/**` 或 `src/server/**` 出现改动 | **立即回滚该文件并停止** |
| 6 | 测试中出现对 `D:/RE.0/output/**` 的写入 | 立即停止，保留现场 |
| 7 | `grep -rn "character" src/agent/ src/server/` 非空 | 停止（说明出现了反向依赖） |
| 8 | `R3-S` 启动后 8032 被占用 | 停止，不换端口 |
| 9 | `R3-S` 启动后生产哈希变化 | **立即 kill + 保留现场 + 停止全部 R3** |
| 10 | 任何测试写入了生产库 | **P0，停止全部工作** |

---

## 9. 验收标准（分批）

### 9.1 `R3-F` 完成判据

- [ ] `node tests/test_v5_state_alias.mjs` → `10 passed, 0 failed`（T1~T10）
- [ ] `python tests/test_v5_state_source_guard.py` → 退出码 0
- [ ] `R3-S` 启动后，在 8032 页面确认 1 条任务显示"等待确认"黄色徽标
- [ ] 生产四文件哈希不变
- [ ] `git status -- src/`（主仓）仍空

### 9.2 `R3-a` 完成判据

- [ ] `python tests/test_character_system.py` → `14 passed, 0 failed`
- [ ] `import src.character` 不引入 torch/flask/numpy（测试内断言）
- [ ] `grep -rn "character" src/agent/ src/server/` → 0 命中
- [ ] `grep -c "INSERT\|UPDATE\|DELETE" src/character/**/*.py` → 0

### 9.3 `R3-b` 完成判据

- [ ] `python tests/test_character_adapters.py` → `12 passed, 0 failed`
- [ ] 全部测试用 `TemporaryDirectory`，跑完目录已删
- [ ] `assert_isolated()` 在每个 Adapter 测试的 setUp 通过
- [ ] 生产四文件哈希不变

### 9.4 状态词（严格）

| 项 | 允许写的状态 |
|---|---|
| R3-F | `IMPLEMENTED` + `UNIT_TESTED` + `DISPLAY_VERIFIED`（若 R3-S 通过） |
| R3-a | `IMPLEMENTED` + `UNIT_TESTED` |
| R3-b | `IMPLEMENTED` + `UNIT_TESTED` / **不得写 `INTEGRATED`** |
| 整体 | **不得写 `ACCEPTED`**（需用户审查后） |

---

## 10. 授权勾选

### 必选

- [ ] **`R3-F`** 修改 `src/ui/v5/js/states.js` + `src/ui/v5/pages/workbench.html`（共 7 行）
- [ ] **`R3-E`** 创建 worktree `D:/RE.0_v5_impl` + 分支 `feature/v5-r3-character`
- [ ] **`R3-T`** 新增 4 个测试文件（`test_character_system.py`、`test_character_adapters.py`、`test_v5_state_alias.mjs`、`test_v5_state_source_guard.py`）

### 建议

- [ ] **`R3-a`** 新增 `src/character/` 9 个文件
- [ ] **`R3-S`** 实施 worktree 内 8032 端口单次启动（视觉验证）

### 可选

- [ ] **`R3-b`** 新增 2 个 Adapter + 增补 `snapshot()`
- [ ] **`R3-C`** 本地提交到 `feature/v5-r3-character`（不 push、不合并）

### 明确不申请

- [ ] ❌ `R3-merge`（合并到 main）—— 需代码审查后单独申请
- [ ] ❌ 任何 `src/agent/**`、`src/server/**` 改动
- [ ] ❌ 任何依赖安装

---

## 11. 如果只批准一部分

| 批准范围 | 能得到什么 | 得不到什么 |
|---|---|---|
| 只 `R3-F` | 12 条任务显示正确 | 无自动化测试保护（回归风险） |
| `R3-F` + `R3-T` + `R3-S` | **完整可验证的修复**（含截图） | Character System |
| 加 `R3-a` | + 可运行的角色状态机 | 真实数据接入 |
| 加 `R3-b` | + 真实事件驱动 | HTTP 入口、前端展示 |

**推荐：`R3-F` + `R3-E` + `R3-T` + `R3-S` 先走一批**，30 分钟出结果，风险最低，能立刻看到 12 条生产任务的修复效果。

---

**申请状态：`READY_FOR_USER_REVIEW`**
**未获批准前不创建 worktree、不修改任何文件、不启动服务。**
