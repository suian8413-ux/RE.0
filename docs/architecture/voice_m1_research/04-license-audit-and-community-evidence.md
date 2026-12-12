# 04 · 本地 TTS 候选：许可证交叉核验 + 社区 CPU/Windows 证据审计

- 审计日期：2026-11-14（所有 URL 访问日期均为 2026-11-14）
- 适用范围：RE.0 医学 AI 助手 M1 语音层选型（中文为主、CPU 优先、Windows 11）
- 作者：许可证与可靠性审计代理
- 关联：`voice_m1_research/` 其余性能调研文档（本文不重复性能结论，只提供许可证与社区实测证据）

## 0. 审计方法与可信度说明（必读）

1. 本机无法直连 github.com / raw.githubusercontent.com / huggingface.co，故采用三条通道：
   - **GitHub 官方 REST API（api.github.com）**：与网页版 LICENSE/README 同源同内容（API 返回 base64，已解码核对）；
   - **GitHub 网页快照（server-side 抓取）**：用于 LICENSE blob 全文（VoxCPM、CosyVoice）与 HF 模型卡；
   - **hf-mirror.com（HF 官方仓库的公共镜像）**：仅用于读取 HF 上无法直连的文件（MODEL_CARD / README），引用一律标注官方原始 URL。
2. 所有许可证结论均来自"逐个打开官方页面/官方 API"的原文核验，**非凭印象**。凡带引号的句子均为原文摘录。
3. 搜索引擎摘要中的数字一律回溯到 issue 原文核实；已发现至少一处搜索摘要与原文不符（Spark-TTS #49，见 §4.6），本文以原文为准。
4. 风险等级定义：
   - 🟢 低：宽松许可（MIT/Apache-2.0），权重/数据链清晰，可商用、可再分发；
   - 🟡 中：主许可宽松但存在数据链不透明、许可标签不一致或软性警告；
   - 🟠 较高：权重含 NC（非商用）条款或传染性许可（AGPL）；
   - 🔴 高：自定义受限协议、数据许可 Unknown、或明确禁止商用/禁止医疗场景。

---

## 1. 许可证矩阵总表

> 代码许可证 = 推理代码/运行时；权重 = 可执行模型（.pt/.onnx/.safetensors）；数据 = 训练语料；音色 = 内置说话人/音色文件许可；再分发 = 分发权重时需满足的义务；商用 = 直接商用（含集成到商业产品）可行性。

