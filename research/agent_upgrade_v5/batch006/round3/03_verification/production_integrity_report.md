# 第三轮生产完整性核验报告

**批次：** `V5-BATCH-20261107-006` 第三轮
**核验时间：** before `2026-11-07 19:13:42` / after `2026-11-07 19:19:48`（GMT+8）
**核验对象：** 主仓 `D:\RE.0`（`main@83c28979`）
**结论：`ALL_UNCHANGED` —— 生产数据零变化**

---

## 1. 受保护四文件哈希

| 文件 | before | after | 大小 | 结论 |
|---|---|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a58e1c6614067827734512d93746bb99f8a0e92b9d68af864e6860` | **同左** | 48,167 B | **未变** |
| `output/agent/agent_context.db` | `46805f36c421cd7a8ae72036680ceb1e614da485d113e130f9dc6a1288e8b4e5` | **同左** | 503,808 B | **未变** |
| `src/ui/teeth_viewer_web.html` | `c223d521f6492a2eceb19d590700215f8f97f3321ee875d598f37f2708f68c12` | **同左** | 170,454 B | **未变** |
| `src/inference/predictor.py` | `f8d6fd2997c14d09f5b7e67a0cfdc26255ad41d06ab5edfb16c67c2c959588e0` | **同左** | 97,803 B | **未变** |

**四文件逐字节一致，大小一致。**

---

## 2. 其它生产状态

| 项 | before | after | 结论 |
|---|---|---|---|
| `output/agent/plans` 文件数 | 198 | **198** | **未变** |
| 主仓 HEAD | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` | **同左** | **未变** |
| `git status --short -- src/` | 空 | **空** | **主仓源码未动** |
| `output/agent/` 目录 mtime | `2026-11-07 18:35:33` | **同左** | **未变**（早于本轮开始 19:12） |
| `agent_context.db-wal` | 0 B（mtime 18:35） | **0 B（同 mtime）** | 无未提交事务 |
| `agent_context.db-shm` | 32,768 B（mtime 19:03） | **32,768 B（同 mtime）** | 第二轮只读查询遗留，本轮未触 |
| 端口 8000 / 8021 / 8031 / 8032 | 未监听 | **未监听** | 无服务启动 |
| 服务启动次数 | — | **0** | — |
| `pip install` 次数 | — | **0** | — |
| 浏览器操作 | — | **0** | — |
| 病例上传 | — | **0** | — |
| 真实分割 | — | **0** | — |

---

## 3. worktree 状态

```
D:/RE.0                      83c2897 [main]                        ← 主仓，HEAD 未变
D:/RE.0_v5_impl              0cc8567 [feature/v5-r3-impl]          ← 本轮新增（其后 cb535b0）
D:/RE.0_v5_phase1_1          dbfd555 [feature/v5-phase1.1-task-source]
D:/RE.0_v5_phase1_2          83c2897 [feature/v5-phase3-implementation]
D:/RE.0_v5_stage05_langgraph 83c2897 [feature/v5-stage0.5-langgraph]
```

**worktree 数：4 → 5（+1，仅 `_impl`）。`_g1` 仍未创建。**

---

## 4. 禁止文件检查（`_impl` 内 `git status`）

```
 M src/ui/v5/js/states.js
 M src/ui/v5/pages/workbench.html
?? src/character/
?? tests/test_character_adapters.py
?? tests/test_character_system.py
?? tests/test_v5_state_alias.mjs
?? tests/test_v5_state_source_guard.py
```

正则过滤 `predictor\.py|teeth_viewer_web\.html|output/|\.jsonl|plans/` → **零命中**。

| 禁止文件 | 是否被改 |
|---|---|
| `src/inference/predictor.py` | ❌ 未改 |
| `src/ui/teeth_viewer_web.html` | ❌ 未改 |
| 任何 `src/agent/**` `.py` | ❌ 未改（`git diff --stat` 无） |
| 任何 `src/server/**` `.py` | ❌ 未改 |
| 任何 SQL / 数据库文件 | ❌ 未改 |
| 任何 `output/**` | ❌ 未改 |
| 任何 `tasks.jsonl` / `plans/` | ❌ 未改 |

---

## 5. Git 提交记录

### 5.1 提交链

| # | commit | 时间 | 内容 | 文件数 | 行变更 |
|---|---|---|---|---|---|
| 1 | `0cc8567d2db0b027b7ea3a2cb6b0c9915abb2b86` | 19:19 | feat(v5): B006-R01 状态兼容修复 + Character System 第一批 | 15 | +2121 / -3 |
| 2 | `cb535b0e066708b85dc5d8d29f1c56cd830c3280` | 19:20 | test(character): 补双模块名防护守卫（C5） | 1 | +24 / -1 |

