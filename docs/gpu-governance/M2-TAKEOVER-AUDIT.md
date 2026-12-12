# M2-TAKEOVER-AUDIT · 上一阶段成果接管与真实性复核

> RE0-GPU-GOVERNANCE-002 M0。原则：不读最终报告定事实——全部交付物 + 原始数据 + 代码复读 +
> 实测复核。日期：2026-11-15。

## 1. 已完成且经本阶段复核验证的功能

| 上阶段交付 | 复核方式 | 判定 |
|---|---|---|
| src/gpu 七模块 | 代码复读 + 22 单测（本轮 +7 新用例） | ✅ 真实实现 |
| VLM FairGate/优先级/OOM 结构化 | 代码复读 + 契约测试 3 项 | ✅ 代码级；**8010 未激活**（见 §4） |
| agent_core 准入钩子 | 代码复读 + 本轮升级为跨进程预留 | ✅ |
| predictor 生命周期钩子 | **导入解析复核**：app.py 的 `from inference.predictor` 经 sys.path 解析到 src/inference.predictor——钩子在 Flask 真实路径上（上阶段"app.py 冲突未接"的担忧部分解除） | ✅ |
| 前端 GPU 面板 | 代码复读 + 字段来源逐项审计（M6 文档） | ✅ 含诚实 N/A 降级 |
| 混合压测（m9_stress_100725.json） | 原始 JSON 复读：双态对照数据成立 | ✅ |
| 26/26 测试 | 本轮重跑 20→22 全绿（含新增跨进程竞态） | ✅ |

## 2. 仅有代码但没有真实验证的功能（上阶段遗留）

| 功能 | 阻塞原因 | 本阶段动作 |
|---|---|---|
| VLM 服务 FairGate//metrics/优先级/排队超时/OOM 结构化 | 8010 重启需授权（生产服务） | 保持代码就绪；M3 审计其真实调度边界 |
| qwen3_vl_4b_text_96tk 实测峰值（准入精确评估） | 同上（需服务自报 /metrics） | 低水位守卫兜底（实测推理验证有效） |

## 3. 上阶段遗留的未完成事项 → 本阶段处置

| 遗留项 | 处置 |
|---|---|
| 2h soak 运行中（m9_soak_102130.jsonl） | M1 继续：运行至 130min + 完整性分析（M2-SOAK-ANALYSIS.md） |
| Flask get_model 缓存路径钩子（所有权顾虑） | **M4 重审**：sys.path 解析证实 predictor 已覆盖 Flask 的加载/推理；get_model 缓存 dict 本体不触（22MB 权重保留成本 < 重载成本，豁免合理化） |
| 双态震荡根因（上阶段仅"桌面挤压"推测） | **M2 已裁定主因 CONFIRMED**（P4/352MHz 时钟陷阱，直接证据链） |
| 跨进程调度（上阶段自认单进程） | **M3 已实现**：SQLite 原子预留 + 真子进程竞态测试通过 |
| 面板数据更新时间 | **M6 已修**（gpu_panel sub 行加"更新于 HH:MM:SS"） |
| 公平性（饿死/堆积） | **M7 已补**：Aging 机制 + 6 项调度专项测试 |

## 4. 生产部署阻塞项（用户授权清单）

1. 重启 8000 Flask（获得 voice/assistant-state/gpu 路由 + 新 predictor 钩子）
2. 重启 8010 VLM 服务（FairGate/优先级/排队超时/metrics/OOM 结构化生效；顺带重置 CUDA 上下文）
3. （可选，用户侧）NVIDIA 控制面板为 VLM 进程设"首选最高性能"或 Windows 电源模式调"最佳性能"——针对已 CONFIRMED 的时钟陷阱根因

详见 GPU-GOVERNANCE-PRODUCTION-READINESS.md。

## 5. 当前 Git 与文件所有权状态（本阶段开始时复核）

- 分支 feature/v5-ui-morphicons-001 @ 68ec5f0；worktree 22 个未动
- 干净可改（已改）：vlm_service.py / agent_core.py / predictor.py / reservations.py(新) / scheduler.py / gpu_panel.js / api.py / test_gpu_manager.py / app.py+2 行 / shell.js+1 行
- 冲突未触碰：v5_agent_api.py / agent_console.js / character_* / settings.html / liquid.css / src/voice/** / src/character/avatar/**
- 本阶段零 git 破坏性操作、零 commit/push、零生产重启

## 6. 原始数据索引

| 数据 | 路径 |
|---|---|
| 长稳 soak（130min 设计） | evals/gpu/results/m9_soak_102130.jsonl |
| 双态探针（25min 全维度） | evals/gpu/results/dual_state_104534.jsonl（55 行） |
| 混合压测 | evals/gpu/results/m9_stress_100725.json |
| M1 基线 | evals/gpu/results/m1_baseline_094730.json + m1_mixed_095424.json + vram_samples_094730.jsonl |
| 抬频对照实验 | 会话记录（基线 1.6 / 负载期 2.1@P0-885MHz / 移除后 1.9 tok/s） |
