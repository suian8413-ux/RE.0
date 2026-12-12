# 01 · 轻量 ONNX / CPU 原生 TTS 路线调研（sherpa-onnx 生态为主）

- 调研日期：2026-11-14（所有来源均为当日访问，下文标注"访问 2026-11-14"）
- 调研人：M1 语音层调研线 B
- 方法：WebSearch + WebFetch/webReader 抓取官方仓库、HF 模型卡、官方文档、GitHub Issue、Reddit/知乎社区帖；并用 curl 实测本机对 huggingface.co 与 hf-mirror.com 的连通性。
- 来源类型标注：**[官方]**=官方仓库/文档/HF 模型卡/论文原文；**[第三方]**=GitHub Issue、Reddit、知乎、CSDN 等用户实测/评价（数字为单方口径）；**[未验证宣传]**=SEO/博客类内容，数字无法回溯原文；**[内部实测]**=本次调研 curl 实测；**[内部审计]**=本目录 04 号许可证审计报告（交叉引用）。
- 与 04 号报告的关系：04 号（04-license-audit-and-community-evidence.md）已完成许可证全文与部分 CPU 证据审计，本报告在其基础上补齐"候选矩阵 + 中文质量 + Windows 工程 + 流式/打断 + 音色定制"维度，许可结论与 04 保持一致。
- 上游背景：另一调研线已确认**重型生成式 TTS 的 CPU 路线判死**（VoxCPM CPU RTF≈1.3-3.6、CosyVoice CPU 约 7min/次）。本报告聚焦的是真正能跑在 CPU 上的**轻量 ONNX 路线**（VITS/Matcha/Kokoro/ZipVoice-ONNX 等），该路线仍然成立。

---

## 1. 结论速览（推荐前 3 名）

| 排名 | 候选 | 一句话理由 | 最大风险 |
|---|---|---|---|
| 1 | **sherpa-onnx + vits-melo-tts-zh_en**（MeloTTS zh_en ONNX） | 许可面最干净（代码+权重 MIT、官方明示可商用）、中英混合原生支持、桌面 CPU 可实时、Windows 纯 wheel 零编译 | 训练数据未披露（法务残余风险）；音色固定 1 个女声，无"原创音色"能力；弱 CPU（≤4 核低压）上 RTF>1 |
| 2 | **sherpa-onnx + kokoro-multi-lang-v1_1**（Kokoro v1.1-zh） | Apache-2.0 权重、103 音色（约 100 个 zf_/zm_ 中文新音色，可挑年轻亲和女声）、模型卡数据声明较完整 | 中文音色为"早期收集反馈"的实验性质，官方自认"not a strict upgrade"；RTF 全场最慢（RPi4 4 线程 3.19）；龙猫数据商用条款未公开 |
| 3 | **sherpa-onnx + matcha-icefall-zh-baker**（仅限非商用原型/内部验证） | CPU 最快最稳的中文模型（RPi4 4 线程 RTF 0.391）、73MB、音质清晰 | 训练数据 DataBaker 官方文档明示"non-commercial use only"→ **产品化商用实质不可行**；单一音色 |

**排除/观察**：zipvoice（权重 CC-BY-NC，产品排除，仅技术参考）；vits-zh-aishell3（AISHELL-3 学术口径争议+音质差）；piper huayan（训练数据许可 Unknown+中文口碑一般）；kitten-tts（无中文）；PocketTTS（许可干净+CPU 克隆优秀，但无中文，列观察名单）。

**重大风险汇总**（详见 §7）：
1. "原创音色"在纯 CPU 路线上**缺位**：CPU 可用的中文零样本克隆模型只有 zipvoice（CC-BY-NC ✗）；许可干净的 PocketTTS 不支持中文。原创音色只能靠 GPU 例外场景（见 02 号报告）或离线微调导出 ONNX。
2. 全部轻量候选均为**非流式架构**（离线 TTS），只有"按句分段 + 逐块回调"的伪流式；首句延迟 = 首句完整合成时间。
3. sherpa-onnx Windows wheel 偶发缺失特定 Python 版本（Issue #3177），需备好手动 wheel 源。

---

## 2. 候选矩阵总表

