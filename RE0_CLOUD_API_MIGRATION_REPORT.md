# RE.0 第一阶段：AI 云端 API 接入与本地小模型退出 · 实施报告

- 日期：2026-12-14
- 基线：`6228220371d6554804bd67d35a3ff6ddfbddeaeb`
- 本阶段 HEAD：`7825259a6b2c114c8a214d58f134dbd641b9e43e`（已快进推送并复核 0/0）
- 快照：`D:/RE.0_snapshot_pre_cloud_api_2026-12-14/`（全量 bundle 141MB `bundle verify` 通过 + 未跟踪文件 + 状态清单）
- 状态口径：PASS / PARTIAL / NOT_VERIFIED；**无真实凭证不做真实 API 验收，不用 Mock 冒充**。

---

## 1. AI 模型与调用链审计（第一步，只读完成）

| 能力 | 现状模型/调用 | 证据 | 迁移方案 |
|---|---|---|---|
| 分割/网格质量 | 本地 3D U-Net，`models/finetuned/*.pth`（22MB×2），`torch/cuda` | `src/inference/predictor.py`、`src/train/` | **保留本地**（医学算法，非 LLM/VLM） |
| 中央决策 4B | Qwen3-VL-4B NF4，独立服务 8010，默认 `RE0_AGENT_BRAIN=off` | `src/agent/v5/brain/client.py:17,247`、`brain/engine.py:85-95` | 迁移到统一 API `brain.decide` 路由；本地回退保留 |
| 对话/路由/改写 | 规则路由 `route_rule` + 可选 VLM（8010 或进程内 2B） | `src/agent/chat/router.py`、`src/server/runtime.py:97-133` | 迁移到 `chat.reply` / `chat.route` 路由 |
| VLM 图像理解/QC | 拼图经 `{"type":"image","image":path}` 送入 VLM | `src/agent/vlm/prompts.py:188-199`、`evaluator.py:100-110` | 迁移到 `vlm.qc`/`vlm.describe`；**受隐私闸门约束** |
| Avatar 角色大脑 | `HttpVLMClient(127.0.0.1:8010)` | `src/character/avatar/integration.py:85-92` | 迁移到 `avatar.decide` 路由 |
| ASR 语音识别 | sherpa-onnx 本地独立服务 8021（`D:\RE.0_asr`） | `src/asr/service.py`、`src/server/asr_api.py` | **暂不迁移**：独立类型服务，503 诚实降级已可用 |
| TTS/口型 | 时间线近似（非音素同步），无独立云端 TTS 调用 | `src/character/avatar/adapter.py` | 暂不动（无本地模型可退） |
| 搜索/知识 | 自研 BM25 + 只读项目检索，无模型依赖 | `src/agent/retrieval/`、`src/agent/rag/` | 保持（非模型能力） |
| 密钥管理 | 迁移前无云端凭证；授权票据为会话派生，非 API Key | `src/agent/v5/authorization.py` | 新增：只从环境变量读取，配置只写变量名 |

**结论**：本地 LLM/VLM 集中在 `vlm_service.py`（transformers/accelerate/bitsandbytes，独立 venv）+ `qwen2vl.py` + 4 个消费点；医学 U-Net/CUDA 与之正交，必须保留。

## 2. 隐私与凭证审查（用户已决策）

- 患者影像外发：审计发现 QC 链路会把口扫拼图送入模型。**用户已授权"允许外发影像"**，并要求显式开关 + 审计；实现为：默认 `allow_external_patient_images=false`，需 `configs/ai_models.json` 或 `RE0_AI_ALLOW_EXTERNAL_IMAGES=1` 才放行；审计只记 task/是否含影像/决策/原因，**不记正文、路径、患者标识**（`src/aiapi/privacy.py`）。
- 凭证：环境中确认无云端 API Key。用户选择"先建基础设施，凭证后配"。本轮**真实 API 验收标记 NOT_VERIFIED**。

## 3. 统一 API 基础设施（已实施，PASS）

