# RE0-VOICE-M0-AUDIT — Voice System 只读资产审计

- 任务：RE0-VOICE-SYSTEM-LOW-VRAM-AUTONOMOUS-001 · M0
- 日期：2026-11-14（全部信息当日实测）
- 审计方式：只读（git / netstat / PowerShell CIM / curl / 文件读取），零修改
- 基线：`68ec5f0` @ `feature/v5-ui-morphicons-001`，工作区 **27 处未提交改动**（上一任务 RE0-AI-AVATAR 交付物待审 + `app.py`/`v5_agent_api.py`/`liquid.css` 修改）

## 1. Git 与并行工作线

- worktree 共 **22 个**（`git worktree list`），活跃分支多为 v5/char/character 线。
- 当前工作区未跟踪：`src/character/avatar/`（avatar 全系统）、`tests/test_avatar_*.py`、`docs/architecture/RE0-AI-AVATAR-M*.md`、`evals/avatar/`、`assets/`、`research/ui_morphicons/` 等 —— **均为其他交付的待审产物，语音任务不得覆盖/清理**。
- 隔离目录惯例：根目录存在 `m2_isolated/ m3_security/ m3b_isolated/ m3c_isolated/ m3d_audit/ m4a_isolated/`——本项目"独立隔离实验目录"有先例，Voice 实验沿用 `experiments/voice_tts/`。

## 2. 系统资源基线（实测）

| 项 | 值 |
|---|---|
| CPU | Intel i7-14650HX，16C/24T |
| RAM | 31.7 GB 总量；**实测空闲仅 8.4~8.6 GB** |
| GPU | RTX 5060 Laptop 8151 MiB；**实测已用 7009 MiB、空闲 802 MiB**（4B NF4 常驻） |
| 磁盘 | D: 空闲 454 GB；C: 空闲 53 GB（**HF 缓存必须重定向 D 盘**） |

结论：GPU 仅剩 ~0.8GB，TTS 默认 CPU 的硬约束不是纸面要求而是当前现实；CPU TTS 也必须控制内存峰值（空闲 RAM 有限）。

## 3. 现有语音/音频能力（关键结论：零 TTS）

- `src/` 全树无任何真实 TTS/ASR。无 onnxruntime、无 sounddevice/soundfile/pyaudio/librosa。
- `src/character/avatar/speech.py`（92 行）：`text_to_visemes()` 文本节拍近似口型，模块头**诚实声明**：
  - "RE.0 当前没有 TTS/语音系统"；本函数是文本节拍近似，**非音素级同步**；
  - 预留升级路径："当 RE.0 未来接入真实 TTS 音频时，应改用**振幅驱动（渲染端 AnalyserNode RMS → mouthOpen）**或 TTS 音素时间信息，届时本函数降级为兜底"。
  - VISEME_IDS = `silent/small_open/mid_open/wide_open/round`（5 态）。
- 渲染端另支持浏览器 speechSynthesis 词边界驱动（同为近似，非主链路）。
- **【重要修正，M0 复核发现】渲染端振幅口型已经存在**：`D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\control-poc\ruic2d-lab\public\avatar-control.js` 实装了
  `ampStart({src})`（MediaElementSource → AnalyserNode(512) → RMS×6 → mouthOpen，**静默分析不接 destination，不出声**）/ `ampStop` / `speak` / `speakStop` + kebab 别名；
  M4 报告实证打断 352ms 内全静默。页面内含 WebAudio 保活（60Hz 增益 0.001 振荡器，防隐藏冻结）与 rAF 隐藏态垫片。
  ⇒ **M7 不是从零建振幅口型，而是接通"声音输出通道"**：渲染端为静默分析时钟，实际出声由 UI 侧播放（lab 文件零改动，尊重其他任务交付边界）。

## 4. Character / Avatar 系统集成面（M4/M6/M7 挂载点）

`src/character/avatar/`（14 文件共 1867 行，未提交待审）：

