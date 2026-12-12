# 第三轮前置条件与隔离记录

**批次：** `V5-BATCH-20261107-006` 第三轮
**时间：** 2026-11-07 19:12 ~ 19:20（GMT+8）
**性质：** 第一批真实模块实施（已授权）

---

## 1. 实施 worktree 建立

| 项 | 值 |
|---|---|
| **绝对路径** | `D:\RE.0_v5_impl` |
| **分支名** | `feature/v5-r3-impl`（新建，从 `main` 拉出） |
| **基线 commit** | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| **创建命令** | `git worktree add -b feature/v5-r3-impl D:/RE.0_v5_impl 83c28979...` |
| **是否复用 `_g1`** | **否**。`D:/RE.0_v5_g1` 至今不存在（G1 未获批准，未创建） |
| **是否复用其他 worktree** | 否。`_phase1_1` / `_phase1_2` / `_stage05_langgraph` 均未触碰 |

### 1.1 提交链

| # | commit | 说明 |
|---|---|---|
| 1 | `0cc8567d2db0b027b7ea3a2cb6b0c9915abb2b86` | feat(v5): B006-R01 状态兼容修复 + Character System 第一批（15 files, +2121 -3） |
| 2 | `cb535b0e066708b85dc5d8d29f1c56cd830c3280` | test(character): 补双模块名防护守卫 C5（1 file, +24） |

**当前 HEAD：** `cb535b0e066708b85dc5d8d29f1c56cd830c3280`

---

## 2. 基线捕获（任何动作之前）

在 `D:\RE.0` 执行，时间 `2026-11-07 19:13:42`：

```
38ea250927a58e1c6614067827734512d93746bb99f8a0e92b9d68af864e6860 *output/agent/tasks.jsonl
46805f36c421cd7a8ae72036680ceb1e614da485d113e130f9dc6a1288e8b4e5 *output/agent/agent_context.db
c223d521f6492a2eceb19d590700215f8f97f3321ee875d598f37f2708f68c12 *src/ui/teeth_viewer_web.html
f8d6fd2997c14d09f5b7e67a0cfdc26255ad41d06ab5edfb16c67c2c959588e0 *src/inference/predictor.py
```

| 项 | 实测 | 与第二轮报告期望值 |
|---|---|---|
| `tasks.jsonl` | 48,167 B / `38ea2509…` | ✓ 一致 |
| `agent_context.db` | 503,808 B / `46805f36…` | ✓ 一致 |
| `teeth_viewer_web.html` | 170,454 B / `c223d521…` | ✓ 一致 |
| `predictor.py` | 97,803 B / `f8d6fd29…` | ✓ 一致 |
| `output/agent/plans` 文件数 | **198** | ✓ 一致 |
| 主仓 HEAD | `83c28979…` | ✓ 一致 |
| `git status -- src/` | 空 | ✓ 干净 |
| 端口 8000/8021/8031/8032 | 全部未监听 | ✓ |

**基线完全符合，允许进入实施。**

---

## 3. 生产目录不在测试写入路径中（机器验证）

### 3.1 磁盘层面

| 检查 | 结果 |
|---|---|
| `D:/RE.0_v5_impl/output` 是否存在 | **不存在**（测试后仍不存在） |
| `_impl` 内 `.db` / `.jsonl` / `.db-wal` / `.db-shm` 残留 | **0 个**（`find -maxdepth 3`） |
| 主仓 `output/agent/` mtime | `2026-11-07 18:35:33`（早于本轮开始 19:12，**未变**） |
| 主仓 `output/agent/agent_context.db-shm` mtime | `2026-11-07 19:03`（第二轮只读查询时间，本轮未触） |

### 3.2 本轮测试的写入面积

| 测试文件 | 写入行为 |
|---|---|
| `test_character_system.py` | **零写入**（纯内存） |
| `test_character_adapters.py` | 一个 `tempfile.NamedTemporaryFile`（自动删除），其余只读源码 |
| `test_v5_state_source_guard.py` | **零写入**（只读源码） |
| `test_v5_state_alias.mjs` | **零写入**（读写 `states.js` 源码到内存） |

