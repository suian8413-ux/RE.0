# RE0-GLOBAL-ASSISTANT-VOICE-INTEGRATION-001 · M0 全项目与 Git 审计

> 任务：将 RE.0 看板娘升级为全局 AI 助手（全页面可呼出 / 真实对话 / 既有 Voice System 播报 / 口型同步）。
> 执行模式：FULL AUTONOMOUS。声音系统为既有资产，只整合不重做。
> 本文档：M0 审计结论。日期：2026-11-15。

## 1. Git 状态

| 项 | 值 |
|---|---|
| 当前分支 | `feature/v5-ui-morphicons-001` |
| HEAD | `68ec5f0` perf(ui): 灵动岛 Edge 卡顿治理 |
| worktree | 22 个（D:/RE.0_*，并行 AI 开发线） |
| stash | 1 条（main 上 run.py venv-switch 备份，与本任务无关） |

## 2. 未提交修改与所有权（关键：禁止覆盖）

工作区存在**两条已交付但未提交的功能线**，是本任务的整合基线：

### 2.1 Voice System 线（RE0-VOICE，M0-M10 已 PASS_WITH_WARNINGS）
- `src/voice/`（runtime.py / provider.py / engine_kokoro.py / engine_melo.py / engine_base.py）
- `src/server/voice_api.py`（HTTP 路由，app.py 中 `register_voice_api(app)` 接线）
- `src/ui/v5/js/voice_player.js`（前端播放器）
- `tests/test_voice_provider.py`、`tests/test_voice_runtime.py`
- 文档：`docs/architecture/RE0-VOICE-*.md`
- **处置：只读复用 + 适配层，禁止重写。**

### 2.2 AI Avatar / Kujira 线（RE0-AI-AVATAR-SYSTEM-001 M0-M10 + KUJIRA-001 进行中）
- `src/character/avatar/`（adapter/brain/protocol/bridge_map/composer/emotions/integration/manifest/outbox/registry/scheduler/speech/transport）
- `src/ui/v5/pages/avatar.html`（角色页面，iframe 嵌 8797 渲染器）
- `evals/avatar/`（m3~m9 gate + kj_e2e）
- `tests/test_avatar_*.py`
- `assets/`（Kujira 资产）、`experiments/`（EXPERIMENT-P01-KUJIRA 基线）
- 文档：`docs/architecture/RE0-AI-AVATAR-*.md`、`RE0-CHARACTER-KUJIRA-*.md`
- **处置：只读复用（ACP 协议 / 桥命令面 / 渲染 iframe），禁止重写状态机与桥。**

### 2.3 已跟踪文件的未提交修改（其他线的成果，保留原样）
- `src/server/app.py`（+42 行）：avatar 运行时接线（attach_avatar_runtime + /api/v5/character/avatar/reset|switch + snapshot 透出）+ voice_api 注册。**本任务在其基础上继续接线，不回退。**
- `src/server/v5_agent_api.py`（1463 行 diff）：V5 Agent API 大改（fusion/central-intel 成果）。chat 路由内已含 avatar 双钩子与 voice auto_read 钩子。
- `src/ui/v5/pages/character.html`（485 行）、`settings.html`（93 行）、`character_page.js`（11 行）、`agent_console.js`（8 行）、`liquid.css`（2 行）：角色/设置页改造（KUJIRA-001 线）。

### 2.4 本任务允许新增的文件范围
- 全局助手 Runtime/Adapter（新目录 `src/ui/v5/js/assistant/`）
- 集成审计与最终报告文档
- 测试脚本（`tests/` 或 `evals/` 下新文件）
- 服务端如需补路由：**只新增，不改动既有路由语义**

## 3. 服务拓扑（实测 + 代码实证）

| 端口 | 服务 | 状态 |
|---|---|---|
| 8000 | Flask 主服务（app.py，V5 SPA + 全部 API） | 旧进程占用（PID 7208，历史遗留） |
| 8797 | RuiC-2D lab 渲染器（avatar-control.html + /__bridge 命令面） | Kujira 渲染 |
| 8010 | VLM（HttpVLMClient，4B 角色决策） | 角色决策 |
| 8944 | 某旧进程 | 实测可用性待验证 |
| 8124/8125/8126/8931 | 历史遗留 | 占用 |

**启动纪律**（来自记忆与实测）：旧 Flask 进程会抢答，UI 验证前必须选空闲端口。本任务测试用新端口启动新实例，不杀旧进程（保护规则）。

## 4. 模块地图（与全局助手相关的）

```
src/server/
  app.py                 # 主 Flask：TaskService 组合根 + character/avatar/voice 接线
  v5_agent_api.py        # /api/v5/chat（真实 4B 对话）+ sessions/plans/capabilities/files
  voice_api.py           # 语音系统 HTTP 面（RE0-VOICE M8）
src/character/
  manager.py             # CharacterManager（状态机权威）
  interfaces.py          # ICharacterAdapter（6 方法 ABC，永不抛异常契约）
  avatar/                # Kujira 适配器 + ACP 协议 + 桥传输 + 口型近似
src/voice/
  runtime.py             # Voice Runtime（speak/auto_read/队列）
  provider.py engine_*   # TTS 引擎（kokoro int8 定型）
src/ui/v5/
  shell.js router.js     # SPA 外壳 + 路由（M1 详审）
  agent_console.js       # Agent 控制台（现有对话面板）
  voice_player.js        # 前端语音播放器
  pages/*.html           # 17 个业务页面
```

## 5. 事件与同步机制现状

- 任务事件：SSE `/api/tasks/<task_id>/events`（app.py:745）
- 角色状态：前端 `subscribeCharacter`（共享 2s 轮询 /api/v5/character，含 avatar 快照字段）
- 页面清理：`registerCleanup`（ui.js）
- avatar 对话钩子：`notify_chat_input` / `notify_chat_answered`（chat 路由内，已接线）
- voice 自动朗读：`voice.runtime.auto_read(session_id) → speak()`（chat 路由内，已接线）

## 6. M0 结论与风险

1. **基线可用**：chat → avatar 钩子、chat → voice 自动朗读两条链路已在未提交工作区中打通；本任务的核心增量是"全局助手 UI + 播放状态驱动的口型同步 + 页面切换连续性"。
2. **口型同步现状**：avatar `speech.py` 为文本节拍近似；其文档串明确预留了真实 TTS 接入路径——渲染端 AnalyserNode RMS → mouthOpen（振幅驱动）。本任务 M8 采用该预留路径。
3. **单实例约束**：角色 iframe 渲染器在 8797 独立进程，天然全局唯一；全局助手前端容器必须单实例挂在外壳层。
4. **禁止事项落实**：不改 src/voice/ 内部、不改 src/character/avatar/ 协议与桥、不回退 app.py/v5_agent_api.py 未提交成果、不动医学资产、不未经授权 commit。
