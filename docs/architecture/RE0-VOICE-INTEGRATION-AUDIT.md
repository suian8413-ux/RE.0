# RE0-GLOBAL-ASSISTANT-VOICE-INTEGRATION-001 · M2 既有 Voice System 审计

> 审计对象：已完成的声音系统（RE0-VOICE M0-M10 交付，未提交待审工作区）。
> 审计方式：真实代码逐文件阅读 + 桥/渲染器实测探测。本文档回答任务书 M2 十问。
> 十问结论均基于实现，非历史计划书推测。日期：2026-11-15。

## 0. 系统分层（实证）

```
UI voice_player.js (ES module 单例, 8000 页面内)
    │  POST /api/v5/voice/*（主 Flask）
    ▼
src/voice/runtime.py (VoiceRuntime 模块级单例, 主 Flask 进程内)
    │  HTTP 127.0.0.1:8020
    ▼
src/voice/provider.py (独立进程, 单 worker 分句流式合成队列, WAV 落盘)
    │  GET /audio/<uid>/<nnn>.wav（带 CORS 头，供渲染器静默拉流）
    ▼
engine_kokoro.py (sherpa-onnx int8 t4, CPU 硬约束, 音色 zf_046/sid=29)
```

## 1. 如何提交文本

三入口汇聚 Provider `POST /speak`：
- **对话自动朗读**（已接线）：`v5_agent_api.py:486-492` — 回答就绪后 `voice.runtime.auto_read(sid)` 为真则 `speak(reply_text, sid)`。
- 手动 HTTP：`POST /api/v5/voice/speak` `{text, session_id?, opts?}`（voice_api.py:34-45）。
- 前端：`voicePlayer.speak(text, sid)` → 同上（voice_player.js:275-286）。

opts 白名单：speed(0.5~2.0)/voice_id/emotion_hint/style_hint（engine_base.py:33-52）；缺省时 runtime 从 avatar 4B 情绪管线派生语气（runtime.py:72-85）。

## 2. 如何获得音频

**异步 id + 轮询**（非同步 wav/base64/chunked）：
1. `POST /speak` → `{ok, id}`；
2. 轮询 `GET /api/v5/voice/current?session_id=` → `{state, segments[]}`，段 = `{url(绝对地址), duration_s, sentence, is_last}`；
3. 音频本体：Provider 静态 WAV（24kHz 16bit mono），URL 已被改写为绝对地址（provider.py:192-196，M9 教训——相对路径会被页面 origin 误解）。

## 3. 如何开始/停止播放

`voicePlayer`（voice_player.js:50,341-351，IIFE 单例）无 play/pause：
- `speak(text, sid)`：入队即播（`_killAudio` 停上一段 → 立即 `_startPlayback`）。
- `stop(sid)`：唯一停止入口（见 §6）。
- 自动主链路：`tick()` 轮询 current，发现可播 utterance 即播；`init()/dispose()` 可逆挂载。

## 4. 播放进度

**无对外进度回调**。`state()` 返回 `{state: idle|polling|playing, playingId, degraded, disabled}`；段时长 `duration_s` 由 Provider 下发，前端仅作兜底 guard。整合如需进度：拿 segments[].duration_s 自行累加，或观察 state()。

## 5. 播放结束

**无对外事件**。整条播完内部 `POST /api/v5/voice/played {id}` 置 Provider done（voice_player.js:220-224）。消费方只能轮询 `voicePlayer.state()` 观察 `playing → polling` 转变。本任务助手状态机采用 500ms 轮询观察（零侵入）。

## 6. 用户打断

三联动（已通）：
1. 前端 `voicePlayer.stop(sid)`：`_killAudio()` + 状态复位 + `POST /api/v5/voice/stop`；
2. 主 Flask：`runtime.cancel_all(sid)`（Provider /cancel）+ `runtime.mouth_stop()`（桥 ampStop，口型立即闭嘴）；
3. Provider：置 cancelled，合成中 utterance 下一句句界停止。

已知缺口：cancel_all 只取消会话**最新** utterance（runtime.py:150-151）。

## 7. 音频时间轴/振幅

**声音系统不提供音素时间轴或振幅帧**（SynthChunk.meta 从不填充；设计文档中的 amplitude_timeline 未实装）。口型同步的真实路径是**渲染端实时 RMS 分析**（见 §8），这是整合应走的路。