**结论：本轮 263 项测试对磁盘的净写入为 0 个文件（临时文件由 tempfile 自动回收）。**

---

## 4. 模块导入路径检查

在 `_impl` 内以测试脚本同样的方式注入路径，实测：

```
=== sys.path 主仓污染检查 ===
sys.path 条目数: 12
命中主仓的条目: NONE
sys.path[:4]:
    D:/RE.0_v5_impl
    （空串 = 当前目录 = D:/RE.0_v5_impl）
    D:\简笔画\WorkBuddy\resources\app.asar.unpacked\cli\vendor\shim
    C:\Users\岁安\AppData\Local\Programs\Python\Python311\python311.zip
RESULT: PASS - 实施进程 sys.path 无主仓路径
```

`.venv` 侧核查：

| 项 | 结果 |
|---|---|
| `pyvenv.cfg` `home` | `C:\Users\岁安\AppData\Local\Programs\Python\Python311` |
| `include-system-site-packages` | `false` |
| `site-packages/*.pth` | 仅 `distutils-precedence.pth`、`pywin32.pth`，**无 `RE.0` 路径** |
| 解释器版本 | Python 3.11.3 |

**结论：复用主仓 `.venv` 解释器不会把 `D:\RE.0` 带进 `sys.path`。**

---

## 5. 双模块名导入风险（本轮新增实测证据）

第二轮已记录 `utils.paths` 与 `src.utils.paths` 是两个对象。本轮**在 Character 包上再次实测**，且后果更严重：

```
src.character.models id: 1288185335056  D:\RE.0_v5_impl\src\character\models.py
character.models     id: 1288186050608  D:\RE.0_v5_impl/src\character\models.py
同一对象? False
sys.modules 键: ['src.character.models', 'character.models']

m1.CharacterState is m2.CharacterState : False   ← 两份独立枚举
```

**这不是理论风险**：一旦两种名字混用，`CharacterState.IDLE` 与 `src.character.models.CharacterState.IDLE` 判定为不同值，状态机将出现"看起来相等但不相等"的静默错误。

### 5.1 已采取的防护

| 措施 | 实现 | 验证 |
|---|---|---|
| 包内**一律相对导入** | 10 处 `from .xxx import`，0 处绝对 | 测试 `C5` 断言 `^\s*(from\|import)\s+(src\.)?character` 零命中 |
| 外部**统一 `src.character.*`** | 4 个测试文件全部使用该前缀，与仓库既有 `src.agent.*` 风格一致 | 同上 |
| `map_event` 严格 `isinstance` 检查 | 跨名对象会 **TypeError** 而非静默处理 | 测试 `map_event 拒绝非 CharacterEvent` |
| `manager.consume` 捕获后降级 | 跨名对象不会让 Agent 崩，只降级 WARNING | 测试 `T13` |

### 5.2 仍然存在的残余风险

若未来有人写出 `from character.manager import CharacterManager`，再喂入 `src.character.event_protocol.normalize()` 的产物，会得到"降级为 WARNING 但原因难查"的结果。

**登记为 `B006R3-R02`（见 05_backlog）。**

---

## 6. 依赖安装

| 项 | 值 |
|---|---|
| `pip install` 次数 | **0** |
| 新增 `requirements.txt` 条目 | **0** |
| 是否安装 pytest | **否**（沿用自执行脚本风格，`B006R2-R08` 仍开放） |
| 是否安装 pytest-cov | **否**（沿用"方法清单 vs 用例清单"人工核对，`B006R2-R21` 仍开放） |

---

## 7. 服务与端口

| 项 | 值 |
|---|---|
| 启动服务次数 | **0** |
| 绑定端口 | 无 |
| 端口 8000/8021/8031/8032 终态 | 全部未监听 |
| 浏览器操作 | **0 次** |
| 病例上传 | **0 次** |
| 工具调用（真实分割） | **0 次** |
| 真实病例分割 | **0 次** |

---

**文件状态：`COMPLETE`**
**本文件所述全部数据来自本轮实测，无推断值。**