| 模块 | 职责 |
|---|---|
| `integration.py` | 组合根：`attach_avatar_runtime(service, adapters)`（`app.py:147-148` 调用）；chat 双钩子 `notify_chat_input`（`v5_agent_api.py:409`）/ `notify_chat_answered`（`v5_agent_api.py:472`）；`RE0_AVATAR_DISABLE=1` 静默降级 |
| `brain.py` | AvatarBrain：经 `HttpVLMClient(127.0.0.1:8010)` 调真实 4B 出角色决策；校验+安全默认 neutral；铁律：禁止伪造模型输出 |
| `composer.py` | ACP 合成；`OVERRIDE_FRESH_S=20`：模型输出仅 20s 新鲜期覆盖层，**权威状态永远来自 CharacterManager（C1）** |
| `bridge_map.py` | ACP→桥命令差分去重（桥是串行队列，防打爆）；能力协商降级表 |
| `transport.py` | `BridgeTransport` FIFO 串行泵 → `http://127.0.0.1:8797/__bridge`，timeout 120s |
| `speech.py` | 文本节拍口型（见 §3） |
| `manifest.py`/`manifests/` | 能力协商（bundled: `ruic2d_p01_kujira.json`） |
| `protocol.py` | ACP 结构 + `ACP_EMOTIONS` 白名单 |

铁律（沿用）：C1 权威状态来自真实事件；C3 **Character 只加适配器禁重写**；桥 FIFO 串行。

## 5. RuiC-2D 渲染器（仓库外，只读）

- 位置：**`D:\RuiC2D_ABTEST`**（`node server.mjs`，`YOUXING_PORT` 控制；RE.0 当前实例绑 **8797**，历史默认 8796；当前两个 node 实例 8796/8797 都活着）。
- 公模资产：`p01.livliv`（Kujira，v4 ZIP：model.json + 41 分层贴图 + 24 图层分组）；表情 smile/shy/angry/sad（各带 talk 变体）；**口型 f0-f4** 与 VISEME_IDS 对齐。
- 桥操作面（`/__bridge/*` 已验证）：`setExpression / act / setParams / setAttention / neutral / resetAll / saveShot / status / getParams / mouthState`。
- 许可：CC BY-NC-SA，**禁 AI 训练**（原始工程 sha256 全 OK 零改动基线在档）。语音系统对形象资产零改动。

## 6. 4B 模型服务

- `scripts/vlm_service.py`（248 行，标准库 `ThreadingHTTPServer`）：端口 `RE0_VLM_PORT` 默认 **8010**（当前 PID 38508 以全局 Python 3.11.3 运行，非项目 venv）；模型 `D:\models\Qwen3-VL-4B-Instruct`；`RE0_VLM_QUANTIZE auto`（>6GiB 自动 NF4）。
- 与 Agent/Avatar 通过 `HttpVLMClient` HTTP 契约交互。M6 语气参数扩展将复用该链路（不新建第二套大脑）。

## 7. 医学深度学习模型

- `src/inference/predictor.py:95-129`：`load_model()` device 自动选 cuda，在**主 Flask 进程内按需加载**。
- 权重很小：`models/finetuned/{lower,upper}_unet_best.pth` 合计 44MB、`models/agent/jaw_classifier_latest.pth` 1.2MB（另有 `models/sft/` 549MB 为数据非权重）。
- **无全局 CUDA 锁**——显存竞争靠"语音默认 CPU + GPU 例外准入流程"规避（任务 §2.3），不引入锁机制改动。

## 8. 服务端 / 端口

- 主 Flask：`run.py` → port **8000**（依赖自检 + execv 自动切项目 venv；302→V5）。`app.py` 1561 行 31 路由；`v5_agent_api.py` 735 行（`/api/v5/chat`、sessions、plans、capabilities、health、stats、startup、`/v5/*` 静态）。
- avatar 相关端点：`/api/v5/character`（GET，含 avatar 快照）、`/api/v5/character/avatar/reset|switch|test`。
- 当前监听：8000（Flask 主）、8010（4B）、8796/8797（node 渲染器双实例——历史坑"双实例竞争队列"已清，**语音命令只走 8797**）。
- 已知坑（记忆）：8000/8124/8125/8126 曾被旧进程占用；UI 验证选空闲端口（8931 占、8944 可用）。

## 9. Python 环境与依赖

