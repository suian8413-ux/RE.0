# M6-MONITORING-TRUTH-AUDIT · GPU 面板与监控真实性验收

> RE0-GPU-GOVERNANCE-002 M6。逐字段审计数据来源（2026-11-15，代码复读 + 实测对照）。

## 1. 面板字段来源审计（gpu_panel.js ↔ /api/gpu/snapshot）

| 面板字段 | 数据源 | 口径 | 真实性判定 |
|---|---|---|---|
| 专用显存 used/total | monitor → nvidia-smi memory.used/total | Dedicated（权威口径） | ✅ 实测，可追溯 |
| 利用率/温度 | nvidia-smi utilization.gpu/temperature.gpu | 驱动采样 | ✅ 实测 |
| 窗口峰值（5min） | Monitor 环形缓冲 max | 同口径聚合 | ✅ |
| 计算进程数 | nvidia-smi --query-compute-apps | 数量（非显存） | ✅（WDDM 限制下诚实只报数量） |
| VLM 自报 alloc | /health vram_allocated_gb → monitor.report_service | **进程内 torch allocated**（≠进程 WDDM 提交 5759MB） | ✅ 已标注"(自报)"且口径独立——**不与总量相加**（M0 纪律） |
| 模型状态/权重/峰值 | Registry（bootstrap 实测常量 + predictor 回填） | 实测值 | ✅ |
| 队列（gate/waiters/超时） | VLM /metrics（8010 重启后）或 selfreport | 服务进程内 | ✅ 不可达时显示"N/A（8010 /metrics）"——诚实降级 |
| 事件（OOM/准入/队列超时） | Monitor 事件环 | 治理层记录 | ✅ |
| 预留账本 | reservations.snapshot() | **调度承诺口径**（非 CUDA 实分配） | ✅ 002-M3 新增；字段语义已在代码注释区分两口径 |
| GPU N/A 态 | /api/gpu/snapshot 404/降级 | — | ✅ 旧实例（8000）实测显示 N/A，不伪造 |

## 2. 审计发现与处置

| # | 发现 | 严重度 | 处置 |
|---|---|---|---|
| 1 | VLM 自报 2795MB 与 WDDM 进程提交 5759MB 差异巨大（CUDA 上下文+保留池+提交粒度） | 提示 | 两者口径已在面板分离展示（服务自报独立行）；新增文档口径说明（M0-ENVIRONMENT-AUDIT §3）；**禁止相加**纪律已在三份文档声明 |
| 2 | 8000（旧 Python）下面板永远 N/A | 预期 | 设计行为（诚实降级）；拓扑文档已说明重启后自动恢复 |
| 3 | 隐藏页轮询 | — | 已实现 ×4 降频（gpu_panel.js tick 的 document.hidden 分支）；5s 基频只读轻端点，合规 |
| 4 | 数据更新时间 | 提示 | 面板 sub 行已显示窗口峰值/采集降级状态；snapshot ts 由后端透出。**本轮增强**：sub 行追加"更新于 HH:MM:SS" |
| 5 | 助手/灵动岛/页面影响 | — | z-index 940（charWidget 990/assistant 951 之下）；零新增轮询冲突；E2E 已验证共存 |

## 3. 本轮最小增量修复

- gpu_panel.js：sub 行追加数据更新时间（要求 4：过期数据显示更新时间）；
- api.py：+reservations 快照（跨进程账本可见性）。

（改动 2 处，均在前任务已建立的文件与模式内。）
