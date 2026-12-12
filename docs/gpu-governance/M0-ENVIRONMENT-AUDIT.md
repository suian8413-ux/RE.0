# M0-ENVIRONMENT-AUDIT · GPU 环境审计

> RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 阶段 M0。日期：2026-11-15。
> 全部数据为实时采集（nvidia-smi / python 运行时自检），非推测。

## 1. 硬件与驱动

| 项 | 值 |
|---|---|
| GPU | NVIDIA GeForce RTX 5060 Laptop GPU |
| 驱动 | 573.01 |
| CUDA（驱动支持上限） | 12.8 |
| 显示模式 | **WDDM**（Windows 桌面 GPU 共享模式；关键约束：NVMI/nvidia-smi 的进程级显存占用返回 N/A，无法按进程精确归因显存） |
| 总显存 | 8151 MiB（专用 Dedicated） |
| 采集时点占用 | 7344-7450 MiB（≈90-91%），利用率 11-23%，49-50°C，15-17W/70W |

**WDDM 约束对工程的影响**：本机无法从 API 精确获得"每个进程的专用显存占用"（均为 N/A）。
监控体系必须诚实标注 N/A，采用「总量 + 进程存在性 + 推理服务自报 torch.cuda 统计」三层口径。

## 2. 软件栈（.venv 实测）

| 项 | 值 |
|---|---|
| Python | 3.11.3 |
| PyTorch | 2.11.0+cu128 |
| CUDA Runtime（torch） | 12.8 |
| cuDNN | 91900（9.19） |
| bitsandbytes | 0.50.2（NF4 量化依赖，已安装） |
| pynvml | **未安装**（监控走 nvidia-smi CLI，不新增依赖） |
| VLM venv | D:\RE.0\.venv（run.py 复用主 venv）+ sherpa venv（voice） |

## 3. 显存口径定义（任务书要求，禁止混用）

| 口径 | 来源 | 本机可用性 |
|---|---|---|
| Dedicated GPU Memory（专用显存） | nvidia-smi memory.used/total | ✅ |
| Shared GPU Memory（共享内存溢出） | nvidia-smi 无直接字段；任务管理器可见 | ⚠️ 仅人工核对，程序内 N/A |
| CUDA Allocated | torch.cuda.memory_allocated()（进程内） | ✅（VLM 服务/医学进程各自可报） |
| CUDA Reserved | torch.cuda.memory_reserved()（进程内） | ✅ |
| 模型权重占用 | 加载后 allocated 基线 | ✅ 实测 |
| KV Cache | 随上下文/生成长度变化（进程内） | ✅ 差分实测 |
| 推理临时显存 | 峰值 - 权重 - KV | ✅ 差分实测 |
| 峰值/碎片 | torch.cuda.max_memory_allocated / 碎片比 | ✅ 进程内 |

**禁止行为**：跨进程把 nvidia-smi 总量与进程内 torch 统计直接相加（口径不同）。

## 4. GPU 进程清单（采集时点）

计算进程（C）：仅 1 个 —— PID 38508 `python.exe`（Qwen3-VL-4B VLM 服务，端口 8010）。
图形+计算（C+G）：~25 个，无法精确归因显存（WDDM N/A）。归类：

| 类别 | 进程 | 归属判定 |
|---|---|---|
| RE.0 自身 | python(8010 VLM)、python(8000 Flask)、python(8950 隔离 Flask)、python(8020 Provider)、node(8797 渲染器宿主)、浏览器内 RE.0 WebView | 明确 |
| 开发工具 | ZCode.exe ×2、Trae CN、Qoder ×2、DeepSeek Harness、WorkBuddy、WindowsTerminal | 外部 |
| 桌面/通讯 | Weixin ×2、WeChatAppEx、QQNT、CokeCloud、bilibili、Creative App | 外部 |
| 系统壳层 | StartMenuExperienceHost、SearchHost、TextInputHost、CrossDeviceResume、ShellHost、PhoneExperienceHost、msedgewebview2 | 外部 |
| 创作/浏览器 | blender.exe、其他 WebView 实例 | 外部 |

**保护规则声明**：外部进程一律不杀、不禁用。治理只在 RE.0 自身可控边界内实施 + 提供用户侧建议。

## 5. 显存紧张的结构性原因（M0 结论）

1. **8GB 消费级 GPU 被桌面全量共享**（WDDM）：RE.0 的 4B 模型只是众多租户之一；
2. RE.0 自身可控部分：4B 服务（NF4，常驻）+ 医学 UNet（按需加载后**永不卸载**，见 MODEL-INVENTORY）
   + 浏览器 WebGL 画布（Kujira 渲染器 + three.js 工作台）；
3. 历史实测（2026-11-15 文件超时任务）：4B 在 91% VRAM 下生成吞吐退化 15-25 倍
   （96tk：健康 ~2-10s → 受压 ~50s）——退化与桌面负载相关，RE.0 无法单方面根治；
4. 结论：治理主战场 = ① RE.0 自身模型的按需生命周期；② 推理排队与优先级；
   ③ OOM 预防与恢复；④ 可观测性；⑤ 用户侧显存卫生建议（写进报告，不擅自执行）。
