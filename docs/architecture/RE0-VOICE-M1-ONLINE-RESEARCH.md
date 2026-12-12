# RE0-VOICE-M1 — 全网在线调研总报告

- 日期：2026-11-14（全部证据当日实测访问；来源类型：官方/第三方/社区 Issue，逐条标注于分报告）
- 方法：WebSearch + WebFetch/GitHub REST API + HF 官方页快照/hf-mirror 镜像；README 宣传数据不当作实测
- 分报告（证据全文）：
  - `voice_m1_research/01-onnx-cpu-route.md` — 轻量 ONNX/CPU 路线（sherpa-onnx 生态/melo/kokoro/matcha/zipvoice/piper/kitten/PocketTTS 观察项）
  - `voice_m1_research/02-lightweight-generative-tts.md` — 轻量生成式（CosyVoice/VoxCPM/Spark/IndexTTS/MegaTTS3/F5-TTS/Qwen3-TTS）
  - `voice_m1_research/04-license-audit-and-community-evidence.md` — 许可证交叉核验 + 社区 CPU 证据（13 模型/7 数据集/26 条 Issue）
  - `voice_m1_research/03-original-voice-design.md` — 原创音色设计路线（进行中；当前结论已并入 §4）

## 1. 候选矩阵（结论列 = M2 实测与许可综合）

| 路线 | 候选 | 中文 | 许可（代码/权重/数据） | CPU RTF（本机实测） | Windows | 判决 |
|---|---|---|---|---|---|---|
| ONNX 固定音色 | kokoro v1.1-zh | ✅103音色 | Apache / Apache / LongMaoData 授权 | 1.36@t4（短句 0.4-0.8） | wheel 直装 | **生产主选** |
| ONNX 固定音色 | vits-melo-tts-zh_en | ✅单音色 | MIT / MIT / 未披露 | 1.31@t4 | wheel 直装 | 生产备用 |
| ONNX 固定音色 | matcha-icefall-zh-baker | ✅ | Apache / Apache / **DataBaker NC** | （RPi4 官方 0.391，本机最快档） | wheel | 许可排除 |
| ONNX 零样本 | zipvoice(-distill) | ✅ | Apache / **CC-BY-NC** | 论文单线程≈1 | wheel | 许可排除 |
| ONNX 固定音色 | piper zh_CN-huayan | ✅ | MIT / MIT / **Unknown** | 快 | wheel | 许可排除 |
| 生成式 0.5B | CosyVoice2 | ✅ | Apache / Apache / Emilia 混合 | CPU 判死（7min/次社区报告） | pynini 坑 | 仅 GPU 例外实验 |
| 生成式 0.5B | VoxCPM | ✅ | Apache / Apache（卡面"研发用途"软警告） | RTF≈1.3-3.6 判死 | 需依赖链 | 仅 GPU 例外实验 |
| 生成式 0.5B | Spark-TTS | ✅ | Apache / **CC-BY-NC-SA** | 慢 | 需依赖链 | 许可排除 |
| 生成式 | IndexTTS-2 | ✅ | **B站协议禁医疗部署** | — | — | 许可排除 |
| 生成式 | ChatTTS | ✅ | AGPL-3.0 | 慢 | — | 许可排除 |
| 生成式 | MegaTTS3 | ✅ | 权重门控 + WaveVAE 未发布 | — | — | 排除 |
| 生成式 | F5-TTS | ✅ | **权重 CC-BY-NC** | CPU 判死 | — | 许可排除 |
| 生成式 | **Qwen3-TTS 0.6B/1.7B** | ✅ | Apache / Apache | 未知 | — | **v2 音色设计线**（2026 初开源） |
| 声线转换 | GPT-SoVITS v4 | ✅ | MIT / MIT / 底模不明 | CPU 慢 | 一键包成熟 | v2 备选 |
| 零样本克隆 | PocketTTS (Kyutai) | ❌无中文 | MIT+CC-BY-4.0 | CPU 6× 实时 | — | 观察名单（出中文即评估） |

## 2. 许可证矩阵核心结论（详见 04 分报告）

- 安全集：**kokoro v1.1-zh**（双 Apache + LongMaoData 明示授权）、**melo-zh_en**（MIT，数据未披露留档）、**GPT-SoVITS**（双 MIT，底模不明留档）。
- 红线：IndexTTS-2 明文禁止医疗诊断部署；Spark/ZipVoice/matcha-baker 权重或数据 NC；ChatTTS AGPL 传染。
- 教训确认："仓库 Apache ≠ 权重可用"——7 个候选死于权重/数据层许可。

## 3. CPU 性能社区证据（26 条，详见 04 分报告）

1. sherpa 官方 RPi4 RTF 基准（同机同口径可比）：melo 2.518 / kokoro-v1.0 3.191 / matcha 0.391。
2. VoxCPM 维护者确认 M4 CPU 9.5 帧/s < 实时 12.5（RTF≈1.3）；VoxCPM.cpp i5-12600K RTF 3.609。
3. CosyVoice GPU 双 4080/5090 RTF≈0.7；CPU 7min40s/次。
⇒ **0.5B 生成式模型 CPU 运行时路线全线判死**；CPU 生产只可能走 ONNX 小模型（<200M）。

## 4. 推荐路线（AI 自主选型）

1. **生产运行时（v1，CPU-only）**：sherpa-onnx + **kokoro v1.1-zh**，103 个合规中文音色供用户试听选型（M3 唯一人工决策点）；melo 为可切换备用引擎。
2. **原创音色 v2 路线**：**Qwen3-TTS-1.7B-VoiceDesign**（Apache-2.0，2026 初开源）一次性设计原创语料 → **melo(VITS) 自训**（MIT 代码 + 自有语料 = 自有权重）→ CPU 运行时闭环。此路线打破"GPU 设计→CPU 部署"链条断裂问题。前置：GPU 例外窗口协调 + VITS 训练管线实验（工程量观察项）。
3. **GPU 例外实验排序**（8GB 与 4B 共存，一次性任务可临时卸载 4B）：Qwen3-TTS-1.7B-VoiceDesign（FP8 口径≈2GB 待实测）> VoxCPM 0.5B（≈5GB）> CosyVoice2（pynini 坑）> GPT-SoVITS（V2 训练 4GB）。
4. 风险与观察项：kokoro 中文韵律为"实验性升级"（官方自述，含英文词发音 Issue）；melo 数据许可留档；PocketTTS 中文化跟踪；int8 量化收益验证中。

## 5. 待办

- 03 分报告（原创音色设计路线细案）由调研线补齐。
- int8 基准回填 M2 §4；M9 受控复测裁决"短句 0.4-0.8 vs 整卷 1.36"矛盾。