| # | 候选 | 代码 | 权重 | 训练数据（及许可） | 音色/说话人 | 再分发与署名 | 商用 | 风险 |
|---|------|------|------|--------------------|-------------|--------------|------|------|
| 1 | **VoxCPM**（OpenBMB/VoxCPM；shermankx/python-openbm-voxcpm 为其 fork） | Apache-2.0 | Apache-2.0 | 内部约 180 万小时双语语料，**未公开、无外部数据许可义务** | 无内置音色文件；零样本克隆由用户自备参考音频 | Apache-2.0 标准义务（保留版权/NOTICE、标注修改） | ✅ 可（模型卡附"仅研发用途"软性警告） | 🟡 |
| 2 | **CosyVoice**（FunAudioLLM/CosyVoice + CosyVoice2-0.5B） | Apache-2.0 | Apache-2.0 | 未披露 | 无专门标注（内置音色随权重分发） | Apache-2.0 标准义务 | ✅ 可 | 🟡（许可低风险；Windows 工程风险高，见 §4.4） |
| 3a | sherpa-onnx + **vits-melo-tts-zh_en** | sherpa-onnx：Apache-2.0 | MeloTTS-Chinese：**MIT**（"free for both commercial and non-commercial use"） | MeloTTS 训练数据**未披露** | 单一女声 | MIT：保留版权声明 | ✅ 可（数据链不透明） | 🟡 |
| 3b | sherpa-onnx + **kokoro-multi-lang-v1_1**（=hexgrad/Kokoro-82M-v1.1-zh） | sherpa-onnx：Apache-2.0 | **Apache-2.0** | 中文：龙猫数据（LongMaoData）100 名专业说话人，官方称"freely and permissively granted"；英文：3 小时众包合成音频 | 103 个音色（zf_001…zm_100 编号制），随 Apache 权重分发 | Apache-2.0 标准义务 | ✅ 可 | 🟢 |
| 3c | sherpa-onnx + **kokoro-multi-lang-v1_0**（=hexgrad/Kokoro-82M） | sherpa-onnx：Apache-2.0 | **Apache-2.0** | 官方声明全部为"permissive/non-copyrighted audio"（公有领域/Apache/MIT/大厂闭源 TTS 合成）；CC-BY 清单仅 Koniwa（日）、SIWIS（法）；**v1.0 的 8 个中文命名音色（zf_xiaoxiao 等）来源未具名** | 54 个音色随 Apache 权重分发 | Apache-2.0 | ✅ 可（中文音色来源不透明） | 🟡 |
| 3d | sherpa-onnx + **matcha-icefall-zh-baker** | sherpa-onnx/icefall：Apache-2.0 | 模型文件随 icefall 分发（Apache-2.0） | **DataBaker 免费中文女声数据集，sherpa 官方文档原文："The dataset is for non-commercial use only."** | 单一女声（Baker） | 随 sherpa-onnx 再分发无额外声明，但**数据层 NC** | ❌ 实质不可商用 | 🔴 |
| 3e | sherpa-onnx + **zipvoice**（k2-fsa/ZipVoice） | Apache-2.0 | **CC-BY-NC**（"The pre-trained model is licensed under the CC-BY-NC"） | Emilia（CC-BY-NC-4.0）、LibriTTS、OpenDialog + in-house | 零样本克隆 | 权重 NC → 不可再分发用于商业 | ❌ 不可商用 | 🔴 |
| 3f | sherpa-onnx + **vits-piper-zh_CN-huayan-medium** | sherpa-onnx：Apache-2.0 / piper 代码：MIT | piper MODEL_CARD：**MIT** | HuaYan_TTS（PlayVoice），MODEL_CARD 数据集 License 字段=**"Unknown"**；huayan 由英文 lessac-medium 微调 | 单一女声 | MIT（模型），但数据许可不明 | ⚠️ 权重可分发，数据链不透明 | 🟠 |
| 3g | sherpa-onnx + **vits-zh-aishell3**（icefall 训练） | Apache-2.0 | Apache-2.0（icefall） | AISHELL-3：**Apache License v2.0**（SLR93 官方页） | 174 说话人 | Apache 标准义务 | ✅ 可 | 🟢 |
| 4 | **Spark-TTS**（SparkAudio） | Apache-2.0 | Spark-TTS-0.5B：**CC-BY-NC-SA-4.0** | Emilia 系（CC-BY-NC-4.0） | 零样本克隆 | 权重 NC-SA → 商业产品不得内嵌权重 | ❌ 权重不可商用（代码可） | 🔴 |
| 5 | **IndexTTS 1.5**（IndexTeam/IndexTTS-1.5） | index-tts 仓库现为 bilibili 协议（见 6） | HF cardData：**apache-2.0**（2025-05 时点） | 未披露 | 零样本克隆 | 存在"HF 标 Apache vs 仓库协议已整体更换"的不一致 | ⚠️ 以 HF 标签为准但需留变更证据 | 🟠 |
| 6 | **IndexTTS 2**（IndexTeam/IndexTTS-2） | bilibili Model Use License（GitHub 检测 NOASSERTION） | **bilibili Model Use License**（LICENSE.txt/LICENSE_ZH.txt，无 SPDX） | 未披露 | 零样本克隆 | 须逐级约束下游、保留版权与协议副本；分发衍生品需附指定免责声明 | ⚠️ 受限可商用（≤1 亿 MAU 且 ≤10 亿元年收入）；**4.2 条明确禁止医疗诊断等高风险场景部署** | 🔴 |
| 7 | **ChatTTS**（2noise/ChatTTS，顺带核验） | **AGPL-3.0** | AGPL-3.0 | 未披露 | 随权重分发 | AGPL 传染：网络服务须提供源码 | ⚠️ 可商用但强传染义务 | 🟠 |
| 8 | **GPT-SoVITS**（RVC-Boss） | **MIT（纯标准文本，无附加条款）** | HF lj1995/GPT-SoVITS：license:mit | 未披露 | 零样本克隆；克隆授权仅以 WebUI 文案提示（见 §3.8） | MIT 标准义务 | ✅ 可 | 🟢（克隆合规自担） |
| 9 | **piper 运行时**（rhasspy/piper） | MIT | 各 voice 见 MODEL_CARD | 各 voice 不同（见 §3.3f） | 各 voice 不同 | MIT | 视具体 voice | 🟢/🟠 |

---

## 2. 逐项核验记录（许可证）

### 2.1 VoxCPM（OpenBMB/VoxCPM）

- 代码 LICENSE（blob 全文核对）：**Apache License 2.0**，版权行 "Copyright OpenBMB"。
  - https://github.com/OpenBMB/VoxCPM/blob/main/LICENSE （访问 2026-11-14）
- HF 模型卡 openbmb/VoxCPM-0.5B：License 章节原文——"The VoxCPM model weights and code are open-sourced under the Apache-2.0 license."
  - 同卡 ⚠️ 软性警告原文："This model is released for research and development purposes only. We do not recommend its use in production or commercial applications without rigorous testing and safety evaluations."
  - 训练数据："trained on a massive 1.8 million-hour bilingual corpus"（内部语料，未命名、未附带数据许可义务）。
  - 性能口径：RTF 0.17 @ RTX 4090（GPU）。
  - https://huggingface.co/openbmb/VoxCPM-0.5B （访问 2026-11-14）
- fork 关系：shermankx/python-openbm-voxcpm → 上游 OpenBMB/VoxCPM（本仓库现为 "VoxCPM2: Tokenizer-Free TTS for Multilingual Speech Generation"，GitHub 页面元数据 og:description 证实）。上游核验结论覆盖 fork。
- 审计结论：代码+权重均为 Apache-2.0，无硬性商用限制；风险来自①"仅研发用途"软警告的措辞（法律上不构成许可限制，但尽调时应留档）②零样本克隆的授权合规由使用方承担。

### 2.2 CosyVoice（FunAudioLLM）

- 代码 LICENSE（blob 全文核对）：**Apache License 2.0**（标准文本，LICENSE 文件内无附加条款）。
  - https://github.com/FunAudioLLM/CosyVoice/blob/main/LICENSE （访问 2026-11-14）
- 权重 CosyVoice2-0.5B（HF API cardData）：`"license": "apache-2.0"`，tags 含 `license:apache-2.0`，gated=false。
  - https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B （访问 2026-11-14）
- 训练数据未披露；音色无单独许可标注。
- 审计结论：许可面干净（🟢 许可 / 🟡 整体）；真正的问题在 Windows 工程化（pynini）与 CPU 速度，见 §4.4。

### 2.3 sherpa-onnx 及其模型链

