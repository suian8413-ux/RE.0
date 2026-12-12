# Companion P1-E：安全与隐私边界（companion_security_boundary.md）

> RE0-COMPANION-P1 · 交付物 5/10 · 设计文档（不构成实施授权）
> 定位：单向展示通道的安全契约。本文与 event_contract / state_mapping / adapter_design 交叉引用，冲突时以本文为准（安全优先）。

---

## 1. 单向边界（规划书 8.1 落地）

```
允许：RE.0 ──脱敏状态行──▶ 本地事件文件 ──▶ 桌宠读取
禁止：桌宠 ──▶ RE.0 任何接口（HTTP/文件/数据库/进程）
```

技术保障（非约定式）：
1. 桌宠侧（CustomAgentMonitor）源码已核验为**纯只读 tail**：不创建目录、不写任何外部位置、无网络（agent_link/__init__.py:3124-3147）。
2. RE.0 侧 Writer 对外暴露的唯一写目标是白名单校验后的单一事件文件（§4.1）；Companion 代码不 import flask/sqlite3/requests（P3 验收静态守卫 S-3）。
3. Companion 无确认入口、无任务操作入口——代码层面不存在可被桌宠调用的 RE.0 端点（桌宠也不具备发起调用的能力）。

## 2. 数据白名单（规划书 8.2 落地为字段级契约）

桌宠事件文件**每行允许的全部字段**（event_contract §7 的安全版重申）：

| 字段 | 类型 | 允许值 | 泄漏风险评估 |
|---|---|---|---|
| ts | float | epoch 秒 | 时间元数据，可接受 |
| agent | str | 固定 "re0" | 无 |
| state | str | 六态词之一 | 无 |
| tool | str（可选） | **Tool Registry 已注册工具名**（白名单的子集：15 个注册名，如 run_segmentation） | 工具名是产品功能词汇，不含数据；但"用户正在分割"这一行为元数据本身属轻微敏感——接受（桌宠本地展示所需），不外发 |

**除此之外任何字段、任何内容都禁止进入事件文件**——包括看似无害的 event_id/task_id/step_id（内部关联标识不外发，缩小"文件被第三方读取"时的信息量；task_id 格式含时间戳可推断使用习惯）。

## 3. 明确禁止的数据（规划书 8.3 逐条落实 + 防泄漏机制）

| # | 禁止项 | 现实泄漏路径（代码核查） | 防线 |
|---|---|---|---|
| 1 | 患者姓名/编号 | 不在 task_events 任何字段 | 白名单字段制（结构上不可能携带） |
| 2 | 病例原始文件名/路径 | task_failed 的 detail=str(exc) 可能含 OSError 路径；step_failed 的 detail=reason | **detail 列整体不进 Companion**：Tap 层只取白名单字段（event_type/step_id/status/tool 解析），detail 丢弃 |
| 3 | 医学影像/分割结果/病例元数据 | 同上 | 同上 |
| 4 | 用户聊天内容 | chat_messages 表与 task_events 完全分离；Companion 不接 chat_messages | 结构隔离 + 静态守卫 |
| 5 | 工具输入参数/输出内容 | detail 字段 | 同 #2 |
| 6 | 异常堆栈/路径 | detail 字段 | 同 #2 |
| 7 | 令牌/密码/凭据 | RE.0 无认证体系，不存在此类凭据；未来引入后 Companion 白名单亦不携带 | 字段白名单 + 变更评审 |
| 8 | sample_id（如病例目录名） | task_events 无此列；未来若事件携带 → 白名单评审拒绝 | 字段白名单 + 变更评审 |

**机制性结论**：Companion 的脱敏不是"过滤内容"，而是**"字段结构上就不存在"**——Tap 层从 task_events 行只挑 5 个白名单字段，detail/正文/参数在进入 Companion 内存的那一刻已被丢弃，后续任何 bug 都无法泄漏不存在的东西。

## 4. 通道与文件安全

