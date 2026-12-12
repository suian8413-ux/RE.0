# EXECUTION-LOG · RE0-GPU-GOVERNANCE-ROOT-CAUSE-AND-PRODUCTION-READINESS-002

> 持续更新（任务书 §15.1）。每条：时间/阶段/完成/发现/修改/测试/下一步/阻塞。

## 2026-11-15 10:40 · M0 接管开始

- **soak 状态确认**：m9_soak_102130.jsonl 运行中（15.6/130 分钟），18 探针（3 快 / 14 慢——当前处于退化态为主），医学 1/1 成功。预计 ~12:31 结束。
- **仪器突破（新发现）**：Windows GPU 性能计数器在本机可用，提供 nvidia-smi（WDDM N/A）给不了的**进程级显存归因**：
  - `pid_38508`（VLM 服务）Dedicated **5759.5 MB**——占 8GB 总量 71%，而其 torch 自报仅 2795MB
    （差值 = CUDA 上下文 + allocator 保留池 + WDDM 提交粒度）；
  - 存在**第二适配器**（LUID f581 = 核显，混合图形），pid_2384 在核显侧有 3092MB Shared；
  - `pid_34784`（DeepSeek Harness）在 RTX 上 310MB Dedicated + **copy 引擎 11.6% 活跃**——同适配器外部 GPU 计算负载实锤；
  - GPU Engine Utilization 可按进程观察（VLM 3D 引擎 89.4% @ 探测时刻）。
- **根因假说细化**（待探测仪证实）：bimodal 机制 = RTX 总提交显存逼近上限 → VidMm 把 VLM 进程部分页
  降级到 Shared → decode 走 PCIe → 10-20x 减速；桌面租户涨落触发往返。判别变量 = VLM 进程自身
  Shared Usage（慢态 >0 / 快态 ≈0）。VLM 进程已观测到 78MB Shared（基线即有降级页）。
- 双态探测仪 `evals/gpu/dual_state_probe.py` 启动（25 分钟）。初版两处解析 bug 已修
  （PS 内嵌引号在无 shell 子进程丢失 → 改 Python 侧解析；正则漏 `0x` 的 x）。
- 下一步：探测数据相关性分析 → M3 跨进程预留 → M4 Flask 生命周期。
- 阻塞：无。

## 2026-11-15 10:55 · 关键架构澄清 + 拓扑确认（M5 提前）

- **"影子包"排除（修正早先猜测）**：app.py 顶部 `sys.path.insert(0, _SRC_DIR)` 使
  `from inference.predictor import ...` 实际解析到 **src/inference/predictor.py**——
  Flask 与 CLI 用**同一份** predictor，上一阶段的钩子已在 Flask 路径上（import 解析实证：
  根目录无 inference/ 包，裸 import 报 ModuleNotFoundError，经 src/ 命名空间才解析）。
- **8000 进程漂移模式铁证**：cwd=D:\RE.0（静态文件实时伺服——api_client.js 含 330s 修复、
  gpu_panel.js 200），但 **Python 代码冻结在 2026-11-14 20:58:25**（启动时刻的内存快照）：
  voice/assistant/gpu 路由 404。即"静态新 + Python 旧"混合服务。
- **8010 细节**：命令行相对路径 `python scripts/vlm_service.py`，解释器为**系统 Python311**
  （非 .venv）；cwd=D:\RE.0（模型路径来自 RE0_VLM_MODEL env）。运行旧代码（无 FairGate//metrics）。
- 修改文件：EXECUTION-LOG.md。测试：无新测试。下一步：M5 拓扑文档 + M3 预留实现收尾。
- 阻塞：无。

## 2026-11-15 11:10 · M2 根因裁定完成（本阶段最重要成果）

- **FairGate Aging（M7）**：等待每 15s 有效优先级 +1（上限提升至 25）——防低优先级永久饿死。
- 修改文件：reservations.py（新增）、scheduler.py（aging）、agent_core.py（预留）、
  predictor.py（预留窗口+重入门卫）、api.py（预留快照）、test_gpu_manager.py（+5 用例）。
- 测试：20 passed（含跨进程竞态）。CLI 实跑验证预留账本（创建→RELEASED/done→归零）。
- 阻塞：无。soak 预计 ~12:31 结束。
## 2026-11-15 11:35 · M0/M4/M6/M7/M8 文档落地 + M8 聚焦验证通过