- 运行时代码：**Apache-2.0**（api.github.com/repos/k2-fsa/sherpa-onnx → license.spdx_id=Apache-2.0）。 https://github.com/k2-fsa/sherpa-onnx （访问 2026-11-14）
- **melo（vits-melo-tts-zh_en）**：
  - sherpa 官方文档（vits.rst）原文："This model is converted from <https://huggingface.co/myshell-ai/MeloTTS-Chinese>"，单说话人（女），中英双语。
    - https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html （源文件 api.github.com/repos/k2-fsa/sherpa/contents/docs/source/onnx/tts/pretrained_models/vits.rst，访问 2026-11-14）
  - MeloTTS 仓库：**MIT**（api.github.com/repos/myshell-ai/MeloTTS → license=MIT）；README License 章节原文："This library is under MIT License, which means it is free for both commercial and non-commercial use."
    - https://github.com/myshell-ai/MeloTTS （访问 2026-11-14）
  - **关键审计点：melo 的 MIT 是否覆盖其训练数据？MIT 只覆盖代码与权重分发，MeloTTS 官方 README 与模型卡均未披露训练数据集及许可。** 即：分发/商用 melo 权重有 MIT 背书，但"训练数据是否合法获得"无官方披露，属数据链不透明（若训练数据含未授权爬取音频，风险由权重使用方解释）。未发现 aishell3/aidatatang/WenetSpeech 与 MeloTTS 的官方关联声明。
- **kokoro（v1.1-zh 与 v1.0）**：
  - hexgrad/Kokoro-82M-v1.1-zh 模型卡（raw README 全文核对）：`license: apache-2.0`；中文数据来源原文——"added 100 Chinese speakers from a professional dataset. The Chinese data was freely and permissively granted to us by [LongMaoData]（龙猫数据）"。即 **v1.1-zh 的中文音色来自龙猫数据商业语料库的无偿许可授权，且以 Apache-2.0 权重对外**；英文部分为 3 小时众包合成音频（作者援引美国版权局"纯合成音频通常不受版权保护"的指导意见）。
    - https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh （访问 2026-11-14）
  - hexgrad/Kokoro-82M（v1.0）模型卡：`license: apache-2.0`；数据声明原文——"Kokoro was trained exclusively on permissive/non-copyrighted audio data"，例举公有领域、Apache/MIT 许可音频、大厂闭源 TTS 合成音频，并声明"No synthetic audio from open TTS models or custom voice clones"；CC-BY 部分仅 Koniwa（<1h, CC BY 3.0）与 SIWIS（<11h, CC BY 4.0）。**v1.0 的 8 个中文命名音色（zf_xiaobei/zf_xiaoni/zf_xiaoxiao/zf_xiaoyi/zm_yunjian/zm_yunxi/zm_yunxia/zm_yunyang）的数据来源未逐项具名。**
    - https://huggingface.co/hexgrad/Kokoro-82M （访问 2026-11-14）
  - **关于"aishell3 是否被 kokoro 使用"：两份官方模型卡的数据披露中均无 AISHELL-3**；AISHELL-3 出现在 sherpa-onnx 生态的是另一个独立模型 vits-icefall-zh-aishell3。aishell3 本体许可见 §3（Apache-2.0，即便被用也合规）。
  - sherpa-onnx 打包：kokoro-multi-lang-v1_1（103 音色）/v1_0（53 音色，含 zm_yunyang），见 kokoro.rst（源文件 api.github.com/repos/k2-fsa/sherpa/contents/docs/source/onnx/tts/pretrained_models/kokoro.rst）。
- **matcha-icefall-zh-baker**：
  - sherpa 官方文档（matcha.rst）原文：训练数据来自 DataBaker 免费数据集页 `https://en.data-baker.com/datasets/freeDatasets/`，并明示警告 **"The dataset is for `non-commercial` use only."**；模型 72M + vocos vocoder 51M。
    - 源文件 api.github.com/repos/k2-fsa/sherpa/contents/docs/source/onnx/tts/pretrained_models/matcha.rst （访问 2026-11-14）
  - 审计结论：模型文件虽随 Apache 仓库分发，但**训练数据层为非商用**，用于商业产品属于"用 NC 数据训练的权重商用"灰色区，sherpa 官方已用原文警示 → 判 🔴。
- **zipvoice**：
  - 代码：**Apache-2.0**（api.github.com/repos/k2-fsa/ZipVoice → license=Apache-2.0）。
  - 权重模型卡原文："Our code is released under the Apache 2.0 License. The pre-trained model is licensed under the CC-BY-NC"；训练数据披露含 Emilia、LibriTTS、OpenDialog + in-house（Emilia=CC-BY-NC-4.0，见 §3）。
    - https://huggingface.co/k2-fsa/ZipVoice （镜像读取 resolve/main/README.md，访问 2026-11-14）
  - 注意：HF API 的 tags 中 **没有** license 标签（核验记录），许可仅存在于模型卡正文——引用时务必链接正文。
  - 审计结论：权重 CC-BY-NC → 商用 ❌（🔴）。
