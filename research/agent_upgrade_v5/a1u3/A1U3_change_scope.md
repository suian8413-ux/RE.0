# A1U3 变更范围与并行任务分解（A1U3_change_scope.md）· v1.0

**日期**：2026-11-06 · **性质**：第四步交付物——A1 与 U3 的并行任务分解、文件修改范围、依赖关系与测试矩阵。
**生效条件**：用户确认联合核对报告并明确授权正式实施后生效；生效前不发生任何代码改动。

---

## 1. 文件修改范围（冻结基线：worktree HEAD cfdd114）

### 1.1 A1 后端允许修改/新建

| 文件 | 动作 | 内容 |
|---|---|---|
| `src/server/v5_agent_api.py` | 新建 | Flask Blueprint：八端点（api_contract §1.1）；路由只收请求/校验/调服务/返回 |
| `src/server/app.py` | +1 行 | 蓝图注册（唯一改动点，契约冻结期间禁止其他改动） |
| `src/agent/v5/executor_v5.py` | 修改 | +PAUSED 状态位（步骤边界语义）；pause/resume 方法 |
| `src/agent/v5/agent_core.py` | 修改 | 任务落库（TaskStore 接入）；会话消息写入 |
| `src/agent/v5/context.py` | 修改 | +session_id 支持；消息 seq |
| `src/agent/context/store.py` | 修改 | +chat_messages 表（迁移脚本 + 备份 + 回滚）；NEEDS_REVIEW/PAUSED 状态支持 |
| `src/agent/runtime/service.py` | 谨慎修改 | 仅在 V5 任务编排需要处增量；V4 行为零变化 |
| `tests/test_v5_agent_api.py` 等新测试 | 新建 | A0 test plan A/C 矩阵 |

### 1.2 U3 前端允许新建（待用户确认技术栈 D6/R-U1）

| 文件 | 动作 | 内容 |
|---|---|---|
| `src/ui/v5/` 目录 | 新建 | 九页面实施（U3.1~U3.8）；设计令牌 CSS 对齐 U2 v1.1 |
| `src/ui/v5/api_client.js` | 新建 | 唯一 API 出口（契约实现 + Mock Adapter 显式标记） |
| `src/ui/v5/viewport.js` | 新建 | Three.js 视口模块（能力源自 teeth_viewer_web.html 复用分析，**该文件本身零改动**） |
| 既有 `src/ui/teeth_viewer_web.html` 等 | **禁止修改** | 受保护；V4 原有页面零改动 |

### 1.3 明确禁止（承接计划书第十一章 17 条）

P3 迁移 / 双事实源合并 / 删生产数据 / 改分割算法 / 改 predictor.py / 改 teeth_viewer_web.html / mock 冒充真实 / 静态 JSON 冒充实时 / CPU 冒充 GPU / 扩 FDI 范围 / 计划功能显示为可用 / 篡改业务状态 / 新生产库 / 新状态体系 / 重写 V4 链路。

## 2. 并行任务分解

### A1 后端工作流（六任务）

| 任务 | 内容 | 依赖 | 验收 |
|---|---|---|---|
| A1.1 HTTP 接入层 | Blueprint + 八端点 + 校验/错误处理 | 契约冻结 | 八端点独立可测；非法输入明确错误；既有路由回归过 |
| A1.2 Agent Core 接入 | handle→HTTP 打通；区分规则/VLM/真实工具/模拟四类 | A1.1 | 自然语言经真实 HTTP 生成计划；确认门禁真实有效 |
| A1.3 任务持久化 | V5 任务写 TaskStore；chat_messages 表；重启恢复 | A1.2 | 详情可查；重启状态符合恢复策略；迁移脚本就绪 |
| A1.4 真实工具接入 | 八工具逐一核实；segmentation.run 真实执行六条纪律 | A1.2 | 真实产物存在可读；真实 QC；DEGRADED/UNAVAILABLE 如实报告 |
| A1.5 动态调整 | 补充/拒绝/确认/失败重规划/新要求更新；已完成步骤不抹除 | A1.3 | 基于真实任务状态，非对话文字 |
| A1.6 健康分层 | 六层健康端点（进程/API/模型加载/工具注册/工具执行/GPU） | A1.1 | GPU 无接口时如实"未检测"（R-LEG2） |

### U3 前端工作流（八任务）

