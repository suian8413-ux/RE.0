# R3 文件所有权与冲突预防

**批次：** `V5-BATCH-20261107-006` 第二轮
**权限：** R1 清单编制
**目的：** 让 R3 授权可以**精确到文件**，不留解释空间

---

## 1. 一个必须先说清的边界：需要几个 worktree

当前已有 4 个 worktree：

| 路径 | 分支 | 用途 |
|---|---|---|
| `D:/RE.0` | `main` | **主仓，生产** |
| `D:/RE.0_v5_phase1_1` | `feature/v5-phase1.1-task-source` | 历史阶段 |
| `D:/RE.0_v5_phase1_2` | `feature/v5-phase3-implementation` | 历史阶段 |
| `D:/RE.0_v5_stage05_langgraph` | `feature/v5-stage0.5-langgraph` | 隔离验证侧 |

**本轮结束时计划新增 2 个，用途完全不同，不能混用**：

| 路径 | 用途 | 是否允许写代码 | 是否允许被污染 |
|---|---|---|---|
| `D:/RE.0_v5_g1` | G1 隔离验证：**只跑不改** | ❌ 绝不 | ❌ 必须保持纯净 |
| `D:/RE.0_v5_impl` | **R3 代码实施** | ✅ 只在授权范围内 | ✅ 必然有改动 |

**为什么不能共用一个**：

G1 的核心判据是"启动后生产哈希不变 + 隔离库正常生成"。如果同一 worktree 里有**未提交的代码改动**，那么：

- `git status` 不再干净，无法证明"跑的是基线代码"
- 若改动碰了 `paths.py` 或 `app.py`，隔离结论直接失效
- after 报告无法归因

**所以：G1 先跑，跑完保留 `D:/RE.0_v5_g1` 作为"纯净基线证据"；R3 另开 `D:/RE.0_v5_impl`。**

---

## 2. 五线文件所有权（承 §8.1，落到具体路径）

| 线 | 所有权范围 | R3 范围内的具体文件 |
|---|---|---|
| **A 线**（Agent/后端） | `src/agent/**`、`src/server/**` | **本批次零改动**（SSE 实施在后续） |
| **B 线**（UI/工作台） | `src/ui/v5/**` | `src/ui/v5/js/states.js`、`src/ui/v5/pages/workbench.html` |
| **C 线**（旧功能迁移） | 迁移 Adapter（尚未创建） | **本批次零改动** |
| **D 线**（测试） | `tests/**` | 全部新增测试文件 |
| **E 线**（Character） | `src/character/**` | 全部 9 个新文件 |

**关键：A 线与 C 线在本批次 R3 中零改动。** 这意味着 R3 的整个授权面只有 **B 线 2 个文件 + D 线 4 个测试 + E 线 9 个文件**。

---

## 3. 精确文件清单（R3 授权面）

### 3.1 新增文件（13 个）

| # | 路径 | 线 | 行数估计 | 说明 |
|---|---|---|---|---|
| 1 | `src/character/__init__.py` | E | 3 | 仅 docstring |
| 2 | `src/character/models.py` | E | ~120 | 5 个模型 |
| 3 | `src/character/event_protocol.py` | E | ~90 | 15 事件词 + normalize + dedup_key |
| 4 | `src/character/state_mapper.py` | E | ~80 | 纯函数映射 |
| 5 | `src/character/manager.py` | E | ~150 | CharacterManager |
| 6 | `src/character/interfaces.py` | E | ~50 | ABC |
| 7 | `src/character/adapters/__init__.py` | E | 3 | 仅 docstring |
| 8 | `src/character/adapters/workbench.py` | E | ~70 | 骨架 + snapshot |
| 9 | `src/character/adapters/desktop.py` | E | ~45 | probe → NONE |
| 10 | `src/character/adapters/agent_event.py` | E | ~100 | R3-b |
| 11 | `src/character/adapters/task_state.py` | E | ~90 | R3-b |
| 12 | `tests/test_character_system.py` | D | ~200 | T1~T14 |
| 13 | `tests/test_character_adapters.py` | D | ~180 | A1~D1 |
| 14 | `tests/test_v5_state_alias.mjs` | D | ~90 | T1~T10（node） |
| 15 | `tests/test_v5_state_source_guard.py` | D | ~25 | 静态守卫 |

**实际 15 个新增文件**（上表编号 1-15，其中 12/13 是 Python 脚本，14 是 node 脚本）。

### 3.2 修改文件（2 个，共 7 行）

| # | 路径 | 改动 | 行数 |
|---|---|---|---|
| 1 | `src/ui/v5/js/states.js` | 加 `STATUS_ALIASES` + 改 `taskState()` | +6 / −1 |
| 2 | `src/ui/v5/pages/workbench.html` | `canConfirm` 改用 `taskState(...).actions` | +1 / −1 |

### 3.3 **绝对不碰清单**（本批次 R3 下，零例外）

| 类别 | 文件 |
|---|---|
| **受保护文件** | `src/ui/teeth_viewer_web.html`、`src/inference/predictor.py` |
| **生产数据** | `output/agent/agent_context.db`、`output/agent/tasks.jsonl`、`output/agent/plans/**` |
| **A 线核心** | `src/agent/runtime/service.py`、`src/agent/context/store.py`、`src/agent/tools/**`、`src/agent/v5/**`、`src/agent/planner.py` |
| **服务层** | `src/server/app.py`、`src/server/v5_agent_api.py` |
| **启动** | `run.py` |
| **路径** | `src/utils/paths.py` |
| **推理/预处理** | `src/inference/**`（除受保护文件本就不改）、`src/preprocess/**` |
| **阶段 0.5** | `D:/RE.0_v5_stage05_langgraph/**`（一行都不改） |
| **历史工作树** | `D:/RE.0_v5_phase1_1/**`、`D:/RE.0_v5_phase1_2/**` |

