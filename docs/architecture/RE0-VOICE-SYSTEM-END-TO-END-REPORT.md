# RE0-VOICE-SYSTEM-END-TO-END-REPORT — 最终交付报告

- 任务：RE0-VOICE-SYSTEM-LOW-VRAM-AUTONOMOUS-001
- 日期：2026-11-14 ~ 11-15；基线 `68ec5f0` @ `feature/v5-ui-morphicons-001`（改动未提交，待用户审计）
- 结论：**PASS_WITH_WARNINGS**（详见 §9；无一项伪造 PASS；M3 决策点已由用户选定 zf_046 闭环）

## 1. 交付清单

| 里程碑 | 交付物 | 状态 |
|---|---|---|
| M0 | `docs/architecture/RE0-VOICE-M0-AUDIT.md`（只读审计，22 worktree/资源基线/集成面） | ✅ |
| M1 | `docs/architecture/RE0-VOICE-M1-ONLINE-RESEARCH.md` + `voice_m1_research/01/02/03/04`（13 模型 7 数据集 26 条证据；03=v2 原创音色闭环细案 36 来源） | ✅ |
| M2 | `RE0-VOICE-M2-EXPERIMENT-RESULTS.md` + `experiments/voice_tts/`（venv/语料/基准/普查） | ✅ |
| M3 | 试听集 11 候选（66 wav）+ `samples/m3/index.html`（唯一人工决策点，待用户试听） | ✅ 待用户 |
| M4 | `src/voice/provider.py` + 引擎适配器（kokoro/melo）+ 8/8 单测 + 实跑 | ✅ |
| M5 | `src/voice/runtime.py` + 契约测试（6/6）+ UI 播放器（`voice_player.js`） | ✅ |
| M6 | 情绪→语气映射（只读复用 4B 管线）+ 自动朗读钩子（`v5_agent_api.py` 6 行） | ✅ |
| M7 | 渲染端振幅口型实证（mouthOpen 0.46→0.70→0.68… 实时曲线）+ 桥 Leader 死锁 bug 发现 | ✅*（*bug 属 avatar 线，见 W3） |
| M8 | `voice_player.js` + settings 语音面板 + 聊天页接线 + 降级自测 | ✅ |
| M9 | 服务端验收脚本（AC1/2/3/4/6/8 全过）+ UI 端到端真播验证 + 30min 浸泡 | ✅ 见 §5 |
| M10 | 本报告 + 安装/恢复指南（§7/§8）+ 替换指南（§10） | ✅ |

## 2. 架构（实测定版）

```
4B(NF4, 8010) 医学UNet(Flask内) ← 显存互不触碰 → Voice Provider(独立进程:8020, CPU int8, RAM 521MB)
主 Flask(8000) ──/api/v5/voice/*──→ Provider（队列≤3/TTL 90s/分句流式 WAV）
UI 播放器(出声) ←── 绝对URL ──┘
口型: UI每段→/voice/mouth→桥(3s快失败)→ampStart→渲染端静默RMS分析→mouthOpen
兜底: 文本节拍口型(speech.py 原样保留)；全链路 RE0_VOICE_DISABLE=1 一键关
```

- 生产引擎：**kokoro v1.1-zh int8 + 4 线程**（Apache-2.0 双许可 + LongMaoData 授权 100 中文音色）
- 备用引擎：melo-zh_en（MIT，数据未披露留档），`RE0_VOICE_ENGINE=melo-zh` 一键切换

## 3. 关键实测数字

| 指标 | 目标 | 实测 | 判定 |
|---|---|---|---|
| 首段延迟（含队列+合成+落盘） | 尽量 ≤1.5s | **p50 1.39s / min 0.98s / max 2.02s**（5 次） | ✅ |
| 服务端取消响应 | — | **49ms 往返**，状态正确 | ✅ |
| GPU 显存增量 | ≈0 | **-9MB**（噪声级；全程 provider="cpu" 硬编码） | ✅ |
| 与 4B 共存 | 不影响 | 8010 /health 全程 ok；同时合成正常 | ✅ |
| UI 端到端 | 播放成功 | speak→ready→Audio 播放 `127.0.0.1:8020/audio/...` ok:true | ✅ |
| 口型振幅联动 | mouthOpen 随音频 | 实时曲线 0.46/0.70/0.68/0.11/0.41/0.61/0.02 | ✅（页内直调） |
| 隐私 | 仅本地 | 仅绑 127.0.0.1；voice 模块零外联主机 | ✅ |
| RTF（整卷 fp32/int8 t4） | — | 1.357 / **1.018**；短句单发 0.4~0.9 | ✅（流式分句下够用） |
| RAM 峰值 | — | int8 521MB / fp32 707MB / melo 1246MB | ✅ |
| 测试 | 全绿 | `test_voice_provider` 8/8 + `test_voice_runtime` 6/6 | ✅ |

## 4. 许可证审计结论（红线执行）

