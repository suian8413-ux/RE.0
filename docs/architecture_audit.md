# RE.0 架构审计

## 1. 运行时拓扑

```
浏览器 (Vanilla ES Module)
  │  /v5/* 静态页        │  /api/v5/* JSON        │  /output/* 产物
  ▼                      ▼                        ▼
Flask app (单进程, 8000)
  ├─ V5 Blueprint (v5_agent_api.py)
  │    └─ V5Agent (agent_core) → IntentRouter → PlannerV5 → TaskService
  ├─ V4 路由 (app.py): /segment, /segment-enhanced, /preprocess-view, /cut-preview
  ├─ TaskService (runtime/service.py) ── TaskExecutor(max_workers=1)
  │    └─ ToolRegistry (14 tools) → 模型 / 文件 / QC / 检索
  ├─ TaskStore + FileStore + ChatStore → SQLite output/agent/agent_context.db
  ├─ CharacterRuntime (旁路只读 task_events)
  └─ 可选 VLM 子进程 (8010, 独立 venv)
```

## 2. 分层与耦合

| 关注点 | 现状 | 评价 |
|---|---|---|
| HTTP 层 | app.py 1400+ 行，V4/V5 混布；V5 独立 blueprint | 可运行；V4 遗留端点与新任务语义并存，前端必须明确选择 |
| 业务编排 | `planner.py` 模板规划 + `runtime/service.py` 状态机 | 确定性、可测试、可恢复；没有自由 LLM 规划 |
| 工具层 | 注册表 + 权限（READ/SAFE_ACTION）+ 确认 + 审计 | 边界清晰；`run_segmentation` 是唯一重写操作 |
| 持久化 | SQLite WAL + 本地文件系统 | 单机单用户可用；无迁移框架（schema 版本靠代码内建表） |
| 推理 | Torch 模型常驻进程；`/segment` 同步执行 | 长任务应走任务队列；遗留端点会阻塞请求线程 |
| 前端 | 无构建、无状态库 | 轻量、易部署；无类型约束，需靠约定与测试 |
| 旁路系统 | Character 只读事件 | 设计正确，未侵入核心 |

## 3. 数据与一致性

- **单一事实源**：任务状态只存在 SQLite；文件/产物在磁盘。V4 与 V5 共用同一 TaskService 单例（`app.py:104-115`），不存在双写。
- **产物核对**：任务完成时校验 manifest/STL 数/GLB 成对，失败置 FAILED，避免“假成功”（`service.py:383-428`）。
- **恢复策略**：重启不重跑 RUNNING 任务，标记 INTERRUPTED（`service.py:46-86`）；符合安全优先。
- **确认一致性**：一次性 token + plan_version 校验，防伪造/重放；V4 的 `/confirm` 是另一套旧语义，前端主路径不得使用。
- **风险**：SQLite 无迁移工具；`/output` 无鉴权；`download-to-desktop` 暴露服务器桌面路径（本机演示可用，部署前需移除/限制）。

## 4. 安全与权限

- 无用户认证、无角色权限（确认缺失，不是 UNKNOWN）。
- 事实上的安全边界：本机单用户 + 文件归属校验 + 写操作确认 + 工具权限 + 审计日志。
- 前端约束：不得绕过确认；不得直接构造 `task_id` 调用 V4 `/confirm`；不得把服务器桌面下载当浏览器下载。

## 5. 性能与容量

- 执行器 `max_workers=1`：任务串行，前端需明确排队状态。
- 上传上限 200MB（Flask 配置）；仅网格格式。
- 推理耗时为分钟级（模型 3D U-Net）；前端必须展示阶段进度而非只转圈。
- 样本目录随任务增长，`/api/samples` 全量扫描，无分页；前端应限制展示并做客户端过滤。

## 6. 可测试性

- 后端：pytest 覆盖确认、任务、工具、QC、判颌、恢复、Character。
- 前端：无单测框架；有 Node 凭据流脚本与 `tests/ui_ux/` 资产；浏览器 E2E 需自行编写脚本或人工验证。
- 无 CI 配置证据（UNKNOWN）。

## 7. 架构级结论

1. 后端能力完整度显著高于前端：核心链路已闭环，缺口主要在“暴露与呈现”，不是“重写”。
2. 前端重构应定位为**表现层 + 接入层**升级，禁止改动模型、任务语义、确认协议。
3. 唯一合理的主业务入口是 V5 Agent 任务流；V4 同步分割端点只作兼容/快速预览，并在 UI 中明示限制。
4. 3D 能力必须基于真实 GLB 产物，不能承诺 CBCT 体数据。
5. 知识库没有独立 HTTP 接口，前端只能通过 Agent 检索并展示引用，不得伪造搜索 API。
