# 变更边界审计

## 1. 授权范围（本轮可直接修改）

| 范围 | 路径 | 说明 |
|---|---|---|
| 前端页面 | `src/ui/v5/pages/**`、`src/ui/v5/index.html` | 允许重构布局、组件、交互 |
| 前端资源 | `src/ui/v5/css/**`、`src/ui/v5/js/**` | 允许新增 token、组件、API 客户端扩展 |
| 前端静态资源 | `src/ui/v5/assets/**`（新增） | 仅本地图标/纹理，无外链业务数据 |
| 文档 | `docs/*.md`、`docs/frontend_rebuild/**`（新增） | 审计、设计规范、测试报告 |
| 测试 | `tests/ui_ux/**`（新增浏览器脚本） | 不改既有后端测试 |
| 本地 Git | 提交到 `main` 的本地 commit | **不 push、不合并、不切换 worktree** |

## 2. 必须保护（只读，不修改）

| 资产 | 原因 |
|---|---|
| `src/server/app.py`、`src/server/v5_agent_api.py` | V5 稳定业务链路与 V4 兼容层 |
| `src/agent/runtime/**`、`planner.py`、`tools/**`、`qc.py` | 任务持久化语义、工具权限、QC 规则 |
| `src/agent/v5/confirmation.py` | 一次性授权凭据核心语义 |
| `src/character/**` | Character 核心实现 |
| `src/train/**`、`src/inference/**`、`src/preprocess/**`、模型权重 | 医学算法核心 |
| `output/**`、`data/**`、`output/agent/agent_context.db` | 真实业务数据与数据库 |
| 主工作区未提交/未跟踪文件 | 其他开发线成果 |
| 所有其他 git worktree | 其他 AI 开发线 |

## 3. 高风险操作（必须暂停并单独授权）

- 合并 `main` / push / 正式部署 / 替换正式版本 / 下线 V4。
- 不可逆数据库迁移、删除真实业务数据。
- 修改医学算法核心、改变核心授权语义。
- 覆盖其他 worktree 或未提交成果。
- 改动 Flask 路由契约（新增字段尚需评估，删除/改名一律禁止）。

> 本轮计划中**没有**需要上述授权的操作；若出现，立即暂停该子项并继续其他安全工作。

## 4. 前端改造的“不得越界”清单

1. 不得新增后端接口（如文件列表、CBCT 体渲染、知识库搜索）来“补全”前端；缺口以真实能力呈现或标注不可用。
2. 不得用静态数据伪装真实业务（当前牙位图谱的假 detected 状态必须移除）。
3. 不得绕过 `confirmation_token` 直接确认任务；不得调用 V4 `/api/tasks/<id>/confirm` 作为主路径。
4. 不得改变任务状态文案对应的语义（例如把 INTERRUPTED 显示为失败或完成）。
5. 不得把 `download-to-desktop` 当浏览器下载；浏览器统一使用 `/output/*`。
6. 不得引入 npm 构建链（部署形态为 Flask 静态服务），如需 Three.js 采用与旧查看器一致的 CDN importmap，并提供加载失败兜底。
7. 不得修改 `output/` 内已有样本；只读消费。
8. 不得在 UI 中承诺“医学诊断结论”；QC 文案保留“程序性质检”限定。

## 5. 提交策略

- 每个完成模块一个本地 commit，信息注明模块与验证结果。
- 不提交 `.workbuddy/`、日志、测试临时截图目录之外的脏文件。
- 不提交 `output/`、`data/`、`models/`。
- 当前工作区已有的 `M docs/notes/v43_flask.log` 与未跟踪 research 目录**不纳入**本轮提交。
