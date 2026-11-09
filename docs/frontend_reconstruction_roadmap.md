# 前端重构路线图

## 0. 总体策略

- 形态：保留 Flask 静态服务 + 原生 ES Module，不引入构建链。
- 范围：重做视觉系统与应用外壳，补齐 6 个真实业务页面，替换全部假数据，主链路只走 V5 任务与确认。
- 原则：一页一验收，先链路后装饰；真实 API 优先，缺失能力明确“不可用”，不伪造。
- 复用：`workbench` 的对话/上传/确认逻辑、`character` 的真实接入、旧查看器的 GLB 加载与交互经验。

## 1. 阶段划分与顺序

| 阶段 | 产出 | 关键文件 | 验收 |
|---|---|---|---|
| P0 设计基座 | 设计规范 + 新 token + 组件库 + 应用外壳 | `docs/frontend_rebuild/ui_design_spec.md`、`css/tokens.css`、`css/app.css`、`js/shell.js`、`js/api_client.js` | 全站统一导航、玻璃层级正确、无大面积渐变 |
| P1 工作台总览 | 真实概览页 | `pages/workbench.html`、`js/pages/overview.js` | health/samples/tasks/Agent 均为真实数据 |
| P2 病例管理 | 样本列表 + 详情 + manifest + QC 聚合 | `pages/cases.html`、`js/pages/cases.js` | 真实样本可检索、可跳转、无假字段 |
| P3 三维工作站 | GLB 视口 + 牙位面板 + QC + 下载 | `pages/viewer.html`、`js/viewer/*` | 真实模型加载、逐牙隔离、四态着色、下载可用 |
| P4 分割工作区 | 上传→参数→计划→确认→进度→结果 | `pages/segment.html`、`js/pages/segment.js` | 全链路真实，确认 token 生效，刷新可恢复 |
| P5 任务中心 | 列表/详情/事件/取消 | `pages/tasks.html`、`js/pages/tasks.js` | 状态机完整、SSE 优先、可取消 |
| P6 QC 质控 | 四态总览 + 逐牙明细 + 建议动作 | `pages/qc.html`、`js/pages/qc.js` | 与 `/api/qc` 一一对应 |
| P7 Agent 工作区 | 意图/计划/工具/确认/历史 | `pages/agent.html`、`js/pages/agent.js` | 展示真实 plan/intent/tool/确认/错误 |
| P8 文件与产物 | 会话文件 + 样本产物 + 下载 | `pages/artifacts.html`、`js/pages/artifacts.js` | 不伪造列表接口，下载真实 |
| P9 知识库 | 经 Agent 的 BM25 检索 + 引用 | `pages/knowledge.html` | 引用可回溯、无独立 API 的说明 |
| P10 系统设置 | health/capabilities/identity/mcp/vlm/character | `pages/settings.html` | 真实状态，未知项诚实显示 |
| P11 统一与验收 | 响应式、可访问性、E2E、截图、报告 | `tests/ui_ux/**`、`docs/frontend_rebuild/*` | 构建/接口/E2E/业务四类证据齐全 |

## 2. 依赖关系

```
P0 → P1 → (P2 → P3 → P6) 
        → P4 → P5
        → P7 → P9
        → P8 → P10 → P11
```

- P3/P4/P6 共用任务/样本读取模块（`js/data/*.js`），先做只读数据层再铺页面。
- P7 复用 P4 的确认卡与 P5 的事件时间线组件。

## 3. 每个模块的完成定义（DoD）

1. 页面数据全部来自真实 API（或 manifest/产物），无 mock。
2. 加载态 / 空态 / 错误态 / 无权限或不可用态齐全。
3. 状态文案与后端状态一一映射；不新增未定义状态。
4. 关键动作有防重复提交与失败回滚提示。
5. 桌面 1440 与窄屏 1024 无布局破损；键盘可达主要操作。
6. 通过构建校验（模块语法）+ 浏览器 E2E 冒烟；无法验证项标 NOT VERIFIED。

## 4. 测试计划

| 类型 | 方法 | 覆盖 |
|---|---|---|
| 静态校验 | `node --check` 全部 JS；HTML 链接检查 | 语法/引用 |
| API 契约 | 实际启动服务后 curl / 浏览器网络面板 | 响应字段与映射 |
| 组件/交互 | 浏览器自动化点击、上传、确认 | 关键控件 |
| 集成 | 真实样本 → 任务 → 结果 → QC → 下载 | 主链路 |
| E2E | 浏览器全流程 + 截图 | 用户视角 |
| 回归 | 角色/Character/旧查看器入口 | 不破坏既有 |

## 5. 风险与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| Three.js CDN 不可达 | 3D 空白 | 加载失败态 + 明确提示 + 保留 `/viewer` 入口 |
| 推理耗时长/排队 | 用户误判卡死 | 阶段进度、排队说明、超时文案 |
| 无文件列表 API | 产物页信息不全 | 仅展示会话 file_ids 与样本产物，明示限制 |
| 无认证 | 不可部署公网 | UI 不宣称多用户/权限；文档记录 |
| 现有假数据残留 | 可信度受损 | 全站搜索 devtag/mock 并清零 |
| 大样本列表性能 | 首屏慢 | 限条数 + 客户端搜索 |
| 修改误伤后端 | 破坏稳定链路 | 只改 `src/ui/v5/**`，后端零改动 |

## 6. 明确不在本轮范围

- CBCT/DICOM 体数据、MPR、体渲染（后端不存在）。
- 患者主数据/多用户/角色权限（后端不存在）。
- 自由 LLM 规划、新工具、新任务类型（核心语义受保护）。
- 正式部署、push、合并 main、V4 下线。

## 7. 本轮实施结果（2026-11-09）

| 阶段 | 状态 | 落点 |
|---|---|---|
| P0 设计基座 | 已完成 | `css/tokens.css`、`components.css`、`app.css`、`js/ui.js`、`js/shell.js` |
| P1 工作台 | 已完成 | `pages/workbench.html`（真实 3D + Agent + 牙位图 + 底部三面板） |
| P2 病例管理 | 已完成 | `pages/cases.html` |
| P3 三维工作站 | 已完成 | `pages/viewer.html`、`js/viewport.js`、`vendor/three/**` |
| P4 分割工作区 | 已完成 | `pages/segment.html` |
| P5 任务中心 | 已完成 | `pages/tasks.html`（SSE + 轮询降级 + 取消 + 产物救援） |
| P6 QC | 已完成 | `pages/qc.html` |
| P7 Agent | 已完成 | `pages/agent.html`、`js/agent_console.js` |
| P8 文件与产物 | 已完成（受限） | `pages/artifacts.html`（无源文件列表端点） |
| P9 知识库 | 已完成 | `pages/knowledge.html` |
| P10 设置 | 已完成 | `pages/settings.html` |
| P11 统一与验收 | 已完成 | `docs/frontend_rebuild/*`、`screenshots/*`、真实链路报告 |

未达成的验收项与原因见 `docs/frontend_rebuild/remaining_issues.md`（如浏览器整颌成功链路 NOT VERIFIED、移动端真机未验收、后端 FAILED 误判）。