## 8. 口型同步对接点（★ 关键发现：已全线打通）

```
voice_player.js:231-235  每段播放前 POST /api/v5/voice/mouth {id, segment}
    ▼
runtime.mouth_segment(uid, seg)  拼 Provider 音频绝对 URL（3s 快失败，非 120s）
    ▼
桥 POST http://127.0.0.1:8797/__bridge/command  op=ampStart
    ▼
8797 渲染器 Leader 画布：new Audio(url)+crossOrigin=anonymous → AnalyserNode
    （MediaElementSource 只接 analyser 不接 destination ⇒ 静默拉流，无双重播放）
    ▼ rAF 率 RMS → mouthOpen = clamp(rms*6, [0.02, 0.95])
    ▼ BroadcastChannel 250ms 快照（含全量 params）→ 所有 Standby 画布跟随口型
```

降级链：桥不可达/Leader 不消费 → mouth_segment ok:false → UI 静默出声（不阻塞）。
实测证据：`experiments/voice_tts/scripts/m7_amp_smoke.py`（真桥真渲染器 mouthOpen 随音频变化）。
文本节拍兜底：avatar 线 `speech.py text_to_visemes()`（非本任务主路径）。

## 9. 全局单实例约束

- 前端：ES module 单例，跨 SPA 导航存活（router 按模块表去重）；每段 `new Audio()`，不用 AudioContext。同 tab 重复 init 无第二实例。**多 tab 无跨页互斥**（各自轮询各自播）。
- 后端：runtime 模块级单例；Provider 单 worker FIFO（MAX_QUEUE=3，满则 429）。

## 10. 流式播放

**支持，分句粒度流水线**：分句正则（全角句末/超长 48 字硬切）→ worker 逐句合成落盘 → 前端边生成边播（播完已有段若无 is_last 等 700ms 重拉）。首段延迟 p50 1.39s。单句内部不流式。

## 11-13. 队列/音色/服务（补充）

- 队列在 Provider（uid FIFO）；`_latest[sid]` 只记最新 → UI 实际只播会话最新一条（先前条目 TTL 90s 清理）。
- 音色 zf_046 固化于 `src/voice/voice_profile.json`（sid=29）；请求级 opts.voice_id 优先。文档所称 `RE0_VOICE_VOICE_ID` 环境变量**不存在**（代码实证）。
- 服务：`register_voice_api(app)` 2 行挂主 Flask（app.py:274-275，未提交工作区已接线）；Provider 独立进程 `python -m src.voice.provider`（8020，启动时阻塞加载模型）；模型不在主 Flask。

## 14. 已知坑（整合必须规避）

1. **W1 现役 8000 是旧进程**，voice 路由 404 —— 本任务验证一律用空闲端口起新实例。
2. **W2 桥 Leader 死锁历史 bug**：语音侧已用 3s 快失败绕过；Leader/Standby 协议已在 KUJIRA-001 M9 重建（租约 10s/心跳 2s/失联 6s 接管）。
3. 分段 URL 必须绝对地址（已由 Provider 出口统一改写）。
4. 浏览器自动播放策略：`audio.play()` 被拒 → 跳段 catch(finish)。
5. 打断不彻底：cancel_all 只取消最新 utterance。
6. GPU 硬禁（CPU only，实测 GPU 增量 -9MB）—— 与 4B/医学模型共存安全。
7. 浸泡：30min 231/232 成功（99.6%），Provider RSS +100MB（观察项）。

## 整合结论（M7/M8 技术路线定案）

1. **Voice Adapter = 零重做**：助手直接复用 `voicePlayer` 单例 + chat 内建 auto_read；助手状态机轮询 `voicePlayer.state()` 驱动 speaking/idle；打断直接 `voicePlayer.stop()`。
2. **口型同步 = 零重做**：`voice/mouth → ampStart` 链路已通；全局助手嵌入的 Kujira 画布（embed=1 iframe）天然参与 Leader/Standby 选举——无 avatar.html 时助手画布即为 Leader 消费口型命令，多开时 Standby 跟随快照。唯一前置条件：Provider(:8020) 与渲染器(:8797) 进程在线。
3. 唯一需要补的钩子：助手面板的语音状态显示（读 state()）与停止按钮（调 stop()）。
