# 03 · 原创音色 v2 闭环可行性细案：Qwen3-TTS VoiceDesign 产语料 → MeloTTS 微调 → 回 CPU 主线

> 调研日期：2026-11-14（部分来源访问于 2026-11-15，统一按任务约定记 2026-11-14）。
> 定位：承接 01（ONNX/CPU 路线）、02（GPU 例外场景）报告。02 报告 §5 指出"音色资产与渲染后端解耦"的落地路径②——"用 GPU 微调固定音色模型再导出 ONNX 回 CPU 主线（工程量大）"。本报告对该路径做证据型细化：**上游用 Qwen3-TTS-12Hz-1.7B-VoiceDesign（Apache-2.0）设计并量产原创音色语料，下游用 MeloTTS（MIT）微调出新说话人权重，最终经 sherpa-onnx 导出回 CPU 生产管线**。
> 硬件口径：RTX 5060 Laptop 8GB（训练/产语料属 GPU 例外场景，可临时独占或卸载主模型）；生产推理仍走 kokoro v1.1-zh int8 / melo 备用（CPU）。

---

## 1. 结论速览

1. **Qwen3-TTS-1.7B-VoiceDesign 官方核验通过**：HF/ModelScope 均有官方权重（Apache-2.0、非门控、约 1.92B 参数 / 3.83-4.52GB bf16 单文件），输出 24kHz，官方支持批量推理（list 输入）与流式（首包 97ms）。官方模型卡与 GitHub LICENSE 均为**标准 Apache-2.0 全文，无任何"生成内容不得用于训练其他模型"类限制条款**（详见 §3）。
2. **闭环可行，但有一个官方未写明的关键工程决策**：批量产语料时音色一致性不能只靠 VoiceDesign 重复生成（纯文本描述→音色，无音色种子/参考锁定 API，多次采样可能漂移）；官方为此提供了 **"Voice Design then Clone" 工作流**（README 原文：先 VoiceDesign 生成参考音频 → `create_voice_clone_prompt` → 用 Base 模型克隆量产，"especially useful when you want a consistent character voice across many lines"）。**推荐量产方案：VoiceDesign 定音 1 条 + Base(0.6B/1.7B) 克隆量产全部语料**。
3. **MeloTTS 官方训练代码完整可用**（`melo/train.py`、`train.sh`、`preprocess_text.py` + 官方文档 `docs/training.md`），且 `train.py` 默认从预训练底模初始化（微调语义，非从零训练）。**最大风险：官方默认底模（openvoice S3 的 G/D/DUR.pth）社区实测不支持中文（输出噪声），必须替换中文底模**；社区已验证的解法（Bert-VITS2 系中文底模）引入 **AGPL-3.0 许可链疑点**，需在方案 A（社区底模）与方案 B（官方 MeloTTS-Chinese checkpoint.pth 作 G 初始化，许可干净但无公开成功先例）之间取舍（详见 §5）。
4. **8GB 显存训练 VITS 可行但有代价**：默认 batch_size=6@44.1kHz 是 12GB+ 卡口径；8GB 需降到 2-4 并辅以显存优化（有社区专文）；训练墙钟 12-48h 量级（推算）。**8GB 上无直接公开实测报告**——这是 P4 阶段第一优先验证项。
5. **"合成语料训练新说话人"有学术与社区先例**：zero-shot 克隆合成数据增强论文（合成+真实混训效果≈纯真实）、XTTS re-voicing 研究、Unsloth 官方 TTS 微调指南等。用 Qwen3-TTS 输出训练 MeloTTS 属于"合成数据训练另一架构"的常规操作，无理论障碍，但需 ASR 回标质检过滤伪影。
6. **总工程量：约 12-18 人日**（乐观 10 / 悲观 25+），最大不确定项为"中文底模选型 + Windows 训练环境"（P4）。低成本替代方案（官方 Design-then-Clone 运行时方案，2-3 人日）见 §6.2。

---

## 2. Qwen3-TTS-12Hz-1.7B-VoiceDesign 官方核验

### 2.1 开源事实与权重地址

2026-01-21/22 官方博客宣布 Qwen3-TTS 全系列开源（0.6B/1.7B，含 VoiceDesign/CustomVoice/Base）[官方博客]；技术报告 arXiv:2601.15621 [官方]。

