# GPU-PROCESS-INVENTORY · GPU 进程清单与服务归属

> RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 M0。采集时点：2026-11-15 09:43。
> WDDM 模式下进程级显存为 N/A——本清单记录**进程存在性 + 端口 + 角色**，显存归因依赖推理服务自报。

## 1. RE.0 自身服务

| PID | 端口 | 进程 | 角色 | GPU 关系 | 启动来源 |
|---|---|---|---|---|---|
| 38508 | 8010 | python | VLM 服务（Qwen3-VL-4B, NF4） | **计算进程（C）**，RE.0 唯一 CUDA 常驻 | run.py start_vlm_service（昨日复用） |
| 7208 | 8000 | python | 生产 Flask（昨日 20:58 快照，brain=on） | 间接（医学模型按需加载进此进程） | 用户/前次会话 |
| 29748 | 8950 | python | 隔离 E2E Flask（当前全量代码） | 同上（未触发医学加载） | 前任务 evals/assistant/e2e_server.py |
| 42152 | 8020 | python | Voice Provider（kokoro int8） | **无 GPU**（CPU 硬约束） | 独立进程 |
| 49532 | 8797 | node | RuiC-2D 渲染器宿主（WebView 承载 canvas） | 浏览器 GPU（WebGL） | 独立进程 |
| — | — | IAB/浏览器 | RE.0 前端 + three.js 工作台 + Kujira iframe | 浏览器 GPU 进程内 | 用户会话 |

## 2. 外部进程（C+G，约 25 个，全部不杀不禁用）

| 类别 | 进程 |
|---|---|
| 开发工具 | ZCode ×2、Trae CN、Qoder ×2、DeepSeek Harness、WorkBuddy、WindowsTerminal |
| 通讯/桌面 | Weixin ×2、WeChatAppEx(RadiumWMPF)、QQNT、CokeCloud、CrossDeviceResume、PhoneExperienceHost |
| 系统 | StartMenuExperienceHost、SearchHost、TextInputHost、ShellHost、msedgewebview2 ×N |
| 创作/媒体 | blender.exe、bilibili、Creative App |

**归属纪律**：无法确认归属的进程不认定为无用进程（任务书 4.1）；外部治理仅以「用户侧建议」形式输出。

## 3. 显存归因口径（本机现实）

```
总专用显存（nvidia-smi） ──┬── RE.0 计算进程：torch.cuda 自报（allocated/reserved/峰值）✅ 可精确
                          ├── RE.0 浏览器侧：WebGL 画布（WDDM N/A，仅可测「开启/关闭差分」）
                          └── 外部桌面进程：N/A（仅存在性）
```

→ GPU Monitor 设计（M3）：总量 + 利用率 + 温度为权威；RE.0 服务进程通过 /metrics 自报
torch 统计；浏览器侧差分测量；不伪造进程级数字。
