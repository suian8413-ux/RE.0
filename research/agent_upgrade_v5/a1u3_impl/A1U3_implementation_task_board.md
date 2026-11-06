# A1U3 实施任务看板（A1U3_implementation_task_board.md）

**日期**：2026-11-06 · **分支**：feature/v5-phase3-implementation · **持续更新**

## 六阶段看板

| 阶段 | 内容 | 状态 | 交付 |
|---|---|---|---|
| 0 | 基线冻结与实施准备 | ✅ 完成 | phase0_baseline_report / frontend_migration_matrix / 本看板 |
| 1 | 新工作站首屏 + 后端骨架 | 🔄 进行中 | 运行地址+截图+浏览器报告 / chat_messages+蓝图 |
| 2 | Agent 对话与任务闭环 | ⬜ | 真实请求→Task→Plan→事件闭环 |
| 3 | 医学工具与三维影像 | ⬜ | 真实工具/视口/牙位/QC |
| 4 | 动态规划与异常处理 | ⬜ | replan/取消/恢复/幂等 |
| 5 | 九页面整合与迁移 | ⬜ | 迁移矩阵全闭环 |
| 6 | I0 整体验收 | ⬜ | I0_final_acceptance_report |

## 阶段 1 任务分解

| # | 线 | 任务 | 状态 |
|---|---|---|---|
| 1.1 | A1 | store.py +ChatStore（chat_messages：seq/client_msg_id 幂等/查询） | ⬜ |
| 1.2 | A1 | TaskService + V5 包装方法（create_task/record_event/update_task_plan/finish_task） | ⬜ |
| 1.3 | A1 | V5Agent 落库接入（任务分支四调用点 + 会话消息写入） | ⬜ |
| 1.4 | A1 | v5_agent_api.py 蓝图（chat/sessions/messages/capabilities/health/plans + /v5 静态伺服 + 错误协议） | ⬜ |
| 1.5 | A1 | app.py 蓝图注册（唯一改动点） | ⬜ |
| 1.6 | U3 | 设计令牌 tokens.css + 组件 components.css | ⬜ |
| 1.7 | U3 | api_client.js / poller.js / states.js / store.js | ⬜ |
| 1.8 | U3 | 主工作台 workbench.html（导航/Agent 区/任务规划区/三维容器/病例产物区） | ⬜ |
| 1.9 | U3 | index.html 全局导航页 | ⬜ |
| 1.10 | 验证 | 8021 隔离启动 + headless 截图（桌面/窄屏）+ 控制台检查 | ⬜ |

## 阶段 1 验收清单（计划书 §11.1 十项）—— 全部通过

- [x] 新页面浏览器可打开
- [x] 主布局对齐 U2 与参考图方向
- [x] 导航切换有效
- [x] Agent 区可输入发送
- [x] 任务区有明确结构
- [x] 三维区有视口容器（开发态明确标注）
- [x] 病例区信息展示
- [x] 产物区展示结构
- [x] 常见桌面窗口布局正常
- [x] 控制台无未解释关键错误

## 契约变更记录

（冻结；实施中如需变更按 §9.2 流程在此登记）