| 仓库 | 地址 | 状态 | 来源类型 |
|---|---|---|---|
| HF 权重（VoiceDesign 1.7B） | https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign | apache-2.0 标签、**not gated**、单文件 `model.safetensors`（BF16，1,916,676,352 参数，约 3.83-4.52GB）、last modified 2026-01-29 | [官方页面 + HF API 实测] |
| ModelScope 权重 | https://www.modelscope.cn/models/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign | 存在（页面标题确认；README 为 JS 渲染未能全文抓取，文件结构同 HF） | [官方页面] |
| 配套 tokenizer | `Qwen/Qwen3-TTS-Tokenizer-12Hz`（HF/ModelScope 同名） | 12.5Hz 帧率、24kHz 输出（`preprocessor_config.json` `sampling_rate: 24000`） | [官方配置文件] |
| 代码仓库 | https://github.com/QwenLM/Qwen3-TTS | qwen-tts Python 包 + 官方文档 | [官方] |
| PyPI 包 | `qwen-tts==0.1.1`（2026-02-06 发版） | Apache-2.0 | [官方 PyPI] |
| 全系列其他成员 | CustomVoice 0.6B/1.7B、Base 0.6B/1.7B | 共 5 模型 + 1 tokenizer；**VoiceDesign 仅 1.7B 一个尺寸，无 0.6B-VoiceDesign** | [官方 README 模型表] |

下载命令（官方 README）：
```bash
modelscope download --model Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign --local_dir ./Qwen3-TTS-12Hz-1.7B-VoiceDesign
huggingface-cli download Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign --local-dir ./Qwen3-TTS-12Hz-1.7B-VoiceDesign
```

### 2.2 VoiceDesign 用法（文本描述→音色的输入格式）

官方 README 原文用法（单条 + 批量）[官方 README，2026-11-14 抓取]：

```python
import torch, soundfile as sf
from qwen_tts import Qwen3TTSModel

model = Qwen3TTSModel.from_pretrained(
    "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",
    device_map="cuda:0", dtype=torch.bfloat16,
    # attn_implementation="flash_attention_2",  # 可选，Windows 不必装
)

# 单条：text = 要说的话，instruct = 音色的自然语言描述
wavs, sr = model.generate_voice_design(
    text="哥哥，你回来啦，人家等了你好久好久了，要抱抱！",
    language="Chinese",
    instruct="体现撒娇稚嫩的萝莉女声，音调偏高且起伏明显，营造出黏人、做作又刻意卖萌的听觉效果。",
)
sf.write("output_voice_design.wav", wavs[0], sr)

# 批量：text/instruct 均为 list
wavs, sr = model.generate_voice_design(
    text=["……", "……"], language=["Chinese", "English"], instruct=["……", "……"],
)
```

要点：
- 输入格式为 `(text, language, instruct)` 三元组，`instruct` 是**自由文本音色描述**（性别/年龄/音高/语速/情绪/质感均可写），支持中文描述 [官方 README]。
- `language="Auto"` 可自动检测（PyPI 文档）[官方 PyPI]。
- 除列出的参数外，`generate_*` 透传 HF Transformers `model.generate` 参数（`max_new_tokens`、`top_p` 等）[官方 README]。
- 返回 `(wavs, sr)`，`sr` 为 24kHz [官方 README + tokenizer 配置]。

### 2.3 官方"Voice Design then Clone"工作流（本闭环的核心依赖）

官方 README §Voice Design then Clone 原文 [官方 README，2026-11-14 抓取]：

> "If you want a designed voice that you can reuse like a cloned speaker, a practical workflow is: (1) use the **VoiceDesign** model to synthesize a short reference clip that matches your target persona, (2) feed that clip into `create_voice_clone_prompt` to build a reusable prompt, and then (3) call `generate_voice_clone` with `voice_clone_prompt` to generate new content without re-extracting features every time. **This is especially useful when you want a consistent character voice across many lines.**"

即官方明确为"一个稳定角色音色 × 大量台词"设计了产语料工作流：VoiceDesign 出 1 条参考 → Base 模型（0.6B/1.7B，"3 秒音频快速克隆"）以 `voice_clone_prompt` 复用克隆量产。`ref_audio` 支持本地路径/URL/base64/`(numpy, sr)` 元组；`x_vector_only_mode=True` 可仅用说话人嵌入（无需 ref_text，但质量降低）[官方 README]。

**对 v2 的意义**：这是"音色一致性"问题的官方解法——VoiceDesign 只负责"定音"，量产交给 Base 克隆；0.6B-Base（FP16 权重约 1.2GB）显存压力更小。

### 2.4 采样率 / 流式 / 帧率

| 项 | 值 | 来源 |
|---|---|---|
| 输出采样率 | **24000 Hz**（`Qwen3-TTS-Tokenizer-12Hz` 的 `preprocessor_config.json: sampling_rate=24000`） | [官方配置文件] |
| 语音帧率 | 12.5 Hz（12Hz tokenizer；README 评测表列 12.5 fps、codebook 2048×16） | [官方 README 评测表] |
| 流式 | 全系列 ✅（"Dual-Track hybrid streaming"，单模型同时支持流式/非流式），端到端首包 **97ms**（官方口径，GPU 场景） | [官方 README] |
| 单条最大时长 | 评测用 `max_new_tokens=2048` → 2048/12.5 ≈ **163s/条** 上限（实际建议 10-30s 切块，见 §6 风险 R6） | [官方 README + PyPI] |

### 2.5 显存口径：官方未给数字，社区实测汇总

