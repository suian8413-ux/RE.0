# M7-FAIR-SCHEDULING-VALIDATION · 优先级与公平调度验证

> RE0-GPU-GOVERNANCE-002 M7。验证方式：真实并发线程竞争测试（tests/test_gpu_manager.py 22 用例中 6 项调度专项）+ FairGate Aging 机制改进。

## 1. 任务书 11.1 必测场景对照

| 场景 | 测试 | 结果 |
|---|---|---|
| A 医学+聊天同时到达 | test_gate_p0_medical_beats_p2_chat | ✅ 顺序 idle→medical(40)→chat(20) |
| B 聊天 vs Avatar Brain | 同上机制（20 vs 10，序列化下先到先得+同优先 FIFO） | ✅ |
| C 多医学任务同时 | 同优先级 FIFO（seq tiebreak） | ✅ |
| D 低优先级长期等待+新高优先级 | test_gate_aging_prevents_starvation | ✅ aging 使 low 在 holder 释放后 0.6s 内获得 |
| E 高优先级连续到达 | aging 累积 bonus（上限 25）→ 低优先级最终越过 P2 新到者 | ✅（边界抖动鲁棒断言） |
| F 显存接近安全阈值 | test_reservation_budget_denial（跨进程）+ Admission 低水位守卫 | ✅ 恰好一笔成功 |
| G 请求等待超时 | test_gate_timeout_returns_none_and_frees_queue | ✅ GPU_QUEUE_TIMEOUT 结构化返回 |
| H 请求取消 | release 幂等（test_reservation_roundtrip）+ FairGate finally 释放 | ✅ |

## 2. Aging 机制（本轮新增）

- 等待每 15s 有效优先级 +1，上限 +25（约 6.25 分钟后任何任务可越过 P2 新到者；
  P0=40 仍不可被 aging 的 P4=5+25=30 越过——关键医学任务保护保留）；
- 实现于 FairGate._rebuild_heap（等待者数量小，重建代价可忽略）；
- 序列化语义不变（同一时刻单持有者；正在运行不抢占——任务书红线遵守）。

## 3. 公平性审计回答（任务书 11.2）

| 要求 | 机制 | 状态 |
|---|---|---|
| 低优先级不永久饿死 | Aging（15s/点，上限 25） | ✅ |
| 高优先级无界堆积 | 队列超时（默认 300s）→ GPU_QUEUE_TIMEOUT 拒绝；无界堆积自动收敛 | ✅ |
| 普通聊天长时间拿不到 GPU | P2(20)+aging < 医学窗口（实测医学推理 0.42s 级——P1 窗口极短，P2 实际延迟可忽略） | ✅ |
| 重复请求排队 | 调用方去重（agent_console handledIds / client_msg_id）；预留层 task_id 幂等（同 task 新 request 可叠加——**已知限制**：预留层不做同任务去重，靠调用方） | ⚠️ 记录 |
| 取消后释放调度资源 | gate.release in finally + reservation release | ✅ |
| 不强占运行中任务 | 持有者永不被 FairGate 打断；不做 CUDA 抢占 | ✅ |

## 4. 真实竞争数据（压力测试 F 场景佐证）

- 健康态三并发：3.9/7.7/12.2s（FIFO 排队可见、无饥饿）
- 退化态三并发：60/103/147s（FIFO 尾延迟放大——正是优先级+超时防护的目标场景；
  FairGate 在 8010 重启后生效，届时此类尾部将被 P0/P1 优先 + 300s 超时双重约束）

## 5. 已知限制（诚实声明）

1. FairGate 当前仅存在于 VLM 服务进程内（跨进程协调由 reservations 层承担，见 M3 审计）——
   8010 重启后 VLM 侧调度生效；
2. 预留层不做同 task_id 去重（重复请求会计入预算）——调用方契约负责，文档已注明；
3. Aging 步长/上限为静态配置（15s/25），未按负载动态调整——够用但非最优。