- **piper zh_CN-huayan-medium**：
  - piper 运行时代码：MIT（rhasspy/piper）；VOICES.md 收录 zh_CN-huayan x_low/medium 两档，无数据集备注。
  - 官方 MODEL_CARD（rhasspy/piper-voices `zh/zh_CN/huayan/medium/MODEL_CARD`）：模型 License=**MIT**；Dataset 段：URL=`https://github.com/PlayVoice/HuaYan_TTS`，**License="Unknown"**；Training 段：由英文 lessac(medium) 声音微调而来。
    - https://huggingface.co/rhasspy/piper-voices/tree/v1.0.0/zh/zh_CN/huayan/medium （经镜像读取，访问 2026-11-14）
  - PlayVoice/HuaYan_TTS 的 GitHub 仓库现已 404（api.github.com 核验），数据许可无从查证 → 审计结论 🟠：模型权重 MIT 可分发，但训练数据许可官方标注 Unknown，商用尽调无法闭环。
  - 社区补充：zh_CN-huilin（社区音色）训练于 AISHELL-3；与 huayan 无关。
- **vits-zh-aishell3**（顺带）：icefall 训练、174 说话人；aishell3 数据许可为 Apache-2.0（见 §3.2）→ 🟢。

### 2.4 Spark-TTS（SparkAudio）

- 代码：**Apache-2.0**（api.github.com/repos/SparkAudio/Spark-TTS → license=Apache-2.0）。 https://github.com/SparkAudio/Spark-TTS （访问 2026-11-14）
- 权重 SparkAudio/Spark-TTS-0.5B（HF API cardData）：**`"license": "cc-by-nc-sa-4.0"`**，tags 含 `license:cc-by-nc-sa-4.0`。
  - https://huggingface.co/SparkAudio/Spark-TTS-0.5B （访问 2026-11-14）
- 训练数据：论文与社区均指向 Emilia 系语料（Emilia=CC-BY-NC-4.0，见 §3.1），与权重 NC 一致。
- 审计结论：**"代码 Apache、权重 NC-SA"是最典型的坑**：集成到 RE.0 这类产品 = 内嵌权重再分发，NC 直接禁止。风险 🔴（若只当本地工具给医生个人使用，NC 的"非商业目的"解释空间也极小，因为机构使用普遍被认定为商业使用）。

### 2.5 IndexTTS（1.5 与 2 的差异）

- GitHub index-tts/index-tts 当前 LICENSE：**bilibili Model Use License Agreement**（GitHub license API：key=other/NOASSERTION），协议 1.4 条定义 Model = "bilibili indextts2"。
  - https://github.com/index-tts/index-tts/blob/main/LICENSE （api.github.com/repos/index-tts/index-tts/license 解码核对，访问 2026-11-14）
- IndexTTS-2 权重页（IndexTeam/IndexTTS-2）：**无 license 标签**；仓库含 LICENSE.txt 与 LICENSE_ZH.txt，内容为同一 bilibili 协议（已全文读取英文版）。
  - https://huggingface.co/IndexTeam/IndexTTS-2 （访问 2026-11-14）
- **IndexTTS-1.5 权重页**（IndexTeam/IndexTTS-1.5）：HF cardData `"license": "apache-2.0"`（2025-05-14 lastModified）。
  - https://huggingface.co/IndexTeam/IndexTTS-1.5 （访问 2026-11-14）
- bilibili 协议关键条款（原文摘录）：
  - 2.2（商用门槛）："your or any of your Affiliates' products or services had more than 100 million monthly active users ... or ... annual revenue ... exceeded RMB 1 billion, You must request a separated license from us"（即 1 亿 MAU / 10 亿元年收入以下免费可用，超限需单独授权）；
  - 3.4c（不得喂养他人模型）："You may not Use the bilibili indextts2 or any Derivative Work to improve any AI model, except for the bilibili indextts2 itself, its Derivative Works, or non-commercial AI models."；
  - 4.2（高风险禁用）：不得部署于 "medical diagnosis, autonomous driving, military applications, critical-infrastructure control, large-scale biometric surveillance, or automated decision-making"；
  - 4.1a（再分发声明义务）：分发衍生品必须声明"Any modifications made to the original model in this Derivative Work are not endorsed, warranted, or guaranteed by the original right-holder..."；
  - 5.1：违约即撤回授权并要求删除；6：中国法律 + 上海仲裁；中英冲突以中文版为准。
- 审计结论：
  - **IndexTTS-2 对 RE.0 是硬伤**：4.2 条点名 "medical diagnosis"——医学 AI 助手属于被明确列出的高风险禁用场景（协议允许自行完成合规后部署，但把合规举证责任全部压给使用方，且 RE.0 若商用即触碰 3.4c 之外的另一重风险）→ 🔴。
  - IndexTTS-1.5：HF 标 Apache-2.0，但 GitHub 仓库 LICENSE 已整体替换为 bilibili 协议（针对 indextts2），两者时间线不一致；1.5 权重若选用，需在采购留档中固化 HF 页面快照与下载记录 → 🟠。

### 2.6 ChatTTS（2noise，顺带）

- **AGPL-3.0**（api.github.com/repos/2noise/ChatTTS → license=AGPL-3.0）。 https://github.com/2noise/ChatTTS （访问 2026-11-14）
- AGPL 可商用，但作为服务被网络调用时须提供对应源码（第 13 条），对闭源商业产品的工程与法务成本高 → 🟠。权重未单独披露训练数据。

### 2.7 GPT-SoVITS（RVC-Boss）