官方 README/HF 卡/PyPI **均未标注显存需求**，只推荐 bfloat16 + 可选 FlashAttention-2 [官方]。社区实测（均为第三方，未复现）：

| 硬件 | 精度/方案 | 显存峰值 | RTF | 来源类型 |
|---|---|---|---|---|
| RTX 3060 12GB / RTX 4070 12GB | bf16（1.7B-Base） | **约 5.2-5.3GB** | — | [第三方，知乎性能测试帖] |
| RTX 3090 | PyTorch 原生优化前/后 | 7.8GB → **4.2GB** | 1.26 → **0.78** | [第三方，CSDN] |
| RTX 5050 | **GGUF 量化**（HaujetZhao/Qwen3-TTS-GGUF，llama.cpp 系） | — | **0.35** | [第三方，HF 量化仓库] |
| CPU/集显 | GGUF | — | **约 1.3** | [第三方，同上] |
| Reddit 用户实测 | 未优化 bf16 | **4.01GB** | 3.9s 音频耗时 6.51s（RTF≈1.67） | [第三方，Reddit 项目帖] |
| 通用口径 | fast-qwen3-TTS 优化 | **6GB 可部署** | — | [第三方，教程视频] |

**对 RTX 5060 Laptop 8GB 的判断**：1.7B bf16（权重 3.83GB + 激活/KV）显存峰值社区口径 5.2-7.8GB，8GB 独占或 B 档（临时卸载主模型）可行；0.6B 系更低 [推算，基于上表外推]。GGUF 量化路线已落地（llama.cpp 主线已合并 Qwen3-TTS 支持，PR #26254，含 Base 模型与 wav/mp3 参考；另有 qwentts.cpp C++17/GGML 移植）——**但 GGUF/llama.cpp 路线对 VoiceDesign 变体的支持未见明确声明，需实测验证** [第三方，状态不明]。**对 02 报告 §4.1.5 的更正**：02 写"无官方量化包/GGUF"，本次核验发现社区 GGUF 生态（HaujetZhao/Qwen3-TTS-GGUF、qwentts.cpp、llama.cpp PR #26254）已在 2026 年内落地 [第三方]。

### 2.6 批量/长语料生成能力

- **批量推理官方一等公民**：`generate_voice_design`/`generate_custom_voice` 均接受 list 输入（官方示例即批量）；vLLM-Omni 提供 `--use-batch-sample` 批量任务（官方 README vLLM 节）[官方]。
- **长语料**：单条上限约 163s（max_new_tokens=2048），评测集含 long-zh/long-en（Base 25Hz WER 1.517/1.225）[官方]；无官方分块/拼接指引，建议语料按句切块生成（10-30s/条）[内部判断]。
- **流式在线 serving**：vLLM-Omni 目前仅离线推理，流式待 pipeline 拆分（RFC #938）[官方 vLLM 文档]。对本闭环（离线量产语料）无影响。
- **速度估算（5060 Laptop 8GB）**：无 5060 实测报告；参照 5050-GGUF RTF 0.35 与 3090 优化后 0.78，5060 bf16 推算 RTF 0.5-1.0 → **1 小时语料约需 1-2.5h 墙钟**（推算，P0 阶段实测校准）。

---

## 3. 许可证三层拆解（Qwen3-TTS 全链）

| 层 | 结论 | 证据 |
|---|---|---|
| **代码层**（qwen-tts 包 / GitHub 仓库） | **Apache-2.0** | PyPI license 字段 apache-2.0 [官方 PyPI]；GitHub LICENSE 全文为标准 Apache License 2.0，落款 "Copyright 2026 Alibaba Cloud"，无附加条款 [官方 LICENSE 全文抓取] |
| **权重层**（5 模型 + tokenizer） | **Apache-2.0**，非门控，无额外使用协议 | HF API `license: apache-2.0`、`gated: false` [HF API 实测]；模型卡仅 Overview/Quickstart/Evaluation/Citation 四节 |
| **数据层**（训练数据） | **未披露**。官方模型卡/README 无训练数据声明（仅技术报告 arXiv:2601.15621，未核验其数据附录） | [官方 README 全文检索无 data/license 声明] |

**关键问题：输出音频能否用于训练其他模型？**

