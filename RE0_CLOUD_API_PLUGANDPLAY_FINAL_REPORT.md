# RE.0 云端 AI API 即插即用 · 最终实施与验收报告

- 日期：2026-12-14
- 起始 HEAD：`7825259a6b2c114c8a214d58f134dbd641b9e43e`
- 最终 HEAD：本报告提交后 commit（见 §7）
- 快照：`D:/RE.0_snapshot_pre_plugandplay_2026-12-14/`（全量 bundle 141MB `bundle verify` 通过）
- 口径：PASS / PARTIAL / NOT_VERIFIED；真实云端调用未执行（无凭证），不用 Mock 冒充。

---

## 1. 交付标准对照

| 要求 | 状态 | 证据 |
|---|---|---|
| 用户只需填供应商/地址/Key/模型即可用 | **PASS（配置闭环已实现，真实验收待凭证）** | `/api/v5/ai/setup` 一键闭环；`/v5/pages/ai.html` 管理界面 |
| 完整 AI 配置界面 | **PASS** | `src/ui/v5/pages/ai.html` + `src/ui/v5/js/ai_settings.js`；系统设置→AI 配置入口 |
| 统一 API 调度中心 | **PASS（基础设施层）** | `src/aiapi/`（多供应商/路由/重试/故障切换/统计/隐私闸门） |
| 全部目标业务真实调用接线 | **PARTIAL（接线完成，真实调用 NOT_VERIFIED）** | 见 §3；无凭证无法验证真实返回 |
| 本地小模型退出报告 | **PASS（报告与开关）** | 见 §5；权重/历史代码未删（待真实验收） |
| 自动化测试 + 真实 API 验收报告 | **PARTIAL** | 离线测试 PASS；真实 API NOT_VERIFIED |
| 配置说明 + GitHub 提交 | **PASS** | `docs/ai_api/CONFIG_GUIDE.md`；见 §7 |

## 2. 配置系统（PASS）

- `src/aiapi/store.py`：配置 `configs/ai_models.json`（gitignore）+ **DPAPI 加密**密钥
  `configs/.ai_keys.enc`（gitignore）；非 Windows 回退本机随机 key；解密失败=未配置，
  绝不记录明文；UI 只见 `key_set` 布尔。
- 完整 CRUD：provider 增删改查/启停/换 Key，model 增删改查/启停，任务路由设置，
  隐私开关，显式 reload；`revision` + mtime 变化触发 `CloudModelClient` **热生效**，
  配置修改无需重启。
- 多协议：`openai_compatible`、`anthropic`；多供应商/多模型独立配置；
  默认模型 + 按任务分配（`default`/`brain.decide`/`chat.reply`/`chat.route`/
  `vlm.qc`/`vlm.describe`/`avatar.decide`）。
- 后端：`src/server/ai_admin_api.py` 提供 `/api/v5/ai/config`、`/providers/*`、
  `/models/*`、`/routes`、`/privacy`、`/providers/<name>/test`、`/models/discover`、
  `/setup`、`/reload`；任何响应不含密钥明文。
- **一键闭环** `/api/v5/ai/setup`：校验 → 凭证加密保存 → 连通性 → 拉取/验证模型 →
  能力检查 → 保存激活 → （`real=true` 时）真实调用；结果逐步返回 PASS/FAIL/NOT_VERIFIED。

## 3. 业务接线（代码完成，真实调用 NOT_VERIFIED）

| 业务 | 入口 | 接线 |
|---|---|---|
| Agent 主模型/规划 | `src/agent/v5/brain/client.py` | `resolve_vlm_client(task="brain.decide")` |
| 普通对话/多轮 | `src/server/runtime.py` | `task="chat.reply"`；`ChatAgent.memory` 管理多轮 |
| 推理/复杂任务 | `src/agent/v5/agent_core.py` + executor | 经 V5Brain 统一调度，工具链不变 |
| VLM 图像/QC | `src/agent/vlm/evaluator.py` | `task="vlm.qc"`，受隐私闸门约束 |
| 角色大脑 | `src/character/avatar/integration.py` | `task="avatar.decide"` |
| CLI | `src/agent/cli.py` | 同样走统一开关 |
| 状态自检 | `src/server/blueprints/agent_chat.py` | 云端健康优先，本地回退 |

