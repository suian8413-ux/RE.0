# U0 前端现状审计报告

**审计对象**：`src/ui/teeth_viewer_web.html`（单文件应用，4478 行，75 个函数，保护对象——本阶段零改动）
**审计方法**：只读静态审计（结构标注 / API 调用映射 / 交互流程追踪）。

---

## 一、页面结构（无路由，单页应用）

| 区块 | 位置（行号） | 内容 |
|---|---|---|
| Sidebar | :1347-1682 | Header（心电图装饰）、自动/手动模式切换（:1365）、自动模式纯对话（:1374）、手动三步流程（步骤 1 选牙列 :1410 / 步骤 2 操作方式 :1423 / 步骤 3 分割结果 :1513）、历史分割记录（:1536）、QC 质检报告（:1548）、历史任务（:1566）、MCP 工具生态状态（:1588）、模型信息（:1605）、高级设置（:1651） |
| 3D Viewport | :1685-1758 | 水印、Top bar、Tips、Toast（:1722）、华丽版 Loading overlay（:1725）、牙位详情弹窗（:1749） |
| Three.js | :1760+ | **unpkg importmap CDN 依赖**（V4 已知风险 B-06） |

## 二、交互流程审计

### 2.1 双聊天入口（requestMode 机制）

- `:2988` `requestMode = options.mode || chatAgentMode`，两模式：`router`（AgentRouter）与默认（ChatAgent v3）。
- `:2990-2998` 文件附件按模式隔离（`pendingChatFiles[requestMode]`）。
- `:3015` router 模式分流；`:3056` 每模式独立 sessionId（`ensureChatSessionId`）。
- **现状分类**：IMPLEMENTED / VERIFIED（V4.3.1 浏览器闭环验证过）。

### 2.2 任务轮询

- `:2795` `taskPollers[taskId] = setInterval(tick, 900)`——900ms 轮询 `/api/tasks/<id>`。
- **无 SSE/EventSource**（全文件 0 命中，与阶段 0 审计一致）。IMPLEMENTED / VERIFIED。
- **缺口**：轮询无退避策略；断网时 loading 清理行为是 V4 B-03 未验证风险。

### 2.3 前端实际消费的 API（grep 实测）

`api/tasks`、`api/tasks/<id>`（confirm/cancel/events 由 UI 元素触发）、`api/identity`、`api/samples`、`api/teeth/<sample>`、`api/qc/<sample>`、`api/mcp/status`、`api/files`、`api/download-to-desktop`、`api/download-all-to-desktop`、`agent/chat`、`agent/v3/chat`、`agent/plans/`、`/segment`、`/segment-enhanced`、`/preprocess-view`、`/cut-preview`、`/output/<path>`（静态产物）。

## 三、核心 UI 能力六态分类

| UI 能力 | 状态 | 证据 |
|---|---|---|
| 聊天对话（双模式） | IMPLEMENTED / VERIFIED | V4.3.1 浏览器闭环 |
| 文件上传与上下文 | IMPLEMENTED / VERIFIED | `/api/files` + pendingChatFiles |
| 3D 查看（旋转/缩放/单牙） | IMPLEMENTED / VERIFIED | Three.js + tooth detail modal |
| 手动分割流程（三步） | IMPLEMENTED / VERIFIED | `/segment`、`/segment-enhanced` |
| 切片视图 | IMPLEMENTED / UNVERIFIED | `/preprocess-view`、`/cut-preview` 存在，端到端充分性未单独验证 |
| QC 报告展示 | IMPLEMENTED / VERIFIED | `/api/qc/<sample>` |
| 历史任务 | IMPLEMENTED / VERIFIED（SQLite 范围） | `/api/tasks`（**JSONL 66 条历史不可见**，TD-01） |
| 牙位图谱（FDI 状态分区） | IMPLEMENTED / PARTIAL | FDI 仅 3 处引用；无"待处理/未识别/QC 未通过"独立状态分区——**U1/U2 设计重点** |
| 产物管理/导出 | IMPLEMENTED / VERIFIED | download-to-desktop ×2 |
| Agent 计划展示（Plan/Step 可视化） | **PLANNED** | 前端无 Plan/Step 渲染（仅 agent/plans/ 引用 1 处） |
| 任务暂停/恢复 UI | **PLANNED** | 后端无对应 API |
| 工具能力区（四态展示） | **PLANNED** | 后端 capability_report 已具备，前端无消费 |
| 深色/浅色主题切换 | NOT IMPLEMENTED | 单一浅色主题 |

## 四、错误处理与加载状态

- Toast 系统（`:1722`）+ 华丽版 Loading overlay（`:1725`），错误提示/showToast/catch 相关代码 136 处。
- **已知未验证风险**（V4 B 类继承）：前端断网与 500 故障时 loading 清理行为（B-03）、900s 超时与迟到产物的前端表现（B-02）。

## 五、U1/U2 设计输入要点

1. 自动/手动双模式是现有核心交互，设计需决定其融合方式（而非推翻）。
2. Plan/Step 可视化、工具能力区、牙位状态分区是三大**设计新增区**（后端能力已就绪，前端缺失）。
3. 900ms 轮询在 U2 设计中应考虑任务事件流的更优呈现（SSE 属 A0 范围）。
4. Three.js CDN 依赖维持现状（保护文件零改动约束下，UI 改版不得引入新的外部依赖破坏）。
