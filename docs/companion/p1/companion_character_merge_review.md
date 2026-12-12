# Companion P1-A：Character System 合流审查（companion_character_merge_review.md）

> RE0-COMPANION-P1 · 交付物 1/10 · 只读审查（未执行任何合并/切分支/写操作）
> 基线：main@`83c2897`；审查日 2026-11-07
> 证据方法：`git merge-base` / `git diff main...feature/v5-r3-impl`（只读）+ 源码逐文件复读 + 测试源码核对

---

## 1. 分支拓扑事实（本次实测）

```
merge-base(main, feature/v5-r3-impl) = 83c2897 = main HEAD
→ feature 分支自 main HEAD 切出，main 此后零提交
→ 合并形态：可快进（fast-forward），零冲突风险
```

`main..feature/v5-r3-impl` 共 3 个提交：

| 提交 | 内容 |
|---|---|
| `0cc8567` | B006-R01 状态兼容修复（states.js/workbench.html 小改）+ Character System 第一批（src/character 全部 + 2 个 character 测试）+ 2 个守卫测试 |
| `cb535b0` | 测试补充：双模块名防护守卫 C5（+22 行） |
| `6732625`(HEAD) | R2-D01：确认/拒绝按钮安全门禁（FEATURE_FLAGS.confirm_actions=false，B005-R02 关联）+ state-badges.html 研究用徽标页 |

## 2. 文件差异清单（`git diff main...feature/v5-r3-impl --stat` 实测，16 文件 +2420/-3）

**新增（14 个）**：

| 文件 | 行数 | 性质 |
|---|---|---|
| src/character/__init__.py | 6 | 包 docstring |
| src/character/models.py | 113 | 10 态枚举 + 4 frozen dataclass |
| src/character/event_protocol.py | 163 | 15 事件词 + normalize/dedup_key |
| src/character/state_mapper.py | 92 | map_event 纯函数 + 2 映射表 |
| src/character/manager.py | 232 | CharacterManager 状态机（RLock） |
| src/character/interfaces.py | 50 | ICharacterAdapter 6 方法 ABC |
| src/character/adapters/__init__.py | 11 | 包说明 |
| src/character/adapters/workbench.py | 115 | JSON 快照 Adapter（含 nav） |
| src/character/adapters/desktop.py | 108 | 桌宠探测占位（永不 AVAILABLE） |
| src/ui/v5/pages/state-badges.html | 184 | **研究用 harness，非产品 UI**（页面自述） |
| tests/test_character_system.py | 504 | 128 项（round4 日志 0 失败） |
| tests/test_character_adapters.py | 335 | 56 项（含 C1-C5 静态守卫） |
| tests/test_v5_state_alias.mjs | 270 | states.js 状态映射浏览器/Node 测试 |
| tests/test_v5_state_source_guard.py | 213 | 状态源交叉守卫（G1-G8） |

**修改（2 个，均属 B006-R01/R2-D01，非 Character 本体）**：

| 文件 | 变更 | 影响 |
|---|---|---|
| src/ui/v5/js/states.js | +17/-3（12 态映射 + FEATURE_FLAGS.confirm_actions=false） | **合流将把确认按钮安全门禁带入 main**——与 B005-R02 整改方向一致，属正面效应 |
| src/ui/v5/pages/workbench.html | +10/-7（确认门禁表达式改为两级判断） | 同上；确认/拒绝按钮在门禁下不可达 |

## 3. 代码依赖图（实测 import 面）

```
src/character/（890 行，零第三方依赖）
  models.py          ← 仅标准库
  event_protocol.py  ← models
  state_mapper.py    ← models
  manager.py         ← models + state_mapper + event_protocol
  interfaces.py      ← models
  adapters/workbench.py ← interfaces + models
  adapters/desktop.py   ← interfaces + models
反向依赖：src/agent、src/server、src/ui 对 character 的引用 = 0（被测试 C3 固化为契约）
第三方依赖：0（requirements.txt 无新增，被测试 C4 固化）
```

结论：**不存在循环依赖，不依赖 main 缺失的任何接口**——合流是纯增量。

## 4. 逐项回答审查问题（§4.3 十二问）

