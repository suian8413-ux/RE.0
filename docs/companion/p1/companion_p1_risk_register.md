# Companion P1：风险登记表（companion_p1_risk_register.md）

> RE0-COMPANION-P1 · 交付物 8/10 · 活文档（P2-P5 执行时逐项更新状态）
> 状态：OPEN / MITIGATED / CLOSED / ACCEPTED；P=概率 I=影响（高/中/低）

---

## R1 架构与代码事实类

| ID | 风险 | P | I | 证据 | 缓解 | 状态 |
|---|---|---|---|---|---|---|
| R1-1 | **Character System 未合流**：Companion 设计引用的 ICharacterAdapter/CharacterManager 在 feature 分支，main 无 src/character | 高 | 中 | merge_review §2 | P2 第一批合流（快进零冲突）；P3 开工前设硬门槛"合流完成" | OPEN |
| R1-2 | **D5 粘性缺口**：WAITING_CONFIRMATION 可被任意后续事件冲掉（设计文档要求粘性） | 高 | 中 | state_mapper.py 全文 vs character_state_model.md §5.4；P0-A 审计新发现 | P2 修复+补测试；P2 前的降级表现"错向安全"（提示消失≠虚假授权），接受临时风险 | OPEN |
| R1-3 | CharacterManager 并发无测试（代码有 RLock） | 低 | 低 | round4_summary.md:16 自认 | P2 补 2-3 个多线程用例 | OPEN |
| R1-4 | tool 名藏于 detail 字段（非结构化）：agent_core.py:201 `detail=reason or tool`，reason 优先于 tool——**reason 非空时 tool 信息丢失**，桌宠过程气泡可能缺失 | 高 | 低 | 本次 add_event/emit 写入点核查 | 契约定为"尽力而为"（解析失败留空）；P2 可选 1 行改动使 emit 结构化携带 tool | OPEN |
| R1-5 | add_event 挂钩（方案A）未来被 G1 双事实源统一重构波及 | 中 | 低 | phase1.1 G1 方案 v1.4.4 在审 | G1 执行前复核挂钩点；挂钩是订阅者模式，重构只是换触发位置 | OPEN |
| R1-6 | 生产库存在 15 词之外事件（diagnostic_write 实测 1 条）——事件词不封闭 | 已证 | 低 | event_protocol docstring；生产库实测 | 已被三层设计消化（未知词→保持当前+unknown 计数） | MITIGATED |

## R2 协议兼容类

| ID | 风险 | P | I | 证据 | 缓解 | 状态 |
|---|---|---|---|---|---|---|
| R2-1 | 桌宠 backfill 跳过历史：桌宠重启/后启时错过已写事件，状态可能长期陈旧 | 高 | 中 | agent_link/__init__.py:3124 | keepalive 10 分钟重申（有意的官方建议偏离，event_contract §4 已登记理由）；L-2 联调验证 | MITIGATED（待 L-2 复证） |
| R2-2 | RE.0 异常退出无收尾输出：桌宠停留陈旧状态直至下次重演 | 中 | 低 | 无进程死亡通知通道 | 设计接受（state_mapping §7）；文档明示；远期可向桌宠项目提议 dead-writer 探测扩展（其 DSH 桥已有同类机制 :2204） | ACCEPTED |
| R2-3 | 桌宠协议无版本字段，未来升级可能静默失效 | 低 | 中 | normalize 对未知词返回空串（:929） | 失效表现=状态停滞，验收 A 组+L-4 延迟测量可发现；风险登记跟踪桌宠 release notes | OPEN |
| R2-4 | ts 语义分歧：规划书示例 ISO 字符串 vs 官方"秒浮点" | 已裁决 | 低 | AGENT_LINK_PROTOCOL §2.2 | 契约定为浮点秒；差异已写入 event_contract §6 修订记录 | CLOSED |
| R2-5 | 双实例/第三方写 re0.jsonl 交错 | 低 | 低 | 无写者身份机制 | Writer 进程锁；残余风险=显示层欺骗（security §6 威胁模型） | MITIGATED |