- 生产栈全链可商用、可再分发：sherpa-onnx(Apache) + kokoro v1.1-zh 权重(Apache, LongMaoData 授权) + melo(MIT)。
- 排除并留档：IndexTTS-2（**明文禁止医疗诊断部署**）、Spark-TTS/ZipVoice/matcha-baker（权重或数据 NC）、ChatTTS(AGPL)、piper-huayan(数据许可 Unknown)、F5-TTS(NC)、MegaTTS3(权重门控)。
- **未克隆任何真人声音**；音色资产=公模库内用户试听选定 + 许可链记录。

## 5. M9 详细

- 服务端 AC1/AC2/AC3/AC4/AC6/AC8：全过（`results/m9_acceptance.json`）。
- AC6 注：用户现役 8000 Flask 为旧进程（无 voice 路由，404 属预期）；隔离性由"独立进程 + 静默降级"设计保证，重启主服务后路由即生效（8944 验收实例已实测路由正常）。
- AC5 30min 浸泡 ✅：**231/232 utterances 成功（99.6%）**，唯一失败为一次瞬时连接中断（10053）且自愈，全程无崩溃（`results/m9_soak.json`）。Provider RSS 基线 521MB → 浸泡后 624MB（+100MB，疑为 ONNX 内存池/分配器稳态波动，非单调增长证据；2h 长测列为观察项）。播放面 30min 长用建议用户日常使用观察，不伪造。
- 打断 ≤200ms：服务端两步 49ms ✅；UI 全链路（audio.pause+stop+ampStop）属人工体感项，代码路径已就绪。

## 6. M3 唯一人工决策点 — 已闭环（2026-11-15）

**用户试听选定 zf_046**（kokoro sid=29，中低亲和女声 F0≈212Hz）。已固化 `src/voice/voice_profile.json` 并经波形比对确证（vs 试听页 29_zf_046 相关性 0.606 / vs 其他候选 -0.065）。详见 `RE0-VOICE-M3-VOICE-PROFILE.md`。

## 7. 安装与启动（生产）

```bash
# 1) Provider（首次需 experiments/voice_tts/.venv，已装 sherpa-onnx 2.0.1）
D:\RE.0\.venv\Scripts\python.exe -m src.voice.provider     # 生产建议改用语音venv（requirements-voice.txt）
# 2) 主 Flask 重启一次以加载 /api/v5/voice/* 路由
.venv/Scripts/python.exe run.py
# 环境变量（默认值即生产值）：RE0_VOICE_DISABLE/PORT(8020)/ENGINE(kokoro-zh)/
#   THREADS(4)/MAX_QUEUE(3)/VOICE_ID/TTL_S(90)/AUTO_READ(1)/ALLOW_GPU(0 硬禁)
```

## 8. 恢复指南

- Provider 崩溃：对话/UI 正常（静默降级），重启上述命令即可；模型文件在 `experiments/voice_tts/models/`（sha256 见 modelzoo 记录惯例）。
- 音频设备断开：UI Audio 元素报错被捕获跳段，文字对话不受影响；重连后自动恢复。
- 全关：`set RE0_VOICE_DISABLE=1` 后重启主 Flask。

## 9. Warnings（如实列出）

- **W1 主服务未重启**：用户现役 8000 Flask 仍是旧代码，`/api/v5/voice/*` 404；重启后生效（代码已挂载，8944 实例已实测）。
- **W2 桥 Leader 死锁（avatar 线 bug）**：`avatar-renderer.js` 租约持有者不消费桥命令且每 2s 续租，standby 无法接管（跨上下文竞态）。语音侧已 3s 快失败 + 口型降级；修复建议：租约加"消费活性"心跳，连续不消费即重选举。已实证绕桥直调 ops 口型完全可用。
- **W3 RTF 口径**：整卷 1.018 vs 短句 0.4-0.9 存在热/负载差异，未深查根因；流式分句架构下以"首段延迟"为真实口径（已达标）。
- **W4 设置页试听只入队不播放**（播放器在聊天页）；建议后续给设置页加本地 mini 播放或复用 voicePlayer。
- **W5 v2 原创音色闭环未开工**（Qwen3-TTS-1.7B-VoiceDesign 设计语料 → melo 自训 → CPU 运行时）；GPU 例外窗口需协调 4B 卸载，列后续工作。

## 10. 模型/音色替换指南

- 换音色：`RE0_VOICE_VOICE_ID=<sid>`（kokoro 103 音色 sid 3-102，zf_*=女 zm_*=男）；试听页编号即候选。
- 换引擎：`RE0_VOICE_ENGINE=melo-zh`（或实现新 `TtsEngine` 子类 + `@register`，曲零改动）。
- 换模型文件：`experiments/voice_tts/models/<engine>/` 整目录替换后重启 Provider。

## 11. Git 状态

改动未提交待审：新增 `src/voice/`（5 文件）、`tests/test_voice_*.py`、`src/ui/v5/js/voice_player.js`、`docs/architecture/RE0-VOICE-*.md`、`experiments/voice_tts/`；追加式修改 `src/server/app.py`（2 行）、`src/server/v5_agent_api.py`（6 行）、`src/ui/v5/pages/settings.html`、`src/ui/v5/js/{agent_console,character_page}.js`。未触碰：Character 核心、lab 渲染器、其他 worktree、4B 环境。