### 4.1 路径白名单
Writer 目标路径必须满足：位于 `%APPDATA%\dsh-pet-standalone-webm-chat\agent-events\` 下（或 `RE0_COMPANION_EVENTS_DIR` 测试重定向目录，且仅当该变量指向用户目录内的可写位置）；文件名固定 `re0.jsonl`。路径含 `..`/符号链接/网络盘 → 拒绝启动通道（channel_offline）。

### 4.2 文件性质
- 事件文件**不是业务事实源**（业务事实源 = SQLite task_events）；文件可被用户随时删除/清空，Companion 下次状态变化自然重建——无一致性负担。
- 权限：继承用户 profile ACL；Companion 不修改 ACL。
- 轮转：>1MB → re0.jsonl.1（保留一代），防止无界增长（桌宠读方自动适配，event_contract §6）。
- 防双写：进程锁文件（adapter_design §5.9）。

### 4.3 无注入面
- 桌宠不接收可执行命令：事件行只有状态词，桌宠侧 normalize 后仅用于查动作池/气泡模板（其源码无 eval/exec/命令拼接路径——本次核验其文件头设计红线"桌宠不得接收可执行命令"与实现一致）。
- RE.0 不解析任何来自桌宠的输入：Companion 代码零读回路径（无"读取事件文件检查写入结果"之类的回读逻辑——回读既无必要也制造注入面）。

## 5. 与 B005-R02 确认安全整改的关系（规划书 8.5）

| 事项 | 裁定 |
|---|---|
| B005-R02 现状 | main 确认机制存在 4 项已证实缺陷（executor_v5.py:106-110 confirm=True 硬编码等，P0-A 记录）；feature 分支已用 FEATURE_FLAGS.confirm_actions=false 前端冻结确认按钮（SECURITY_GATE_PENDING） |
| Companion 对确认态的参与 | **只读展示**：WAITING_CONFIRMATION → attention 气泡"需要你看一眼～"。不提供确认/拒绝任何入口；不渲染确认按钮；不携带任何确认凭据 |
| 时序约束 | **B005-R02 修复优先于 Companion P3 上线**——若 Companion 先行而用户把"桌宠出现 attention"误解为"可以在这确认"，会增加误操作面。缓解：attention 气泡语义由桌宠固定文案保证（无确认动词）；文档与用户指引明示"请回主工作台处理" |
| 未来红线 | 即使 B005-R02 修复后，桌宠也**永远不升级**为确认入口（医疗工作流的授权动作必须留在有完整上下文与审计的主工作台）；本裁定写入 P4/P5 的输入约束 |

## 6. 威胁模型摘要（STRIDE-lite）

| 威胁 | 场景 | 缓解 |
|---|---|---|
| 信息泄露 | 本机其他程序/人读事件文件 | 字段极简（4 字段）；文件在用户 profile；轮转；无内容字段。残余：行为元数据（"有人在跑分割"）——接受，桌宠产品语义所需 |
| 篡改 | 恶意程序改写事件文件 | 影响=桌宠显示错误状态（显示层欺骗）。不产生业务后果（桌宠无执行能力）；RE.0 不读回，无回注路径。接受 |
| 拒绝服务 | 文件塞满磁盘/海量行 | 1MB 轮转 + Writer 写失败降级；Companion 不受外部输入驱动（无解析循环） |
| 权限提升 | 无 | 通道无代码执行、无凭证、无回传 |
| 伪装 | 第三方程序冒充写 re0.jsonl | 同一用户权限下无法防御（Windows 无每文件写者身份）；影响同"篡改"=显示层。接受并登记 |
| 误用 | 用户把桌宠当确认入口 | attention 文案固定无确认动词；用户指引；B005-R02 时序约束 |

## 7. 隐私合规要点（医疗软件语境）

1. **患者数据零接触可证明**：事件文件字段结构（4 字段）+ Tap 层丢弃 detail 的实现 + 静态守卫（验收 S-5：对生成文件全文 grep 禁止词模式——路径分隔符/常见姓名字段键/文件后缀名）。
2. **行为元数据最小化**：tool 字段是唯一"动作"信息；若用户要求更严格模式，`RE0_COMPANION_OMIT_TOOL=1` 可去掉 tool 字段（功能损失：无过程气泡）——提供开关、默认开。
3. **本地化**：全链路无网络（Writer 不联网；桌宠读本地文件；审计落本仓 output/）。唯一网络相邻项：桌宠自身功能（对话/TTS 等）与 RE.0 主服务，均与本通道无关。
4. **可审计**：Companion 自身行为（启停/降级/丢弃计数）写 output/_agent/audit.jsonl——安全事件可追溯。

## 8. 安全验收（与 acceptance_plan S 组对应）

- S-1 生成的事件文件逐行 schema 校验：仅 4 白名单字段。
- S-2 长时间运行 + 故障注入后，文件无 detail/路径/消息内容（自动化 grep + 人工抽查）。
- S-3 Companion 包静态扫描：零 flask/sqlite3/requests/socket import；零 `open(..., "r")`（无读回）。
- S-4 桌宠侧复述验证：仅读文件（源码级已核验，验收时以行为测试复证：文件设只读 → 桌宠正常读）。
- S-5 无确认入口：Companion 全部代码 grep "confirm" 仅出现在"过滤/忽略"语境。
- S-6 B005-R02 状态检查：P3 上线前确认 FEATURE_FLAGS.confirm_actions 处置与主工作台确认机制状态一致。