| 候选 | 架构 | 中文 | 说话人 | 模型大小 | RTF（RPi4 官方实测，1线程→4线程）[官方] | 许可（代码/权重） | 数据层许可 | Windows wheel | 定制原创音色 |
|---|---|---|---|---|---|---|---|---|---|
| vits-melo-tts-zh_en | VITS | 中+英混合 | 1 | 163MB | 6.727 → 2.518 | MIT / MIT | **未披露** | ✅ sherpa wheel | ❌（需 GPU 微调） |
| kokoro-multi-lang-v1_1 | StyleTTS2 系 | 中+英 | 103（约100 zf_/zm_ 中文） | 311MB | 7.635 → 3.191 | Apache-2.0 / Apache-2.0 | 声明"permissive"，中文音色=龙猫数据，商用条款未公开 | ✅ | ❌（社区微调不成体系） |
| matcha-icefall-zh-baker | Matcha+HiFiGAN | 中 | 1（女） | 73MB+声码器 | 0.892 → 0.391 | Apache-2.0 / Apache-2.0 | **DataBaker 免费集=仅非商用**[官方原文] | ✅ | ❌（icefall 重训，成本高） |
| zipvoice-distill（int8） | Zipformer 流匹配 | 中+英零样本克隆 | 任意（参考音频+文本） | 123M 参数 | 论文口径：单 CPU 线程 RTF≈1 [官方论文] | Apache-2.0 / **CC-BY-NC** | Emilia=CC-BY-NC-4.0 | ✅ | ✅ 零样本克隆（但权重 NC） |
| vits-zh-aishell3 | VITS | 中 | 174 | 30MB | 0.365 → 0.156 | Apache-2.0 标签 / 权重来源社区 | AISHELL-3：HF 镜像标 apache-2.0，官方口径学术用途 | ✅ | ❌ |
| vits-zh-hf-fanchen-C / theresa / eula | VITS | 中 | 187 / 804 / 804 | 116-117MB | 4.3 / 6.0 / 6.0（1线程） | 未标注 | **未披露/疑似游戏语音，风险高** | ✅ | ❌ |
| piper zh_CN-huayan-medium | VITS | 中 | 1 | ~60MB（medium 档推算，未精确核验） | 未入官方表（piper en medium ≈0.77/0.36） | MIT / MIT（voices 仓库） | **MODEL_CARD 原文：Dataset License: Unknown** | ✅ | ❌ |
| kitten-tts-nano (en) | 自研轻量 | **无中文** | 8 | 25MB | 未核验（宣称 CPU 实时）[第三方] | Apache-2.0 [第三方，未直接核验] | 未核验 | ✅ | ❌ |
| PocketTTS (Kyutai) | 100M 零样本克隆 | **无中文**（en/fr/de/es/pt/it） | 任意（5-20s 参考） | 100M 参数（int8 包已发布） | 宣称 CPU ~6x 实时 [官方博客] | MIT / CC-BY-4.0 | 未逐项核验（CC-BY 权重） | ✅ | ✅ 克隆（无中文） |

> RTF 表来源：sherpa 官方 RTF 基准页，硬件为 Raspberry Pi 4 Model B（4 核 A72，弱 ARM），https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/rtf.html （访问 2026-11-14）[官方]。**注意口径**：现代 x86 桌面 CPU（8 线程）对 RPi4 约有 4-10 倍性能优势，RPi4 上 RTF<1 的模型在桌面机上可视为宽裕实时；RPi4 上 RTF≈2.5 的 melo 在桌面机上大概率 RTF≈0.3-0.6，但**此换算为推算，需在目标机实测**。

---

## 3. 许可证矩阵（代码 / 模型权重 / 训练数据 三层分离）