- **M4 定案（重要修正）**：上阶段"Flask 路径未接入"的担忧经导入解析复核**部分解除**——
  app.py 的 `from inference.predictor` 经 sys.path(0, src/) 解析到 src/inference.predictor
  （根目录无影子包），predictor 层钩子已覆盖 Flask 的加载（load_done 登记）与推理
  （run_inference 预留+峰值回填）。get_model 缓存 dict（app.py 冲突文件）豁免合理化：
  22MB 权重保留成本 << 重载成本。
- **M8 聚焦验证**：真实 API 三场景（chat 规则路径 / 医学 CLI 预留全生命周期 / chat∧medical
  并发）全部通过，账本零泄漏；压测中断的前几步医学预留也正确释放（意外发现的账本记录）。
- 8950 第三次重启（加载 reservations 集成）。
- 修改文件：M8-MIXED-LOAD-REGRESSION.md（新增）。
- 测试：22/22。
- 下一步：等待 soak（62.3/130min，预计 12:31）→ M1 分析 → M9 对照 + 生产就绪。
- 阻塞：无。

## 2026-11-15 11:50 · 跨进程预留端到端集成验证（决定性）

- 起 brain-on 隔离实例（8951）：**两个并发 brain-on chat** → 观察到 **max 2 个并发 ACTIVE 预留**
  （watcher 0.3s 轮询实测）→ 结束后 **ACTIVE=0 零泄漏** → 双 4B 决策成功（clarify，退化态
  102.7s/218.1s——P4 时钟陷阱在脑调用上的真实体现，均在 330s 预算内）。
- 至此 M3 证据双层闭合：进程内（FairGate 6 项调度测试）+ 跨进程（子进程竞态测试 + 本实测）。
- 8951 测试实例已清理。soak 73.1/130min 健康运行。
- 阻塞：无。

- **双态震荡根因 CONFIRMED**：NVIDIA/WDDM 电源管理把 4B 微内核 decode（util 3-7%）压在
  **P4/352MHz**（42s 推理 90+ 样本时钟恒 352）；并发负载实验证明硬件可正常 P0/885MHz——
  无热节流/无功耗墙/无时钟锁/溢出非主导。健康态 = 外部 GPU 活动抬频后 decode 搭车；
  退化态 = 桌面安静后驱动重新降频。完整证据链见 M2-DUAL-STATE-ROOT-CAUSE.md。
- **跨进程原子预留落地（M3）**：src/gpu/reservations.py（SQLite BEGIN IMMEDIATE 租约），
  接入 predictor.run_inference（全部医学推理 GPU 汇聚点，线程本地重入门卫）与 predict_single
  窗口；agent_core brain 调用预留（300MB/330s TTL，finally 释放）。**真子进程并发竞态测试
  通过**（两进程同抢 3000MB，恰好一笔成功）。20/20 测试全绿。

## 2026-11-15 12:35 · 长稳完成 + 全部交付收尾

- **soak 完成**：129.2 分钟（PASS ≥120min）。131 探针 0 错误（8 健康态 17.2 t/s + 122 退化态
  2.6 t/s——双态并存任务全成功）、13/13 医学成功、Flask RSS +0MB、零 OOM、Provider 131/131。
  与根因裁定交叉吻合（M2-SOAK-ANALYSIS.md）。
- 全量回归：296 项中 280 过；1 环境依赖失败（既有 W4）+ 14 test_v431 fixture 错误（既有，
  与本阶段无关）；GPU/voice/assistant 专项全绿（22+8+3）。
- 交付文档 12 份全部就位（TAKEOVER/SOAK-ANALYSIS/DUAL-STATE-ROOT-CAUSE/CROSS-PROCESS/
  FLASK-LIFECYCLE→并入 TAKEOVER §3 与 M8/TOPOLOGY/MONITORING-TRUTH/FAIR-SCHEDULING/
  MIXED-REGRESSION/PERFORMANCE-COMPARISON/EXECUTION-LOG/PRODUCTION-READINESS）。
- 最终状态：PASS_WITH_WARNINGS（生产激活待两项授权重启）。

## 2026-11-15 12:45 · M4 专属文档补齐 + 最终测试确认

- M4-FLASK-MODEL-LIFECYCLE.md 成文（任务书交付清单对齐）。
- 最终测试：GPU 22 + assistant 8 + VLM 契约 3 = 33 项专项全绿。
- 全部 12 项任务书交付物就位。执行结束。
