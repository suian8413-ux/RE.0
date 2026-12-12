# RE0-VOICE-M2 — 本机统一 TTS 实验结果与选型

- 日期：2026-11-14；机器：i7-14650HX（16C/24T）/ 31.7GB RAM / RTX 5060 8GB（显存全程零占用）
- 平台：`experiments/voice_tts/`（独立 venv，Python 3.11.3，sherpa-onnx 2.0.1 win_amd64 wheel 直装成功）
- 语料：`corpus/` 10 类（日常/角色/100字/500字/医学术语/FDI编号/数字单位/中英混合/播报/风险提醒）
- 诚实声明：以下全部为本机实测；社区/官方数据单独标注来源；失败与矛盾如实记录。

## 1. 许可证筛杀（详见 voice_m1_research/04-license-audit-and-community-evidence.md）

| 候选 | 判决 | 依据 |
|---|---|---|
| **kokoro v1.1-zh** | ✅ 入围 | 运行时+权重双 Apache-2.0；100 中文音色来自 LongMaoData 授权（官方模型卡明示 permissive） |
| **vits-melo-tts-zh_en** | ✅ 入围 | MIT（明文可商用）；训练数据未披露（留档风险） |
| matcha-icefall-zh-baker | ❌ 排除 | DataBaker 数据官方原文 non-commercial |
| zipvoice（已进 sherpa-onnx） | ❌ 排除 | 权重 CC-BY-NC |
| Spark-TTS | ❌ 排除 | 权重 CC-BY-NC-SA |
| IndexTTS-2 | ❌ 排除 | B站协议**明文禁止医疗诊断部署**（与 RE.0 直接冲突） |
| ChatTTS | ❌ 排除 | AGPL-3.0 |
| piper huayan | ❌ 排除 | 训练数据许可 Unknown |
| GPT-SoVITS | ⚠️ 备用 | 代码+权重 MIT；预训练底模许可未明确授予（调研B） |

## 2. 本机实测基准（bench_sherpa.py，全语料整卷口径）

| 引擎 | 配置 | RTF(整卷) | RAM峰值 | 加载 | CPU峰值 | 备注 |
|---|---|---|---|---|---|---|
| melo-zh_en fp32 | t2 | 2.26 | 1246MB | ~2.7s | 213% | 修正 num_threads 后 |
| melo-zh_en fp32 | t4 | **1.31** | 1246MB | ~2.7s | 419% | 线程甜点 |
| melo-zh_en fp32 | t8 | 1.63 | — | — | — | 线程过订阅反降 |
| kokoro v1.1-zh fp32 | t4 | **1.36** | 707MB | 1.6s | 431% | 全 10 卷语料 |
| kokoro 短句单发 | t4 | 0.36~0.48 | — | — | — | 普查 100 音色口径；与整卷矛盾，疑热节流/负载差异，M9 受控复测裁决 |

- 首句首段（generate_with_callback，daily 首句 5.3s 音频）：t4 实测 7.2s（RTF 1.36）→ 分句流式下首段延迟 = RTF × 首句音频时长，**短首句策略下预计 2~3s**（t4 fp32）。
- 结论：**fp32 两引擎均略慢于实时**；提速路径 = int8 量化（见 §4）+ 短首句流式。RAM 峰值均 <1.3GB，安全。

## 3. CPU 路线生态核验（调研A，voice_m1_research/01）

- sherpa-onnx 2.0.1（2026-10-26 发布）win_amd64 wheel 覆盖 cp37-cp315，Windows 零编译。
- RPi4 官方 RTF 口径（4 线程）：aishell3 0.156 / matcha 0.391 / melo 2.518 / kokoro-v1.0 3.191——与其实测倍率（RPi4≈本机 2×）基本吻合。
- 生成式 0.5B CPU 全部判死：VoxCPM RTF≈1.3-3.6（维护者确认）、CosyVoice 有 7min40s/次报告（调研B）。
- 观察名单：PocketTTS（Kyutai，MIT+CC-BY-4.0，CPU 6× 实时零样本克隆）——**无中文**，若出中文模型则为"原创音色 CPU 部署"最优解，季度复查。

## 4. kokoro int8 量化（官方 model.int8.onnx）

| 配置 | 整卷 RTF | RAM 峰值 | CPU 峰值 | 结论 |
|---|---|---|---|---|
| int8 t4 | **1.018**（fp32 1.357 → 提速 25%） | **521MB**（fp32 707 → 省 26%） | 425% | 生产配置 |
| int8 t8 | 1.409 / 1.347（反降，过订阅） | — | — | 否决，t4 甜点 |

- int8 单句 RTF 0.73~1.18；加载 1.5s。
- **生产定版：kokoro v1.1-zh int8 + t4**；M9 实测首段延迟 p50 1.39s / min 0.98s（目标 1.5s 达成）。
- 基准产物命名教训：fp32 与 int8 共用 `kokoro_t4_s1.0.json` 文件名发生覆盖；fp32 数字已录入 §2，int8 以本节为准。

## 5. 103 中文音色普查（m3_gen_candidates.py --survey，自相关 F0 + 语速）

- zf_*（女）55 个：F0 中位 265Hz（160~348）；zm_*（男）45 个：中位 162Hz（117~231）。
- 语速 3.4~5.2 字/秒（中位 4.3）——全部处于自然区间。
- 音高法选出试听短名单 11 个（6 女声簇 228-240Hz 亲和区 + 2 中低女声 + 3 男声）：
  zf_047 / zf_006 / zf_022 / zf_051 / zf_040 / zf_036 / zf_019 / zf_046 / zm_066 / zm_013 / zm_031
- sid→音色名为**排序假设**（103 文件=num_speakers 103，zf_* 产出中文女声实证）；试听以音频为准。

## 6. 选型结论（AI 自主决策）

1. **生产引擎：kokoro v1.1-zh**（sherpa-onnx CPU）——许可最干净、103 音色给 M3 足够选择面、RAM 最省（707MB vs 1246MB）；melo 为备用引擎（单音色、数据许可留档）。
2. **音色定版：M3 用户试听选定**（唯一人工决策点）——短名单 11 + melo 对照，试听页 `samples/m3/`。
3. **原创音色 v2 路线**（不阻塞 v1）：Qwen3-TTS-1.7B-VoiceDesign（2026 年初开源，Apache-2.0，文本描述造音色）一次性设计语料 → melo(VITS) 自训（MIT 代码，权重自训即自有）→ CPU 运行时闭环。前置条件：GPU 例外窗口（4B 常驻 7GB，需协调）+ 训练管线实验。瓶颈=VITS 训练工程量，列观察项。
4. GPU 例外结论：0.5B 生成式运行时全部不适合 8GB 共存场景（4B 7009MiB 常驻 + 医学模型）；**生产配置 CPU-only 定案**。

## 7. 测试条件覆盖（任务 §5.2）

- ✅ TTS 独立 CPU（本表全部数字）
- ⏳ 4B 正常运行 + CPU TTS：Provider 冒烟联测时补测（4B 现役运行中）
- ⏳ 医学模型 + CPU TTS / 双真实负载并发：M9 验收执行（需真实工作负载，不伪造）
