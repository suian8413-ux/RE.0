# MODEL-INVENTORY · 模型资产清单

> RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 M0。显存列均为实测或「待实测-已排期」标注，禁止估算冒充实测。
> 覆盖 RE.0 全部实际运行的 AI 模型，不止 Qwen。

## 1. GPU 模型

### M1 · Qwen3-VL-4B-Instruct（中央多模态决策）
| 字段 | 值 |
|---|---|
| Model ID | `qwen3_vl_4b` |
| 类型 | VLM（LLM+Vision） |
| 路径 | `D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct`（磁盘 8.3GB，BF16） |
| 推理框架 | Transformers + bitsandbytes NF4（auto：权重>6GiB 自动量化，qwen2vl.py:16,45） |
| 加载方式 | **外部独立服务常驻**（scripts/vlm_service.py，端口 8010，由 run.py 拉起/复用） |
| 设备 | CUDA:0 |
| 加载方式细节 | device_map={"":0}，max_new_tokens 默认 512（请求可覆写） |
| 权重显存 | **2795 MB（实测）**：/health 自报 vram_allocated_gb=2.73GB（NF4 后常驻） |
| 推理峰值 | 增量未实测（需 /metrics 上线）；吞吐双态实测见 M1 |
| 空闲占用 | = 权重 + 常驻缓存 |
| 卸载能力 | **已实现**（client.unload() 存在，服务退出时调用；无运行时卸载 API） |
| 调用方 | Agent Brain（agent_core decide_initial/decide_next）、Avatar Brain（integration HttpVLMClient 8010）、VLMRouter（chat 路由） |
| 已知问题 | 全局 Lock 串行（vlm_service.py:49）；VRAM 受桌面挤压时退化 15-25x（11-15 实测）；无运行时优先级字段 |

### M2 · UNet3D 医学分割（上下颌 ×2）
| 字段 | 值 |
|---|---|
| Model ID | `unet3d_lower` / `unet3d_upper` |
| 类型 | 3D CNN（128³ 体素分割） |
| 路径 | `models/finetuned/lower_unet_best.pth` / `upper_unet_best.pth` |
| 推理框架 | PyTorch 2.11 + **AMP autocast FP16**（predictor.py:389-390 已有） |
| 加载方式 | Flask 进程内**按需加载、永不卸载**（app.py get_model/_models 字典缓存，每颌一实例） |
| 设备 | CUDA（load_model 自动选择，predictor.py:108-109） |
| 权重显存 | **22 MB（实测）**：torch.cuda.memory_allocated |
| 推理峰值 | **534 MB（实测）**：max_memory_allocated；0.42s/次 AMP |
| 卸载能力 | **未实现**（Flask 缓存无失效/卸载路径；CLI 模式进程退出即释放） |
| 调用方 | Flask 各分割/检查路由（get_model ×4 处）+ Agent 工具（segmentation backend → predict_single） |
| 已知问题 | 双颌各缓存一份即双份常驻；任务结束后不释放 |

### M3 · 判颌分类器（jaw_classifier）
| 字段 | 值 |
|---|---|
| Model ID | `jaw_classifier` |
| 类型 | 小型分类 CNN |
| 加载方式 | 按需（resolve_auto_jaw，延迟导入） |
| 设备 | 按需延迟导入（jaw=auto 时才加载） |
| 调用方 | 分割 auto 模式 |

## 2. CPU 模型（不占显存，登记备查）

### M4 · kokoro-zh TTS（Voice System）
| 字段 | 值 |
|---|---|
| Model ID | `kokoro_int8_zh` |
| 类型 | TTS（ONNX int8） |
| 路径 | `experiments/voice_tts/models/kokoro-int8-multi-lang-v1_1/`（另有 fp onnx 留档） |
| 加载方式 | Provider 独立进程（8020）启动时常驻，**CPU 硬约束**（engine_kokoro.py:79 `provider="cpu"`；GPU 硬禁实测增量 -9MB） |
| 资源释放 | 常驻但纯 CPU + 575MB RSS（进程内存，非显存） |
| 处置 | **保持 CPU 方案不动**（任务书 M6：不强制迁 GPU） |

### M5 · RuiC-2D Kujira 渲染
| 字段 | 值 |
|---|---|
| 类型 | Live2D 类 WebGL 渲染（livliv player） |
| 加载方式 | 8797 渲染器 iframe 内（浏览器 GPU 进程承担） |
| 显存 | 浏览器进程内（WDDM 无法归因）；画布 72px chip 态极小，展开态中等 |
| 处置 | 前端可见性治理候选（M8 关联）；不重写渲染器 |

### M6 · Qwen2-VL-2B-Instruct（留档）
| 字段 | 值 |
|---|---|
| 路径 | D:\RE.0_vlm_spike\models\Qwen2-VL-2B-Instruct（4.11GB） |
| 状态 | **未运行**（回退备选；auto 量化逻辑会跳过 NF4） |
| 处置 | 保留文件，不加载，不删除 |

## 3. 资源释放能力总评

| 模型 | 卸载 | 保留策略 | 缺口 |
|---|---|---|---|
| qwen3_vl_4b | 进程退出时 | 常驻 | 无运行时卸载 API、无优先级、无排队指标 |
| unet3d ×2 | ❌ | 永久缓存 | Flask 内无卸载路径（本任务补 Hooks；app.py 所有权受限见 FILE-OWNERSHIP） |
| jaw_classifier | 进程内 | 按需 | 待实测 |
| kokoro | 常驻 | 不适用（CPU） | 无 |

## 4. 明确不动的资产（保护清单）
- 全部权重文件（Qwen3-VL-4B/Qwen2-VL-2B/UNet×2/kokoro×2）
- 已冻结的 V4 predictor（segmentation backend 注释明确"冻结文件"）
- Voice 引擎/音色/引擎选型
- Agent Runtime / 授权机制 / 医学影像链路
