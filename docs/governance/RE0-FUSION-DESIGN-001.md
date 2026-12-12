# RE0-FUSION-DESIGN-001 统一架构设计：状态事件协议 v2 与统一工作空间（§4.3-4.5 交付物）

> 依据：RE0-FUSION-AUDIT-001（缺口 G1-G8）。实现分支：待瘦身后新基线上开 `feature/v5-agent-character-fusion-001`。
> 本文档为实现蓝本；所有"改造"均不改动 Agent Core 的任务真相与授权语义（§12 红线）。

---

## 1. 统一职责划分（§4.3 落地映射）

| 规划层 | 现有模块 | 边界裁定 |
|---|---|---|
| **Agent Core（智能与执行真相）** | src/agent/v5/*（agent_core/planner_v5/executor_v5/confirmation/intent）、runtime/service.py（TaskService）、context/store.py（TaskStore/FileStore/ChatStore） | 唯一任务真相源；授权账本唯一；Character 只读其输出 |
| **Character Presentation（人格化表现）** | src/character/*（manager/state_mapper/event_protocol/adapters×3）+ 前端 character_widget/page/client | 无独立任务真相、无第二授权机制（现状已满足，保持）；只消费 task_events 与任务 payload |
| **Unified Interaction（统一交互）** | src/ui/v5/workbench.html + agent_console.js + character 组件 + tasks.html | 本阶段主工程：对话/计划/工具/结果/授权/Character 同屏联动 |

红线重申：Character 适配器异常不影响 Agent（进程内吞异常 + D5 粘性已达标）；`CharacterStatus.task_status` 保留后端原始词的机制不废除。

## 2. 状态与事件协议 v2

### 2.1 状态词表单源化（修 G1）

新建 `src/agent/state_vocab.py`：

```python
# 唯一权威表：V5 响应/任务级状态 → 前端展示词
TASK_STATES = ("CREATED", "PLANNING", "READY", "RUNNING", "WAITING_FOR_INPUT",
               "WAITING_FOR_CONFIRMATION", "COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED")
# plan/step 状态 → 任务状态收敛函数 plan_status_to_task()，四处调用点全部改引此模块：
#   runtime/service.py:20-29、v5/agent_core.py:274-282、server/v5_agent_api.py:415-420
#   前端经 GET /api/v5/capabilities 扩展字段拉取（states 字段），agent_console.js:624-627 改为查表
# 修正：v5_agent_api.py:417 "WAITING_CONFIRMATION" → "WAITING_FOR_CONFIRMATION"（向后兼容：响应同时带 alias 字段一个版本）
```

前端 `states.js` 增加同一词表常量 + `fromServerTaskStatus()` 归一化（容忍旧拼写），字符表来源于 API 而非硬编码双份。

### 2.2 事件协议增强（修 G5、G2，不动 15 词封闭集）

1. **event_id 补全**：`executor_v5.py` emit 的五个 step 事件构造 `CharacterEvent` 时填 `event_id=uuid4().hex`（或 `f"{task_id}:{step_id}:{event_type}:{monotonic_counter}"`），dedup 不再退化为内容哈希。改动点：agent_core.py `_task_event_emitter`（:305-319）。
2. **PLANNING 表达**（不改协议）：规划期由 V5 响应 `type=plan` 之前的 `type=chat`（"正在规划…"占位）+ 前端 plan_card 渲染驱动 Character widget 显示 PLANNING 态——走 HTTP 层已有语义，`GET /api/v5/character` snapshot 增加 `phase_hint` 字段（值：thinking/planning/executing/waiting/…），由 agent_core 在 handle 各阶段写入进程内存。**不新增事件词**（15 词 assert 与生产库兼容性优先），B006R2-R09 以 phase_hint 关闭。
3. **WAITING_INPUT 与 WAITING_CONFIRMATION 区分**：CharacterState 只有 WAITING_CONFIRMATION 一个等待态——保持；区分交给 UI 文案（plan_card 显示"需要您确认执行"vs clarify 消息"需要补充信息"），数据层 `task_status` 原始词已区分。

### 2.3 凭据可恢复（修 G4）

`confirm_and_continue` 签发 confirmation 时，将 `{token, plan_id, plan_version, step_id, expires_in_s}` 写入 `chat_messages.metadata.confirmation`（与 plan 快照同路，`_get_chats` 已返回 metadata）。刷新恢复路径：消息重放 → agent_console 发现 pending confirmation 且 `expires_in_s` 未过 → 恢复确认条；已过期 → 显示"凭据已过期，重新生成计划"按钮（调 replan）。服务端 token 仍进程内存（**不持久化 token 本体**，避免凭据落库的安全面扩大）；重启后凭据丢失走过期分支，语义一致。

### 2.4 事件通道收敛（修 G3，最小改动版）

- Agent 控制台轮询 2.2s → **与 Character 轮询合并**：`GET /api/v5/character` 扩展 `agent_panel` 字段（运行中任务的 steps 概要 + 最新事件 5 条），character_client 一次请求同时喂 widget 与控制台徽标；控制台自己仍保底 5s 慢轮询（解耦兜底）。
- SSE 端点保留（tasks.html live 视图消费中），不再扩展新 SSE 消费方。
- 任务中心 tasks.html 维持现状（2.5s）。

## 3. 统一工作空间（§4.5 落地设计）

### 3.1 布局（workbench.html 改造，遵循 2026-11-10 用户裁定）

```
┌─ topbar（不变）────────────────────────────────────────────┐
├─ rail（导航，独立玻璃卡，不黏连——用户裁定保持）┬─ main ────────────────────────────┤
│                                          │ ┌───────────────┬──────────────┐ │
│                                          │ │ wb-left（结果区）│ wb-right      │ │
│                                          │ │  · 3D/影像/产物 │  （固定尺寸）  │ │
│                                          │ │  · 牙位图谱     │ agent_console │ │
│                                          │ │  · QC/缺牙状态  │  · 消息流     │ │
│                                          │ │  ┌──────────┐ │  · plan_card  │ │
│                                          │ │  │char-dock │ │  · 确认条     │ │
│                                          │ │  │(可折叠)  │ │  · 输入框     │ │
│                                          │ │  └──────────┘ │               │ │
│                                          │ └───────────────┴──────────────┘ │
└──────────────────────────────────────────────────────────────────────────────┘
```

- **char-dock**：character_widget 升级为 wb-left 底部可停靠/折叠面板（默认展开 96px 高条：角色头像 + 状态词 + 一句话描述 + 气泡）。点击展开浮层显示详细（角色页入口保留）。折叠时仅剩 28px 状态点。**隐藏开关**入 settings（"显示 AI 助手角色"），关 = 不渲染 dock 且 `/api/v5/character` 轮询停止（Agent 功能零依赖，现状已解耦）。
- **联动规则**：
  - 消息发送 → widget: LISTENING→THINKING；plan_card 出现 → PLANNING（phase_hint）；
  - step_started(tool) → EXECUTING + dock 显示工具名（"正在执行：牙齿分割"——tool→中文名映射走 capabilities 元数据）；
  - step_needs_confirmation → WAITING_CONFIRMATION + dock 呼吸提示 + 确认条高亮（D5 粘性沿用）；
  - task_finished(COMPLETED) → COMPLETED + wb-left 结果区刷新 + dock 庆祝态（现有 morphicon 动效复用）；
  - FAILED/ERROR → dock 显示 error 摘要 + "查看任务详情"链接。
- **固定尺寸不变**：wb-right 高度锁定（2026-11-10 修复成果），dock 在 wb-left 内部滚动。

### 3.2 数据流（新增/修改接口清单）

| 接口 | 变更 |
|---|---|
| GET /api/v5/character | 响应扩展：`phase_hint`、`agent_panel:{task_id,status,steps[],recent_events[5]}`（由 CharacterManager 消费同一 TaskStore 生成，**不新建第二真相源**） |
| GET /api/v5/capabilities | 扩展 `states` 词表 + `tool_labels` 中文名映射 |
| chat_messages.metadata | 增加 `confirmation` 字段（§2.3） |
| POST /api/v5/chat action=replan | 已存在，前端补"凭据过期"入口 |

### 3.3 实现顺序（瘦身后执行）

1. state_vocab.py + 四处调用点替换 + spelling 修正（含兼容 alias）——配静态守卫测试（词表一致性 assert）。
2. executor emit event_id + phase_hint。
3. /api/v5/character 扩展 + character_client 合并轮询。
4. workbench char-dock + 联动规则 + settings 开关。
5. 凭据恢复链路。
6. 回归：tests/test_character_*（2,384 行）全绿 + 新增 test_state_vocab.py + test_ui_fusion.mjs（静态守卫）+ 真实浏览器 12 场景（§4.7）。

## 4. 扩展性保留确认（§4.6）

- ICharacterAdapter 6 方法契约**零改动**；未来语音/桌宠变体 = 新 adapter 注册。
- CharacterProfile.asset_ref 预留视觉资源；renderer 字段支持 "workbench"/"desktop"/未来 "pet-window"。
- Agent Core 不 import 任何 character 模块（现状核实：app.py 组合根单向接线）；换 Character 不动 Core ✅。

## 5. 与缺牙工作台的衔接

缺牙分析任务（§9）将注册为 TaskService 任务类型，天然获得：状态事件→Character 表达（"正在进行缺牙分析…"）、授权流（如需运行分析确认）、统一工作空间展示。缺牙工作台页 missing.html 复用 char-dock 组件与 agent_panel 数据流——**一次融合，全站受益**。