- 代码 LICENSE：**MIT**（GitHub license API 解码全文核对：标准 MIT 文本，"Copyright (c) 2024 RVC-Boss"，**无任何超出标准 MIT 模板的附加条款**）。 https://github.com/RVC-Boss/GPT-SoVITS/blob/main/LICENSE （访问 2026-11-14）
- 附加条款排查（为回答"MIT + 附加条款"）：
  - 当前 main 分支 README.md 与 docs/cn/README.md：**均无**"免责声明/Disclaimer/使用限制"章节（base64 解码全文检索确认）；
  - 历史 tag `20240821v2` 的 README.md：同样无该章节；
  - 提交历史搜索（api.github.com/search/commits?q=repo:RVC-Boss/GPT-SoVITS+disclaimer）：0 结果；
  - **声音克隆限制实际存在于 WebUI 界面文案**（tools/i18n/locale/zh_CN.json，base64 解码检索）：
    - "如果Clone/模仿的声音未被本人授权或出于盈利目的，请不要使用……请自行解决之后的使用问题。"（句尾部分以界面截断为准）
    - "请确保您拥有使用此模型和声音训练数据的授权。该模型用于合法目的。"
    - "已知模型可能产生模仿声音。"
- 权重：HF lj1995/GPT-SoVITS 标签 `license:mit`。 https://huggingface.co/lj1995/GPT-SoVITS （访问 2026-11-14）
- 审计结论：MIT + 权重 MIT，再分发/商用无附加法律义务；克隆授权合规由使用方承担（UI 文案即其全部"条款"载体）→ 🟢。

### 2.8 VoxCPM fork 说明

shermankx/python-openbm-voxcpm 映射到上游 OpenBMB/VoxCPM（任务给定）；fork 继承 Apache-2.0，上游核验（§2.1）适用。未发现 fork 侧独立许可文件差异。

---

## 3. 数据集许可证速查表

| 数据集 | 官方页 | 许可证（原文关键句） | 商用 | 被哪些候选使用 |
|--------|--------|----------------------|------|----------------|
| **Emilia / Emilia-Large**（amphion/Emilia-Dataset） | https://huggingface.co/datasets/amphion/Emilia-Dataset | ⚠️ HF 仓库 tag 写 `cc-by-4.0`，但 README Terms of Access 原文："The researcher shall use the Emilia dataset under the **CC-BY-NC license** and the Emilia-YODAS dataset under the CC-BY license."；Notes 原文："Users are permitted to use Emilia dataset **only for non-commercial purposes** under the `CC BY-NC-4.0` license."；"Emilia does not own the copyright to the audio files" | ❌ Emilia 主体（101.7k h，中文 49.9k h）NC；✅ Emilia-YODAS（113.9k h）CC-BY-4.0，但中文仅 0.3k h | Spark-TTS、ZipVoice（权重因此 NC）；gated=auto 需签 Terms of Access（含无偿赔偿作者条款，作者可随时终止访问） |
| **AISHELL-3**（OpenSLR SLR93） | https://www.openslr.org/93 | 原文："License: Apache License v.2.0"；218 说话人 / 约 85h / 88,035 条 | ✅ 可商用（Apache 义务：保留许可声明） | sherpa vits-icefall-zh-aishell3；piper 社区音色 zh_CN-huilin。**未见任何候选声明 kokoro/melo 使用了 aishell3** |
| **aidatatang_200zh**（OpenSLR SLR62） | https://openslr.org/62/ | OpenSLR 收录标注为 Apache-2.0；**2026-11-14 实测页面已返回 "Resource not found: 62"（下架）**，许可结论依赖收录快照，引用需谨慎 | ✅（据 Apache-2.0） | 未发现本清单候选明确使用 |
| **WenetSpeech** | https://wenet.org.cn/WenetSpeech/ | 官方页原文："The WenetSpeech dataset is available to download for **non-commercial purposes** under a Creative Commons Attribution 4.0 International License. WenetSpeech doesn't own the copyright of the audios..."——即 **CC-BY-4.0 + 官方声明的非商用用途限制**，音频版权归原始视频/音频所有者 | ❌（官方限定非商用） | WenetSpeech4TTS（ZipVoice 训练数据上游） |
| **DataBaker 免费中文女声（"Baker"）** | https://en.data-baker.com/datasets/freeDatasets/ | sherpa 官方文档转述原文："The dataset is for `non-commercial` use only." | ❌ | matcha-icefall-zh-baker |
| **HuaYan_TTS（PlayVoice）** | https://github.com/PlayVoice/HuaYan_TTS （2026-11-14 已 404） | piper 官方 MODEL_CARD 数据集 License 字段 = **"Unknown"** | ❓无法确认 | piper zh_CN-huayan（x_low/medium） |
| **龙猫数据 LongMaoData（中文 100 人）** | https://www.longmaosoft.com/ | Kokoro v1.1-zh 模型卡原文："freely and permissively granted to us"（对 hexgrad 的授权；对外以 Apache-2.0 权重发布） | ✅（权重层） | kokoro v1.1-zh 的全部 zf_*/zm_* 音色 |

> 结论：Emilia 与 WenetSpeech 的"标签 vs 正文不一致"是本清单最大的数据许可陷阱；任何声明"基于 Emilia/WenetSpeech4TTS 训练"的权重都应默认 NC。

---

## 4. 社区真实 CPU / Windows 证据表

> 访问日期均为 2026-11-14；issue 内容经 GitHub API 读取原文核实（搜索摘要与原文不符处以原文为准）。

### 4.1 sherpa-onnx（运行时/中文模型）