- **官方许可文本无限制**。Apache-2.0 全文（已逐节核验）不含任何针对"生成物/输出内容"的用途限制条款；GitHub README 与 HF 模型卡**均无** Out-of-Scope / Usage Policy / 生成内容限制章节（逐节检索确认，含中文"限制/注意事项/使用条款/免责声明"关键词）[官方，逐节检索]。
- **结论**：本地权重路径下，Qwen3-TTS 生成音频用于训练下游模型**无许可障碍**。注意两点：① 若走 DashScope **API**（`qwen-tts-voice-design`），平台服务条款另行约束 API 输出用途——本方案走本地权重，不适用 [官方 README 链接 https://help.aliyun.com/zh/model-studio/qwen-tts-voice-design ，条款未逐条核验]；② 合成音色对应的"人设声音"不存在真人授权问题（原创音色），但下游模型输出若用于冒充真人仍受一般法律约束 [内部判断]。
- **学术先例支持**：合成 TTS 数据训练下游模型已被多篇研究验证——zero-shot 克隆合成数据增强（合成+真实混训 WER 9.2% vs 纯真实 8.8%，效果几乎无损；合成说话人约 40 个时收益饱和，arXiv:2611.03050）[第三方论文]；XTTS 对既有语料 re-voicing 扩展低资源语言 [第三方论文]；Unsloth 官方 TTS 微调指南将合成/克隆语料列为常规用法 [第三方文档]。

**MeloTTS 许可（下游）**：MIT（"Copyright (c) 2024 MyShell.ai"，README 明示 "free for both commercial and non-commercial use"）[官方 LICENSE/README]。**例外**：若中文底模采用 Bert-VITS2 系权重（§5 方案 A），Bert-VITS2 代码库为 AGPL-3.0，底模权重许可链未完全披露——可能污染下游音色资产的许可纯度 [第三方，需法务评估]。

---

## 4. MeloTTS 训练管线现状核验

### 4.1 训练代码现状：完整且官方维护

- 官方文档 `docs/training.md` 存在且完整（数据准备→预处理→训练→推理四步）[官方文档，2026-11-14 抓取]。
- 训练入口：`melo/train.py`（torchrun 启动，DDP 封装）、`melo/train.sh`（含 gloo 崩溃自动重启循环）、`melo/preprocess_text.py`（生成 config.json）、`melo/data_utils.py`、`melo/losses.py` 等 [官方仓库结构]。
- **微调语义内置**：`train.py` L169 `load_pretrain_model()` 自动下载 G/D/DUR 底模并 `load_checkpoint(..., skip_optimizer=True)` 初始化；config.json 可用 `pretrain_G`/`pretrain_D`/`pretrain_dur` 字段覆盖下载源（代码 `hps.pretrain_G or pretrain_G`）——**替换中文底模无需改代码** [官方 train.py L165-200]。
- 推理验证：`python infer.py --text "..." -m /path/G_<iter>.pth -o <dir>` [官方文档]。

### 4.2 数据格式与语料量

官方文档数据格式 [官方 docs/training.md]：
```
path/to/audio_001.wav |<speaker_name>|<language_code>|<text_001>
```
- 音频建议 44100Hz；文本可用 whisper 等 ASR 转写；`preprocess_text.py --metadata ...` 生成 config.json（官方明示"OOM 时调小 batch size"）[官方文档]。
- 社区实践补充（CSDN 实测帖）：统一 ffmpeg 转 44.1kHz/单声道/pcm_s16le；中文混英标签用 `ZH_MIX_EN`；epochs 从 10000 降到 500 量级即可；tensorboard 监控 loss [第三方博客]。
- **语料量门槛（社区口径，非官方）**：
  - Issue #267：约 **10 小时**中文数据（ZH_MIX_EN）可训出可用音色，但个别多音字发音异常（"想"读一声）[第三方 Issue]。
  - CSDN 底模帖作者：10066 条音频、epochs=500、batch_size=16（RTX 4090D）出片 [第三方博客]。
  - 另一用户：默认配置 8 卡训练一天多，中英混训需数据均衡 [第三方 Issue #267 评论]。
  - **本闭环场景（合成语料，1 说话人）推算**：10-20h 语料（约 400-800 条 10-30s 音频）起步够用；合成语料的文本可控性（无转写错误）部分抵消其与真人录音的韵律差距 [推算]。

### 4.3 中文底模问题（本方案最大技术风险）

- **官方默认底模对中文失败**：`download_utils.py` 的 `PRETRAINED_MODELS` 指向 openvoice S3（`.../openvoice/basespeakers/pretrained/G.pth|D.pth|DUR.pth`），Issue #69 及评论：用它训中文模型输出"noise or something"（13000 步后仍失败）；#66 "底模是英文的" [第三方 Issue 多人复现]。
- **社区已验证解法（方案 A）**：替换为 Bert-VITS2 系中文/多语底模（OpenI `Stardust_minus/Bert-VITS2` 中文特化底模，或 HF `OedoSoldier/Bert-VITS2-2.2-CLAP`），通过 config.json 的 `pretrain_G/D/dur` 或改 `download_utils.py` 指定；Issue #267 评论多人确认"目前中文是完全可以的"，但中英混合质量一般 [第三方博客 + Issue 链]。
- **许可更干净的候选（方案 B，无公开成功先例）**：`LANG_TO_HF_REPO_ID` 显示官方 HF 仓库 `myshell-ai/MeloTTS-Chinese`（MIT）含 `checkpoint.pth`；将其作为 `pretrain_G` 初始化理论上合规且最贴近目标域，但 train.py 的加载键格式是否兼容（checkpoint.pth vs G.pth 的 state_dict 结构）**未经验证**，P4 阶段需 0.5 天 spike 验证 [内部推断，基于官方代码结构]。

### 4.4 训练显存（8GB 口径）

- 官方默认 config：`batch_size=6`、44100Hz、segment_size=16384、128 mel、epochs 10000、lr 3e-4 [官方 config.json]。官方文档明示 OOM 时调小 batch size [官方文档]。
- 8GB 无直接公开实测；相邻证据：
  - CSDN《显存优化指南》：MeloTTS 训练显存爆炸的系统优化（量化技术+12 处配置微调，含 batch_size=4 配置与"显存不足 2GB 应急方案"）[第三方]。
  - 通用 VITS 经验：8GB 卡 batch 2-4 + fp16 + 梯度累积 + 缩短 segment_size；VITS 原始论文为 4×V100@batch64，单 8GB 属"极限压缩"场景 [第三方讨论/论文口径]。
  - CSDN 底模帖：4090D + batch 16 正常训练 [第三方博客]。
- **推算**：8GB 上 batch_size 2-4 + segment_size 8192-16384 可训（VITS 192/192 通道规模不大，瓶颈在 44.1kHz mel 与判别器）；墙钟 10-20h 语料 × 数百 epochs ≈ **12-48h**（推算，P4 实测校准）。

### 4.5 Windows 训练可行性（有坑，可绕）

| 问题 | 证据 | 绕法 |
|---|---|---|
| `train.sh` 是 bash 脚本，Windows 原生不可用 | Issue #61："train.sh script doesn't work, can just run it using `torchrun train.py -c <config_path> --model <model_name>`" [第三方 Issue] | Git Bash 或直接 torchrun 单进程（nproc=1 时自动重启循环可不要） |
| metadata/文本编码 BOM 错误 | Issue #148（train.sh 读到 `\ufeff` 报错）、#61 [第三方 Issue] | metadata.list 用 UTF-8 无 BOM 保存；文本编辑器/脚本控制 |
| monotonic_align 等 Cython/C++ 扩展编译 | 仓库 setup.py 构建流程 [官方] | 需 MSVC Build Tools；或预编译 wheel；排半天调试 |
| CPU-only 训练不现实 | Issue #218：用户改 train.py 强行 CPU 训，autocast/设备错误不断，无人给出成功案例 [第三方 Issue] | **训练必须在 GPU**（符合本方案定位：训练属 GPU 例外场景） |

### 4.6 依赖链（版本锁定依据）

官方 requirements.txt [官方]：`transformers==4.27.4`（**极旧**）、`librosa==0.9.1`、`num2words==0.5.12`、`pypinyin==0.50.0`、`cn2an==0.5.22`、`jieba==0.42.1`、`tensorboard==2.16.2`、`cached_path`、torch/torchaudio（未锁版本）等。
→ **必须独立 venv**（与生产 kokoro/melo-sherpa 环境、与 qwen-tts 环境三方隔离）。Python 建议 3.10（transformers 4.27.4 + librosa 0.9.1 的兼容甜点区）[内部判断]。

---

## 5. 合成语料训练新说话人的先例

| 先例 | 内容 | 对本方案的意义 | 来源 |
|---|---|---|---|
| arXiv:2611.03050 | Zero-shot 克隆 TTS 做数据增强：合成+真实混训 WER 9.2% vs 纯真实 8.8%，几乎无损；说话人数约 40 个饱和 | 证明"合成音频训练/微调 TTS"有效性；本方案是单说话人内分布（一致性更好） | [第三方论文] |
| XTTS re-voicing 研究 | 用微调 XTTS 对既有语料重新发声扩展低资源语言 | "合成→再训练"管线成立 | [第三方论文] |
| Unsloth TTS 微调指南 | 将声音克隆/TTS 微调（含合成语料）列为标准流程 | 工程实践普及度佐证 | [第三方文档] |
| MeloTTS 社区（Issue #267 链） | 10h 中文真实录音微调成功（多音字小瑕疵） | 下游微调可行性直接证据；**尚无人公开声明"用 LLM-TTS 合成语料训 MeloTTS 中文新音色"的完整案例**——本方案若走通有先行价值，若失败无现成答案 | [第三方 Issue] |

---

## 6. v2 Pipeline 工程量评估（人日粗估）

### 6.1 推荐管线（VoiceDesign 定音 → Base 克隆量产 → MeloTTS 微调 → sherpa-onnx 回 CPU）

| 阶段 | 内容 | 人日 | 关键不确定项 |
|---|---|---|---|
| P0 环境 spike | RTX 5060 上跑通 qwen-tts（torch 2.7+cu128 for Blackwell sm_120、bf16、无 FA2）单条生成；实测 RTF 与显存峰值 | 1-1.5 | 5060+Windows 的 torch cu128 wheel 兼容 |
| P1 音色定稿 | 撰写音色描述词（性别/年龄/音高/语速/情绪/质感，中文），批量生成候选 → 人耳评审定稿 1 条参考音频 | 1 | 描述词→音色稳定性需多轮迭代 |
| P2 语料量产 | 文本库设计（10-30s 句、日常陪伴语域、情绪维度覆盖）；**Base(0.6B/1.7B) 克隆模式批量生成**（`create_voice_clone_prompt` 复用）；speaker 相似度抽检（防克隆漂移） | 2-3 | 0.6B-Base 克隆质量 vs 1.7B-Base 取舍；批量显存管理 |
| P3 数据清洗 | ffmpeg 44.1kHz/mono/pcm_s16le；ASR 回标（faster-whisper）WER 过滤伪影/复读；时长/VAD 过滤；生成 metadata.list（UTF-8 无 BOM） | 1.5-2 | 过滤阈值需实验（建议 WER<0.1 拒收） |
| P4 训练环境 | 独立 venv（py3.10 + transformers 4.27.4 锁定）；MSVC 编译 monotonic_align；**中文底模选型验证**（方案 A Bert-VITS2 底模 vs 方案 B MeloTTS-Chinese checkpoint.pth）；config.json 编写（pretrain_G/D/dur、batch_size 2-4、segment_size 8192、epochs 500-1000） | 2.5-4 | **全管线最大不确定项**：方案 B 键格式兼容性未知 |
| P5 训练执行 | torchrun 单进程启动；tensorboard 监控；断点续训（官方 train.py 支持 G_*.pth latest resume） | 0.5（配置）+ 12-48h 墙钟 | 8GB 显存口径无先例，OOM 则降参 |
| P6 评估迭代 | ASER WER 自测、多音字抽查（#267 类问题）、试听矩阵（对比 kokoro/melo 基线）；不达标→补语料/调 epochs 重训 1-2 轮 | 2-3 | 多音字/韵律问题可能需 2 轮迭代 |
| P7 导出集成 | G_*.pth → sherpa-onnx VITS 导出（对照 csukuangfj 转换流程，需核对 config/text 符号表一致）；接入生产 CPU 管线；回归测试（打断/流式行为不变） | 2-3 | 自训模型的 sherpa 导出需自转（官方 sherpa 包只有官方发布模型） |
| **合计** | | **12-18 人日**（乐观 10 / 悲观 25+） | |

### 6.2 低成本替代方案（对比基线，非本报告主推荐）

- **运行时 Design-then-Clone（不训练）**：官方工作流直接用于产品运行时——VoiceDesign 定音 + Base 克隆生成。若接受 GPU 例外（每次对话占 2.5-5GB 显存）或 GGUF CPU RTF≈1.3（边缘可用，仅 Base 路线已入 llama.cpp），2-3 人日即可上线。缺点：与 8GB 主模型共存冲突、CPU RTF 边缘、音色资产绑定在运行时管线。
- **定位**：作为 v2 训练路线的降级备份（P4 若彻底失败切换），架构上"音色资产=参考音频+描述词"的解耦设计（02 报告 §5 已建议）使两条路线可共享 P0-P2 产出。

---

## 7. 风险清单

| # | 风险 | 等级 | 依据/缓解 |
|---|---|---|---|
| R1 | **默认中文底模不存在**：官方默认 G/D/DUR（openvoice 源）训中文输出噪声 | 高 | Issue #69/#267 多人复现 [第三方]；缓解：方案 A/B 底模替换（§4.3），P4 先 spike |
| R2 | **方案 A 底模许可链**：Bert-VITS2 代码 AGPL-3.0，底模权重许可/数据来源未完全披露，可能污染音色资产许可纯度 | 高 | [第三方]；缓解：优先验证方案 B（MeloTTS-Chinese checkpoint.pth，MIT）；法务留档评估 |
| R3 | 8GB 训练显存无直接实测，OOM 迭代成本未知 | 中 | 相邻证据（batch 2-4 + 显存优化指南）支持可行 [第三方]；缓解：P4 首日用 1h 语料试训校准 |
| R4 | MeloTTS 依赖极旧（transformers 4.27.4/librosa 0.9.1），Windows + Python 3.10/3.11 安装摩擦；与生产环境冲突 | 中 | [官方 requirements]；缓解：独立 venv + 版本全锁（§8） |
| R5 | Windows 训练坑：train.sh 不可用、BOM 编码、C 扩展编译 | 中 | Issue #61/#148/#218 [第三方]；缓解：torchrun 直启、无 BOM 生成、MSVC Build Tools |
| R6 | Qwen3-TTS 合成语料伪影（复读/破音/克隆漂移）混入训练集导致下游学坏 | 中 | 长句评测存在但无官方分块指引 [官方]；缓解：ASR 回标过滤 + speaker 相似度抽检 + 10-30s 切块 |
| R7 | VoiceDesign 批量量产时音色漂移（无音色种子 API） | 中 | 官方未提供 seed/参考锁定 [官方 API 面]；缓解：**量产改走 Base 克隆**（官方工作流），VoiceDesign 只出 1 条参考 |
| R8 | GGUF/llama.cpp 对 VoiceDesign 变体支持未声明（影响 CPU 边缘兜底） | 低 | [第三方，状态不明]；缓解：按纯 GPU 假设规划，GGUF 为惊喜项 |
| R9 | RTX 5060（Blackwell sm_120）需 torch≥2.7+cu128；旧轮子不可用 | 低 | [内部判断，基于 CUDA 版本史]；缓解：P0 锁定 torch 2.7.x+cu128 |
| R10 | 官方训练代码活跃度一般（大量 training 相关 Issue 长期 open，如 #180/#170/#284） | 低 | [第三方 Issue 列表]；缓解：遇到问题按 #267/#69 社区路径解决 |
| R11 | 许可残余：MeloTTS 训练数据未披露（01 报告已记录）；本方案自训新权重的"训练数据=Qwen3-TTS 输出+自写文本"，数据层风险实质优于官方权重 | 低 | 01 报告 §4.2 + 本报告 §3 [内部判断] |

---

## 8. 依赖版本锁定建议

### 8.1 语料生成环境（`v2-tts-gen`，GPU 例外场景临时用）

```text
python==3.12            # 官方 README 推荐 conda py3.12；包支持 3.9-3.13
qwen-tts==0.1.1         # 2026-02-06 最新；锁死
transformers==4.57.3    # qwen-tts 硬锁定（requires_dist）
accelerate==1.12.0      # qwen-tts 硬锁定
torch>=2.7.0,<2.8 ; --index-url https://download.pytorch.org/whl/cu128   # RTX 5060 Blackwell sm_120 必需 cu128；tf32/bf16 默认即可
soundfile / librosa     # 生成后处理用
# 不装 flash-attn：Windows 编译成本高、非必需（官方 attn 默认 sdpa 可跑）
# sox：qwen-tts 依赖列表含 sox（pysox），Windows 需额外安装 sox 二进制——若仅用 generate_* 基本路径，先验证是否可跳过 [P0 验证项]
```

### 8.2 训练环境（`v2-melo-train`，独立 venv，严禁与生产/生成环境混装）

```text
python==3.10            # 兼容老依赖甜点区
# 按 MeloTTS requirements.txt 原样锁定：
transformers==4.27.4
librosa==0.9.1
num2words==0.5.12  pypinyin==0.50.0  cn2an==0.5.22  jieba==0.42.1
tensorboard==2.16.2  loguru==0.7.2  pydub==0.25.1  gruut[de,es,fr]==2.2.3
fugashi==1.3.0  unidic_lite==1.0.8  g2p_en==2.1.0  anyascii==0.3.2  jamo==0.4.1
torch>=2.7.0+cu128      # 同卡；requirements 未锁 torch，训练在 torch 2.x 上社区可行（#267 等案例）
                        # 若 2.7 与老依赖冲突，训练环境可降 torch 2.1-2.4+cu121——但 5060 不支持旧 cu121 轮子 → 必须留 2.7+cu128，冲突时回补丁级兼容 [P4 验证项]
# MSVC Build Tools（C++ 桌面开发工作负载）——monotonic_align 编译
```

### 8.3 生产环境（不变）

kokoro v1.1-zh int8（sherpa-onnx）/ melo 备用，与训练/生成环境物理隔离；P7 导出产物仅以 ONNX 模型文件形态进入生产。

---

## 9. 来源清单

> 类型标注：[官方]=项目官方页面/文档/配置/API；[第三方论文]=arXiv；[第三方博客]=CSDN/知乎/博客园等；[第三方 Issue]=GitHub 社区 Issue/讨论；[第三方仓库]=社区量化/集成项目；[内部实测]=本次调研通过 API/配置文件直接抓取核验；[推算]=基于相邻证据外推。除注明外访问日期均为 2026-11-14（部分 2026-11-15 复核）。

**Qwen3-TTS 官方侧**
1. HF 模型卡 Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign：https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign （经 hf-mirror.com 全文抓取）[官方]
2. HF API 元数据（文件列表/许可/门控/大小）：https://huggingface.co/api/models/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign （经 hf-mirror.com）[内部实测]
3. Tokenizer 采样率配置：https://huggingface.co/Qwen/Qwen3-TTS-Tokenizer-12Hz/raw/main/preprocessor_config.json （sampling_rate=24000）[内部实测·官方配置]
4. GitHub 仓库 README（模型表/Voice Design/Voice Design then Clone/vLLM 节）：https://github.com/QwenLM/Qwen3-TTS （经 api.github.com 全文抓取，60KB）[官方]
5. GitHub LICENSE 全文（标准 Apache-2.0，Copyright 2026 Alibaba Cloud）：https://github.com/QwenLM/Qwen3-TTS/blob/main/LICENSE [官方]
6. 官方开源博客：https://qwen.ai/blog?id=qwen3tts-0115 （2026-01-21/22；JS 渲染页，内容经搜索摘要核验）[官方]
7. 技术报告：arXiv:2601.15621 "Qwen3-TTS Technical Report" [第三方论文·官方署名]
8. PyPI qwen-tts 0.1.1（版本/依赖/许可）：https://pypi.org/project/qwen-tts/ 及 JSON API [官方 PyPI]
9. ModelScope 模型页：https://www.modelscope.cn/models/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign [官方页面]
10. vLLM-Omni Qwen3-TTS 文档（批量/流式状态）：https://docs.vllm.ai/projects/vllm-omni/en/v0.14.0/user_guide/examples/online_serving/qwen3_tts [官方(vllm 项目)]
11. DashScope VoiceDesign API 文档入口：https://help.aliyun.com/zh/model-studio/qwen-tts-voice-design [官方(阿里云)]

**Qwen3-TTS 社区实测**
12. RTX 3090 RTF/显存优化：https://blog.csdn.net/weixin_30765637/article/details/157883252 [第三方博客]
13. GGUF 量化仓库（RTF 0.35@5050 / 1.3@CPU）：https://huggingface.co/HaujetZhao/Qwen3-TTS-GGUF 与 https://github.com/HaujetZhao/Qwen3-TTS-GGUF [第三方仓库]
14. llama.cpp 合并 Qwen3-TTS（PR #26254，Base GGUF + wav/mp3 参考）：https://github.com/ggml-org/llama.cpp （PR 编号经搜索核验）[官方(llama.cpp)·第三方]
15. RTX 3060/4070 12GB 峰值显存约 5.2-5.3GB：知乎性能测试帖（https://zhuanlan.zhihu.com/ 2026 系列）[第三方]
16. ComfyUI-Qwen3-TTS（device cpu/fp16/low_cpu_mem_usage 选项）：https://github.com/starsFriday/ComfyUI-Qwen3-TTS [第三方仓库]
17. 2026 完全指南（FA2 提速 30-40%）：https://www.cnblogs.com/sing1ee/p/19521609/2026-qwen3-tts-full-guide [第三方博客]

**MeloTTS 官方侧**
18. 训练文档：https://github.com/myshell-ai/MeloTTS/blob/main/docs/training.md [官方]
19. train.py（预训练初始化/断点续训）：https://github.com/myshell-ai/MeloTTS/blob/main/melo/train.py [官方]
20. train.sh（torchrun + 自动重启）：https://github.com/myshell-ai/MeloTTS/blob/main/melo/train.sh [官方]
21. download_utils.py（底模 URL/HF 仓库映射）：https://github.com/myshell-ai/MeloTTS/blob/main/melo/download_utils.py [官方]
22. 默认训练配置：https://github.com/myshell-ai/MeloTTS/blob/main/melo/configs/config.json [官方]
23. requirements.txt：https://github.com/myshell-ai/MeloTTS/blob/main/requirements.txt [官方]
24. LICENSE（MIT）：https://github.com/myshell-ai/MeloTTS/blob/main/LICENSE [官方]

**MeloTTS 社区证据**
25. Issue #69（默认底模不支持中文）：https://github.com/myshell-ai/MeloTTS/issues/69 [第三方 Issue]
26. Issue #267（10h 中文训练 + 评论链：底模解法/8 卡一天多/中英混训）：https://github.com/myshell-ai/MeloTTS/issues/267 [第三方 Issue]
27. Issue #61（Windows：train.sh 不可用、torchrun 直启、编码）：https://github.com/myshell-ai/MeloTTS/issues/61 [第三方 Issue]
28. Issue #148（BOM 报错）：https://github.com/myshell-ai/MeloTTS/issues/148 [第三方 Issue]
29. Issue #218（CPU 训练失败无人成功）：https://github.com/myshell-ai/MeloTTS/issues/218 [第三方 Issue]
30. 中文底模解法博客（Bert-VITS2 底模替换/10066 条/4090D）：https://blog.csdn.net/xie1xiao1jun/article/details/148404334 [第三方博客]
31. MeloTTS 显存优化指南（batch_size=4 等）：https://blog.csdn.net/gitblog_02956/article/details/150221538 [第三方博客]

**合成语料先例**
32. Zero-Shot Voice Cloning for Synthetic Data Augmentation：https://arxiv.org/abs/2611.03050 [第三方论文]
33. Unsloth TTS 微调指南：https://unsloth.ai/docs/zh/ji-chu-zhi-shi/text-to-speech-tts-fine-tuning [第三方文档]
34. XTTS re-voicing 低资源语言研究（Estonian，2026）：arXiv [第三方论文]

**本仓库既有结论引用**
35. 01 报告（melo CPU RTF/许可/sherpa 导出）：`D:\RE.0\docs\architecture\voice_m1_research\01-onnx-cpu-route.md` [内部]
36. 02 报告（Qwen3-TTS GPU 例外首选/音色资产解耦路径②）：`D:\RE.0\docs\architecture\voice_m1_research\02-lightweight-generative-tts.md` [内部]
