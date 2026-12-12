# RE0-VOICE M4/M5 架构设计 — TTS Provider 与 Audio Runtime

> 状态：设计定稿（M2 实测数据回流后选型填充）。本文档是 M4/M5 实现的契约源。

## 0. M0 审计给出的硬边界（引用 RE0-VOICE-M0-AUDIT.md）

1. GPU 默认禁用（`VOICE_ALLOW_GPU=false`），语音进程不得常驻显存。
2. 渲染端 `ampStart/ampStop` 已就绪且为静默分析（不出声）——**出声通道由 UI 侧 HTMLAudioElement 承担**，lab 文件零改动。
3. 桥 FIFO 串行 + 120s 超时——振幅分析经 ampStart 一次下发，不逐帧过桥。
4. 文本交互优先：语音全链路可关（`RE0_VOICE_DISABLE=1`），任何语音故障静默降级。
5. 4B 服务（8010）与主 Flask（8000）继续独立；语音进程独立端口（默认 **8020**，冲突时环境变量 `RE0_VOICE_PORT` 覆盖）。

## 1. 进程拓扑

```
┌──────────────┐   HTTP /api/v5/voice/*    ┌──────────────────┐
│ 主 Flask 8000 │ ────────────────────────> │ Voice Provider    │
│ (v5_agent_api)│   enqueue/status/control  │ 独立进程 :8020    │
└──────┬───────┘                           │ - 独立 venv       │
       │                                   │ - 引擎适配器      │
       │ queue event (轮询)                │ - WAV 缓存+HTTP   │
       ▼                                   │ - 队列/打断/过期  │
┌──────────────┐    ampStart(src)          └──────────────────┘
│ v5 workbench │ <── BridgeTransport(8797 FIFO) ──> 渲染端(静默分析)
│ <audio> 出声  │ <── audio_url 轮询返回
└──────────────┘
```

- Provider 为唯一合成/队列权威；主 Flask 只是转发与鉴权（不再造第二套队列）。
- 出声与口型双通道：
  - 口型：Provider 就绪某段 → 主 Flask 经现有 `adapter.interact`（桥 FIFO）发 `ampStart {src: http://127.0.0.1:8020/audio/<id>.wav}`（渲染端静默分析、驱动 mouthOpen）；
  - 出声：前端轮询 `/api/v5/voice/current` 拿到 `{audio_url, start_after_ms}` → workbench 页 `new Audio(url)` 播放（音量/设备/打断控制全在 UI 侧）；
  - 同步：ampStart 先行（口型微领先 ~100ms 属自然），UI 拿到 URL 即播；不追求采样级对齐，诚实标注为"近似同步"。
- 降级链：Provider 挂 → 无语音（文本照常）；桥挂 → 无口型（ampStart 静默失败不影响出声）；UI 音频失败 → 仅文本。

## 2. TTS Provider 接口（M4 契约）

独立进程 `src/voice/provider.py`（自含 HTTP 服务，仿 `vlm_service.py` 模式；引擎实现放 `src/voice/engines/`）：

```python
# 引擎适配器接口（新增引擎 = 新增一个类 + 注册，不改编曲层）
class TtsEngine:            # 全部方法不抛异常；线程安全由 Provider 串行化保证
    def initialize(self, config: dict) -> None: ...   # 加载模型（阻塞，一次性）
    def synthesize(self, text: str, opts: SynthOpts) -> SynthResult: ...  # 整段
    def synthesize_stream(self, text: str, opts: SynthOpts) -> Iterator[Chunk]: ...  # 分句流式
    def stop(self) -> None: ...                       # 取消当前合成（尽力而为）
    def health(self) -> dict: ...                     # {ok, engine, device, queue, last_error}
    def shutdown(self) -> None: ...
# SynthOpts: {speed, emotion_hint, style_hint, voice_id}  —— 白名单，非法回退默认
# SynthResult/Chunk: {wav_bytes|samples, sample_rate, duration_s, voice_id}
```

Provider HTTP API（8020，全部 JSON；不抛异常，错误体 `{ok:false,error}`）：