| # | 来源（URL） | 内容摘要 | 关键数字 | 日期 |
|---|-------------|----------|----------|------|
| E1 | 官方 RTF 基准页 https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/rtf.html （源：api.github.com k2-fsa/sherpa docs/source/onnx/tts/pretrained_models/rtf.rst） | Raspberry Pi 4（4 核 A72，弱 ARM）官方实测，1/2/3/4 线程 RTF | **vits-melo-tts-zh_en：6.727→2.518（4 线程），163MB；matcha-icefall-zh-baker：0.892→0.391，73MB；vits-zh-aishell3：0.365→0.156，30MB；kokoro-multi-lang-v1_0：7.635→3.191，311MB；kokoro-en-v0_19：6.629→2.774** | 页面为持续更新文档（读取于 2026-11-14） |
| E2 | https://github.com/k2-fsa/sherpa-onnx/issues/1939 | C#/.NET（WASAPI，Windows 音频路径）循环调用 VITS int8 推理内存持续增长；根因指向 ONNX Runtime memory pattern 优化对张量 shape 的缓存 | 初始 ~274MB → 首次推理后 341MB → 342MB → 343MB，**每次推理 +~1MB**；issue 仍 open | 2025-02-27 |
| E3 | https://github.com/k2-fsa/sherpa-onnx/issues/825 | 句子/标点后 5 秒以上停顿（en_GB amy 模型，sherpa-onnx 1.9.18） | 停顿 >5s/句；作者 12 天后自行关闭（completed） | 2024-05-01（closed 2024-05-13） |
| E4 | https://github.com/k2-fsa/sherpa-onnx/issues/2820 | 低端 Android 初始化+合成慢；社区建议增大线程数显著提速 | 定性 | 2025-11 |
| E5 | https://github.com/k2-fsa/sherpa-onnx/issues/3498 | 手机持续 CPU 推理发热；结论为 int8 量化模型最有效 | 定性 | 2026-04 |
| E6 | https://github.com/k2-fsa/sherpa-onnx/issues/1081 | OfflineTts 实例化+generate 内存问题报告（早期） | 定性 | 2024-07 |

### 4.2 melo-tts（Windows 安装与 CPU 速度）

| # | 来源 | 内容摘要 | 关键数字 | 日期 |
|---|------|----------|----------|------|
| E7 | MeloTTS 官方安装文档 https://github.com/myshell-ai/MeloTTS/blob/main/docs/install.md | 官方建议 **Windows 用户走 Docker** 以规避依赖问题 | 定性 | 文档现行版 |
| E8 | https://github.com/myshell-ai/MeloTTS/issues/154 | 冷启动/重复加载：单词与长句耗时几乎相同，疑每句重复搬运张量/清缓存 | 无具体毫秒数（作者描述"INSTANT vs short lag"）；open | 2024-06-24 |
| E9 | https://github.com/myshell-ai/MeloTTS/issues/238 | ARM 平台无硬件加速 TODO；社区反馈边缘设备 RTF≈2（约 50% CPU 占用） | RTF ~2.0（ARM，社区报告） | 2025-01-21（open） |
| E10 | sherpa RTF 表（同 E1） | melo-zh_en 在弱 CPU 上 RTF 2.5（4 线程）～6.7（1 线程） | 见 E1 | 同 E1 |

### 4.3 kokoro 中文质量

| # | 来源 | 内容摘要 | 关键点 | 日期 |
|---|------|----------|--------|------|
| E11 | https://github.com/hexgrad/kokoro/issues/238 | 中英混合句子识别/合成表现差，有时完全失败 | 定性 | issue 页 |
| E12 | https://github.com/Blaizzy/mlx-audio/issues/226 | v1.0 对中英数字混排差；v1.1-zh 明显改善（中文专项训练） | 定性 | issue 页 |
| E13 | https://github.com/hexgrad/kokoro（/v1/audio/speech zh 报错路径） | espeak 后端不支持 zh：`RuntimeError: language "zh" is not supported by the espeak backend`——必须走 misaki[zh] G2P | 报错原文 | issue 页 |
| E14 | https://github.com/PierrunoYT/Kokoro-TTS-Local/blob/master/CHINESE_TTS_GUIDE.md | 发音差的主因是误用 espeak 音素化器；misaki zh 才处理多音字/变调 | 定性 | 现行文档 |

### 4.4 CosyVoice（CPU 速度与 Windows pynini）

| # | 来源 | 内容摘要 | 关键数字 | 日期 |
|---|------|----------|----------|------|
| E15 | https://github.com/FunAudioLLM/CosyVoice/issues/1262 | "The inference speed is too slow"：RTX 4080 与 5090（Linux）RTF 几乎相同；GPU 利用率 <50%；TRT/JIT 已开；最终被 stale-bot 关闭 | **RTF≈0.7（两张旗舰 GPU 同速）**；GPU util <50% | 2025-05-05（closed stale 2026-10-09） |
| E16 | https://github.com/FunAudioLLM/CosyVoice/issues/49 | RTX 4090 (24GB) 上 CosyVoice-300M-SFT 推理非常慢 | 定性 | 2024-07 |
| E17 | https://github.com/FunAudioLLM/CosyVoice/issues/233 | V100 部署咨询：RTF≈0.5，最大并发 ~2 | RTF≈0.5 @V100；并发≈2 | 2024 |
| E18 | HuggingFace transformers 仓库 CPU 推理讨论（2024-11） | CosyVoice 微调版在 CPU 上生成一次耗时 7 分 40 秒 | **CPU：7min40s/次** | 2024-11 |
| E19 | Windows pynini：官方不支持 pip 直装；社区通行解法 `conda install -c conda-forge pynini=2.1.6`；社区 Windows 移植 https://github.com/sdbds/CosyVoice-for-windows | Windows 上 pynini/WeTextProcessing 构建失败是普遍阻塞 | 定性 | 持续 |

### 4.5 VoxCPM

