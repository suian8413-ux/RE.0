# M5-M6-COORDINATION-AUDIT · 医学协同与 Voice/Character 资源审计

> RE0-GPU-GOVERNANCE M5（医学协同）+ M6（Voice/Character，零重写）。2026-11-15。

## 1. M5 医学模型与中央模型协同

### 1.1 共存实测结论（M1）
| 组合 | 结果 |
|---|---|
| Qwen 单独 | 健康态 9-19 tok / 退化态 1.3-2.5 tok/s（双态震荡，环境相关） |
| UNet 单独 | 0.42s/次，峰值 534MB，×3 稳定，无泄漏 |
| Qwen + UNet | UNet 窗口内 4B 吞吐降至 1/4-1/6（2.8-3.5 t/s）；两者均完成、零 OOM |
| UNet ×2（双颌） | 未同时加载测试（Flask 按需；合计权重 44MB + 2×激活 ≈1.1GB 理论；实际无并发场景） |

### 1.2 协同策略（按实测确定）
- **可以共存**：显存账面（2.73GB Qwen + 0.53GB UNet 峰值 + 桌面 ~3.5GB）< 8GB，实测零 OOM
- **必须串行**：GPU 计算本身（VLM 全局锁已串行 VLM 侧；医学推理是独立上下文，其窗口
  压缩 4B 吞吐——低水位准入已把"医学窗口内发起 brain 决策"的代价显性化）
- **按需卸载**：UNet 注册表已标记 allow_unload=True（实际不卸载——22MB 权重不值得）
- **优先保留**：Qwen（常驻，服务级）
- **CPU 预处理**：预处理已在 CPU（predictor 流程）；推理必须 CUDA（性能红线）
- **可延后**：P3/P4 级任务（avatar 决策等）经 FairGate 让位

### 1.3 任务执行生命周期（已接线）
```
predictor.load_model → lifecycle.load_done（权重显存自报）
predictor.run_inference → MemoryEstimator.update_measured（峰值实测回填）
agent_core brain 调用 → AdmissionController.evaluate（低水位守卫）
VLM /generate → FairGate(priority) + OOM 结构化
```
缺口（诚实声明）：Flask 内 get_model 缓存路径（app.py 冲突文件）未接注册表钩子——
待并行线成果合并后接入；CLI/工具路径（predictor，干净文件）已接。

### 1.4 精度保护
未改任何模型/精度参数；AMP 为既有实现；M9 回归在原始模型上执行（见压力测试报告）。

## 2. M6 Voice System（零重写，只审计）

| 审计项 | 结论 |
|---|---|
| 实际设备 | **CPU 硬约束**（engine_kokoro.py provider="cpu"；RE0_VOICE_ALLOW_GPU=1 也被忽略并警告） |
| GPU 使用 | **零**（实测增量 -9MB，即无分配） |
| 独立模型 | kokoro-int8 ONNX（Provider 进程常驻，RSS 575MB 纯 CPU） |
| 音频队列 | Provider 单 worker FIFO（8020），MAX_QUEUE=3 |
| 与 GPU 任务冲突 | **无**（CPU-only 设计天然隔离）——**保持不动** |
| 处置 | 不迁移、不重写、不改音色（任务书 M6 红线遵守） |

## 3. M6 Character / Avatar

| 审计项 | 结论 |
|---|---|
| 角色渲染 | 8797 浏览器 WebGL（无 CUDA 参与） |
| 角色决策（Avatar Brain） | 4B @8010，chat 输入触发（min_interval 8s）——**已识别为延迟放大器**（前任务 D-3 提案） |
| 与口型链路 | voice/mouth → ampStart → 浏览器 RMS（无 GPU 计算竞争） |
| 角色动画阻塞风险 | 渲染独立于决策（决策异步线程）；animation/口型不被后台 Brain 阻塞（架构上已分离） |
| 处置 | 不重写状态机/桥/协议；决策降频为提案（所有权在 avatar 线） |

## 4. M4.4 中央模型调用策略现状核对

| 任务类型 | 现状 | 评估 |
|---|---|---|
| 能力查询/身份/闲聊（规则可答） | classify 直答，不经 4B | ✅ 已是轻量路径 |
| brain-on 时全部未知意图 | decide_initial 同步 4B（300s 预算） | ⚠️ 前端超时已对齐（330s）；准入低水位守卫新增 |
| 医学工作流 | brain 出计划 → 工具调度（专业模型执行） | ✅ 符合"中央决策+专业执行" |
| 界面操作/状态查询 | 前端直读 API（subscribeCharacter 等），不经大模型 | ✅ |