| 候选 | 代码许可 | 权重许可（含 ONNX 转换件） | 训练数据/音色数据许可 | 商用判定（RE.0 产品场景） |
|---|---|---|---|---|
| sherpa-onnx 框架 | Apache-2.0 [官方] | —（框架不含模型） | — | ✅ |
| vits-melo-tts-zh_en | MeloTTS GitHub+HF：MIT，"free for both commercial and non-commercial use" [官方] | sherpa ONNX 转换仓库 `csukuangfj/vits-melo-tts-zh_en` **未标 license**（仅上游 MIT 标签可依）[内部实测：HF API tags] | **全链路未披露任何数据集名称与许可** [官方README/模型卡均无数据声明] | 🟡 权重层 MIT 明确可商用；数据层不可验证 → 建议法务留档"官方明示可商用"声明后采用 |
| kokoro v1.1-zh | hexgrad/kokoro Apache-2.0 [官方] | Apache-2.0 [官方模型卡] | 官方声明"trained exclusively on permissive/non-copyrighted audio"；v1.1-zh 中文音色来自**龙猫数据(LongMaoData) 100 名中文说话人**（"freely provided"），**商用授权条款未公开**；v1.0 的 8 个中文命名音色来源未具名 [官方+内部审计04] | 🟡 数据层"基本干净但条款未核"，留档模型卡原文 |
| matcha-icefall-zh-baker | icefall/sherpa Apache-2.0 [官方] | Apache-2.0 [官方] | **HF 模型卡原文："The dataset is for non-commercial use only."（DataBaker 免费中文女声集，10k 句/12h）**[官方] | 🔴 数据 NC → 商用实质不可行 |
| zipvoice / zipvoice-distill | Apache-2.0 [官方] | **HF README 原文："The pre-trained model is licensed under the CC-BY-NC due to constraints from its training data (Emilia)."** [官方] | Emilia（CC-BY-NC-4.0 实际）、LibriTTS、OpenDialog+in-house [官方] | 🔴 权重 NC → 不可商用、不可再分发 |
| vits-zh-aishell3 | sherpa Apache-2.0 [官方] | HF 仓库标 apache-2.0；权重实际来自社区训练件 jackyqs/vits-aishell3-175-chinese [官方README自述] | AISHELL-3：HF 镜像标 apache-2.0，但官方口径为学术用途、商用需另行协议 [第三方检索，未取得原始协议文本] | 🟠 数据层需向 AISHELL 核实 |
| piper zh_CN-huayan | piper MIT [官方] | piper-voices 仓库 MIT [官方] | **MODEL_CARD 原文："Dataset: URL: https://github.com/PlayVoice/HuaYan_TTS / License: Unknown"** [官方] | 🔴 数据许可 Unknown → 不可采用 |
| PocketTTS | MIT [官方GitHub] | CC-BY-4.0（kyutai/pocket-tts 与 without-voice-cloning 变体均 cc-by-4.0）[官方HF tags，内部实测] | 未逐项核验 | ✅（但无中文） |

---

## 4. 逐候选详情

### 4.1 框架：sherpa-onnx（k2-fsa）

1. **仓库/文档/模型下载**
   - GitHub：https://github.com/k2-fsa/sherpa-onnx （Apache-2.0）[官方]
   - 文档：https://k2-fsa.github.io/sherpa/onnx/tts/index.html [官方]
   - 模型下载双通道：GitHub Release tag `tts-models`（本次访问显示 **Assets 648**，2026-11 前后由 CI 更新）https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models [官方]；HF 镜像仓库（csukuangfj / csukuangfj2 / k2-fsa 组织）。
   - **hf-mirror.com 可用性[内部实测]**：本机直连 `huggingface.co` 超时不可达（curl HTTP 000）；`hf-mirror.com` 可达，`/raw/main/` 文件与 `/api/models` 查询均成功（实测拉取 `hexgrad/Kokoro-82M/raw/main/README.md` 成功，返回完整 YAML+正文）。注意：仓库名拼错时 hf-mirror 返回 "Invalid username or password" 而非 404，排障时注意区分。
2. **Windows pip 可用性与 Python 版本矩阵（专项核验）**
   - PyPI 实测[官方]：最新版 **sherpa-onnx 2.0.1（2026-10-26 发布）**，`requires_python >=3.7`，win_amd64 wheel **连续覆盖 cp37/cp37m、cp38、cp39、cp310、cp311、cp312、cp313、cp314、cp315**（逐个核对文件名，无空洞）→ **Python 3.10/3.11 完全覆盖，`pip install sherpa-onnx` 即装即用，无需编译**。https://pypi.org/project/sherpa-onnx/ （访问 2026-11-14）
   - 风险 1[第三方]：个别版本发布流程曾漏传 win_amd64 wheel（如 cp312 时段），Issue #3177 https://github.com/k2-fsa/sherpa-onnx/issues/3177 ；备用源：GitHub Release 手动 wheel、HF `csukuangfj/sherpa-onnx-wheels`。
   - 风险 2[第三方]：2026-01 有报告称 Windows DLL 搜索顺序可能让 sherpa-onnx 加载到不兼容的 `onnxruntime.dll`（模型要求 ONNX API v23 时报错），需注意依赖环境隔离。
   - CUDA wheel：官方提供 Linux x64 与 Windows x64 的 GPU wheel（安装文档 https://k2-fsa.github.io/sherpa/onnx/python/install.html [官方]）。
