# RE0-VOICE-M3 — Original Voice Profile（定版）

- 定版日期：2026-11-15；决策方式：**用户试听选定**（本任务唯一人工决策点，已闭环）
- 选定音色：**zf_046**（kokoro v1.1-zh sid=29，中低亲和女声，F0≈212Hz/普查口径，语速 4.11 字/秒）

## 1. 选择记录

- 候选集：11 个 kokoro 中文候选（6 亲和女声簇 + 2 中低女声 + 3 男声）+ melo 对照，试听页 `experiments/voice_tts/samples/m3/index.html`（74 段，HTTP :8945）。
- 用户决策："我选择 zf_046"（2026-11-15，试听页 8 号）。
- 身份验证（防标签漂移）：以试听页音频为准而非名字标签——用 Provider（读 profile 默认 sid）对同文本生成并与试听页文件做波形比对：vs 29_zf_046 相关性 **0.606**（同声音），vs zf_047 仅 -0.065（不同声音）→ **用户听到的与生产默认是同一条声音，确证**。

## 2. 资产与许可链

| 层 | 内容 | 许可 |
|---|---|---|
| 运行时 | sherpa-onnx 2.0.1 | Apache-2.0 |
| 模型权重 | hexgrad/Kokoro-82M-v1.1-zh（model.int8.onnx） | Apache-2.0 |
| 音色数据 | zf_046 来自 LongMaoData（龙猫数据）100 人专业中文集 | 官方模型卡明示 "freely and permissively granted"，可商用可再分发 |
| 记录 | docs/architecture/RE0-VOICE-M1-ONLINE-RESEARCH.md + voice_m1_research/04 | 2026-11-14 访问核验 |

- 未克隆任何真人声音；音色=许可库内听感选型，RE.0 以此作为自己的声音身份（诚实口径：授权公模音色选型，非人工合成新音色；v2 全自研音色线见 M1 §4）。

## 3. Profile 文件与替换

- `src/voice/voice_profile.json`：`voice_id=29`、引擎、许可链、试听记录、替换指引。
- 引擎默认音色即读此文件（`engine_kokoro._default_voice_id()`，缺失回退 3）。
- **换声音**：改 json 的 `voice_id`（kokoro sid 3-102，zf_*=女 zm_*=男）→ 重启 Provider 即生效；`RE0_VOICE_VOICE_ID` 环境变量仍可运行时覆盖。

## 4. 语气参数（M6 联动）

zf_046 属中低音区，与 M6 映射天然契合：concerned/sad → 0.92x 慢速更沉稳，serious → reminder 风格；医学提醒保持标准语速与专业表达，不因音色削弱。