| 任务 | 内容 | 依赖 | 验收 |
|---|---|---|---|
| U3.1 主工作台 | 全局导航/病例信息/Agent 输入/Plan 卡/确认门禁/3D 视口/牙位/快速分割/任务状态/QC 入口 | 契约冻结 + API Client | 布局对齐参考图；3D 视口核心地位不被挤压 |
| U3.2 三维工作区 | 模型加载/旋转缩放平移/单牙聚焦/牙位图谱/分割查看/返回 | viewport.js | 真实模型加载，非截图 |
| U3.3 任务中心 | 列表/筛选/详情/Plan 版本/Step 状态/Event 时间线/取消 | /api/tasks 复用 | 数据全来自后端；总数=各状态和 |
| U3.4 病例文件 | 列表/白名单导入/类型识别/详情/影像与产物查看/QC 查看/任务关联 | /api/files | ArtifactStore 未实现能力不伪装 |
| U3.5 产物 QC | verdict/复核/验收三态分离/牙位状态/指标/追溯链 | A1 产物端点 | NOT_EVALUATED≠PASS；缺失≠不支持 |
| U3.6 工具能力中心 | 八工具四态 + 依赖/权限/超时/副作用/最近检测 | /api/v5/capabilities | 15=14 Legacy+1 新增口径；演示工具不计入 |
| U3.7 设置 | 服务健康六层/Agent 模式/模型路由/配置/存储/版本 | A1.6 | 每项状态带数据来源与更新时间 |
| U3.8 全局状态体系 | 加载/空/错误/网络异常/确认弹窗/失败/复核 | U3.1 | 状态图集按真实业务态实施 |

### 协调工作流

契约维护、Mock Adapter 清单管理、每日协作记录（后端完成/前端完成/接口变化/联调页面/阻断项）、双哈希登记。

## 3. 依赖关系与阶段门禁（计划书第八章六阶段）

```text
阶段0 联合核对+契约冻结（本报告，已完成待确认）
  ↓ 用户授权
阶段1 骨架并行：A1.1+A1.6 ‖ U3 布局/路由/API Client/错误处理
  → 验收：前端启动、后端启动、API Client 访问真实接口、V4 入口不破坏
阶段2 任务闭环：A1.2+A1.3 ‖ U3.1 对话/Plan卡/确认/任务中心
  → 验收：浏览器提交任务→真实规划→确认→执行→查询
阶段3 工具与影像：A1.4 ‖ U3.2/U3.4/U3.5/U3.6
  → 验收：真实工具结果展示、三维真实加载、产物 QC 可追溯
阶段4 动态与异常：A1.5 ‖ U3.8
  → 验收：补充/拒绝/暂停/失败/重规划全链路，前后端状态一致
阶段5 整体联调：API/状态/事件/对话/确认/工具/三维/产物/QC/恢复/取消/异常
  → 验收：所有关键页面真实数据，禁用 Mock
阶段6 I0 整体验收（独立报告）
```

## 4. 测试矩阵

### 4.1 A1（继承 A0_integration_test_plan，端口 8021，worktree 隔离）

| 组 | 套件 | 通过标准 |
|---|---|---|
| A | A1~A12 新链路场景（身份/capability/上传/规划/确认门禁/不可用不编造/QC FAIL/replan/暂停恢复/刷新恢复/历史查看/失败原因） | 12/12 |
| B | 回归：agent_chat 19 + vlm 11+38 + agent_router 29 + tool_executor_v5 27 + v5_agent_core 10 + task 套件 | 全过 |
| C | 异常：非法迁移 409 / 跨会话 403 / 重复 confirm 幂等 / 轮询退避 / 超长 400 | 5/5 |
| D | 生产完整性：tasks.jsonl 双哈希 + 66 行；SQLite 哈希；/api/tasks 快照对比 | 零变化 |

### 4.2 I0 端到端（计划书第九章 18 场景）

I0-01~18 逐条真实浏览器执行；标注纪律 REAL/MOCK/FIXTURE/UNVERIFIED；关键场景不得以 MOCK/FIXTURE 通过；GPU 场景 UNVERIFIED 如实单列。

### 4.3 U3 页面验收

九页面逐页：视觉（对齐 U2 v1.1 + 主工作台参考图对比截图）、交互（录屏/截图）、真实数据联调确认（Mock 替换清单）。

## 5. 交付物索引（计划书第十二章）

- 联合：A1U3_api_contract / state_contract / event_contract（本目录，已产出待冻结确认）+ integration_report + issue_register（实施期）
- 后端：A1_implementation_report / A1_api_test_report / A1_agent_integration_report / A1_data_integrity_report / A1_tool_execution_report / A1_backend_e2e_report
- 前端：U3_frontend_implementation_report / U3_page_acceptance_report / U3_visual_consistency_report / U3_interaction_test_report / U3_browser_test_report + 九页面实现 + 参考图对比截图
- 终局：I0_acceptance_report
- 所有报告含：实际修改文件、Git commit、测试命令与结果、关键日志、REAL/MOCK 区分、已知问题、风险建议。