## R3 安全合规类

| ID | 风险 | P | I | 证据 | 缓解 | 状态 |
|---|---|---|---|---|---|---|
| R3-1 | detail 字段携带异常文本/路径（task_failed detail=str(exc)），若误入通道即路径泄漏 | 中 | 高 | service.py:196, :251 detail=str(exc) | Tap 层结构性丢弃 detail（security §3"字段上不存在"）；S-2 验收预埋毒化用例 | MITIGATED（待 S 组固化） |
| R3-2 | B005-R02 未修复期间上线 Companion，用户误把 attention 当确认入口 | 中 | 中 | executor_v5.py:106-110 等 4 项缺陷；FEATURE_FLAGS 冻结中 | security §5 时序约束（B005-R02 优先）+ attention 文案无确认动词（桌宠固定）+ 用户指引 | OPEN |
| R3-3 | RE.0 无认证（0.0.0.0:8000）被误读为"通道可开放网络" | 中 | 中 | run.py:200；P0-A 安全审计 | security §1 单向+本地文件；P3 实施检查单禁任何监听端口 | MITIGATED |
| R3-4 | 事件文件含行为元数据（"正在分割"）引发隐私争议 | 低 | 低 | tool 字段 | RE0_COMPANION_OMIT_TOOL 开关（security §7.2）；默认开 tool（产品价值） | ACCEPTED |

## R4 实施与运营类

| ID | 风险 | P | I | 证据 | 缓解 | 状态 |
|---|---|---|---|---|---|---|
| R4-1 | Writer 线程泄漏/僵尸（RE.0 测试环境频繁重建） | 中 | 低 | 设计含守护线程 | daemon=True + atexit 收口（2s 超时放弃）；X-7 重启用例覆盖 | OPEN（P3 落实） |
| R4-2 | keepalive/轮转参数不当：文件膨胀或重申风暴 | 低 | 低 | 设计参数 1MB/10min | 参数集中定义+可配置；X-11 轮转用例 | OPEN（P3 落实） |
| R4-3 | 用户配置桌宠 custom_agents 失败（路径错/未重启/开关未开）导致"RE.0 正常但桌宠无反应"被误报为通道缺陷 | 高 | 中 | 配置为用户手工操作 | P3 交付用户指引（adapter_design §8 三步）+ L-1 联调清单；Companion probe() 提供自检数据 | OPEN |
| R4-4 | V5 同步执行链上事件密度高（每步 2-3 事件）造成输出抖动 | 中 | 低 | executor_v5 emit 序列 | 聚合层变化检测天然节流（状态不变不写）；桌宠 2s 换帧节流兜底 | MITIGATED |
| R4-5 | 文档-实现漂移（本套契约随 P3 实施演进） | 中 | 中 | — | acceptance S 组守卫固化词表/字段；dependency_graph §2 一致性锚点清单；P3 验收含文档回写步骤 | OPEN |
| R4-6 | G1/确认修复/Companion 三线并行改动 store.py/service.py 冲突 | 中 | 中 | 多 worktree 并行惯例 | 实施计划 §4 排序建议（B005-R02 → P3 → G1）；每线独立小提交 | OPEN |

## R5 已裁决事项（不再打开）

| ID | 事项 | 裁决 | 依据 |
|---|---|---|---|
| R5-1 | 是否用独立 tail 进程零侵入采集 | 否 | 规划书 7.1 明确不建议 + 双事实源原则 |
| R2-4 | ts 格式 | 浮点秒 | 官方协议 §2.2 |
| R5-2 | 是否向桌宠发内部富字段 | 否，仅 4 字段 | security §2 红线 |
| R5-3 | 中断是否映射 idle | 否，映射 attention | state_mapping §6.1（防"中断伪装成功"） |
| R5-4 | Outbox 持久化 | 否 | adapter_design §3 丢失容忍论证 |