统一开关 `src/agent/vlm/cloud.py`：`RE0_AI_MODE=auto`（默认，云端优先，无配置回退本地）/
`cloud`（强制，未配置明确报错）/`local`。所有业务通过调度中心调用，不直接绑定供应商。

## 4. 可靠性（PASS，离线验证）

- 超时/重试/故障切换：`client.py` 指数退避（上限 8s）、逐模型切换、
  `controls.retryable()` 仅网络/429/5xx 可重试，认证/参数错误不重试；全失败如实报错。
- 限流/并发/成本：`controls.py` 令牌桶（默认 60/min）、信号量（默认 4）、
  费用上限（需单价才生效，未知不编造）；超限明确拒绝，不无限排队。
- 请求取消：`should_cancel` 在重试前/调用前检查；UI 与 API 不改也能工作。
- 错误分类与日志：`logs/aiapi/usage.jsonl` 记录次数/token/延迟/费用/错误类型，
  不记正文；供应商健康与错误原因在 AI 配置页展示。
- 防重复扣费：仅可重试错误重试且次数有上限；限流/成本超限直接拒绝而非重试。

## 5. 本地小模型退出（开关就绪，删除未执行）

- **已实现**：`RE0_AI_LOCAL_DISABLE=1` 时 `run.py` 不拉起本地 VLM（8010），
  业务入口不再加载 Qwen2-VL 2B/4B；未配云端时明确报错而非静默回退。
  验证：`start_vlm_service()` 返回 None、解析客户端抛 `AINotConfigured`。
- **未执行**：删除权重（`models/agent/jaw_classifier_latest.pth` 属医学判颌器，
  **不属于 LLM/VLM，保留**）、清理 venv 的 transformers/bitsandbytes/accelerate、
  删除 `qwen2vl.py`/`vlm_service.py` 历史代码。原因：任务书要求"云端业务链路完成验证后"
  再清理；当前无真实凭证，真实验收 NOT_VERIFIED。
- **保留**：医学 3D U-Net（`models/finetuned/*.pth`）、网格处理、病例数据能力完全不受影响。
- 清理前已有可恢复快照（§首行）；确认无依赖后再单独执行，避免残留代码继续尝试启动本地模型。

## 6. 测试与验收（如实）

| 项目 | 结果 |
|---|---|
| AI 基础设施/存储/控制测试（`test_aiapi*.py`，14 项） | **14/14 PASS**（离线，假传输仅验证协议/容错） |
| 全量 pytest | **465 项：464 PASS / 1 FAIL**（唯一失败为既有 `test_full_chain` 陈旧断言，无新增失败） |
| Node 守卫（12 脚本） | 9 全绿 / 3 既有陈旧失败（DI-2、IA-13、UI-finalization），无新增失败 |
| 页面/端点实测 | `/v5/pages/ai.html` 200；`/api/v5/ai/config`、`/status` 200；密钥不明文返回 |
| **真实云端 API 调用/多轮/Agent 工具/角色/VLM/切换恢复/持久化/费用** | **NOT_VERIFIED**——无凭证；按纪律不用 Mock 冒充 |

## 7. Git 提交与快照

- 快照：`D:/RE.0_snapshot_pre_plugandplay_2026-12-14/`（全量 bundle + 未跟踪文件 + 清单）。
- 提交链（均快进推送，`ls-remote` 复核 0/0）：
  `c7e4354` → `ad06a3b`（配置/UI/接线/可靠性）→ 本报告 commit。
- 敏感检查：每次提交前扫描 staged diff；真实配置/加密密钥文件 gitignore；
  未跟踪个人 C 盘报告与 `re0_push_plan.json` 不入库。

## 8. 下一步（等待凭证）

用户填写 AI 配置（供应商/地址/Key/模型）→ 点「一键配置并启用」执行真实调用 →
按 §四逐项验证（多轮/工具/角色/VLM/切换恢复/费用）→ 通过后再设置
`RE0_AI_LOCAL_DISABLE=1` 并清理本地 LLM/VLM 环境与历史代码 → 进入病例实体/CBCT 等后续阶段。
