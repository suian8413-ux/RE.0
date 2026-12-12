# 09 风险册（Phase 1 后端审计）

分级：P0（阻断切换）/ P1（切换前应解决）/ P2（兼容/非关键）/ P3（优化）。

## P0

无。

## P1

无（后端审计范围内）。

## P2

| ID | 位置 | 问题 | 复现/证据 | 影响 | 修复建议 | 阻断切换？ |
|---|---|---|---|---|---|---|
| R-01 | git 关系 | main 已前进 3 个前端提交（755c84e→ccbb13e），**V5 切换前必须再做一次 main→integration 合并**；workbench.html（+1023 行）与融合线 D3/确认链修改会真实冲突 | `git log feature/v5-integration..main`；diff stat | 切换流程多一步；冲突解决不当会丢前端或 D3 功能 | 合并由前端定稿后执行，workbench 以「前端视觉为基体+回植 D3/确认链/双形状态」逐块解决 | 否（流程项，但切换前必须完成） |
| R-02 | service.py:189/app.py:629 | 任务级票据绑定以 task_id 兜底（pending_step_id 零生产者），粒度粗于 chat 步骤级 | 代码 + 昨日融合报告 K-I02 | 纵深防御弱化（仍绑 plan/version/task，不可跨任务） | 两侧同步改为真实 waiting step 绑定 | 否 |
| R-03 | v5_agent_api startup | 启动恢复报告进程级缓存，运行中新 WAITING 任务不在报告（?recheck=1 可强查） | 代码精读 + E2E 观察 | 恢复入口可能漏最新任务 | 前端带 recheck 或改为实时查询 | 否 |
| R-04 | router 权限规则 | 训练类问句被过宽拦截（test_intent_routing F04，imaging 基线同样失败） | 今日复跑失败保留 | 用户体验（fail-closed 方向安全） | 细化训练意图判别 | 否 |

## P3

| ID | 位置 | 内容 | 建议 |
|---|---|---|---|
| R-05 | tools/executor.py consume | grant_context 无 task_id 时 task 维度校验跳过（service 路径 task_grant_ctx 未含 task_id）；plan/version/step/args 仍强绑，实际绕过不可达 | task_grant_ctx 补 task_id |
| R-06 | agent_core.py:332 | 终态查询失败 fail-open 于查询（票据仍需过门禁）；文档语义可接受 | 保持，注释已声明 |
| R-07 | find_live+并发 issue | 并发详情请求竞态：先签票被重签压制撤销，下一轮询自愈 | 可改为 find_live 后加锁签发；当前自愈可接受 |
| R-08 | SSE 端点 | 无 Last-Event-ID 断线续传（前端轮询未触发） | 升级 SSE 时补 |
| R-09 | 账本进程内存态 | 重启=票失效（安全默认）；多 worker 需 sticky/外置账本（ADR-004） | 多实例部署前决策 |

## 需要前端定稿后联合验证的事项

1. main 新 UI（Liquid Glass 重构）与融合线 workbench 的 D3 事件轮询/
   恢复确认/双形状态/hasCredential 是否在合并后仍完整（R-01 的验收面）。
2. 确认链字段（confirmation_token）在最终 UI 的传递。
3. 浏览器 12 项 E2E 在最终前端上的复跑。
