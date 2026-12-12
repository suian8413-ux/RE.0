# RE0-AI-AVATAR-M0-AUDIT · 完整源码与系统审计

- 任务：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 · 阶段 M0
- 日期：2026-11-14
- 审计方式：只读源码审计（两路并行 Explore 代理 + 本线实机验证）+ 真实 HTTP 探测；全部结论附路径:行号证据
- 阶段门结论：**M0 PASS**（有 3 项工程约束必须带入后续阶段，见 §8）

---

## 1. 已核实资产（计划 §1.1 路径复核）

| 资产 | 状态 | 证据 |
| --- | --- | --- |
| RuiC-2D 项目 `D:\RuiC2D_ABTEST\RuiC-2D\` | ✅ 在位，服务运行中 `127.0.0.1:8796`（PID 28312，本任务线启动） | 上一任务报告 + netstat 实测 |
| 实验角色 `D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\` | ✅ 在位（p01.livliv 副本 + BASELINE.md + PROJECT-STRUCTURE.md） | 目录实测 |
| RE.0 项目 `D:\RE.0` | ✅ 分支 `feature/v5-ui-morphicons-001` @ 68ec5f0；`liquid.css` 有 1 行未提交空白改动（非本线） | git 实测 |
| 上一任务报告 `D:\RE.0\RUIC2D-...-001-REPORT.md` | ✅ 在位 | 文件实测 |
| 保护文件 4 个 | ✅ 全部在位且未触碰：teeth_viewer_web.html(170,454B)、predictor.py(97,803B)、agent_context.db(823,296B)、tasks.jsonl(57,974B) | 只读确认 |

## 2. RuiC-2D 播放器控制面审计（§4.1）

### 2.1 架构事实

- 播放器运行时 `public/vendor/livliv/`（@livliv-dev/player，**Apache-2.0**，可合法引入 RE.0）＝ minified ES module：`index.js` + `chunks/base-p0Sx5Qp5.js`(25.9KB) + `chunks/params-BCSFSCtz.js`(480B) + `voice.js` + `tracking.js`。
- 页面层 `public/livliv.js`(285 行)：Player 实例在模块闭包内创建（livliv.js:100），**未挂 window、无 postMessage 监听、无 BroadcastChannel、无 HTTP 控制端点**。
- OBS 模式仅靠 URL 参数：`/livliv.html?id=p01&bg=transparent&chrome=0`（livliv.js:233,247）——chrome=0 只是藏 UI，不提供控制。

### 2.2 Player 类 API（静态审计，M1 运行时自省复核）

公开方法/属性（index.js 反混淆枚举）：

| API | 语义 | 证据 |
| --- | --- | --- |
| `new Player(canvas,{followPointer,maxPixelRatio})` | 构造，内部 `this.puppet` 持有渲染核心 | index.js `Player constructor`，`this.puppet=r` |
| `await player.load(url,{poster})` → info | 加载 .livliv，返回 `{meta.license, version, expressions[]}` | livliv.js:102,105 |
| `player.play()/pause()`、`player.playing` | 播放控制 | livliv.js:108,117 |
| `player.setExpression(id|null, weight=1)` → bool | 表情切换（带权重） | livliv.js:148,153；index.js `setExpression(e,t=1)` |
| `player.act(id)` | 内置动作 nod/shake/tilt/hop/shy | livliv.js:158-164 |
| `player.blink()`、`player.lookAt(x,t=0)`、`player.neutral()`、`player.setAway(e)` | 眨眼/注视/回正/离开态 | index.js 方法枚举 |
| `player.view={x,y,zoom,head}`、`player.resize()` | 视图控制 | livliv.js:214-215 |
| `player.snapshot()` → PNG dataURL | 截图 | livliv.js:221；index.js `toDataURL` |
| `player.model`、`player.expressions()` | 模型元数据 | index.js getter |

### 2.3 深层参数通道（统一协议的真实映射目标）★

`chunks/params-BCSFSCtz.js:1` 定义 **Live2D 风格参数模型（带范围表）**：

```
angleX/Y/Z ∈[-30,30]   eyeLOpen/eyeROpen ∈[0,1]   eyeBallX/eyeBallY ∈[-1,1]
browLY/browRY ∈[-1,1]  mouthOpen ∈[0,1]  smile ∈[0,1]  vowel ∈[-1,1]
bodyX ∈[-10,10]  bodyZ ∈[-10,10]  breath ∈[0,1]
```

`player.puppet.params` 每帧被 `update()` 消费：stepMouth（mouthOpen+vowel→三帧嘴型状态机 f0/f1/f2=closed/half/open）→ stepBody → stepPhysics → stepChains → deform（index.js 多处实测引用）。`puppet.tuning`（turn/nod/hair/blink/expr/mouth/breath/gaze 权重）与 `puppet.rig`（yaw/pitch/roll/hair/breath/sway/brow/body 物理幅度）均为可写属性。

**结论：表情/动作/眨眼/口型/眼球/头部/身体/头发物理全部存在可编程入口——条件是能拿到 player 实例。**

### 2.4 外部控制缺口与合规路径

现成外部控制接口＝**零**。按计划 §5.3 授权路径：在 `EXPERIMENT-P01-KUJIRA\control-poc\` 建 RuiC-2D **独立副本**，仅**新增文件**（`public/avatar-control.html/js`，零改动既有文件），通过命令桥实现外部程序控制。原工程与校验基线不动。RuiC-2D 代码 MIT（本副本 LICENSE.md 在位；并行报告 D:\RE.0\RE0-CHARACTER-PIPELINE-...-001.md §3 记录的"许可不明"基于其 11-09 旧副本 5f78bfb，本副本已含 LICENSE，该顾虑对本线失效）。

**并行报告 FAIL 语境澄清**：该报告的「A 组 RuiC-2D FAIL」指**单图自动构造**（grabCut 删 95.1% 主体、长发无独立层、eye 层 0px），与本线用途（驱动已绑定成品 .livliv）不同链路，不构成本线阻碍；其「预览面板全黑」问题未在 livliv.html 播放页复现（上一任务已实测 Yui 渲染+动作正常）。

## 3. RE.0 4B 模型审计（§4.2）

| 项 | 事实 | 证据 |
| --- | --- | --- |
| 模型 | **Qwen3-VL-4B-Instruct，NF4 量化**（bitsandbytes double-quant，权重 8.27GB bf16→显存 ~2.72GB 常驻） | src/agent/vlm/qwen2vl.py:36-115；权重 D:\RE.0_vlm_spike\models\ 实测 |
| 服务 | 独立进程 HTTP `127.0.0.1:8010`，标准库 ThreadingHTTPServer；`/health` `/model` `/generate`；**生成串行全局锁** | scripts/vlm_service.py:146,184-244 |
| 启动 | `D:\RE.0\.venv\Scripts\python.exe run.py` 自动拉起（或 spike venv 直接跑 vlm_service.py）；探活复用 | run.py:96-149 |
| **当前状态** | **未运行**（netstat 无 8000/8010，curl exit 7 实测）——不虚构健康响应 | 本审计实测 |
| 协议 | POST /generate `{"messages":[{role,content:str|[{type:text|image,image:本地路径}]}], max_new_tokens≤8192, json_mode, do_sample}` → `{"ok":true,"text"|"payload"}`；非流式、无 WebSocket | vlm_service.py:123-163；http_client.py:56-85 |
| 上下文 | **多轮记忆未注入模型**（memory.recent() 零消费，W7）；V5 决策仅 system+单 user | brain/client.py:66-71 |
| 结构化 | 无原生 function calling；prompt 约定+extract_json+validate（V5 决策契约 v1 可作范式） | vlm/validators.py:17-60；brain/contract.py:91-197 |
| 视觉通道 | 有：`{"type":"image","image":"<本地绝对路径>"}`，qwen_vl_utils 进程内读文件 | vlm/prompts.py:158-200 |
| 调用链 | V5: /api/v5/chat→AgentV5→V5Brain.decide→BrainClient→HttpVLMClient→:8010；`RE0_AGENT_BRAIN` 默认 off | agent_core.py:177-192；engine.py:84-137 |
| **延迟** | **4B 决策 65.4–163.6s/次（均值 106.1s）**，NF4@RTX5060 8GB；18/18 结构化输出成功 | evals/v5_brain/results/eval_console.log + results_20261113_003828.json 实测读取 |

**★ 工程约束 C1（带入设计）**：106s 级延迟 + GPU 全局串行锁 ⇒ 角色决策必须（a）事件触发、合并去重，绝不逐 token/逐帧调用；（b）`max_new_tokens` 压小（表情决策 ~64-96 token ⇒ 预计 12-20s 量级，M3 实测）；（c）状态机的**状态跃迁由真实事件驱动**（计划 §6.1 本就如此要求），4B 负责情绪/表情/动作/优先级的语义层；（d）与主对话链并发排队需容忍（可接受 M4/M3 中实测排队时长）。

## 4. Character / Agent Runtime / 灵动岛审计（§4.3）

### 4.1 重磅事实：Character 后端系统已存在且完整（禁止重写，直接复用）

`src/character/`（纯标准库，唯一组合根挂接 src/server/app.py:126-148）：

| 组件 | 内容 |
| --- | --- |
| models.py | `CharacterState` **10 态**：IDLE/LISTENING/THINKING/RESPONDING/EXECUTING/WAITING_CONFIRMATION/SUCCESS/WARNING/ERROR/OFFLINE（:25-41）；`CharacterProfile.asset_ref` **立绘预留字段**（:79） |
| event_protocol.py | **15 词封闭事件集**：task_created/started/finished/confirmed/failed/interrupted/cancelled/rejected、step_started/succeeded/needs_confirmation/skipped/failed、cancel_requested、diagnostic_write（:40-65）；normalize/dedup_key |
| state_mapper.py | 纯函数 event→state 映射（:70）；task_finished 按 payload.status 分叉（:49） |
| manager.py | `CharacterManager` 状态机：consume/dedup/粘性 WAITING_CONFIRMATION/永不抛异常（:46-276） |
| integration.py | `CharacterRuntime`（attach/resync/detach/shutdown）；单向数据流 Task→Character，禁反向（:4-13） |
| interfaces.py | **`ICharacterAdapter` 6 方法 ABC**：initialize/update_state/notify/interact/probe/shutdown，任何方法不得抛异常（:25-50）——**本线 AvatarCharacterAdapter 的挂接点** |
| adapters/ | workbench.py（工作台出口+STATE_LABELS 中文）、desktop.py（占位）、pet_channel.py（JSONL 桌宠通道，六态映射是对外协议，不可破坏 :49-60） |

服务端 API：`GET /api/v5/character`（唯一状态源，snapshot+events(80)+phase_hint+adapters，app.py:151-178）；`POST /api/v5/character/test`（测试面板合成事件，app.py:181-231）。

前端：character_client.js `subscribeCharacter()`（**G3 契约：单轮询多订阅、2s 共享轮询、隐藏页 4x 退避，:43-87**）；character_widget.js 全局 pill；char_dock.js 停靠条；character_page.js 8 tab 工作区（**char-stage 角色舞台=官方立绘挂点，P5 预留**，pages/character.html:122）；states.js CHARACTER_STATES 前端手工映射。

### 4.2 Agent Runtime 事件系统（真实事件词逐字）

- task_events 表 15 词封闭集（§4.1 同源）；executor_v5 另有集合外真实词 `step_authorization_denied`（executor_v5.py:152）与 `untrusted_confirm_ignored`（service.py:165）——按未知词吸收不改变状态。
- 任务状态机 10 态（state_vocab.py:43-46）；确认续跑走服务端票据（service.py:170-199）。
- **订阅方式：全库无 WebSocket/BroadcastChannel；HTTP 轮询 + SSE（仅 tasks 页用 app.py:703-734）+ 同步 POST**。

### 4.3 对话级事件缺口（★ 工程约束 C2）

用户输入/模型开始推理/模型开始回答/回答结束**均无独立事件**：思考指示是前端本地 state（agent_console.js:125 showThinking）；推理中唯一信号 `phase_hint='planning'`（agent_core.py:204 → TaskService → /api/v5/character 透出）。⇒ M3 的对话状态同步以 phase_hint + 前端 chat 生命周期（send/hideThinking）为真实事件源；新增对话事件词需扩 event_protocol.py:67 assert + state_mapper + 前端 states.js 三处（M3 评估，遵守"协调后再动"）。

### 4.4 灵动岛边界

`src/ui/v5/js/agent_island.js`：mapCharacterToIsland() 九态映射（idle/think/plan/run/tool/confirm/done/warn/fail），仅消费 subscribeCharacter 共享轮询；性能契约：紧凑态禁 backdrop-filter、脉冲走 opacity 合成器、contain:layout paint（island.css:30-45）。**职责=任务进度/状态/快捷交互；本线不触碰灵动岛代码**（计划 §9.4），角色立绘走 char-stage/#charWidget。

## 5. 能力对照（计划 §4.4 要求矩阵）

| 能力 | 状态 | 落点 |
| --- | --- | --- |
| 角色分层渲染+表情+动作+物理 | ✅ 已有（RuiC-2D Player + p01 工程） | M1 外部控制打通 |
| 角色状态机（10 态）| ✅ 已有（CharacterManager） | **复用，不重建** |
| 真实任务事件→状态 | ✅ 已有（TaskStore listener→CharacterRuntime） | 复用 |
| 情绪系统 | ⚠️ 缺（CharacterState 无情绪维度） | **新建** src/character/brain/（情绪作为 ACP 附加维度，不改 CharacterState 词表，避免破坏桌宠协议） |
| 4B 决策接入 | ⚠️ 服务代码已有、服务未运行 | M3 启动+实测；复用 BrainClient/HttpVLMClient（**不建第二套大脑**） |
| 统一角色协议 ACP | ❌ 缺 | M2 新建（目标映射=§2.3 params 模型） |
| Avatar 适配器 | ❌ 缺 | M2 新建 AvatarCharacterAdapter（实现现有 ICharacterAdapter） |
| 角色能力 manifest | ❌ 缺 | M2/M6 新建 character_manifest.json |
| 对话级事件 | ❌ 缺（C2） | M3 用 phase_hint+前端生命周期补偿，或三处同步扩词（择一实测） |
| 口型驱动 | ✅ 半成品（voice.js 麦克风版现成） | M4 复用其 FFT 管线，改接 RE.0 TTS/文本事件 |
| 前端角色视图 | ⚠️ emoji glyph 占位（asset_ref 预留） | M5 立绘接入 char-stage（iframe lab 页或 vendor 播放器，M1 结束后定） |
| 性能预算 | ❌ 无现状数据 | M7 实测（C1 已给模型延迟边界） |

## 6. 重复能力与冲突风险

- **重复风险**：不新建 LLM 客户端/状态机/事件总线——分别复用 HttpVLMClient、CharacterManager、subscribeCharacter 轮询。若 M2 误建第二套状态机即违反计划 §9.2。
- **冲突风险**（审计实证）：
  1. `event_protocol.py:67` assert 15 词硬编码——加词必须三处同步（后端协议+mapper+前端 states.js 手工副本）；
  2. `/api/v5/character` 是唯一状态源、subscribeCharacter 是唯一订阅入口——Avatar 视图禁止自建 poller；
  3. shell.js 单点挂载、SPA 只挂一次——角色组件须走 shell 或 registerCleanup；
  4. TaskStore 监听器纪律：回调禁抛异常/禁同步写库（store.py:245-252）；
  5. 桌宠协议耦合 pet_channel.py 六态映射——CharacterState 词表不可改；
  6. 并行 AI 未提交资产（assets/character_expression/ 80 文件、RE0_Layer_Experiment* 等）零代码引用——本线不引用、不清理、不纳入 git；
  7. `liquid.css` 1 行未提交空白改动属并行线——本线分支不得裹挟提交。

## 7. 不允许触碰的文件（M0 确认清单）

计划 §1.3 保护文件：`src/ui/teeth_viewer_web.html`、`src/inference/predictor.py`、`output/agent/agent_context.db`、`tasks.jsonl`。
M0 追加（本线全程只读/不修改）：`src/character/**`（现有实现）、`src/agent/**`、`src/ui/v5/js/agent_island.js`、`src/ui/v5/css/island.css`、`public/vendor/livliv/**`（RuiC-2D 侧，Apache-2.0 运行时按原样复用）、`D:\RuiC2D_ABTEST\RuiC-2D\characters\**`（公模资产，SHA-256 基线在档）、`dsh-pet` JSONL 协议消费方。
RuiC-2D 源码修改仅限实验副本内**新增文件**。

## 8. M0 阶段门裁定与下一步

**M0 PASS。** 三项硬约束带入后续：
- **C1**：4B 延迟 65-164s + GPU 串行 ⇒ 角色决策事件触发+低 token+状态跃迁走真实事件；
- **C2**：对话级事件缺失 ⇒ M3 状态同步源=phase_hint+前端 chat 生命周期；
- **C3**：Character 既有 10 态/15 词/6 方法适配器契约不可破坏 ⇒ M2 以新适配器+新 brain 模块扩挂，禁重写。

M1 可执行方案（已定，见 M1 报告）：EXPERIMENT-P01-KUJIRA\control-poc\ 内建 RuiC-2D 独立副本（纯新增 avatar-control 页）+ Node 命令桥（127.0.0.1:8799）+ 外部驱动脚本，对计划 §5.2 的 20 项控制能力逐一实测并留证。

---
*证据链：两份子审计全文存档于会话；关键数字均经实机复核（netstat/curl/文件尺寸/SHA-256）。*