新增 `src/aiapi/`（仅标准库，无新依赖）：
- **多供应商**：`providers.py` 支持 `openai_compatible`（OpenAI/DeepSeek/Moonshot/通义兼容模式等）与 `anthropic`；`ProviderSpec` 独立启停、超时、重试上限。
- **密钥安全**：`config.py` 只存 `api_key_env`（环境变量名），密钥从 `os.environ` 读取；`configs/ai_models.json` 与 `*.key/*.pem` 已 gitignore；仓库内仅无密钥模板 `configs/ai_models.example.json`。
- **注册/路由**：`ModelSpec` 逻辑名 + 任务路由（`default`/`brain.decide`/`chat.route`/`chat.reply`/`vlm.qc`/`vlm.describe`/`avatar.decide`），业务不绑定供应商。
- **超时/重试/故障切换**：`client.py` 指数退避（±抖动，上限 8s），可重试错误才重试，逐模型切换；全部失败抛 `AIAllProvidersFailed`（携带真实尝试记录）。
- **用量统计**：`usage.py` 记录调用次数/token/延迟/费用（有单价才算，未知记 None **不编造**）到 `logs/aiapi/usage.jsonl`（gitignore）。
- **独立启停/测试**：`/api/v5/ai/status` 只读端点返回模式、provider 健康（`GET /models`）、配置与统计，**绝不回传密钥/正文/患者数据**；无需重启即可查看。

## 4. 逐步迁移（已接线，云端优先 + 本地回退）

| 消费点 | 改动 | 回退 |
|---|---|---|
| `src/server/runtime.py` 对话 VLM | `resolve_vlm_client(task="chat.reply")` | 无云端配置 → 原 HTTP/进程内 2B |
| `src/agent/v5/brain/client.py` 中央决策 | `resolve_vlm_client(task="brain.decide")` | 原 8010 HTTP |
| `src/character/avatar/integration.py` 角色大脑 | `resolve_vlm_client(task="avatar.decide")` | 原 8010 HTTP |
| `run.py` VLM 自启 | 云端可用时**不拉起本地 VLM 小模型**（退出第一步） | `RE0_AI_MODE=local` 强制本地 |

统一开关 `src/agent/vlm/cloud.py`：`RE0_AI_MODE=auto`（默认，云端优先）/`cloud`（强制，未配置直接报错）/`local`。**未删除任何模型文件或历史代码**。

## 5. 测试与验收（如实）

| 项目 | 结果 |
|---|---|
| 统一 API 单元测试（`tests/test_aiapi.py`，7 项） | **7/7 PASS**——仅验证协议/故障切换/统计/隐私闸门，注入假传输，**不是真实验收** |
| pytest 全量 | **458 项：457 PASS / 1 FAIL**（唯一失败为既有 `test_char_full_chain`，与迁移前一致，无新增失败） |
| Node 守卫（12 脚本） | 9 全绿 / 3 既有陈旧断言失败（DI-2、IA-13、UI-finalization），无新增失败 |
| `/api/v5/ai/status` 实测 | HTTP 200，`mode=auto`、`configured=false`、`privacy.allow_external_patient_images=false`（无 Key 时的诚实状态） |
| **真实云端 API 调用/工具链/多轮/业务链** | **NOT_VERIFIED**——无凭证，按用户决策延后；配置 Key 后必须单独执行，不得以本轮单测替代 |

## 6. 未执行 / 遗留（诚实登记）

1. **本地小模型退出尚未完成**：按任务书，须"迁移并验收成功后"才取消本地加载/启动、清理 GPU 部署依赖、删权重与历史代码。本轮只做到"云端可用时不拉起本地 VLM"，**权重、代码、venv 依赖全部保留**，快照可恢复。
2. **真实 API 验收**待凭证：需配置 `configs/ai_models.json`（复制 example，填 provider/base_url/model/key 环境变量名）+ 设置对应 Key，再跑真实调用/多轮/工具/业务链。
3. 患者影像外发虽已授权，仍默认关闭；开启前请确认目标供应商的数据处理合规与授权范围（责任边界在你方）。
4. ASR/TTS/BM25 按评估保持独立，未强行合并（符合任务书要求）。
5. 本轮**未**开展后续 8 项（病例实体/CBCT/多轮记忆/性能/Agent 增强/全系统验收/架构精简）——按任务书顺序，待 API 迁移验收后启动。

## 7. 下一步（等待指令）

配置真实凭证 → 执行真实 API 验收（含工具链、多轮、业务链、故障切换与成本核对）→ 验收通过后再执行本地小模型退出（停自动加载/清理 GPU 依赖/确认无引用后移除权重与历史代码，先快照）→ 再进入病例实体/CBCT 等后续阶段。