| 端点 | 方法 | 语义 |
|---|---|---|
| `/health` | GET | 健康检查（含引擎/设备/队列深度） |
| `/speak` | POST | `{text, session_id, priority, opts}` → `{ok, utterance_id, queue_pos}` |
| `/status/<utterance_id>` | GET | `{state: queued|synthesizing|ready|playing|done|cancelled|failed, audio_url?, duration_s?}` |
| `/cancel/<utterance_id>` | POST | 取消（未合成的直接丢弃；合成中的 stop()；已缓存的标记过期） |
| `/audio/<id>.wav` | GET | 静态 WAV（`Access-Control-Allow-Origin: *`——渲染端 ampStart 需要 CORS） |
| `/config` | GET/POST | 引擎/音色/线程数运行时查询与切换（白名单键） |

队列规则：`VOICE_MAX_QUEUE=3`（超限拒新并回 `queue-full`）；单 worker 串行；
utterance 90s 未被播放视为过期自动清理（防旧回答污染）。

## 3. Audio Runtime（M5 契约，主 Flask 侧 `src/voice/runtime.py`）

```python
initialize(provider_url) / speak(text, session_id, opts) -> utterance_id
current(session_id) -> 当前可播 utterance（含 audio_url）
cancel_all(session_id, reason) -> bool     # 用户打断：Provider cancel + 桥 ampStop + UI stop
amplitude_timeline(id) -> 预计算 RMS 分帧（备用：桥不可用时的服务端节拍兜底）
health() / shutdown()
```

- 打断三联动（M9 验收项）：UI `audio.pause()` + `/cancel/<id>` + 桥 `ampStop`；目标 <200ms。
- 状态复位：cancel 后 `notify_chat_answered` 的 speaking 覆盖层照常 20s 回落；额外发 `adapter.interact({"type":"state_override","state":"idle"})` 快速复位。
- 会话隔离：只取消当前 session 的队列；新回答 utterance 带时间戳，播放器拒绝 `created_at < session_start` 的旧音频。

## 4. 与 Character/Avatar 的联动（M7）

- speaking 状态： utterance 进入 ready→playing 时 `adapter.interact(state_override=speaking)`；done/cancel 后 idle。
- 口型：`ampStart`（真实振幅）；兜底 `speak`（文本节拍，speech.py 现成）仅在 ampStart 失败时使用并打日志（诚实标记）。
- 语气（M6）：4B 决策已有 emotion；Provider opts 增加 `speed/emphasis` 白名单映射——4B 输出经 brain 校验器白名单过滤后随 speak 下发；医学警示文本强制 neutral+标准语速（风格不减损医学表达）。

## 5. 配置与开关（全部环境变量，默认值即生产值）

```text
RE0_VOICE_DISABLE=0|1          # 1=全链路关闭（UI/服务端/桥均不挂载）
RE0_VOICE_PORT=8020
RE0_VOICE_ENGINE=kokoro-zh     # 引擎 id（M2 选型后固化）
RE0_VOICE_THREADS=4            # CPU 线程礼貌上限
RE0_VOICE_MAX_QUEUE=3
RE0_VOICE_ALLOW_GPU=0          # 硬开关；1 也需显式引擎支持
RE0_VOICE_UTTERANCE_TTL_S=90
RE0_VOICE_AUTO_READ=1          # UI 自动朗读默认开
```

## 6. 依赖与部署

- Provider 独立 venv：`experiments/voice_tts/.venv` 在 M2 结束后固化为 `src/voice/.venv-deps` 清单（不进主 venv；`requirements-voice.txt` 单列）。
- 模型路径：`models/voice/<engine>/`（RE.0 仓库内，与医学模型同级；实验期模型在 `experiments/voice_tts/models/` 固化时迁入并记录 sha256）。
- 启动：`run.py` 增加 voice provider 子进程拉起（可选，`RE0_VOICE_DISABLE=0` 时）；崩溃自动重启 ≤3 次，超过即停并 UI 提示。

## 7. 验收映射（M9）

| 目标 | 测法 |
|---|---|
| 首段延迟 ≤1.5s | 分句流式：首句 ≤15 字，t4 kokoro RTF~0.4 ⇒ 实测记录 |
| 打断 ≤200ms | UI pause + cancel + ampStop 全链路计时 |
| GPU 增量≈0 | 引擎 provider=cpu，nvidia-smi 前后对照 |
| 30min 连续播放 | 循环语料队列，RSS 曲线无单调上涨 |
| TTS 崩溃不影响主服务 | kill -9 provider → Flask/对话正常，UI 提示服务不可用 |
```