| 环境 | 内容 |
|---|---|
| 项目 venv `D:\RE.0\.venv` | Python 3.11.3；torch 2.11.0+cu128（**sm_120 兼容**）、Flask 3.1.3、numpy 2.4.6、scipy 1.17.1、trimesh/pydantic/mcp |
| 全局 Python 3.11.3 | 亦有 torch 2.11.0+cu128（4B 服务用全局解释器跑） |
| VLM spike | `D:\RE.0_vlm_spike\.venv`（transformers/bitsandbytes，由 run.py 独立拉起） |
| 渲染 venv | `D:\RE.0_agent\.venv`（pyvista/vtk） |

结论：**主 venv 无任何音频/ONNX 依赖**。Voice 依赖走独立 venv（同 VLM spike 隔离模式），不污染主环境。

## 10. 前端

- `src/ui/v5/`：index.html + pages/ 17 页（agent/workbench/character/avatar/settings 等）+ js/ + css/（liquid.css 灵动岛）。
- `avatar.html`（120 行）：iframe 嵌 `http://127.0.0.1:8797/avatar-control.html`（跨域 8000→8797，命令走服务端通道）；**当前无任何音频钩子**（无 Audio/AnalyserNode）。
- 文本交互优先原则（任务 §11）：语音 UI 是增强层，不是依赖项。

## 11. 测试体系

- `tests/`：`test_avatar_brain.py / test_avatar_speech.py / test_avatar_system.py`（未提交，上一任务产物）——命名/组织范式可直接仿照为 `test_voice_*.py`。
- 外部验收矩阵 A-L 十二项范式（M0-M10 avatar 任务）沿用。

## 12. TTS 集成蓝图（M0 审计结论）

| 里程碑 | 挂载点 |
|---|---|
| M4 Provider | 独立进程 + 独立 venv（仿 `vlm_service.py` 模式），`RE0_VLM_PORT` 式环境变量控制，默认 CPU |
| M5 Audio Runtime | `src/voice/` 新模块（主进程控制面 + 独立进程音频面评估）；队列/打断/过期清理 |
| M6 情绪语气 | 复用 `notify_chat_input/answered` + AvatarBrain 决策；emotion/speed/emphasis 白名单进 ACP 扩展字段 |
| M7 口型 | **渲染端 AnalyserNode RMS → mouthOpen**（speech.py 预留方案）+ `mouthState` 桥 op；文本节拍保留为兜底；振幅流经桥前必须节流/分帧（FIFO 串行约束） |
| M8 UI | `settings.html`/`workbench.html` 增语音面板 + `/api/v5/voice/*` 端点组；`RE0_VOICE_DISABLE=1` 全局降级 |

## 13. 风险与已知坑（继承）

1. **IAB/隐藏面板 rAF 暂停**：后台标签 rAF 停摆 → 渲染端驱动的一切动画冻结；Electron 隐藏冻结 renderer 的既有破解 = WebAudio 保活。语音口型播放必须用 WebAudio 路径。
2. **桥 FIFO 串行 + 120s 超时**：振幅流不能逐帧下发，需服务端预分块（如 50-100ms 桶）。
3. **双渲染实例**：只对 8797 下发。
4. **命名漂移**：模块命名统一 `voice` 前缀、报告统一 RE0-VOICE-*。
5. **GPU 显存现实**：常驻只剩 802MB；GPU 例外实验前必须先测量 4B 当前真实占用曲线，实验后完整还原。
6. **不覆盖未提交代码**：27 处改动均为他人/前序任务待审产物；语音新代码全部落新文件，`app.py`/`v5_agent_api.py` 只做最小追加式挂载。

## 14. 能力清单：已实现 / 仅接口 / 实验残留

- 已实现：Character 状态机、avatar 决策链（4B→ACP→桥）、文本节拍口型、**渲染端振幅口型分析（ampStart/ampStop，M4 已实证）**、角色切换白名单、灵动岛、SPA 前端。
- 仅接口/预留：真实音频输出通道（渲染端 ampStart 刻意静默，出声通道待语音任务设计）、mouthState 桥 op（状态查询，M7 实证）。
- 不存在：一切 TTS/音频播放/录音能力（语音任务从零建；渲染端播放分析已就绪 = 省去整段 M7 工程）。
