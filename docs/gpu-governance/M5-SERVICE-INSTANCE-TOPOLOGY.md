# M5-SERVICE-INSTANCE-TOPOLOGY · 服务实例拓扑与版本漂移

> RE0-GPU-GOVERNANCE-002 M5。全部结论经进程命令行 + HTTP 探针 + 静态文件指纹交叉验证（2026-11-15）。

## 1. 实例清单（逐一确认）

| 实例 | PID | 启动时刻 | 解释器 | cwd | 代码版本 |
|---|---|---|---|---|---|
| **8000（生产 Flask）** | 7208 | 2026-11-14 **20:58:25** | 系统 Python311（非 .venv） | **D:\RE.0**（铁证：静态文件实时含本会话改动） | **Python 代码冻结在 20:58 内存快照**——有 avatar reset/switch、无 voice/assistant-state/gpu 路由（404 实测）；**静态 js/css/html 实时**（含 330s 超时修复 + gpu_panel） |
| **8010（VLM 服务）** | 38508 | 早于 11-14 | 系统 Python311（非 venv） | D:\RE.0（相对路径 scripts/vlm_service.py） | 旧代码：裸全局锁、无 FairGate//metrics/优先级/OOM 结构化 |
| **8950（隔离 E2E Flask）** | 29748 | 2026-11-15 09:59 | .venv | D:\RE.0 | **当前全量工作区代码**（voice+assistant+gpu 治理全部在线，/api/gpu/snapshot 实测 200） |
| 8020（Voice Provider） | 42152 | 早于 11-14 | venv | D:\RE.0 | CPU-only，与治理无关 |
| 8797（渲染器宿主） | 49532 | 早于 11-14 | node | — | 浏览器 WebGL，无 CUDA |

**关键机制（易误解点）**：Flask 进程的 Python 代码在**启动时刻载入内存后即冻结**，
而静态文件每请求从磁盘实时伺服 → 8000 呈"前端新 / Python 旧"混合形态。

**导入解析澄清（修正上阶段猜测）**：app.py:29-31 `sys.path.insert(0, _SRC_DIR)` 使
`from inference.predictor import ...` 解析到 **src/inference/predictor.py**（根目录无
inference/ 包）——Flask 与 CLI 共用同一 predictor，GPU 钩子在两条路径上均生效。

## 2. 服务调用图（真实拓扑）

```
用户浏览器（localhost:8000，静态=新前端）
  │
  ├─ 文字/文件对话 ──→ Flask 8000 [Python 快照 20:58]
  │      ├─ /api/v5/chat → Agent(brain: RE0_AGENT_BRAIN=on 实测)
  │      │     ├─ brain.decide_initial → HTTP 8010 [旧代码：裸锁 FIFO，无优先级]
  │      │     └─ Avatar 钩子 → HTTP 8010（同队列）
  │      └─ 医学路由 → get_model（src/inference.predictor，**旧快照无 GPU 钩子**）
  │
  ├─ 隔离验证（8950）→ Flask [当前全量代码]
  │      ├─ brain（RE0_AGENT_BRAIN 默认 off → 规则直答）
  │      ├─ /api/gpu/snapshot → GPU Resource Manager ✓
  │      └─ 医学路径 → predictor（新钩子）+ 跨进程预留 ✓
  │
  └─ GPU 面板（新前端）→ /api/gpu/snapshot
       ├─ 8000 → 404 → 面板诚实降级 "GPU N/A"（设计行为）
       └─ 8950 → 200 → 完整数据

8010 [VLM 独立进程] ←─ 8000/8950/Avatar 均直连
8020 [Provider CPU] ←─ 8000 语音路由（404）→ 前端轮询失败静默降级
8797 [渲染器] ←─ 浏览器 iframe（8000/8950 页面均可）
```

## 3. 版本漂移清单（生产 8000 缺失的能力）

| 能力 | 磁盘代码 | 8000 内存快照 | 影响 |
|---|---|---|---|
| voice 路由 | ✅ | ❌ 404 | 助手语音播报在 8000 页面不发声（前端静默降级） |
| avatar/state 路由 | ✅ | ❌ 404 | 助手 speaking 覆盖失效（chip 状态环仍工作——前端本地） |
| GPU 治理 API | ✅ | ❌ 404 | GPU 面板在 8000 显示 N/A |
| api_client 330s 超时 | ✅（静态实时） | — | **已生效**（前端文件） |
| predictor GPU 钩子 | ✅ | ❌（旧快照） | 8000 内医学推理无登记/无峰值回填 |
| v5_agent_api（1463 行 diff 的当时态） | 当前态 | 20:58 态 | 未知差异——以 20:58 磁盘态为准（不可精确复原，进程内存不可读） |

## 4. 谁在承载真实用户请求

- **8000 = 用户生产入口**（run.py 默认打开 localhost:8000；故障会话 s_b84d067b 经此处理）
- 8950 = 本工程隔离验证（无用户流量）
- 8010 = 两个 Flask 共用的 VLM 后端（唯一的 GPU 计算进程）

## 5. 生产就绪的前置事实（不改任何东西）

1. 8000 重启后即获得 voice/assistant-state/gpu 全部路由 + 新 predictor 钩子（**需用户授权**）
2. 8010 重启后 FairGate/优先级/metrics 生效（**需用户授权**）
3. 静态文件无需任何操作——已实时生效
4. 前端 GPU 面板在 8000 上当前显示 N/A 属**预期诚实降级**，重启 Flask 后自动变为完整数据
