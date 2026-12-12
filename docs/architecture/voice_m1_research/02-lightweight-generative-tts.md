# 02 · 轻量生成式 TTS：GPU 例外场景调研（显存 / 量化 / 一次性原创音色设计）

- 调研日期：2026-11-14（所有来源均为当日访问）
- 调研人：M1 语音层调研线 B
- **任务口径变化（重要）**：本报告原为"轻量生成式 TTS 的 CPU 路线"调研；因另一调研线已确认 **CPU 路线判死**（VoxCPM CPU RTF≈1.3-3.6、CosyVoice CPU 约 7min/次，见 04 报告 §4.4），且 IndexTTS-2 许可禁止医疗部署、Spark-TTS 权重 CC-BY-NC-SA、ZipVoice 权重 CC-BY-NC（均已在 04 报告核验），本报告重心改为：**这些模型的 GPU 例外场景数据——显存占用、NF4/int8/GGUF 量化可行性、以及在 8GB 显存（与 4B NF4 主模型共存约剩 2-3GB）下"一次性原创音色设计"的可行性排序**。
- 代码许可证已在 04 号报告核验完毕，本报告只补充**权重许可证**。
- 来源类型：**[官方]**=官方仓库/文档/HF 模型卡/论文；**[第三方]**=Issue/Reddit/知乎/CSDN 用户口径；**[未验证宣传]**=无法回溯原文的博客数字；**[内部实测]**=本次 curl/HF API 实测；**[内部审计]**=04 号报告；**[推算]**=由参数量/精度推算，需实测。

---

## 1. 结论速览：一次性原创音色设计可行性排序

> 场景设定：8GB 显存卡；4B NF4 主模型常驻（占 ~5-6GB，剩 2-3GB）；**"一次性"任务允许临时卸载主模型**（设计音色是一次性工程动作，不是运行时依赖），因此约束分两档：A=不卸载（2-3GB 预算）、B=临时卸载（~7GB 可用）。

| 排序 | 模型 | 权重许可 | 音色设计能力 | A 档(2-3GB) | B 档(临时卸载) | 综合判定 |
|---|---|---|---|---|---|---|
| 1 | **Qwen3-TTS-12Hz-1.7B-VoiceDesign** | Apache-2.0 [官方实测] | **纯文本描述生成全新音色**，并可"Voice Design→Clone"固化为可复用提示 [官方] | ❓ 1.7B bf16 ≈3.4-4GB [推算] 超 A 档；社区称 FP8 ≈2GB [第三方未验证] | ✅ bf16 可跑 | **首选**：许可干净+能力对口；FP8 数字需实测 |
| 2 | **VoxCPM 0.5B / VoxCPM2** | Apache-2.0 [官方实测04] | VoxCPM2："brand-new voice from a natural-language description alone"；0.5B 仅零样本克隆 [官方] | ✅ 官方 GGUF(Q8_0) 走 llama.cpp-omni，0.5B 量级可入 A 档 [推算] | ✅ VoxCPM2 官方标注 ~8GB 独占可行 | 次选：官方 VRAM/GGUF 数据最全 |
| 3 | **CosyVoice2-0.5B / Fun-CosyVoice3-0.5B** | Apache-2.0 [官方实测] | instruct2 自然语言指令控制音色/情绪/方言（基于参考音频，非纯文本造声）[官方] | △ 社区优化部署 <3GB [第三方未验证] | ✅ | 可用，但 Windows pynini 工程成本高 |
| 4 | **GPT-SoVITS v2/v2Pro** | **预训练底模许可未明确授予** [第三方解读] | 1 分钟参考音频微调 = 最成熟的"真定制"路径 [官方] | △ 推理 4GB+ [官方] 超 A 档 | ✅ 训练 ~4GB | 能力强但许可不透明，商用留档难 |
| 5 | MegaTTS3 | HF 现标 apache-2.0，**权重许可历史有 CC-BY-NC-4.0 争议** [第三方] | ❌ WaveVAE 编码器未发布，无法本地处理新参考音频（官方 latent 队列+人工审查）[官方] | — | — | **排除**（设计流程不自助+许可争议） |
| 6 | F5-TTS v1 Base | **CC-BY-NC-4.0**（Emilia）[官方HF] | 零样本克隆 | — | — | **排除**（NC=商用产品内不可用，含推理） |
| — | ZipVoice | CC-BY-NC [官方] | 零样本克隆 | — | — | **排除**（04 已核验） |
| — | Spark-TTS | CC-BY-NC-SA-4.0 [内部审计04] | 零样本克隆 | — | — | **排除** |
| — | IndexTTS-2 | bilibili 协议，4.2 条明确禁止医疗诊断场景 [内部审计04] | 音色/情感控制 | — | — | **排除**（医疗硬伤） |

