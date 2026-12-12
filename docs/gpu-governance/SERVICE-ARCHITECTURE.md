# SERVICE-ARCHITECTURE · 服务架构与 GPU 调用链审计

> RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 M0。回答任务书 4.3 十问。

## 1. 关键调用链（源码实证）

### 1.1 VLM 服务启动与加载
```
run.py start_vlm_service()
  ├─ _vlm_health() 探活 → 已健康则复用（RE0_VLM_URL 环境变量标记）
  └─ Popen(VLM_PYTHON, scripts/vlm_service.py)
       └─ Qwen2VLClient(model, quantize="auto")   # >6GiB 自动 NF4
            ├─ device_map={"":0}
            └─ client.unload() 仅在服务退出时调用
ThreadingHTTPServer + Handler.lock（全局锁，vlm_service.py:49）
  └─ do_POST /generate → with lock: client.generate(...)  # 串行
```

### 1.2 Agent Brain 调用链
```
POST /api/v5/chat (v5_agent_api.py:361)
  └─ _get_agent().handle(...)                      # 同步阻塞整个请求
       ├─ classify(text)                           # 规则，瞬时
       ├─ brain.enabled() ? RE0_AGENT_BRAIN env    # 默认 off
       │    └─ brain.decide_initial(text, context) # HTTP 8010，同步，预算 300s
       ├─ planner.build_plan / PlanningError       # 规则回退
       └─ _execute_plan_flow → 工具（医学模型按需 get_model）
```

### 1.3 Avatar Brain 调用链
```
chat 路由 → notify_chat_input(message, sid)        # v5_agent_api.py:407-412
  ├─ adapter.interact(state_override thinking)     # 即时，无 GPU
  └─ 后台线程 brain.decide("chat-user-input")      # HttpVLMClient(8010, timeout=180)
       └─ GPU 全局锁排队（与主决策互斥）           # min_interval_s=8.0 节流
```

### 1.4 医学模型调用链
```
Flask 路由（×4 处）→ get_model(jaw) → _models[jaw]（永久缓存，不卸载）
Agent 工具 → segmentation backend.run() → predict_single(model=None) → load_model() 新载
CLI → python -m src.agent.cli segment（独立进程，退出即释放）
predictor.run_inference → torch.amp.autocast("cuda")  # FP16 混合精度已有
```

### 1.5 Voice 链路（CPU 隔离）
```
chat 回复 → voice.runtime.speak → Provider 8020（CPU，kokoro int8）
口型：voice/mouth → 8797 桥 ampStart → 浏览器 AnalyserNode RMS（无 GPU 计算）
```

## 2. 任务书 4.3 十问答

| # | 问题 | 回答（证据） |
|---|---|---|
| 1 | 哪些模型长期占用显存 | qwen3_vl_4b（服务常驻）；unet3d_lower/upper（Flask 内触发一次即永久缓存）【源码+实测】 |
| 2 | 哪些可按需加载 | unet3d（CLI 模式证明可行）；jaw_classifier（已是延迟导入） |
| 3 | 哪些无法安全卸载 | qwen3_vl_4b 运行时卸载无 API（进程级重启才释放；且重启属授权边界） |
| 4 | 可共用推理进程 | Qwen 无重复加载（单服务实例，8010 唯一）；医学模型在 Flask 与 CLI 是两个独立加载上下文（不同进程，非重复加载同一实例） |
| 5 | 必须隔离 | kokoro（CPU 硬约束隔离已存在）；VLM 与医学模型可共存但需显存准入（M1 混合实测数据支撑） |
| 6 | 重复加载同一模型 | 未发现（VLM 单实例；UNet 单例缓存；predictor 直调时会重载——仅在 CLI/工具路径，属按需语义） |
| 7 | 已不用仍持有 CUDA 资源 | UNet 缓存（用完后永久持有）——**是** |
| 8 | 推理后缓存未释放 | torch 推理缓存由 PyTorch 管理（reserved 不还 OS）；VLM 服务无 per-request 清理（合理，避免碎片）；UNet 无推理后清理钩子 |
| 9 | 多服务各自争抢 GPU | VLM（8010）与 Flask 内医学推理（8000/8950 进程）是两个独立 CUDA 上下文，无协同——**核心缺口** |
| 10 | 最严重瓶颈 | ① 8GB 总量被桌面共享（外部，只能建议）；② RE.0 内部：UNet 永久缓存 + 无统一调度/排队指标 + brain-on 同步阻塞（上游任务已修前端超时） |

## 3. 现有 GPU 资源管理代码盘点

| 已有 | 位置 | 说明 |
|---|---|---|
| 量化自适应 | qwen2vl.py resolve_quantize | auto NF4（>6GiB），已有 |
| AMP 混合精度 | predictor.py run_inference | FP16 autocast，已有 |
| 服务健康自愈 | run.py（复用已健康服务）、avatar.html iframe 自愈 | 已有 |
| vram 自报 | qwen2vl client.info['vram_allocated_gb'] | 已有（需暴露为指标） |
| unload() | Qwen2VLClient.unload | 已有（仅服务退出用） |
| CPU 硬约束 | engine_kokoro provider="cpu" | 已有（正确，保持） |

| 缺失（M3 建设目标） |
|---|
| 全局 GPU Monitor（总量/利用率/队列/峰值采集与快照 API） |
| Model Registry（状态机 + 登记） |
| 准入控制（推理前显存评估） |
| 统一排队与优先级（当前全局锁 FIFO 无差别） |
| OOM 分类与恢复 |
| 事件日志（加载/卸载/OOM/排队） |
