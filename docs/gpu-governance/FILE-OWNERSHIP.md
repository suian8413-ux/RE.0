# FILE-OWNERSHIP · 文件所有权清单（GPU 治理边界）

> RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 M0。基线 68ec5f0 @ feature/v5-ui-morphicons-001。
> 纪律：冲突文件只读；新增一律放独立新文件；对干净文件的修改最小化并留审计注释。

## 1. 干净（已提交，本任务可编辑）

| 文件 | 计划改动 |
|---|---|
| `scripts/vlm_service.py` | +/metrics 指标端点（队列/锁等待/VRAM 自报）、+可选 priority 字段、+OOM 结构化错误、+排队耗时打印 |
| `src/agent/v5/agent_core.py` | brain 调用前接入准入检查（fail-open，不阻断既有行为） |
| `src/agent/v5/brain/*` | 只读审计（decide_initial 现状已知） |
| `src/agent/backends/segmentation.py` | 只读（冻结 predictor 的边界注释已确认） |
| `src/inference/predictor.py` | 只读（load_model/run_inference 现状已知；AMP 已有） |
| `src/server/ui_switch.py` 等小文件 | 不涉及 |

## 2. 冲突（含未提交修改，本任务不修改）

| 文件 | 未提交来源 |
|---|---|
| `src/server/v5_agent_api.py` | fusion/central 线（1463 行 diff）+ 前任务确认无改动 |
| `src/server/app.py` | avatar 线接线 + voice 注册 + 前任务助手/口型路由（已有我的增量；GPU API 注册将沿用既有"注册行"模式追加 2 行，见 §3） |
| `src/ui/v5/js/agent_console.js` | voice 线钩子 |
| `src/ui/v5/js/character_page.js`、`character.html`、`settings.html` | KUJIRA 线 |
| `src/ui/v5/js/api_client.js` | **前任务（我）超时修复**——本任务不再改动 |
| `src/ui/v5/js/router.js`、`shell.js` | **前任务（我）助手集成**——GPU 面板挂载沿用我已建立的增量模式追加 |
| `src/character/avatar/**` | avatar 线（含前任务我新增的 state_override 函数） |
| `src/voice/**` | voice 线，禁改 |

## 3. app.py/shell.js 的追加纪律

两文件已含前任务既有的纯增量行（各线以"注释标记 + try/catch + 静默降级"模式追加注册行，
先例：voice_api 注册、avatar reset/switch 路由、mountAssistant）。本任务的 GPU API 注册与
GPU 面板挂载沿用同一模式：纯追加、独立 try/catch、失败不影响宿主。这与"停止修改冲突文件"
规则的精神一致——不触碰他人增量内容，只按既定接口位追加自己的行。

## 4. 本任务新增（所有权：RE0-GPU-GOVERNANCE-001）

| 路径 | 内容 |
|---|---|
| `src/gpu/` | GPU Resource Manager 全模块（monitor/registry/estimator/admission/scheduler/lifecycle/recovery/api/config） |
| `tests/test_gpu_manager.py` | 单元测试 |
| `evals/gpu/` | 基线/压测脚本与结果 |
| `src/server/gpu_api.py` | Flask 蓝图（新文件） |
| `src/ui/v5/js/gpu_panel.js` + `src/ui/v5/css/gpu_panel.css` | 前端面板（新文件） |
| `docs/gpu-governance/*` | 全部文档 |
