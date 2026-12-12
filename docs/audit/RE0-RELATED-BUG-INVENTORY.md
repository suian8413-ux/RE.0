# RE0-RELATED-BUG-INVENTORY · 全项目关联 Bug 巡检清单

> 任务：RE0-FILE-REQUEST-TIMEOUT-AND-BUG-AUDIT-001 阶段 M4。日期：2026-11-15。
> 分级：P0 数据/安全 · P1 核心不可用 · P2 部分场景异常/降级 · P3 UI/提示/边缘体验。
> 证据等级标注：【证实】真实请求/数据实证 ·【源码】代码依据未运行 ·【环境】外部条件。

## A. 文件请求链路

| # | 级别 | 状态 | 问题 | 证据 |
|---|---|---|---|---|
| A-1 | **P1** | ✅ 已修复 | 前端 CHAT_TIMEOUT=40s 与后端 brain 同步决策预算（300s）不匹配 → 文件/复杂消息必然误报「请求超时」（CONFIRM 曾修过同型问题，chat 遗漏） | FILE-TIMEOUT-ROOT-CAUSE.md §1-2；修复于 api_client.js（40s→330s） |
| A-2 | P2 | ⚠️ 环境建议 | 4B VLM 推理退化 ~15-25x（96tk 50s / 8tk 12.8s）：91% VRAM 挤压，与 ~25 个桌面 C+G 进程共享 8GB 显存 | nvidia-smi 实测 + 探针计时对比 |
| A-3 | P2 | 📋 提案 | chat 全程同步阻塞（brain-on 时 152-252s），无阶段计时日志、无请求 ID——排障只能靠消息时间戳反推。建议 v5_agent_api.py chat 路由加 request_id + 分阶段耗时日志（upload/parse/brain/planner） | 全链路追踪过程实证；**该文件属并行线未提交成果（1463 行 diff），按所有权规则不动，形成提案** |
| A-4 | P3 | ✅ 已修复 | TIMEOUT 文案「请求超时」引导用户立即重试，每次重试向 GPU 串行锁再叠加任务（放大器） | 修复为如实文案（后台仍在处理/勿连续重发）；retriable 协议保持不变 |
| A-5 | P3 | 📋 提案 | 前端 abort 后无后台恢复机制：回复迟到落库后，当前页面气泡仍是错误提示，仅刷新/重进可见。建议 agent_console 在 chat TIMEOUT 后启动有界历史轮询（如 5min/3s），迟到回复就地渲染 | agent_console.js 属并行线未提交成果，形成提案 |
| A-6 | P3 | 记录 | 上传白名单仅 .obj/.stl/.ply；PDF/TXT/图片被明确拒绝。功能边界（非 bug），但与用户「发文件给模型理解」期望有落差，建议产品层面明确提示或扩展类型评估 | 实测拒绝行为 + 清晰文案 |
| A-7 | P3 | 记录 | 前端 40s 误报期间，后端回复落库后 auto_read 仍会朗读该回复（用户已看到错误提示后突然出声）。A-1 修复后该窗口基本消失 | 源码链路（voice auto_read 钩子） |

## B. 文件与病例管理

| # | 级别 | 状态 | 问题 | 证据 |
|---|---|---|---|---|
| B-1 | — | ✅ 健康 | 登记与落盘一致（抽查 s_b84d067b 等：文件存在、sha256/size/会话绑定齐全）；空文件/中文名/28MB 边界全部正确 | M1 边界实测 |
| B-2 | — | ✅ 健康 | 无同名覆盖（uuid 前缀命名）；无跨会话引用（chat 路由归属校验） | 源码 + 实测 |
| B-3 | P3 | 记录 | 用户对「可发文件类型」的预期管理（见 A-6） | 实测 |

## C. Agent Runtime