**`_impl` HEAD：** `cb535b0e066708b85dc5d8d29f1c56cd830c3280`

### 5.2 为什么是两次提交而不是四次（两模块各两次）

第一次提交把两个模块合在一起，原因已在提交消息中写明：

> `tests/test_v5_state_source_guard.py` 的 `G8` 会校验本轮全部 4 个测试文件存在。若先只提交 R01 的两个测试，该 commit 单独检出时 `G8` 必然失败——产生"中间态测试必失败"的假红。

第二次提交是 `C5` 守卫，它依赖 `src/character` 已提交，所以必须在其后。

**没有使用 `--amend`，没有 `--no-verify`，没有跳过任何钩子。**

### 5.3 完整 `git show --stat` 输出

```
$ git show --stat 0cc8567
 src/character/__init__.py           |   6 +
 src/character/adapters/__init__.py  |  11 +
 src/character/adapters/desktop.py   | 108 ++++++++
 src/character/adapters/workbench.py | 115 ++++++++
 src/character/event_protocol.py     | 163 ++++++++++++
 src/character/interfaces.py         |  50 ++++
 src/character/manager.py            | 232 +++++++++++++++++
 src/character/models.py             | 113 ++++++++
 src/character/state_mapper.py       |  92 +++++++
 src/ui/v5/js/states.js              |  12 +-
 src/ui/v5/pages/workbench.html      |   4 +-
 tests/test_character_adapters.py    | 313 ++++++++++++++++++++++
 tests/test_character_system.py      | 504 ++++++++++++++++++++++++++++++++++++
 tests/test_v5_state_alias.mjs       | 188 ++++++++++++++
 tests/test_v5_state_source_guard.py | 213 ++++++++++++++++++++++
 15 files changed, 2121 insertions(+), 3 deletions(-)
```

```
$ git show --stat cb535b0
 tests/test_character_adapters.py | 26 ++++++++++++++++++++++++--
 1 file changed, 24 insertions(+), 2 deletions(-)
```

---

## 6. 最终测试汇总（一次全跑）

| 测试 | 命令 | passed | failed | exit |
|---|---|---|---|---|
| Character 单元 | `python tests/test_character_system.py` | 128 | 0 | 0 |
| Character Adapter | `python tests/test_character_adapters.py` | 56 | 0 | 0 |
| 前端源码守卫 | `python tests/test_v5_state_source_guard.py` | 22 | 0 | 0 |
| 前端真行为 | `node tests/test_v5_state_alias.mjs` | 59 | 0 | 0 |
| **合计** | | **265** | **0** | **0** |

负向对照（对未修复代码）：

| 测试 | passed | failed | exit |
|---|---|---|---|
| `test_v5_state_alias.mjs` @ `D:/RE.0` | 47 | **9** | **1** |
| `test_v5_state_source_guard.py` @ `D:/RE.0` | 12 | **8** | **1** |

---

## 7. 隔离有效性结论

| 判据 | 结果 |
|---|---|
| 测试全部在 `D:/RE.0_v5_impl` 内执行 | ✅ |
| 实施进程 `sys.path` 含 `D:\RE.0` 或 `D:\RE.0\src` | **0 条** |
| `_impl/output` 是否被创建 | **否** |
| `_impl` 内 `.db` / `.jsonl` 残留 | **0 个** |
| 生产四文件哈希 | **全一致** |
| 生产 plans 数量 | **198 = 198** |
| 主仓 `src/` | **干净** |
| 主仓 HEAD | **未变** |

**隔离机制在"代码层隔离 worktree + 解释器复用主仓 venv"这个组合下成立。**

> 注意：这次验证的是**测试进程**的隔离，不是**服务进程**的隔离。服务进程的隔离要靠 G1（未执行）。

---

## 8. 未核验项（诚实列出）

| 项 | 为什么没核 | 影响 |
|---|---|---|
| 服务进程的写入落点 | G1 未获批准，未启动服务 | 由 G1 单独验证 |
| `workbench.html` 的实际渲染 | 需浏览器 | `R3-S` 视觉验证 |
| 12 条历史任务在 UI 上的显示 | 需真实数据 + 浏览器 | `R3-S` |
| `output/_agent/audit.jsonl` 是否被写 | 本轮无工具调用，路径未触发 | 无需核（未被触达） |
| 主仓 `output/` 根目录 mtime | 未单独采集 | `create_app` 未调用 → 不可能变 |

---

**文件状态：`VERIFIED`**
**所有数值来自本轮实测命令输出，无推断。**