3. **流式/分段与打断（专项核验）**
   - sherpa-onnx TTS 为离线架构；`OfflineTts.generate(text, sid, speed, callback)` 按**句**切分逐块合成，callback 每产出一块样本即回调，可做**渐进播放（伪流式）**；**callback 返回非 0（约定 1）即立刻中止剩余合成**，已生成音频保留返回 → 工程上实现"随时打断"成本低 [官方 c-api.h `SherpaOnnxOfflineTtsCallback` 语义 + python-api-examples/offline-tts.py；https://github.com/k2-fsa/sherpa-onnx/issues/1357（回调用法与 numpy 2.x 兼容性讨论）]。
   - 限制：首包延迟=第一句完整合成时间；无 token 级真流式。
4. **内存**：官方未给 RAM 数字；各模型文件大小见 §2 表（30-311MB），运行内存约等于模型体积+少量激活缓存（推算，需实测）[未验证推算]。

### 4.2 vits-melo-tts-zh_en（MeloTTS zh_en 的 sherpa ONNX 版）——推荐 #1

1. **URL**：上游 GitHub https://github.com/myshell-ai/MeloTTS （MIT）[官方]；上游 HF `myshell-ai/MeloTTS-Chinese`（license:mit，API 实测）[官方]；sherpa ONNX 转换件 HF `csukuangfj/vits-melo-tts-zh_en`（无 license 标签）[内部实测]；下载 `https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-melo-tts-zh_en.tar.bz2` 与 HF 同名仓库；文档 https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/index.html（vits 节）[官方]。
2. **许可证**：代码 MIT；权重 HF 标 MIT；**训练数据：GitHub README 与 HF 模型卡均无任何训练数据披露**（已全文核对）[官方]。专项结论：**"MIT 是否覆盖训练数据"→ MIT 是对代码与分发的授权，数据本身未披露，因此数据层合规既不能证实也不能证伪**；可用理由是官方在 README 明示"free for both commercial and non-commercial use"。风险评级 🟡（法律残余风险低-中，建议留档该声明）。
3. **中文质量**：官方口径"Chinese speaker supports mixed Chinese and English"+"Fast enough for CPU real-time inference" [官方]；第三方口碑：Reddit r/singularity "Don't sleep on MeloTTS"——免费可本地方案里质量突出但可感知机器味，弱于 ElevenLabs；r/LocalLLaMA 综合帖将 MeloTTS 归为"快但一般"，认为 GPT-SoVITS/Fish Speech 等更新模型中文自然度更好 [第三方]。Issue #238：ARM 平台 RTF≈2 [第三方]。
4. **CPU 性能**：官方 RPi4 RTF 6.727(1t)→2.518(4t)，模型 163MB [官方]。桌面 x86 推算 RTF≈0.3-0.6（推算，需实测）。**内存/文件大小**：163MB [官方]。
5. **Windows**：走 sherpa-onnx wheel 即可，**完全绕开原生 MeloTTS 的 pynini 安装难题**（原生 pip 装 MeloTTS 在 Windows 是已知痛点，04 报告 §4.4 同类问题）。
6. **流式/多说话人/定制**：句级分段+回调；**单说话人**（ZH 女声，中英混合）；定制原创音色需 GPU 微调后重新导出 ONNX（工程量大）。
7. **打断友好度**：callback 返回 1 即停 [官方]。

### 4.3 kokoro-multi-lang-v1_1（Kokoro-82M v1.1-zh）——推荐 #2

1. **URL**：HF `hexgrad/Kokoro-82M-v1.1-zh` https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh [官方]；上游 https://github.com/hexgrad/kokoro [官方]；sherpa 下载 `https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_1.tar.bz2`；文档 https://k2-fsa.github.io/sherpa/onnx/tts/kokoro.html [官方]。第三方 ONNX 运行时备选：thewh1teagle/kokoro-onnx。
2. **许可证**：Apache-2.0（模型卡 YAML `license: apache-2.0`，hf-mirror 实测）[官方]。训练数据：模型卡声明"trained exclusively on permissive/non-copyrighted audio data"，**v1.1-zh 的中文音色=龙猫数据(LongMaoData)提供的 100 名中文说话人专业数据集（"freely provided"）**，龙猫商用条款未公开；v1.0 的 8 个中文命名音色（zf_xiaoxiao 等）来源未具名 [官方+内部审计04]。🟡。
3. **中文质量（专项核验：争议确实存在）**：
   - 官方模型卡原文：**"This model is not a strict upgrade over its predecessor since it drops many voices"**，发布目的是"released early to gather feedback on new voices and tokenization" [官方] → 中文音色属**实验性质**。
   - Cherry Studio #23785：Kokoro v1.1 中英 TTS 对常见英文词持续读错 https://github.com/CherryHQ/cherry-studio/issues/23785 [第三方]。
   - hexgrad/kokoro #114：基础模型中文生成报错/音素化问题 https://github.com/hexgrad/kokoro/issues/114 [第三方]。
   - mlx-audio #226：v1.0 对中英数字混合处理差、v1.1-zh 有改进 https://github.com/Blaizzy/mlx-audio/issues/226 [第三方]。
   - nazdridoy/kokoro-tts #26：zm_* 音色在部分实现中不工作（需 Misaki 中文音素化）[第三方]。
   - 综合判断：**可选出年轻亲和女声（zf_001 等约 100 个），但自然度两极分化、需逐一试听验收；中英混合文本需实测数字/英文词读音**。
4. **CPU 性能**：官方 RPi4 RTF 7.635(1t)→3.191(4t)，311MB [官方] —— **全场最慢**；桌面 x86 推算 RTF≈0.4-0.8（推算）。kokoro 官方宣称 82M 参数"significantly faster and more cost-efficient"（RTF 0.07 口径见于其独立生态，非 sherpa ONNX 口径）[未验证宣传]。
5. **Windows**：sherpa wheel 或 kokoro-onnx（pip）均可，无编译。
6. **流式/音色/定制**：句级分段+回调；103 音色（约 100 中文 zf_/zm_ + 少量 en）；官方未提供微调管线（社区微调项目存在但不成体系）[第三方]。
7. **打断**：同 sherpa callback 机制。

### 4.4 matcha-icefall-zh-baker——推荐 #3（仅非商用原型）

1. **URL**：HF `csukuangfj/matcha-icefall-zh-baker` [官方，模型卡已全文核对]；训练代码 https://github.com/k2-fsa/icefall/tree/master/egs/baker_zh/TTS [官方]；下载 `https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/matcha-icefall-zh-baker.tar.bz2` + 声码器 `vocos`/`hifigan_v2`（vocoder-models Release）[官方]。
2. **许可证**：模型文件 Apache-2.0（随 icefall/sherpa 分发）；**模型卡原文："This model is trained using the dataset from https://en.data-baker.com/datasets/freeDatasets/ ... The dataset is for non-commercial use only."** [官方] → 🔴 商用实质不可行（与 04 报告 §2.3d 一致）。
3. **中文质量**：单一标准女声（Baker），清晰度好、情感平淡，社区无明显差评但反馈样本少 [第三方，样本有限]；官方 HF Space `csukuangfj/text-to-speech` 可试听 [官方]。
4. **CPU 性能**：官方 RPi4 RTF 0.892(1t)→0.391(4t)，73MB [官方] —— **中文模型中最快**；桌面 x86 上 RTF 大概率 ≪0.2（推算）。
5. **Windows**：sherpa wheel，无编译。
6. **流式/音色/定制**：单音色；重训需 icefall recipe + GPU；**建议定位：商用前的算法原型/内部验证/对照基线**。
7. **打断**：同 sherpa callback。

### 4.5 zipvoice / zipvoice-distill（专项：已进 sherpa-onnx，CPU 可用，但许可不可用）

1. **URL**：GitHub https://github.com/k2-fsa/ZipVoice [官方]；HF `k2-fsa/ZipVoice`（onnx+safetensors，HF API 实测 tags 含 dataset:amphion/Emilia-Dataset）[官方]；**sherpa-onnx 集成确认**：官方文档已设 ZipVoice 专页 https://k2-fsa.github.io/sherpa/onnx/tts/zipvoice.html ，发布模型 `sherpa-onnx-zipvoice-distill-int8-zh-en-emilia`（int8 量化、--num-steps=4、配 vocos_24khz.onnx 声码器）[官方]；ZipVoice README 指向 sherpa-onnx PR #2487 作为"C++ deployment solution on CPU" [官方]。
2. **许可证**：代码 Apache-2.0；**权重 CC-BY-NC**（HF README 原文，见 §3 表）[官方]； sherpa 发布的 ONNX 件训练自 Emilia → 数据层同样 NC [官方]。
3. **中文质量**：官方定位"fast, high-quality zero-shot TTS"，123M 参数，中英双语零样本克隆；论文 arXiv:2506.13053 [官方]；第三方评价样本较少 [第三方不足]。
4. **CPU 性能**：论文口径 **ZipVoice-Distill 单 CPU 线程 RTF≈1（接近实时）**，8 步默认/蒸馏可 4 步 [官方论文]；sherpa int8 包进一步降低计算量 [官方]。这是 CPU 上唯一可用的中文零样本克隆方案——**但被许可排除**。
5. **Windows**：sherpa wheel；导出自训模型才需要 PyTorch（推理端不需要）。
6. **定制音色**：零样本克隆（参考音频+参考文本），--reference-text 不准确时音质明显劣化 [官方文档]。
7. **打断**：sherpa callback 机制；流匹配 4-8 步迭代在单句粒度，中断粒度较粗。
8. **判定**：🔴 **产品排除**（NC 权重+NC 数据）。若未来需要克隆能力且能获得商业许可，可联系 k2-fsa；当前仅作技术参考。

### 4.6 vits-zh-aishell3 与 vits-zh-hf-\* 系列

- vits-zh-aishell3：HF `csukuangfj/vits-zh-aishell3`（README 原文：G_AISHELL.pth 来自 jackyqs/vits-aishell3-175-chinese）[官方README]；174 说话人、30MB、RPi4 RTF 0.365(1t)→0.156(4t)——**最快** [官方]。质量：aishell3 社区公认偏"录音棚短句+机械感"，长句稳定性差 [第三方]；AISHELL-3 数据许可学术口径（§3）🟠。定位：多说话人原型实验，不作陪伴主声。
- vits-zh-hf-fanchen-C（187 spk）/ vits-zh-hf-theresa / vits-zh-hf-eula（804 spk）：RTF 4.3-6.0(1t) [官方]；训练数据未披露，theresa/eula 疑似源自游戏角色语音，**版权风险高**，默认排除 [内部判断，基于命名与数据来源不可查证]。

### 4.7 piper zh_CN-huayan-medium

1. **URL**：voices 仓库 https://huggingface.co/rhasspy/piper-voices （zh/zh_CN/huayan/medium，含 MODEL_CARD）[官方]；piper 代码 https://github.com/rhasspy/piper [官方]；sherpa-onnx 亦可直接加载 piper 模型（vits 节文档）[官方]。
2. **许可证**：piper 代码 MIT；voices 仓库 MIT；**MODEL_CARD 原文：Dataset=PlayVoice/HuaYan_TTS，"License: Unknown"；由英文 lessac medium 音色微调而来** [官方] → 🔴 数据许可 Unknown。
3. **中文质量**：知乎实战帖与问答：速度极快但"效果一般"，huayan 为单一说话人小语料，生僻字/少用词组差，需要调校 [第三方：zhuanlan.zhihu.com/p/8013125459 等]；"Piper 速度非常快，可是效果一般"（开源中文 TTS 对比问答，2024-12）[第三方]。**口碑结论：中文质量不达陪伴级**。
4. **CPU 性能**：zh 模型未入官方 RTF 表；同档 piper en_US-lessac-medium：0.774(1t)→0.357(4t)、61MB [官方]。
5. **Windows**：pip install piper-tts 或 sherpa-onnx 加载；注意 piper 新版线（piper1-gpl）GPL 组件边界与主仓维护停滞状态 [第三方]。
6. **流式/音色/定制**：单音色；无中文定制生态。

### 4.8 kitten-tts（排除说明）

KittenML/KittenTTS：nano 15M/25MB、CPU-only、Apache-2.0 [第三方核验（安装指南等），未直接核对仓库 LICENSE 文件]；**仅英语**（官方无中文支持声明）[第三方]；sherpa-onnx 已收录 kitten-nano-en-v0_1/v0_2 fp16 [官方文档]。新线 Kitten-TTS 2（1.7B/1bit）暂未见中文与许可细节 [第三方]。**判定：因无中文而排除**，仅作低资源英语备选。

### 4.9 主动发现的新候选（任务要求"主动发现"）

1. **PocketTTS（Kyutai，2026-01 发布）——CPU 零样本克隆的许可干净方案（无中文，观察名单）**
   - GitHub https://github.com/kyutai-labs/pocket-tts （代码 MIT；宣称 100M 参数、CPU ~6x 实时、5-20s 参考音频零样本克隆）[官方]；权重 `kyutai/pocket-tts` 与 `kyutai/pocket-tts-without-voice-cloning` **均为 CC-BY-4.0**（HF API 实测）[官方]。
   - sherpa-onnx 2.0 已内置 Pocket TTS 引擎并发布 int8 包 `sherpa-onnx-pocket-tts-int8-2026-01-26`（HF `csukuangfj2/...`；社区另有 haex-space 导出）[官方+第三方]；Python 3.10-3.14 [官方GitHub]。
   - **语言：en/fr/de/es/pt/it，无中文**（官方多语言博客 https://kyutai.org/blog/2026-05-04-pocket-tts-multilingual ；2026-08-25 官方开源训练代码，社区可自训中文）[官方]。
   - 结论：**许可干净（MIT+CC-BY-4.0）+ CPU 实时 + 零样本克隆**，一旦出现社区中文权重即可能成为"原创音色"的最优 CPU 载体 → 列入季度复查。
2. SoproTTS v1.5（135M，宣称 CPU 20x 实时）：数字仅见于搜索摘要，未找到官方仓库核验 → [未验证宣传]，观察。
3. Chatterbox-Nano（Resemble AI）：sherpa Issue #3854 提及"3x faster than real-time on standard 8-core CPU" [第三方]；许可未核验 → 观察。
4. edge-tts（微软在线接口）：非本地路线，仅作降级备选提及；依赖联网与微软服务条款，不符合"长期陪伴本地化"约束 [内部判断]。

---

## 5. 任务专项核验结果汇总

| 专项 | 结论 | 证据 |
|---|---|---|
| sherpa-onnx Windows pip 与 Python 矩阵 | 2.0.1（2026-10-26）win_amd64 wheel 连续覆盖 cp37→cp315；3.10/3.11 ✅；无编译；偶发缺 wheel 有备用源 | PyPI 项目页 [官方] + Issue #3177 [第三方] |
| zipvoice 是否已进 sherpa-onnx 且 CPU 可用 | **已进**（官方文档专页 + distill-int8-zh-en-emilia 包，num-steps=4）；CPU 可用（论文单线程 RTF≈1）；**但权重 CC-BY-NC → 产品不可用** | sherpa zipvoice 文档页、ZipVoice README/论文 [官方] |
| kokoro 中文音色质量争议 | **属实**：官方自认"not a strict upgrade / 收集反馈性质"；第三方有读错英文词、zm_* 不工作、中文生成报错等 Issue；音色多（约100个）但需逐个验收 | Kokoro-82M-v1.1-zh 模型卡 + 4 个第三方 Issue |
| melo-tts zh 的 MIT 是否覆盖训练数据 | MIT 覆盖代码与权重分发；**训练数据完全未披露**，"覆盖"无从谈起；依赖官方"可商用"声明 + 法务留档 | MeloTTS GitHub/HF 卡全文核对 [官方] |
| piper 中文模型质量口碑 | "快但一般"，单说话人小语料、生僻字差、由英文音色微调而来、数据许可 Unknown → 不达陪伴标准 | MODEL_CARD [官方] + 知乎 [第三方] |

## 6. 停止/打断工程友好度（横向）

- sherpa-onnx 统一 `OfflineTts + callback`：逐句合成、逐块回调、**返回 1 立即中止**（已生成部分保留）→ 所有 sherpa 生态候选（melo/kokoro/matcha/zipvoice/vits-*/piper/kitten/pocket）打断体验一致、成本低 [官方 c-api.h + python 示例]。
- 首 UTT 延迟取决于首句长度与 RTF：matcha 最快（≈0.4s/句级推算）、melo/kokoro 在弱机上可能秒级 [推算，需实测]。
- 非 sherpa 备选（kokoro-onnx、piper1-gpl）打断需自行封装；原生 MeloTTS 无中断 API [内部判断]。

## 7. 风险清单与建议行动

1. **R1 原创音色缺位（高）**：CPU 路线所有许可干净候选均为固定音色；中文零样本克隆仅 zipvoice（NC ✗）。→ 对策：GPU 例外场景一次性生成/设计音色（见 02 报告）+ 跟踪 PocketTTS 中文社区权重；或 GPU 微调 melo/kokoro 后导出 ONNX。
2. **R2 melo 数据不透明（中）**：官方"可商用"声明留档 + 内部记录下载来源；必要时准备 kokoro 或 matcha 替换方案。
3. **R3 弱 CPU 机型（中）**：melo/kokoro 在低压 4 核机上 RTF 可能 >1；上线前在目标硬件（Windows 11 具体机型）实测 RTF，必要时降级到 matcha（原型期）或限制句长+预合成常用句。
4. **R4 Windows DLL（低）**：venv 隔离 + 固定 onnxruntime 版本；锁定 sherpa-onnx==2.0.x。
5. **R5 hf-mirror 依赖（低）**：模型分发建议自托管（内网/OSS）避免运行时外网依赖。
6. **R6 kokoro 中文音色验收（中）**：建立 20 句中文验收集（含数字、英文夹杂、生僻字、医学术语）逐音色打分。

## 8. 来源清单（全部访问于 2026-11-14）

- [官方] sherpa-onnx RTF 基准： https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/rtf.html
- [官方] sherpa-onnx 预训练模型索引/文档： https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/index.html ；TTS 总文档 https://k2-fsa.github.io/sherpa/onnx/tts/index.html
- [官方] sherpa-onnx ZipVoice 页： https://k2-fsa.github.io/sherpa/onnx/tts/zipvoice.html
- [官方] sherpa-onnx PyPI： https://pypi.org/project/sherpa-onnx/ （2.0.1, cp37-cp315 win_amd64）
- [官方] sherpa-onnx Release tts-models（648 assets）： https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models
- [官方] sherpa-onnx c-api.h 回调语义： https://github.com/k2-fsa/sherpa-onnx/blob/master/sherpa-onnx/c-api/c-api.h ；python 示例 offline-tts.py；Issue #1357；Issue #3177；Issue #3854
- [官方] MeloTTS： https://github.com/myshell-ai/MeloTTS ；https://huggingface.co/myshell-ai/MeloTTS-Chinese ；HF API tags（license:mit，实测）
- [官方] sherpa melo 转换件： https://huggingface.co/csukuangfj/vits-melo-tts-zh_en （HF API 实测，无 license 标签）
- [官方] Kokoro： https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh ；https://huggingface.co/hexgrad/Kokoro-82M ；https://github.com/hexgrad/kokoro
- [官方] matcha-baker 模型卡： https://huggingface.co/csukuangfj/matcha-icefall-zh-baker （DataBaker NC 原文）
- [官方] ZipVoice： https://github.com/k2-fsa/ZipVoice ；https://huggingface.co/k2-fsa/ZipVoice （CC-BY-NC 原文）；论文 https://arxiv.org/abs/2506.13053
- [官方] vits-zh-aishell3： https://huggingface.co/csukuangfj/vits-zh-aishell3
- [官方] piper： https://huggingface.co/rhasspy/piper-voices （zh/zh_CN/huayan/medium/MODEL_CARD）；https://github.com/rhasspy/piper
- [官方] PocketTTS： https://github.com/kyutai-labs/pocket-tts ；https://huggingface.co/kyutai/pocket-tts （cc-by-4.0 实测）；https://kyutai.org/blog/2026-05-04-pocket-tts-multilingual
- [第三方] Cherry Studio #23785；hexgrad/kokoro #114；mlx-audio #226；nazdridoy/kokoro-tts #26；MeloTTS #238
- [第三方] Reddit r/singularity "Don't sleep on MeloTTS"（1b72si8）；r/LocalLLaMA TTS 对比帖（1tm0k2l、1g4eyym、1mfjn88）
- [第三方] 知乎： https://zhuanlan.zhihu.com/p/8013125459 （piper 实战）；开源中文 TTS 对比问答
- [内部实测] curl：huggingface.co 直连 HTTP 000（不可达）；hf-mirror.com raw/API 可用（Kokoro README 实取成功）
- [内部审计] 04-license-audit-and-community-evidence.md（Emilia/WenetSpeech/Matcha/Kokoro 数据许可、IndexTTS-2 医疗禁令、RTF 表交叉一致）
