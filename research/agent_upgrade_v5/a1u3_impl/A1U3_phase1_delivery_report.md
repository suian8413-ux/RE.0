# A1U3 阶段 1 交付报告（A1U3_phase1_delivery_report.md）

**日期**：2026-11-06 · **阶段**：第三道门·阶段 1（新工作站首屏 + 后端基础骨架）
**Git**：worktree `feature/v5-phase3-implementation` @ `ea19e4b`（自 cfdd114）

## 1. 首屏交付（计划书 §11.1 十项验收）

**实际运行地址**：`http://127.0.0.1:8021/v5/`（入口）· `http://127.0.0.1:8021/v5/pages/workbench.html`（主工作台）
**启动方式**：worktree 内 `python -c "import sys; sys.path.insert(0,'.'); sys.path.insert(0,'src'); from src.server.app import app; app.run(host='127.0.0.1', port=8021)"`（.venv；服务当前保持运行）
**隔离**：ROOT 路径推导 → 全部数据落 worktree output/，生产 D:/RE.0/output/ 零接触

| # | 验收项 | 结果 | 证据 |
|---|---|---|---|
| 1 | 新页面浏览器实际打开 | ✅ | Chrome headless 200 + 截图 |
| 2 | 主布局对齐 U2 与参考图方向 | ✅ | 01_workbench_desktop.png（九大区域：顶部三段导航/左浮动菜单/影像三联缩略/深青 3D 视口+工具条+方位立方/AI 助手列/底部三面板） |
| 3 | 导航切换有效 | ✅ | 顶部页签+左侧菜单 href；tasks/viewer/settings 页可达 |
| 4 | Agent 区可输入发送 | ✅ | 真实 POST /api/v5/chat（身份问答 200，seq 落库） |
| 5 | 任务区明确结构与状态 | ✅ | Plan 卡渲染 + 任务信息卡（task_status 徽标，12 态映射） |
| 6 | 三维区视口容器 | ✅ | 容器+工具条+方位立方；**明确标注"开发状态·阶段 3 接入"**（无静态截图冒充） |
| 7 | 病例区信息展示 | ✅ | 当前病例字段（store 共享，localStorage） |
| 8 | 产物区展示结构 | ✅ | 影像三联缩略（输入模型/分割结果/QC 概览）+ 底部产物/QC 入口 |
| 9 | 响应式布局 | ✅ | 03_workbench_narrow_1024.png（1024×680：缩略列隐藏/三列变两列/无严重破坏） |
| 10 | 控制台无未解释关键错误 | ✅ | --enable-logging 捕获：零 CONSOLE error |

**截图**：`screenshots/00_index.png`（入口）、`01_workbench_desktop.png`（1440×900 主工作台）、`02_settings_health.png`（健康六层真实渲染）、`03_workbench_narrow_1024.png`（窄屏）。

## 2. 真实能力 vs 开发状态（如实区分）

### 真实接入（REAL）
- Agent 对话：`POST /api/v5/chat` 全链路真实（意图分类→直答/澄清/规划/执行/确认），会话消息落 chat_messages（seq 递增 + client_msg_id 幂等，重复请求实测不重复落库）。
- 健康检查：`GET /api/v5/health` 六层分离真实渲染；GPU/模型加载 = `not_monitored` 如实降级（设置页截图可见）。
- 能力报告：`GET /api/v5/capabilities` 返回真实 14 工具规格。
- 会话恢复：刷新后 messages 按 seq 重建（restoreSession）。
- 任务状态：plan 响应的 task_status 经 states.js 12 态映射渲染；WAITING_CONFIRMATION 时渲染确认/拒绝按钮（真实 confirm_and_continue 链路）。
- 任务轮询：2s 周期/退避/终态停止（store.js pollTask）。