| # | 来源 | 内容摘要 | 关键数字 | 日期 |
|---|------|----------|----------|------|
| E20 | https://github.com/OpenBMB/VoxCPM/issues/67 | "模型推理占用内存情况"：0.5B 推理内存疑 22GB → 维护者澄清 | 4090 上 30s 语音显存 <5GB；**Mac M4（MPS/CPU）：9.5 帧/秒 < 实时所需 12.5 帧/秒；26s 音频耗时 ~32s（RTF≈1.2-1.3）**；无 CUDA 时降噪模型回退 CPU 拖慢整体；流式段间停顿；closed 2025-10-27 | 2025-10-14 |
| E21 | https://github.com/bluryar/VoxCPM.cpp （README 基准表） | GGML C++ CPU 引擎实测：i5-12600K 8 线程 | **voxcpm-0.5b 最优 Q4_K 完整管线 RTF 3.609**；Q8_0 3.873；F16 4.086；F32 5.260；voxcpm1.5 最优 4.291——CPU 上远不能实时 | 现行 |
| E22 | https://github.com/OpenBMB/VoxCPM/issues/9 | 官方 RTF 口径：timesteps=10，默认 torch.compile；编译失败/禁用会显著变慢 | RTF 0.17 为 RTX 4090 | 2025 |
| E23 | https://github.com/OpenBMB/VoxCPM/issues/194 | 社区 VoxCPM.cpp（GGUF/量化）立项本身即证明 PyTorch CPU 慢 | 定性 | issue 页 |

### 4.6 Spark-TTS

| # | 来源 | 内容摘要 | 关键数字 | 日期 |
|---|------|----------|----------|------|
| E24 | https://github.com/SparkAudio/Spark-TTS/issues/78 | "[Question] How fast is inference supposed to be?"：RTX 4090 上 42 词→约 15s 音频耗时 25-30s；评论确认"慢于实时"、比 Kokoro 慢 | **RTF≈1.7-2.0（RTX 4090）**；open | 2025-03-10 |
| E25 | https://github.com/SparkAudio/Spark-TTS/issues/7 | 用户质疑宣传 RTF 0.025 无法达到；并提到在等 sherpa-onnx 支持 | 宣称 0.025 vs 实际远差 | 2025 |
| E26 | https://github.com/SparkAudio/Spark-TTS/issues/49 | "Most voices need to be sped up when it clones."：克隆语速偏慢、缺控制参数（0 评论，open）——⚠️ 注意：部分搜索摘要将此 issue 误标为"4 核 CPU 10 倍实时"，原文并无该内容，已以原文纠正 | 定性 | 2025-03-09 |

### 4.7 Windows 常驻进程内存泄漏类

| # | 来源 | 内容摘要 | 关键数字 | 日期 |
|---|------|----------|----------|------|
| E2（同上） | sherpa-onnx #1939 | Windows C#/WASAPI 长驻循环推理内存线性增长（ONNX Runtime shape 缓存） | +~1MB/次推理；open | 2025-02-27 |
| E6（同上） | sherpa-onnx #1081 | OfflineTts 生命周期内存问题 | 定性 | 2024-07 |
| — | 结论 | 未发现 Kokoro/CosyVoice/VoxCPM 官方仓库有"Windows 常驻进程内存泄漏"专项 issue；sherpa-onnx #1939 是唯一带数字的 Windows 相关内存增长证据（量级小、可解释、非崩溃型） | — | — |

---

## 5. 汇总判定

### 5.1 许可证最干净的 3 个候选
1. **sherpa-onnx + kokoro-multi-lang-v1_1（hexgrad/Kokoro-82M-v1.1-zh）**：运行时 Apache-2.0 + 权重 Apache-2.0 + 中文音色来自龙猫数据授权（官方模型卡明示）+ 音色随权重分发 → 全链可商用、可再分发，无 NC、无传染、无 Unknown。唯一注意点：misaki zh G2P 正确配置（§4.3）。
2. **sherpa-onnx + vits-melo-tts-zh_en**：运行时 Apache-2.0 + MeloTTS MIT（明文"free for both commercial and non-commercial use"）。弱点：训练数据未披露（数据链不透明），以及弱 CPU 上 RTF 2.5（4 线程）。
3. **GPT-SoVITS**：代码与权重双 MIT，无附加条款（附加条款排查为空，克隆限制仅为 UI 文案）。弱点：非 onnx 一键部署、CPU 实时性依赖社区优化，且克隆合规自担。

（次干净：VoxCPM——双 Apache-2.0，但模型卡有"仅研发用途"软警告 + CPU RTF 3.6+；vits-zh-aishell3——数据 Apache-2.0 但音色库老、质量一般。）

### 5.2 许可证最危险的 3 个候选
1. **IndexTTS-2**：bilibili 自定义协议（NOASSERTION），明文将 "medical diagnosis" 列入禁止高风险场景；禁止用其改进其他商业 AI 模型；违约撤回授权 + 中国法/上海仲裁——对医学 AI 产品是结构性冲突。
2. **Spark-TTS**：代码 Apache-2.0 的表象下，权重 Spark-TTS-0.5B = CC-BY-NC-SA-4.0（HF cardData 原文），商业产品内嵌权重即违规；上游数据 Emilia 亦为 NC。
3. **matcha-icefall-zh-baker 与 zipvoice（并列）**：matcha 训练数据 DataBaker 官方明示 non-commercial only（sherpa 文档原文警示）；zipvoice 预训练权重 CC-BY-NC（模型卡原文），且其数据链（Emilia/WenetSpeech4TTS）全是 NC——两者都是"Apache 仓库里的 NC 权重"陷阱。