**这张表是硬约束。任何一项被改，本批次立即失败。**

---

## 4. 冲突检查（是否有文件被多线同时改）

| 文件 | 涉及线 | 是否冲突 |
|---|---|---|
| `src/ui/v5/js/states.js` | B 线 | 否（单线） |
| `src/ui/v5/pages/workbench.html` | B 线 | 否（单线） |
| `src/character/**` | E 线 | 否（全新目录，无其他线触碰） |
| `tests/test_character_*.py` | D 线 | 否 |
| `tests/test_v5_state_*.{mjs,py}` | D 线 | 否 |

**零文件冲突。**

**唯一潜在交叉点**：`tests/test_v5_state_alias.mjs` 测的是 `src/ui/v5/js/states.js`（B 线文件）。但这是**测试与被测对象的关系**，不是"两线改同一文件"。

**登记约定**：D 线的测试文件**不得**包含对 B 线代码的修改能力（只读断言）。

---

## 5. 三个必须明确的授权边界

### 5.1 授权 R3 ≠ 授权启动服务

用户 §9.2 把"独立 worktree 及分支"列入 R3，但**没提"能否在实施 worktree 里启动服务验证"**。

**这个缺口很实际**：

- B006-R01 改完后，怎么证明"12 条任务真的显示成黄色徽标"？
- `tests/test_v5_state_alias.mjs` 能证明 `taskState()` 返回正确
- **但不能证明 `workbench.html` 渲染正确**

**三种可能**：

| 方案 | 做法 | 额外授权 |
|---|---|---|
| A | 不启动服务，只跑 node 测试 + 静态守卫 | 无 |
| B | 在 `D:/RE.0_v5_impl` 启动服务到 **8032**，浏览器验证 | **需新增授权 `R3-S`** |
| C | 等 G1 通过后，在 `D:/RE.0_v5_g1` 验证（但那里不能有代码改动，矛盾） | 不可行 |

**建议：方案 B，新增 `R3-S` 授权项**（在实施 worktree 内、8032 端口、本地 127.0.0.1、单次启动、验完即停）。

**理由**：没有浏览器验证，B006-R01 只能算 `UNIT_TESTED`，不能算 `DISPLAY_VERIFIED`。用户 §4.4 的验收表里有"正常显示"这一项，**必须有视觉证据**。

### 5.2 提交策略：worktree 内提交，还是只在工作区？

| 方案 | 做法 | 优点 | 风险 |
|---|---|---|---|
| **A（建议）** | 在 `feature/v5-r3-character` 分支上**本地提交** | 有 git 历史，可 diff、可回滚 | 需授权 `git commit` |
| B | 只留工作区改动，不提交 | 零 git 操作 | 无法定位"改了什么"，审查困难 |

**建议 A**：R3 授权应包含"在实施 worktree 的专用分支上本地提交"，**但不包含 push、不包含合并到 main、不包含删除分支**。

**分支名**：`feature/v5-r3-character`（从 `83c28979` 切出）。

### 5.3 谁负责合并

**R3 只产出分支，不合并。** 合并到 `main` 是**独立授权**（可称为 `R3-merge`），需在代码审查后单独申请。

**理由**：本次同时改前端状态映射（B 线）+ 建新模块（E 线），一次合并涉及两类风险。分开审查更安全。

---

## 6. 文件所有权声明（可直接粘进任务板）

```
R3 授权范围（仅此 17 个文件）：

【新增 15】
  src/character/__init__.py
  src/character/models.py
  src/character/event_protocol.py
  src/character/state_mapper.py
  src/character/manager.py
  src/character/interfaces.py
  src/character/adapters/__init__.py
  src/character/adapters/workbench.py
  src/character/adapters/desktop.py
  src/character/adapters/agent_event.py
  src/character/adapters/task_state.py
  tests/test_character_system.py
  tests/test_character_adapters.py
  tests/test_v5_state_alias.mjs
  tests/test_v5_state_source_guard.py

【修改 2，共 7 行】
  src/ui/v5/js/states.js                (+6 / -1)
  src/ui/v5/pages/workbench.html        (+1 / -1)

【环境】
  D:/RE.0_v5_impl                       新建 worktree @ 83c28979
  branch: feature/v5-r3-character        本地提交，不 push、不合并
```

---

## 7. 本单新增风险

| ID | 风险 | 等级 |
|---|---|---|
| `B006R2-R18` | 新增第二个 worktree（`_impl`）增加磁盘与心智成本；若与 `_g1` 混用会破坏 G1 证据 | 中 |
| `B006R2-R19` | R3 授权未包含"启动服务验证"，B006-R01 只能到 `UNIT_TESTED` | **中**（建议以 `R3-S` 补齐） |
| `B006R2-R20` | 若允许本地提交，需防止误 push 到远端 | 低（明确禁止即可） |

---

## 8. 待裁定

| ID | 事项 | 选项 |
|---|---|---|
| `R2-D07` | 是否新建独立实施 worktree `D:/RE.0_v5_impl`（而非复用 `_g1`） | A：新建（推荐）／B：复用 `_g1`（会破坏 G1 证据） |
| `R2-D08` | 是否授权 `R3-S`（实施 worktree 内 8032 端口单次启动，用于视觉验证） | A：批准（推荐）／B：不批准（B006-R01 止于单元测试） |
| `R2-D09` | 是否授权本地 git 提交到 `feature/v5-r3-character` 分支 | A：批准本地提交（推荐）／B：只在工作区留改动 |

---

**文件状态：`READY_FOR_REVIEW`**
