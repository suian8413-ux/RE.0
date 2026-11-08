# Character System 安全审查（character_security_review.md）

> RE0-CHARACTER-MIGRATION-001 · 交付文档 7/8
> 性质：只读安全审查记录 + 守卫现状。发现安全问题只记录证据与建议，不擅自修复（任务书 §4.4/第九章）。

## 1. 本迁移引入的安全面变化（净评估）

| 变化 | 安全影响 | 结论 |
|---|---|---|
| TaskStore 监听器（store.py） | 新增旁路通知路径 | 监听器异常吞掉；通知失败不影响写库；回调内无法反写任务（无 API）；同步调用无提权面。**低风险** |
| CharacterRuntime（integration.py） | 进程内新常驻对象 | 零网络/零写库/零线程创建（C1/C2 守卫）；崩溃只降级自身。**低风险** |
| app.py 组合根接线 | server 新增 character 引用单点 | guarded import，可选降级；单向数据流（store→character），character 无任何指向业务层的调用路径。**低风险** |
| manager D5 粘性 | 状态机语义变化 | 不改变任务业务状态（角色状态与任务状态分离是 models 层结构保证）；无授权语义。**无风险** |
| C3 守卫演化 | 防护面调整 | src/agent 零引用**收紧为全树扫描**（更严）+ 唯一豁免点形态校验（更精确）；importlib/__import__ 绕过模式补入（F5）。**净增强** |

## 2. 单向与权限边界核验

1. **Character 不写任务**：src/character 全目录无 sqlite3/SQL/TaskStore 写调用（C1 守卫正则扫描：INSERT/UPDATE/DELETE/add_event 零命中——`add_event_listener` 因 `\b` 与下划线不构成 `\badd_event\b`，已实测确认不误伤也不漏报）。
2. **Character 不接触确认**：全包 grep "confirm" 仅命中粘性规则白名单词（消费 task_confirmed 事件词）与注释——**角色显示 WAITING_CONFIRMATION 不是授权票据**，粘性离开完全由真实事件驱动，无任何"代替确认"路径。
3. **不执行医学算法、不调用工具**：零 import torch/trimesh/flask；零 registry/executor 引用。
4. **detail 字段隔离**：task_failed 的 detail（异常文本，可能含路径）进入 payload 后**不参与状态判定、不进 Adapter 快照**（workbench snapshot 字段白名单），未来桌宠协议（P3）按 P1 契约只输出状态词——泄漏面封闭。
5. **组合根守卫形态**：app.py 的 character import 位于 try/except Exception 内 + 单一入口 attach_character_runtime + 单点豁免由 C3 守卫静态校验。

## 3. 与已知系统级安全问题的关系（背景记录，不属本迁移修复范围）

| 已知问题 | 本迁移的关系 |
|---|---|
| B005-R02 确认机制 4 项缺陷（executor_v5 confirm=True 硬编码 / confirm_step 客户端可控 / replan 绕过 / 无认证+0.0.0.0） | **正交且未触碰**。本迁移不改 executor/授权机制（任务书 §4.4 禁止）。注意：本迁移分支的 main 基线不含 feature 分支的 FEATURE_FLAGS.confirm_actions=false 前端门禁（该门禁随 R2-D01 文件被刻意排除）——main 前端确认按钮行为维持现状，其整改属 B005-R02 线。**建议：B005-R02 修复前，P3 桌宠通道不得上线 attention 交互面**（与 P1 security §5 时序约束一致） |
| tasks.jsonl/SQLite 双事实源（phase1.1 G1） | 本迁移未触碰 tasks.jsonl 与任何事实源语义；G1 执行时需复核 store.py 监听器挂点（migration_record §7 已登记） |
| 全服务无认证 | Character 通道不新增任何网络端点；runtime 出口（快照 API）属 P3/P4，届时必须绑定 localhost 或走文件通道 |

## 4. 静态守卫清单（本次交付后的防护网）

| 守卫 | 位置 | 内容 |
|---|---|---|
| C1 | test_character_adapters | character 包零写库语句 |
| C2 | 同上 | 零重量级 import（torch/numpy/flask/sqlite3） |
| C3（演化） | 同上 | src/ 全树零 character 引用，唯一豁免 server/app.py 且必须守卫形态（guarded import + 单入口）；REVERSE_DEP 含 importlib/__import__ 模式 |
| C4 | 同上 | requirements.txt 零新增依赖 |
| C5 | 同上 | character 包内仅相对导入（双模块名防护） |
| D5-17 | test_character_d5_stickiness | manager 等待终态集合 ⊆ TASK_FINISHED_STATUS_MAP（协议双表一致性） |
| I 系列 | test_character_integration | 单向性/隔离性/生命周期的运行时证据 |

## 5. 残余风险（如实）

1. C3 是静态启发式（正则）——动态字符串导入（importlib 变量拼接）理论可绕过；已补两种常见模式，残余风险接受（守卫是护栏不是沙箱）。
2. 监听器同步调用（F8）：未来慢消费者会把时延耦合进任务事件路径——已在 store.py docstring 声明为契约约束，P3 引入 Writer 时必须异步化。
3. runtime 当前无对外出口（F4）：无泄漏面也无观测面——P3/P4 暴露快照 API 时须重新过安全评审（本文件将作为基线）。

## 6. 结论

本迁移**未引入新的攻击面**：新增代码全部是只读消费方向、零网络、零写库、可降级；唯一的架构契约变化（C3 单点豁免）以更严格的静态守卫固化。**安全边界完整，可进入合流审查。**