### 开发状态（明确标注，不冒充）
- 3D 视口：容器+交互框架就绪，Three.js 真实模型加载在阶段 3（方案 B viewport_core.js）；页面有橙色 devtag 标注。
- 牙位图谱：设计语义网格（阶段 3 接真实 QC）。
- 快速分割：入口位就绪，阶段 3 接 /segment。
- 任务中心页/产物页：结构就绪，阶段 2/3 接真实数据。

### Mock 使用清单
- **零 Mock**：本阶段未使用任何 Mock Adapter 或固定 Fixture——对话/健康/能力/消息持久化全部为真实接口。

## 3. A1 后端交付明细

| 交付 | 文件 | 说明 |
|---|---|---|
| chat_messages 表 | `src/agent/context/store.py`（+ChatStore） | seq 唯一索引、client_msg_id 部分唯一索引（幂等）、会话隔离、_retry_write；临时目录冒烟：seq 1,2 递增/重复 cmid 去重/跨会话隔离全过 |
| V5 包装方法 | `src/agent/runtime/service.py` | create_task（CREATED+事件）/record_event/update_task_plan/finish_task（终态事件映射）；TaskService 仍为唯一落库入口 |
| V5Agent 落库 | `src/agent/v5/agent_core.py` | _ensure_task/_task_event_emitter/_persist_task_state；handle/replan_and_execute 双路径接入；落库失败不阻断对话（如实降级内存态） |
| 事件转发 | `src/agent/v5/executor_v5.py` | execute(+on_event) 局部回调按 task_id 落步骤事件（step_started/succeeded/failed/needs_confirmation） |
| 蓝图 | `src/server/v5_agent_api.py`（新建） | 9 条路由：chat/sessions/messages/plans/capabilities/health + /v5 静态伺服；错误协议 envelope；file_ids 归属校验（403） |
| 注册 | `src/server/app.py`（唯一改动点） | register_v5_blueprint(app, _get_task_service)——共享 TaskService 单例与 ToolRegistry |

端到端实测（8021）：health 200 六层 / capabilities 200×14 工具 / chat 身份 200（消息 seq 落库）/ 幂等重放不重复 / 空消息 400 INVALID_PARAM / 静态资源 200。

## 4. 回归与生产完整性

| 项 | 结果 |
|---|---|
| test_v5_agent_core | **10/10** |
| test_tool_executor_v5 | **27/27** |
| 路由总数 | 24 既有（行为未动）+ 9 新增 = 33 |
| 生产 tasks.jsonl | 48167 B / 66 行 / sha256 `38ea2509…` ✅ 未变 |
| 生产 agent_context.db | 483328 B / sha256 `247fc0a7…` ✅ 未变 |
| 受保护文件 | predictor.py / teeth_viewer_web.html 零改动 |
| GAP-D1 | 继续登记，未声称补齐 |

## 5. 已知事项与未完成清单

| 项 | 级别 | 说明 |
|---|---|---|
| ChatStore._retry_write 与 TaskStore 重复 | P2 重构项 | 下一提交提取到 _BaseStore |
| tasks.plan_version 列在 V5 replan 时未同步 | P2 | plan_json 已更新；plan_snapshots 表（阶段 2）一并同步 |
| Mock 横幅与底部面板轻微重叠（窄屏） | P3 视觉 | fixed 提示条 z-index，下批调整位置 |
| pause/resume 端点未注册 | 按契约 | NOT_IMPLEMENTED，前端 FEATURE_FLAGS 关闭交互 |
| 三维视口/快速分割/牙位真实 QC | 计划内 | 阶段 3 交付 |
| 任务中心/产物页真实数据 | 计划内 | 阶段 2/3 交付 |

## 6. 下一步（阶段 2：Agent 对话与任务闭环）

会话历史 UI 完整化、任务列表/详情页接 /api/tasks、Plan 卡版本化（plan_snapshots）、事件时间线页、刷新与重启恢复验证。

**阶段 1 门禁自评：首屏十项验收全部通过——"新 UI 可以实际打开并交互"已达成。**