| # | 级别 | 状态 | 问题 | 证据 |
|---|---|---|---|---|
| C-1 | — | ✅ 健康 | 无 RUNNING 僵尸任务（50 任务全为终态：succeeded 24/failed 8/needs_review 2/cancelled 10/interrupted 6） | /api/tasks 实测（8000 与 8950 一致） |
| C-2 | P3 | 记录 | 2 个历史 needs_review 任务长时间滞留（confirm token 已过期）——存在 replan 恢复路径（凭据恢复条），非死锁 | 任务清单 + 源码（renderResumeBar） |
| C-3 | P2 | 📋 提案 | 前端 abort 不联动服务端取消：chat 被 AbortController 中止后，服务端管线继续跑完（152s 白做）。chat 路由已有 should_cancel 参数位但未接前端 abort 信号 | 源码（agent_core.handle 签名）+ 实测后端照常落库 |

## D. Voice / Avatar（只做关联检查，未重写）

| # | 级别 | 状态 | 问题 | 证据 |
|---|---|---|---|---|
| D-1 | — | ✅ 健康 | Provider queue=0、CPU-only、无死锁；30min 浸泡基线（99.6%）仍在区间 | /health 实测 |
| D-2 | — | ✅ 健康 | 文件消息回复照常触发自动朗读（设计行为）；语音轮询与文件链路互不阻塞 | 源码 + 前任务 E2E |
| D-3 | P2 | 📋 提案 | avatar brain 在**每次** chat 输入触发一次 4B 决策（min_interval 8s 节流仍≈50-74s GPU 锁占用/次）；brain-on 场景与主决策串行互斥，是延迟放大器。建议：chat 高频场景降频（如仅每会话首轮决策）或改异步静默决策 | 【源码】integration.py notify_chat_input + 实测探针排队 76.28s；**avatar 线文件，不动，提案** |

## E. 全局助手（上一任务交付物复查）

| # | 级别 | 状态 | 问题 | 证据 |
|---|---|---|---|---|
| E-1 | — | ✅ 健康 | 单例守卫/幂等 init/监听器只挂一次/会话统一（v5_session_re0）/跨页延续/历史恢复——复查无重复初始化、无重复发送 | 前任务 E2E + 本任务源码复读 |
| E-2 | — | ✅ 健康 | 助手与角色页会话竞争：同会话设计，无抢占语义 | 源码 |
| E-3 | — | ✅ 健康 | 助手 iframe 与 8797 渲染器健康自愈、口型链路 | 前任务 E2E |

## F. 环境与工具链

| # | 级别 | 状态 | 问题 | 证据 |
|---|---|---|---|---|
| F-1 | P3 | 记录 | IAB 浏览器宿主不稳定（页面静默重载、webview 反复 guest not attached 楔死）——影响 UI 自动化验证可重复性，与本故障无关 | 本任务与前任务复现记录 |
| F-2 | P2 | 记录 | 生产实例（8000）与磁盘代码版本漂移（昨日 20:58 快照，缺 voice/助手服务端路由）——**前端修复即时生效（静态文件实时伺服），后端需重启才能获得全部能力** | M0 指纹 |

## 修复汇总

| 已修复（本任务） | 位置 |
|---|---|
| A-1 CHAT_TIMEOUT 40s→330s | src/ui/v5/js/api_client.js |
| A-4 TIMEOUT 如实文案（防重试放大） | src/ui/v5/js/api_client.js |

| 提案（所有权冲突，不擅动） | 目标文件归属 |
|---|---|
| A-3 chat 路由 request_id+分阶段计时 | v5_agent_api.py（并行线） |
| A-5 前端超时后台恢复轮询 | agent_console.js（并行线） |
| C-3 abort→服务端取消联动 | v5_agent_api.py + api_client.js（并行线+本任务文件） |
| D-3 avatar brain 决策降频 | src/character/avatar/{integration,brain}.py（avatar 线） |

| 环境建议（用户侧操作） |
|---|
| R-1 缓解 4B 退化：关闭高显存桌面应用（Blender/多 WebView 等）或重启 4B 服务释放碎片；长期建议为 VLM 服务设置独显直连或降低桌面 GPU 占用 |
| R-2 重启生产 8000 实例以加载全部已提交于工作区的服务端能力（voice/助手路由） |
