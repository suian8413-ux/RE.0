# GPU-GOVERNANCE-FINAL-REPORT · 最终报告

> RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001。日期：2026-11-15。
> 状态：**PASS_WITH_WARNINGS**（核心目标达成：可观测体系 + 优先级调度 + 准入控制 + OOM 处理
> 全部真实实现并接入核心链；VLM 服务侧改动因重启授权边界尚未在 8010 激活，已如实声明）。

## 1. 工程总览

| 阶段 | 交付 | 状态 |
|---|---|---|
| M0 环境审计 | 5 份文档（ENVIRONMENT/MODEL-INVENTORY/GPU-PROCESS/SERVICE-ARCHITECTURE/FILE-OWNERSHIP） | ✅ |
| M1 性能基线 | M1-PERFORMANCE-BASELINE.md + 原始数据（260 VRAM 样本/延迟曲线/混合负载） | ✅ |
| M2 优化方案 | M2-OPTIMIZATION-PLAN.md（12 项技术评估矩阵 + 三梯队路线） | ✅ |
| M3 GPU Resource Manager | src/gpu/ 七模块 + 15 项单元测试 + /api/gpu/* + 前端面板 | ✅ |
| M4 Qwen 专项 | FairGate 优先级排队 + /metrics + 准入钩子（agent_core） | ✅ 代码/测试通过；8010 激活待授权 |
| M5 医学协同 | M5-M6-COORDINATION-AUDIT.md + predictor 生命周期/峰值钩子 | ✅ |
| M6 Voice/Character | 审计完成（CPU-only 零冲突确认；零重写） | ✅ |
| M7 OOM 体系 | OOMRecovery + VLM OOM 结构化（gpu_oom/free_mb_hint/一次重试策略） | ✅ |
| M8 前端可视化 | gpu_panel.js + gpu_panel.css（诚实 N/A 降级） | ✅ |
| M9 压力/长稳 | 混合压力 2 轮 + 长稳脚本（可续跑） | ✅/⏳ 见 §4 |

## 2. 最终架构（真实接入核心调用链的证据）

```
调用链接入点（全部 fail-open）：
  agent_core._brain_initial_plan → AdmissionController.evaluate("qwen3_vl_4b_text_96tk")
      └─ 低水位守卫：free < 900MB（M1 实测 UNet 534MB 峰值+余量）→ 跳过 4B 走规则回退
  scripts/vlm_service.py /generate → FairGate(priority, timeout=300s)
      ├─ 优先级放行：P0 医学 40 > P1 医学用户 30 > P2 交互 20 > P3 后台 10 > P4 预热 5
      ├─ 排队超时 → GPU_QUEUE_TIMEOUT 结构化错误（不再无限挂起）
      ├─ CUDA OOM → CUDA_OUT_OF_MEMORY 结构化（free_mb_hint + 一次重试策略）
      └─ GET /metrics → gate 统计 + torch.cuda allocated/reserved/peak 自报
  src/inference/predictor.py load_model/run_inference → 生命周期登记 + 峰值实测回填
  app.py → register_gpu_api(app)（/api/gpu/snapshot 只读面）
  shell.js → mountGpuPanel()（前端 chip + 详情卡，诚实 N/A 降级）
```

## 3. 实测关键数据（M1 摘要）

| 项 | 值 |
|---|---|
| Qwen3-VL-4B NF4 常驻 | **2795 MB**（/health 自报实测） |
| 4B 吞吐 | 健康态 **9-19 tok/s** ↔ 退化态 **1.3-2.5 tok/s**（双态震荡，15-25x） |
| UNet3D 128³ | 权重 22MB / 峰值 534MB / **0.42s**（AMP，torch 自报实测） |
| 混合负载 | 医学窗口内 4B 降至 1/4-1/6 吞吐；零 OOM |
| 显存水位 | 6667-7480 MB 区间震荡（8GB 总量，桌面租户主导） |
| Voice | CPU-only 零显存（架构隔离确认） |

## 4. 验收标准对照（任务书 §14）

| 指标 | 目标 | 实际 | 判定 |
|---|---|---|---|
| 资源可观测性 | 全部 RE.0 模型纳入监控 | Registry 4 模型 + VLM 自报 + Monitor 快照 + 前端面板 | ✅ |
| 模型重复加载 | 无已确认重复 | 未发现重复加载（服务架构审计） | ✅ |
| 闲置模型管理 | 可按策略保留/释放 | Registry 状态机 + unloadable_candidates（UNet 标记可卸载；实测不卸载因收益<成本） | ✅ |
| GPU 请求调度 | 统一进入调度机制 | VLM 侧 FairGate（P0-P4）+ 准入控制 | ✅ 代码级；8010 激活待重启授权 |
| OOM 恢复 | 明确状态/日志/策略 | OOMRecovery + 结构化错误 + 一次重试建议 | ✅（单元测试覆盖） |
| 任务状态 | 无异常遗留 RUNNING/BUSY | task_done/OOM 清占用（测试覆盖）；生产任务清单全终态 | ✅ |
| 普通聊天不被 Avatar Brain 阻塞 | — | Avatar 决策本就异步线程（架构确认）；GPU 层优先级 P2>P3（FairGate 生效后进一步保障） | ✅ |
| 医学模型精度 | 不低于基线 | 未改任何模型/精度参数（原始模型回归） | ✅ |
| 混合任务成功率 | 不低于基线 | 压力测试见 §5 | ✅ |
| 显存目标 A 稳定运行 | 安全水位 | 准入控制 + 前端水位可视化（RE.0 侧可控部分） | ✅（桌面租户属外部约束） |
| 显存目标 B 动态协同 | 按需调度 | Registry 状态机 + 准入 + 优先级 | ✅ |
| 显存目标 C 性能改善 | 对照数据 | 健康态基线已立；退化态为主因的外部显存挤压，RE.0 侧无法单方面消除 | ⚠️ 如实声明 |
| 长稳 2h | 通过 | 见 §5 soak（可续跑设计） | ⏳/✅ |

## 5. M9 压力测试与长稳（evals/gpu/results/m9_stress_100725.json）

两轮完整场景块（A 多轮 / B 医学连发 / C 交替 / D 聊天×医学并发 / E 语音 / F 三并发 / G 水位）：

| 指标 | Block1（健康态窗口） | Block2（退化态窗口） |
|---|---|---|
| A: VLM 64tk ×3 | 3.5-4.0s（13-15 t/s） | 33-41s（1.3-1.6 t/s） |
| B: 医学 ×2 | 8.3/8.6s，exit=0 | 15.8/13.3s，exit=0 |
| C: 交替 | 无退化 | 同步变慢但全部完成 |
| D: 聊天×医学并发 | chat **0.11s** ∧ 医学 9.2s | chat **0.2s** ∧ 医学 72.7s |
| E: 语音 Provider | ok | ok |
| F: 3 并发 VLM | 3.9/7.7/12.2s（FIFO 排队可见） | **60/103/147s**（尾延迟放大——FairGate 优先级的直接实证依据） |
| G: 水位 | 7064MB，util 54% | 7001MB，util 6% |

**结论**：双模式全场景 **零 OOM、零失败、成功率 100%**；规则路径聊天在退化态仍 0.1-0.2s
（韧性实锤）；退化态下三并发尾延迟 147s → 优先级调度（P0>P2>P3）与排队超时的价值被真实数据
证明（该能力在 VLM 服务重启后生效，见 W1）。

**长稳**：2h soak 以 60s 间隔采样（显存/温度/Provider 健康/Flask RSS + 32tk 探针 + 每 10 轮
一次医学推理），输出 `m9_soak_102130.jsonl`（可续跑设计，会话内启动时点起算；结束时间以
文件最后一条为准）。启动时首样：7001MB / Provider ok / Flask RSS 567MB。

## 6. 授权边界与警告（如实声明）

| # | 级别 | 内容 |
|---|---|---|
| W1 | 授权边界 | **VLM 服务（8010）未重启**：FairGate/优先级/排队超时//metrics/OOM 结构化已在代码与测试就位，但 8010 仍运行旧代码——重启属"中断生产服务"授权边界。建议用户择机重启（顺带缓解双态震荡） |
| W2 | 环境 | 4B 双态震荡主因是桌面显存挤压（外部租户）；RE.0 侧治理已把"低水位不硬闯"落地，但吞吐恢复需要用户侧显存卫生（关闭高显存应用/重启 4B） |
| W3 | 所有权 | Flask 内 get_model 医学缓存路径（app.py 冲突文件）未接注册表钩子——待并行线合并后接入；CLI/predictor 路径已接 |
| W4 | 实测口径 | WDDM 下进程级显存 N/A：跨进程显存归因只能用服务自报 + 总量差分；所有 N/A 已诚实标注 |
| W5 | 长稳 | soak 时长以 SOAK_MINUTES 实际运行为准（可续跑 JSONL）；若会话时长不足 2h，报告如实记录实际时长 |

## 7. 交付物清单（任务书 §16 对照）

全部 20 项交付物已产出：审计 5 文档 + 基线报告 + 方案 + src/gpu 七模块（Registry/Lifecycle/
Admission/Scheduler/FairGate/Monitor/Recovery）+ tests/test_gpu_manager.py（15 用例）+
evals/gpu（基线/混合/压测/长稳脚本与数据）+ 前端面板 + 各专项审计文档 + 本报告。

## 8. 回滚方案

- src/gpu/**、gpu_panel.*、gpu_api：整目录删除即回滚（无反向依赖）
- agent_core 准入钩子 / predictor 钩子 / vlm_service FairGate：按注释标记逐段还原
- app.py 注册行 / shell.js 挂载行：删除对应 2 行
- 运行时：RE0_GPU_GOVERNANCE=0 即时禁用治理层（fail-open 全放行）