**重大发现（相对原任务假设）**：**Qwen3-TTS 已于 2026 年初开源**（此前"API-only 不开源"的信息已过时）。GitHub QwenLM/Qwen3-TTS 发布 0.6B/1.7B 全系（VoiceDesign/CustomVoice/Base），权重 HF 全部 6 个仓库实测 `license:apache-2.0`，README 宣称 97ms 端到端首包、单模型双轨（流式+非流式）[官方]。它同时满足"许可干净 + 文本描述音色设计 + 中文强"三个条件，是 GPU 例外场景的首选。

---

## 2. 候选矩阵（GPU 例外场景视角）

| 模型 | 参数量 | 显存（官方/社区） | GPU RTF | 量化路径 | 许可干净度 | 医疗产品可用 |
|---|---|---|---|---|---|---|
| Qwen3-TTS-1.7B-VoiceDesign | 1.92B（HF safetensors 实测 1,916,676,352）| 未官方标注；社区：FP16 6-8GB、FP8 ~2GB [第三方未验证] | 官方宣称首包 97ms（API 口径）[官方] | 社区 FP8 口径存在 [第三方]；无官方 GGUF | ✅ Apache-2.0 | ✅ |
| Qwen3-TTS-0.6B-Base/CustomVoice | 0.6B | 社区：FP16 4-6GB [第三方未验证]；FP16 权重 ~1.2GB [推算] | 同上 | — | ✅ Apache-2.0 | ✅ |
| VoxCPM-0.5B | 0.5B | **官方 ~5GB** [官方 README 对比表] | RTF 0.17 @RTX4090 [官方 HF 卡] | **官方 GGUF**（llama.cpp-omni，F16/Q8_0）[官方] | ✅ Apache-2.0 | ✅ |
| VoxCPM-1.5 | ~1.5B 级 | **官方 ~6GB** [官方] | — | 同上 | ✅ | ✅ |
| VoxCPM2 | 2B（MiniCPM-4 底座） | **官方 ~8GB** [官方] | RTF ~0.30 PyTorch / ~0.13 Nano-vLLM @4090 [官方] | GGUF Q8_0；CPU/Metal RTF ~1.76 @M4 Pro [官方] | ✅ Apache-2.0 | ✅ |
| CosyVoice2-0.5B | 0.5B | 官方未标；社区优化 <3GB [第三方] / WebUI 峰值 ~7.2GB [第三方] | 社区：RTX4080/5090 RTF≈0.7、GPU util<50% [第三方 Issue #1262] | Fun-CosyVoice3-0.5B-2512-GGUF 存在；T4 FP16 RTF 1.17→0.45（llama.cpp，约 2.6x）[第三方知乎] | ✅ Apache-2.0 | ✅ |
| Fun-CosyVoice3-0.5B-2512 | 0.5B | 未标注 [官方] | 双轨流式首包 150ms [官方] | GGUF 社区管线 [第三方] | ✅ Apache-2.0 | ✅ |
| GPT-SoVITS v2/v2Pro | 底模+微调头（非单参数口径） | 官方：V2 训练 ~4GB；V3/V4 训练 ~12GB+、推理 4GB+ [官方cn README]；V2ProPlus 一键包"4G 显存占用" [第三方B站] | — | 无官方量化 | 🟠 底模许可未明确 | ⚠️ 许可留档难 |
| MegaTTS3 | 0.45B（DiT） | 未标注；CPU 10 步约 30s [官方] | — | — | ⚠️ 历史争议 | ❌（流程+许可） |
| F5-TTS v1 Base | 335.8M（fp32 ~1.35GB）[第三方] | 社区：~8GB VRAM 推理 [第三方未验证] | 社区称 RTF<1 [第三方未验证] | — | ❌ CC-BY-NC-4.0 | ❌ |

---

## 3. 权重许可证补充矩阵（只列权重层；代码层见 04 报告）

| 模型 | 权重许可 | 证据（URL + 原文要点） | 判定 |
|---|---|---|---|
| CosyVoice2-0.5B | Apache-2.0 | HF cardData `license: apache-2.0` [官方，04 实测]；模型卡 YAML `license: apache-2.0` [内部实测 2026-11-14] | ✅ |
| Fun-CosyVoice3-0.5B-2512 | Apache-2.0（随 CosyVoice 仓库口径，需逐仓复核） | https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512 [官方] | ✅（建议下载时留档该仓 license 字段） |
| VoxCPM-0.5B / VoxCPM2 | Apache-2.0（权重+代码） | HF 模型卡原文 "The VoxCPM model weights and code are open-sourced under the Apache-2.0 license" [官方，04 实测]；GitHub README "Weights and code released under the Apache-2.0 license, free for commercial use" [官方，本次抓取] | ✅ |
| GPT-SoVITS（RVC-Boss）预训练底模 | **未明确授予**：MIT 仅覆盖代码；底模来自其他项目（UVR5 分离器、chinese-hubert、chinese-roberta 等），官方 README 只要求"使用本人拥有授权的数据训练" | https://github.com/RVC-Boss/GPT-SoVITS/blob/main/docs/cn/README.md [官方]；第三方版权解读：MIT 不含训练数据与预训练模型版权 [第三方] | 🟠 商用需自行梳理底模链条 |
| MegaTTS3 | HF 标签 apache-2.0（HF API 实测 tags `license:apache-2.0`）；但社区记录权重许可曾有 CC-BY-NC-4.0 口径且发生过更正，官方仓库无独立权重授权条款 | HF API 实测 [内部]；GitHub README 仅 "licensed under Apache-2.0" [官方]；争议记录见 pocket-tts 导出器 README 与 drbaph/MegaTTS3-WaveVAE 镜像 [第三方] | ⚠️ 争议未澄清前不采用 |
| F5-TTS v1 Base | **CC-BY-NC-4.0**（训练数据 Emilia 为 NC） | https://huggingface.co/SWivid/F5-TTS （F5TTS_v1_Base 权重页标注；代码 MIT）[官方] | ❌ NC：商用产品内嵌/推理均不可 |
| Qwen3-TTS 全系（6 仓） | Apache-2.0 | HF API 实测：`Qwen/Qwen3-TTS-12Hz-{0.6B,1.7B}-{Base,CustomVoice,VoiceDesign}` 与 `Qwen3-TTS-Tokenizer-12Hz` 全部 `license:apache-2.0` [内部实测 2026-11-14]；GitHub Resources 显示 Apache-2.0 [官方] | ✅ |
| （参照）IndexTTS-2 / Spark-TTS / ZipVoice | bilibili 协议（禁医疗）/ CC-BY-NC-SA-4.0 / CC-BY-NC | 04 号报告 §2 | ❌ |

---

## 4. 逐模型 GPU 数据详情

### 4.1 Qwen3-TTS（2026 年初开源）——GPU 例外场景首选

1. **开源状态（专项核验）**：GitHub https://github.com/QwenLM/Qwen3-TTS News："We have released Qwen3-TTS series (0.6B/1.7B) based on Qwen3-TTS-Tokenizer-12Hz" [官方]。HF 系列页 https://huggingface.co/collections/Qwen/qwen3-tts ；6 个仓库 Apache-2.0（HF API 实测）[内部实测]。
2. **变体**：**VoiceDesign（仅 1.7B）**："Performs voice design based on user-provided descriptions"——纯文本描述生成音色，官方还提供"Voice Design then Clone"工作流：先设计人设音色，再用它构造可复用的克隆提示 [官方]。CustomVoice（0.6B/1.7B）：9 个预设音色+指令风格控制。**Base（0.6B/1.7B）：3 秒参考音频快速克隆、可用于微调（FT）** [官方]。
3. **语言/延迟**：10 语言（含中英）+方言画像（北京/四川）；端到端首包低至 97ms；"Dual-Track hybrid streaming generation architecture"，单模型同时支持流式与非流式 [官方]。
4. **显存**：官方 README 未标数字，推荐 bfloat16+FlashAttention-2 [官方]。第三方：0.6B FP16 约 4-6GB、"8G 显存即可本地部署"（知乎 https://zhuanlan.zhihu.com/p/2004173381927448615 ）；1.7B FP16 约 6-8GB；**1.7B FP8 约 2GB**（CSDN 技巧帖 https://blog.csdn.net/weixin_42522857/article/details/158157542 ）[第三方，均未验证宣传级]。
5. **量化可行性**：社区 FP8 口径存在但无官方量化包/GGUF [第三方]；bitsandbytes NF4 用于自定义 Qwen3-TTS 架构需自行适配（transformers 生态理论上可行，未见现成实现）[推算]。
6. **与 4B NF4 共存**：A 档（2-3GB）内 **0.6B 系（FP16 权重 ~1.2GB + Tokenizer + 激活 ≈ 2-2.5GB）[推算]** 大概率可行，需实测；1.7B-VoiceDesign 走 B 档（临时卸载主模型，bf16 ~4-5GB [推算]）。
7. **Windows**：transformers 技术栈，无 pynini 类编译依赖；FlashAttention-2 可选（无 FA2 也能跑）[官方]。未见官方 Windows 专项文档 → 首次部署需预留调试时间 [内部判断]。

### 4.2 VoxCPM（OpenBMB）——官方数据最全

1. **版本与显存（官方对比表，本次抓取原文）**：VoxCPM-0.5B ~5GB；VoxCPM-1.5 ~6GB；**VoxCPM2（2B，MiniCPM-4 底座，30 语言，200 万+小时语料）~8GB** [官方]。0.5B GPU RTF 0.17 @RTX4090 [官方 HF 卡，04 实测]；VoxCPM2 RTF ~0.30（PyTorch）/~0.13（Nano-vLLM）@4090 [官方]。
2. **量化（专项）**：**官方 GGUF 路线**——llama.cpp-omni 加载 GGUF 权重（BaseLM F16/Q8_0 + Acoustic 文件；"Q8_0 halves the download with negligible quality loss"），支持 CPU/Metal/CUDA/Vulkan [官方]。CPU 口径：VoxCPM2 Q8_0 RTF ~1.76 @Apple M4 Pro [官方]（印证 CPU 判死结论）。**0.5B GGUF Q8_0 量级（<1GB 权重）是 A 档内最现实的常驻候选 [推算]**。
3. **音色设计**：VoxCPM2："Create a brand-new voice from a natural-language description alone"（无需参考音频）；另有 Controllable Cloning（短参考+风格指引）与 Ultimate Cloning（参考+转写续写）；输出 48kHz（16kHz 参考→超分）[官方]。**0.5B 初代仅零样本克隆** [官方/04]。
4. **Windows**：PyTorch 路线正常 pip；GGUF 路线依赖 llama.cpp-omni（Windows 预编译可得性未核验）[未核验]。
5. **许可**：权重+代码 Apache-2.0、"free for commercial use"，附防冒用与 AI 音频标注建议 [官方]。

### 4.3 CosyVoice2-0.5B / Fun-CosyVoice3-0.5B

1. **许可**：Apache-2.0（04 实测 + 本次模型卡 YAML 复核）[官方/内部实测]。**权重许可干净**。
2. **显存**：官方 README 无数字。第三方口径分歧大：优化部署方案 "<3GB"（CSDN https://agent.csdn.net/6a4e4d32662f9a54cb8bb17c.html [未验证宣传]）；WebUI+生成峰值 ~7.2GB（CSDN [第三方]）；官方 FAQ 口径最低 4GB GPU [未验证宣传]。**结论：数字不可靠，需实测；裸推理 0.5B FP16 理论 ~2-3GB [推算]**。
3. **GPU 速度**：Issue #1262（RTX 4080 与 5090 RTF≈0.7 相同、GPU util<50%，被 stale-bot 关闭）[第三方]；TRT-LLM 可 4x 加速、vLLM 0.11.x 支持 [官方]。
4. **量化/GGUF**：llama.cpp GGUF 管线已出现：T4 FP16 上 PyTorch RTF 1.17 → GGUF 0.45（约 2.6x 加速）（知乎 https://zhuanlan.zhihu.com/p/2058933691628491775 [第三方]）；Fun-CosyVoice3-0.5B-2512-GGUF 各量化档已有社区分析 [第三方/未验证宣传]。
5. **音色控制**：模型卡含 `inference_instruct2` 官方示例——自然语言指令（如"用四川话说这句话<|endofprompt|>"）控制方言/情绪/语速 [官方原文实测]。Fun-CosyVoice3：双轨流式首包 150ms、发音矫正（拼音/CMU 音素 inpainting）、18+ 方言 [官方]。**注意：instruct2 是"参考音频+指令"，不是纯文本造声**。
6. **Windows**：pynini/WeTextProcessing 安装是已知痛点（04 §4.4）；仓库默认回退 wetext [官方]。
7. **判定**：许可干净、能力全面，但 Windows 工程成本与显存数字噪声都大 → 排序第 3。

### 4.4 GPT-SoVITS v2/v4（v2Pro/v2ProPlus）

1. **显存（官方中文 README 口径）**：V1/V2 与 V2Pro 系列同硬件特性：**V2 训练约 4GB**；V3/V4 显存要求更高（训练 ~12GB+，推理 4GB+）[官方]。第三方：V2-ProPlus 一键包宣传"4G 显存占用"、支持并行推理 [第三方B站视频，未验证宣传]。
2. **权重许可（专项）**：代码 MIT；**预训练底模（hubert/roberta/UVR5/GPT-SoVITS 自训底模）无统一授权条款**，官方 README 仅约束"使用授权数据训练、不得违法使用" [官方]；第三方解读：MIT 不含预训练模型版权，商用需自行确认底模链 [第三方]。→ 🟠 可用性取决于法务对底模链条的接受度。
3. **原创音色**：**1 分钟参考音频微调（few-shot FT）是本地"真定制"最成熟路径**（V2 硬件门槛 4GB 训练在 8GB 卡独占时可跑）[官方]；也有 zero-shot 克隆模式 [官方]。
4. **量化**：无官方 int8/NF4 路线；推理包体积大、依赖链重 [内部判断]。
5. **判定**：设计能力最强（可微调），但许可不透明 + Windows 一键包生态与许可审计不兼容 → 排序第 4，仅当 Qwen3-TTS/VoxCPM 方案被否时启用。

### 4.5 MegaTTS3（ByteDance）——排除

- 许可：GitHub/HF 均现标 Apache-2.0 [官方+内部实测]，但**权重许可历史有 CC-BY-NC-4.0 记录与更正争议** [第三方]。
- **致命工程限制（官方 README 原文）**："we do not upload the parameters of WaveVAE encoder to the above links"——零样本克隆必须使用官方预提取 voice latent（.npy，Google Drive 分发）或提交 wav（<24s）进官方队列等人工安全审查 [官方] → **无法本地自助处理任意参考音频，"原创音色设计"流程不可自助闭环**。
- CPU：约 30 秒/10 步 [官方]（印证 CPU 判死）。显存未标注。
- 社区镜像 drbaph/MegaTTS3-WaveVAE 补齐了 WaveVAE（**来源与许可存疑，不可用于产品**）[第三方]。

### 4.6 F5-TTS v1 Base——排除（NC）

- **权重 CC-BY-NC-4.0**（Emilia 数据 NC 所致），代码 MIT [官方 HF]。参数 335.8M、fp32 ~1.35GB、社区口径 ~8GB VRAM 推理 [第三方未验证]。
- 与 04 报告结论一致：**NC 权重在商用产品内嵌与推理均不可用**（不只是"不再分发"）。零样本克隆能力再好也不能进医疗产品。

### 4.7 已排除项（沿用 04 号报告结论）

- IndexTTS-2：bilibili 协议 4.2 条点名禁止 "medical diagnosis" 等高风险场景部署 → 🔴 硬伤。
- Spark-TTS：权重 CC-BY-NC-SA-4.0（HF cardData 实测）→ 🔴。
- ZipVoice：权重 CC-BY-NC（HF README 原文）→ 🔴（01 号报告 §4.5 详述）。

---

## 5. 8GB 显存共存策略分析

- 基线：4B NF4 主模型（agent 大脑）常驻约 5-6GB → 剩 2-3GB（任务给定口径）。
- **A 档（不卸载主模型，2-3GB 预算）内可常驻的 TTS 推理候选**：
  1. VoxCPM-0.5B GGUF Q8_0（llama.cpp-omni，CUDA/Vulkan 后端）[推算 ~1.5-2GB，需实测]；
  2. Qwen3-TTS-0.6B（FP16，[推算 2-2.5GB]，含 Tokenizer-12Hz 开销）；
  3. CosyVoice2-0.5B 优化推理（社区称 <3GB [第三方未验证]）。
- **B 档（一次性任务临时卸载主模型，~7GB）**：Qwen3-TTS-1.7B-VoiceDesign（bf16）、VoxCPM-1.5（~6GB）、VoxCPM2（~8GB 边缘，或改用其 GGUF Q8_0 ≈2-3GB [推算]）、GPT-SoVITS V2 微调（4GB）均可执行。
- **建议流程**（一次性原创音色）：临时卸载 4B → Qwen3-TTS-VoiceDesign 用文本描述批量生成候选音色样本 → 人工挑选定稿 → 定稿音色以"参考音频 + 可复用克隆提示"形式资产化 → 恢复 4B。
- **ONNX/CPU 主线的衔接缺口（战略级）**：01 号报告的 CPU 候选（melo/kokoro/matcha）都是固定音色，**无法从参考音频渲染新音色**；CPU 上唯一中文零样本克隆 zipvoice 权重 NC、许可干净的 PocketTTS 无中文。因此"GPU 设计出的原创音色"目前有三条落地路径：① GPU 例外场景下用 VoxCPM-0.5B GGUF / Qwen3-TTS-0.6B-Base 做运行时克隆合成（每次对话 GPU 渲染）；② 用 GPU 微调固定音色模型再导出 ONNX 回 CPU 主线（工程量大）；③ 等 PocketTTS 社区中文权重（其训练代码已于 2026-08 开源）[官方]。M1 架构建议把"音色资产"与"渲染后端"解耦，预留 ①→③ 的切换空间。

---

## 6. 风险清单

1. **R1 Qwen3-TTS 数字未验证（高影响）**：FP8 ≈2GB、0.6B FP16 4-6GB 均为第三方/未验证宣传口径；官方 README 无 VRAM 数字。→ 上手第一件事：在 8GB 卡实测 bf16/FP8 显存与首包延迟。
2. **R2 GGUF/量化生态均为 2025Q4-2026 新生事物（中）**：llama.cpp-omni、CosyVoice GGUF、VoxCPM GGUF 迭代快、Windows 预编译成熟度未核验 → 锁版本、留回退到 PyTorch 路线。
3. **R3 CosyVoice/GPT-SoVITS Windows 工程成本（中）**：pynini、依赖链、一键包生态与许可审计冲突。
4. **R4 医疗场景合规（高）**：NC 权重（F5/ZipVoice/Spark）与 bilibili 协议（IndexTTS-2）在医疗产品内任何形式使用均排除；MegaTTS3 许可争议未澄清前同样排除；克隆他人声音需声纹授权流程（GPT-SoVITS/Qwen3-TTS Base 均要求授权数据）。
5. **R5 设计→部署链条缺口（高，战略）**：见 §5——原创音色在 CPU 主线无合法克隆载体，需架构解耦或 GPU 运行时渲染。

## 7. 来源清单（全部访问于 2026-11-14）

- [官方] Qwen3-TTS： https://github.com/QwenLM/Qwen3-TTS ；HF 系列 https://huggingface.co/collections/Qwen/qwen3-tts ；HF API 实测 6 仓 `license:apache-2.0` 与 1.7B-VoiceDesign 参数量（内部实测）
- [官方] VoxCPM： https://github.com/OpenBMB/VoxCPM （VRAM 表/RTF/GGUF/VoiceDesign 原文）；https://huggingface.co/openbmb/VoxCPM-0.5B （RTF 0.17 @4090）
- [官方] CosyVoice： https://github.com/FunAudioLLM/CosyVoice （instruct 支持与 TRT/vLLM 口径）；https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B （apache-2.0 YAML、inference_instruct2 示例原文，内部实测）；https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512
- [官方] GPT-SoVITS： https://github.com/RVC-Boss/GPT-SoVITS/blob/main/docs/cn/README.md （V2 训练 4GB / V3V4 更高 / 推理 4GB+ 口径）
- [官方] MegaTTS3： https://github.com/bytedance/MegaTTS3 （Apache-2.0、WaveVAE encoder 未上传、CPU 30s/10 步原文）；https://huggingface.co/ByteDance/MegaTTS3 （HF API tags 实测）
- [官方] F5-TTS： https://huggingface.co/SWivid/F5-TTS （F5TTS_v1_Base=CC-BY-NC-4.0）
- [第三方] CosyVoice Issue #1262（RTF≈0.7，GPU util<50%）；Issue #49
- [第三方] 知乎 CosyVoice3 部署横评（GGUF RTF 0.45@T4）： https://zhuanlan.zhihu.com/p/2058933691628491775
- [第三方] 知乎 Qwen3-TTS 本地部署（8G 显存即可）： https://zhuanlan.zhihu.com/p/2004173381927448615 ；CSDN 显存技巧（FP8 ~2GB）： https://blog.csdn.net/weixin_42522857/article/details/158157542 ；CSDN CosyVoice 优化部署（<3GB）： https://agent.csdn.net/6a4e4d32662f9a54cb8bb17c.html
- [第三方] MegaTTS3 权重许可争议记录：pocket-tts 导出器说明、drbaph/MegaTTS3-WaveVAE
- [第三方] GPT-SoVITS 底模版权解读（CSDN 2025-09）与 V2ProPlus 一键包（B站，4G 显存口径）
- [内部审计] 04-license-audit-and-community-evidence.md（IndexTTS-2 医疗禁令、Spark/ZipVoice NC、VoxCPM/CosyVoice 权重 Apache 实测、CPU 判死证据 E15-E17）
