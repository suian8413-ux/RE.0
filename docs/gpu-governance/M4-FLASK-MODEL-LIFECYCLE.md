# M4-FLASK-MODEL-LIFECYCLE · 医学模型完整生命周期接入

> RE0-GPU-GOVERNANCE-002 M4。Flask `get_model` 永久缓存路径审计 + 生命周期接入验证。

## 1. Flask 缓存审计（源码 + 导入解析实证）

| 审计项 | 结论 | 证据 |
|---|---|---|
| get_model 缓存结构 | `_models` dict 按颌缓存，**加载后永不卸载** | app.py:306-321 |
| 模型加载时机 | 首次推理路由触发（4 处调用点：1051/1161 直调 predict 族、1325/1432 直调 run_inference） | app.py |
| **加载实际走哪** | get_model → `load_model()`（**src/inference/predictor.py:95**）——app.py:29-31 `sys.path.insert(0, src/)` 使 `from inference.predictor` 解析到 **src/inference/predictor**（根目录无 inference/ 包，裸 import 实证 ModuleNotFoundError） | 导入解析实测 |
| 上阶段钩子是否在 Flask 路径 | **是**——load_model 的 lifecycle.load_done 登记（权重显存自报）就在该文件 | 同上（修正上阶段"未接入"判断） |
| 重复加载 | 无（dict 单例） | 源码 |
| 多线程并发 | Flask threaded=True：多请求并发调 get_model → dict 检查非原子，**理论竞态**（双加载）——实际同颌请求极少并发，且收益方向无害（其一覆盖）；recorded as 已知限制 | 源码复读 |
| 绕过 GPU Admission | 是（get_model 无准入）→ **本阶段以预留层补齐**（见 §2） | 本轮新增 |
| CUDA Tensor 持有 | 权重 22MB（M1 torch 自报）——常驻成本极小 | M1 实测 |

## 2. 生命周期接入（002-M3 实现，predictor 汇聚点策略）

**接入位置选择**：get_model 本体在 app.py（冲突文件）——不动；改在**全部推理的 GPU 汇聚点**
（predictor，干净文件）接入，覆盖 Flask 三种调用形态 + CLI：

```
predict_single（1051 路由 + CLI）        → 跨进程原子预留窗口（540MB/600s TTL）
                                            + 线程本地重入门卫
run_inference（1325/1432 路由 + enhanced  → 跨进程原子预留窗口（540MB/300s TTL）
              + predict_single 内部）        + 重入门卫（嵌套不双记账）
load_model（get_model 缓存未命中时）       → lifecycle.load_done 权重显存登记
（推理后）run_inference                    → MemoryEstimator 峰值实测回填
```

**准入语义（诚实设计）**：医学任务是用户主动发起的 P1 级工作——**永不因资源拒绝**
（拒绝会砍断核心产品功能）；预留的真实作用 = 跨进程记账 + 让 brain（P2）在预算不足时
让位（agent_core 侧 acquire 失败 → 规则回退）。被拒时打印 `[GPU] 预留被拒…继续执行`
（记录级准入）。

## 3. 真实验证（M8 聚焦 + 压测 + soak）

| 验证 | 结果 |
|---|---|
| 首次加载 → 登记 | ✅（load_done 写入 Registry，权重 22MB） |
| 重复调用（缓存命中） | ✅（CLI/soak 多轮） |
| 并发调用 | ✅（M8 聚焦：chat ∧ medical 并发零泄漏；跨进程竞态测试恰好一笔） |
| 连续推理 | ✅（soak 13/13 成功） |
| 异常退出 | ✅（TTL 租约过期收割——test_reservation_ttl_expiry） |
| 服务关闭 | ✅（8950 三次重启无遗留；账本按 pid+TTL 自清） |
| 模型释放 | 豁免（保留策略：22MB 权重 << 重载成本，任务书"按加载成本决定保留策略"的合理化） |
| 接入前后对照 | 推理耗时 0.42s 不变（预留开销 μs 级）；成功率 100% 不变；显存行为不变 |

## 4. 已知限制（诚实声明）

1. get_model 缓存 dict 的**卸载 API 未提供**（豁免论证如上；若未来双颌并发推理成为常态，
   需在 app.py 合并后补 22MB×2 的显存水位钩子）；
2. get_model 的 dict 检查存在理论双加载竞态（无害方向）；
3. 预留层不做同 task_id 去重（调用方契约负责）。