（另记：piper zh_CN-huayan-medium 数据集 License=Unknown，权重 MIT 但商用尽调无法闭环 → 🟠；ChatTTS AGPL 传染 → 🟠；IndexTTS-1.5 存在 HF 标签与仓库协议不一致的留档风险 → 🟠。）

### 5.3 CPU 性能最可信的 3 条社区证据
1. **sherpa-onnx 官方 RTF 基准（E1）**：同一弱 CPU（RPi4）同口径对比——matcha-zh-baker 0.391（4 线程）< aishell3 0.156（4 线程，最快）< melo-zh_en 2.518 < kokoro-v1_0 3.191。这是唯一官方、同机、多线程受控的中文模型对比数据（但为 ARM）。
2. **VoxCPM 双源交叉验证（E20+E21）**：维护者在 issue #67 确认 M4 上 9.5 帧/秒（实时需 12.5）→ RTF≈1.3；独立 GGML 引擎在 i5-12600K 8 线程上 0.5B 最优 RTF 3.609。两处独立来源一致表明 VoxCPM CPU 无法实时。
3. **CosyVoice #1262（E15）**：连 RTX 4080/5090 都只有 RTF≈0.7（GPU 利用率 <50%，架构瓶颈）——推断 CPU 更是分钟级（与 E18 的 CPU 7min40s 互相印证），"CosyVoice CPU 优先"可判定不可行。

（旁证：Spark-TTS #78 显示 4090 上 RTF≈1.7-2.0，比 CosyVoice 还慢，CPU 场景直接出局。）

### 5.4 对 RE.0 M1 的直接建议（供架构决策）
- 许可证维度下，CPU/Windows 优先的安全集 = **sherpa-onnx 运行时 + [kokoro-multi-lang-v1_1 或 vits-melo-tts-zh_en] 权重**（均为 Apache/MIT、离线、可内嵌分发）；若追求最低 RTF 可加测 vits-zh-aishell3（数据 Apache-2.0）。
- 明确排除：Spark-TTS、ZipVoice、matcha-icefall-zh-baker（NC）；IndexTTS-2（医疗禁用条款）；piper-huayan 仅在完成 HuaYan 数据许可尽调后才可考虑。
- IndexTTS-1.5 若入围，必须固化"HF 页面快照 + 权重哈希 + 下载日期"留档以对冲协议变更风险。
- Windows 常驻进程需为 sherpa-onnx 预留内存观测点（E2：+~1MB/次推理，量级小但应设阈值告警），并优先 int8 量化模型（E5）。
- 模型卡软警告（VoxCPM）与克隆授权（所有零样本克隆模型）须在产品合规清单中登记。

---

## 附：本次核验的完整 URL 清单（访问日期均为 2026-11-14）

**GitHub LICENSE / 仓库元数据**
1. https://github.com/OpenBMB/VoxCPM/blob/main/LICENSE
2. https://github.com/FunAudioLLM/CosyVoice/blob/main/LICENSE
3. https://github.com/k2-fsa/sherpa-onnx （api.github.com 元数据）
4. https://github.com/SparkAudio/Spark-TTS （api.github.com 元数据）
5. https://github.com/index-tts/index-tts （api.github.com license API，bilibili 协议全文）
6. https://github.com/2noise/ChatTTS （api.github.com 元数据）
7. https://github.com/RVC-Boss/GPT-SoVITS （license API + main/docs/cn/20240821v2 README + tools/i18n/locale/zh_CN.json）
8. https://github.com/k2-fsa/ZipVoice （api.github.com 元数据 + readme）
9. https://github.com/myshell-ai/MeloTTS （api.github.com 元数据 + readme）
10. https://github.com/rhasspy/piper （VOICES.md）
11. https://github.com/PlayVoice/HuaYan_TTS （已 404）
12. https://github.com/bluryar/VoxCPM.cpp （readme 基准表）

**HuggingFace 模型卡/数据集**
13. https://huggingface.co/openbmb/VoxCPM-0.5B
14. https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B
15. https://huggingface.co/SparkAudio/Spark-TTS-0.5B
16. https://huggingface.co/IndexTeam/IndexTTS-1.5
17. https://huggingface.co/IndexTeam/IndexTTS-2 （含 LICENSE.txt 全文）
18. https://huggingface.co/hexgrad/Kokoro-82M
19. https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh
20. https://huggingface.co/csukuangfj/vits-melo-tts-zh_en
21. https://huggingface.co/k2-fsa/ZipVoice
22. https://huggingface.co/lj1995/GPT-SoVITS
23. https://huggingface.co/rhasspy/piper-voices/tree/v1.0.0/zh/zh_CN/huayan/medium （MODEL_CARD，经 hf-mirror.com 读取）
24. https://huggingface.co/datasets/amphion/Emilia-Dataset （README/ToA 全文）

**数据集官方页**
25. https://www.openslr.org/93 （AISHELL-3）
26. https://openslr.org/62/ （aidatatang_200zh；页面已下架）
27. https://wenet.org.cn/WenetSpeech/
28. https://en.data-baker.com/datasets/freeDatasets/ （经 sherpa matcha.rst 转引）

**sherpa 文档源（k2-fsa/sherpa，api.github.com）**
29. docs/source/onnx/tts/pretrained_models/{vits,matcha,kokoro,rtf}.rst

**社区证据 issues**：见 §4 各表行内 URL（#1939/#825/#1081/#2820/#3498、MeloTTS #154/#238、hexgrad/kokoro #238、CosyVoice #49/#233/#1262、VoxCPM #9/#67/#194、Spark-TTS #7/#49/#78）。
