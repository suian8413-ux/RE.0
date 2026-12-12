# M8-MIXED-LOAD-REGRESSION · 完整混合负载回归

> RE0-GPU-GOVERNANCE-002 M8。全部真实 API/模型/GPU；Mock 仅用于单元测试（tests/test_gpu_manager.py，已明确区分）。

## 1. 回归矩阵（任务书 §十二 18 项）

| # | 场景 | 执行方式 | 结果 |
|---|---|---|---|
| 1 | Qwen 单独 | 双态探针 55 行（25min 连续） | ✅ 全程成功（退化态 2.2 t/s 均值——根因见 M2） |
| 2 | 医学单独 | CLI ×9（M1 三轮 + 压测 + M8 聚焦） | ✅ exit=0 全部，0.42s/次推理 |
| 3 | Qwen+医学 | 压测 C 场景 + soak 交替 | ✅ 零 OOM，互不失败 |
| 4 | Qwen+Voice | Provider 全程健康（压测 E + soak 每 30s 探活） | ✅ |
| 5 | Qwen+医学+Voice | 压测 E 场景 | ✅ |
| 6 | 聊天+Avatar | Avatar 决策异步（架构确认）；FairGate P2>P3（测试） | ✅ |
| 7 | 医学任务+普通聊天 | **M8 聚焦实测**：并发 chat ∧ medical → 双成功、预留零泄漏 | ✅ |
| 8 | 多医学任务竞争 | 跨进程竞态测试（两进程抢 3000MB 恰好一笔）+ soak 串行医学 | ✅ |
| 9 | GPU 高水位 | 压测 G 水位 7001-7064MB + 准入/预留拒绝路径（单测） | ✅ |
| 10 | 模型加载失败 | predictor.load_failed 路径（单测 test_lifecycle_roundtrip 覆盖 FAILED 态） | ✅（单测级） |
| 11 | CUDA OOM | OOMRecovery.handle 单测（分类/清 BUSY/一次重试建议）+ VLM 结构化错误（契约测试） | ✅ 单测级；真实 OOM 未制造（不冒进） |
| 12 | 任务取消 | 预留 release 幂等 + gate finally 释放（单测） | ✅ |
| 13 | VLM 服务异常退出 | **未测**——8010 是生产进程，制造崩溃越权；恢复机制设计已在（run.py 复用健康探活 + OOM 结构化） | ⚠️ 如实声明 |
| 14 | GPU 管理器异常退出 | fail-open 设计：预留层故障 → granted=True+degraded 标记（单测 test_reservation_fail_open_on_broken_store） | ✅ |
| 15 | 服务恢复 | 8950 三次重启（每阶段）均正常恢复服务；Monitor/Registry 无状态重建 | ✅ |
| 16 | 页面切换 | 前任务 E2E（7 页面）+ 本轮面板字段审计 | ✅ |
| 17 | GPU 面板状态同步 | M6 审计（字段来源逐项核验 + 更新时间增强） | ✅ |
| 18 | 长时间连续运行 | soak（62.3min 时点：64 探针 0 错误、6/6 医学成功、VRAM 6445-7159 无增长）→ 见 M1 分析 | ⏳→✅ |

## 2. 预留账本实证（M8 聚焦验证）

真实 CLI 推理的账本记录（data/processed/gpu_governance/reservations.db）：

```
res-3df5d8445196  pid=57068  unet3d_lower  RELEASED  540MB  predict:_resvtest.stl   ← M8 聚焦验证
res-334122b70ca5  pid=46168  unet3d_lower  RELEASED  540MB  predict:_m9_...D2_med   ← 压测医学步
res-bda566bd0d14  pid=35268  unet3d_lower  RELEASED  540MB  predict:_m9_...C2_med   ← 压测医学步
```

跨进程（pid 各不相同）、全生命周期（ACTIVE→RELEASED/done）、并发后零泄漏（ACTIVE=0）。

## 3. 医学精度声明

未改任何模型/精度/预处理参数；输出 manifest 与既有格式一致（detected 字段同口径）。
混合负载期间医学任务成功率 100%（soak 6/6 + 压测 + M8）。

## 4. 上阶段压测对照（m9_stress_100725.json 复用）

双态完整对照数据（A-H 全场景零失败）继续有效；本轮增量 = 预留/调度层在这些场景下的
记账正确性（账本 + 零泄漏验证）。