| # | 问题 | 结论 | 证据 |
|---|---|---|---|
| 1 | main 与 feature 差异 | 16 文件 +2420/-3，14 新增 2 修改，见 §2 | git diff --stat |
| 2 | 是否依赖主分支不存在的接口 | **否**（纯标准库 + 包内相对导入；C5 守卫防双模块名） | import 面实测 |
| 3 | 循环依赖 | **无**（单向：adapters→interfaces→models；反向 0 引用） | 同上 |
| 4 | 与 TaskService 事件契约一致性 | **一致**：15 事件词与 task_events 实际写入词逐一对得上（含 task_finished 按 status 消歧；diagnostic_write 作为"词不封闭"实证保留） | event_protocol.py:40-65 × 本次 add_event 写入点核查 |
| 5 | 状态机非法转换 | 无显式转换表违规：map_event 对未知词/缺失 status 一律"保持当前"，不会越迁到未定义态；OFFLINE 仅经 offline() 显式进入 | state_mapper.py 全文复读 |
| 6 | WAITING_CONFIRMATION 粘性 | **未实现**（设计文档 §5.4 要求 5 事件才可离开；现任何 SIMPLE_MAP 事件都会冲掉它，且无测试覆盖）——**合流阻塞候选，见 §6** | state_mapper.py 全文（无粘性逻辑）；character_state_model.md §5.4 |
| 7 | 状态优先级冲突 | Manager 无优先级机制（单状态机）；多任务并行优先级属 Companion Adapter 层职责（见 state_mapping 文档 §5），不在本模块 | manager.py 结构 |
| 8 | 并发安全真实测试 | 代码有 RLock（manager.py:63）；**测试缺多线程并发用例**（round4 自认"未验证：多线程并发"） | manager.py:63；round4_summary.md:16 |
| 9 | Adapter 单向原则 | **遵守**：两 Adapter 均无写库/网络/线程；workbench 纯 dict 输出；desktop 全 no-op | interfaces.py:12-14 契约 + 测试 C1/C2 |
| 10 | 占位误标 AVAILABLE | **无**：desktop.probe 只返回 NONE/NOT_IMPLEMENTED，`available` 恒 False（"检测到目标也不声明可渲染"） | desktop.py:30-44, 105-108 |
| 11 | 测试覆盖异常/重复/恢复 | 异常降级（T13）、重复事件幂等（T9）、集合外词（T10）、恢复（offline/reset/bind）均有；**缺**：并发、粘性、真实事件流集成 | test_character_system.py 函数清单 |
| 12 | 能否安全合流 main | **技术上可以（快进，纯增量，无冲突）**；行为上有 1 个建议先决策项（D5）+ 2 个合流后立即补强项，见 §6 | 全文 |

## 5. 测试覆盖情况

- test_character_system.py：导入隔离 / 10 态取值 / 主干推进 / 终态多义 / 幂等去重 / 未知词不抛 / 空 task_id 降级 / 异常降级 / 15 词映射全表 / PLANNING 不伪造 / normalize+dedup / Manager 契约（128 项，round4 日志 0 失败——本轮未复跑，属 NEEDS_RUNTIME_VERIFICATION 的轻量项，合流前在 CI 或本地复跑一次即可）。
- test_character_adapters.py：ABC 契约 / workbench 全字段+nav 三态 / desktop probe 三态（tempfile 造真实存在目标→NOT_IMPLEMENTED）/ 静态守卫 C1-C5（56 项）。
- 负向对照存在：对未修复主仓跑守卫 13 项 FAIL（round3/round4 test_output），证明守卫非恒真。

## 6. 已知缺陷与合流阻塞项

| 项 | 严重度 | 是否阻塞合流 | 说明 |
|---|---|---|---|
| D5 WAITING_CONFIRMATION 粘性缺失 | 中 | **建议不阻塞，但需决策**：合流后该缺口随代码进入 main。粘性缺失的实际后果 = 等待确认被后续普通事件冲掉（桌宠/前端可能闪烁错误状态）。两个选项：①先修后合（P2 第一件事）；②先合后修（模块未被任何生产路径消费，风险为 0，P2 立即修）。**本审查推荐②**——模块当前无消费者，合流零行为影响；粘性修复需新增状态机逻辑+测试，属 P2 范围 |
| 并发测试缺失 | 低 | 不阻塞 | 代码已有 RLock；P2 补 2-3 个多线程用例 |
| round4 文档 B2-5"无锁"描述滞后 | 低 | 不阻塞 | 文档修订，随 P2 |
| PLANNING/LISTENING 死态 | 低 | 不阻塞 | 有登记（B006R2-R09），有"不伪造"测试 |
| test 复跑未做 | 低 | 合流前置动作 | 合流前执行 `python tests/test_character_system.py` + `test_character_adapters.py`（只读测试，不写生产数据——用例自建临时目录） |

## 7. 建议合流顺序（供 P2 授权时参考，本阶段不执行）

```
① 在 CI/本地复跑 2 个 character 测试文件（0 失败确认）
② fast-forward 合并 feature/v5-r3-impl → main（或 --no-ff 保留批次痕迹，二选一）
③ 合流提交信息引用本审查文档
④ P2 立即：补 D5 粘性 + 并发测试 + manager 文档修订（character_adapter_batch2_scope.md B2-5）
⑤ 注意事项：合流同时带入 R2-D01 确认按钮门禁（confirm_actions=false）——
   这是预期行为（B005-R02 整改方向），合流后 main 前端确认按钮将保持隐藏，
   直至后端确认机制修复并显式打开 FEATURE_FLAGS
```

## 8. 合流前验收标准（可执行核对单）

- [ ] `git merge-base main feature/v5-r3-impl` 输出 main HEAD（快进前提，本审查日已满足）
- [ ] `python tests/test_character_system.py` 退出码 0
- [ ] `python tests/test_character_adapters.py` 退出码 0
- [ ] `python tests/test_v5_state_source_guard.py` 退出码 0（交叉守卫）
- [ ] 合并后 `grep -rn "character" src/agent/ src/server/` 仍为 0（隔离契约不因合流破坏——注意：C3 守卫约束的是 character 不被 agent/server 引用，方向勿反）
- [ ] 合并后 `grep -n "confirm_actions" src/ui/v5/js/states.js` 存在且为 false
- [ ] 用户对 D5 处理路线（先合后修 / 先修后合）明确表态

## 9. 结论

Character System 第一批代码**质量良好、依赖纯净、测试充分（单元级）、合流技术上零风险（快进）**。唯一实质决策点是 D5 粘性缺口的处理时序；本审查推荐"先合后修"，理由：模块无生产消费者，合流不改变任何现有行为，而 P2 计划本就包含该修复。
