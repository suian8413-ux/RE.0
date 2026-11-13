# 05 App 生命周期与 Character 集成报告

## 装配链（融合后实测）

`Registry → TaskService → Character Runtime → Routes`

- `_get_task_service()`：build_v5_registry（V4+医学工具唯一装配）→
  TaskService（构造内完成 m4 迁移+备份，同步完成）→ `_attach_character_runtime`。
- 懒加载语义保持：蓝图注册不实例化；character 路由自举 `_get_task_service`
  （先装配后读 runtime_attached——本任务修复的 W2 顺序缺陷）。

## Character 接入（main 三件 + 融合修复）

- `_character_runtime` 全局 + `_attach_character_runtime(service)` +
  GET/POST `/api/v5/character(/test)` 两路由——全链实测 200/降级。
- **融合缺陷修复**：`_CSt`（CharacterState）导入行在融合中丢失 →
  NameError 被静默吞掉 → runtime 永远 None（app.py try/except 全包把
  错误藏了）。修复后 runtime_attached=True 全链生效。
- 故障隔离验证：Character 可选组件失败静默降级不影响医学核心
  （_attach try/except 全包 + 毒监听器 L12a/b 不阻断写库——24/24）。

## 解耦验证

- Character 事件 = TaskStore post-commit 监听器只读旁路；零回写通道
  （P3 JSONL 桌宠通道单向脱敏输出，六态序列 L11a/b/c 实测）。
- 医学链路在 Character 完全禁用（RE0_COMPANION_DISABLE=1）时照常工作
  （workspace_api 双态用例）。

## 启动恢复（M4-E 融合态）

- `/api/v5/startup` 三类分流横幅（待重新确认/执行中断/等待输入）——
  浏览器实测横幅「待重新确认 3→4」随任务演进正确。
- G-P5/G-P8 新增：恢复入口闭环——启动后对最近 WAITING 任务开轮询，
  任务详情票据走任务级确认端点恢复（浏览器两度实测闭环至 COMPLETED）；
  单轮询器纪律防恢复轮询与活跃任务互扰。

## 服务生命周期实测

- 融合树服务三次重启（加载修复），每次启动：迁移检查通过、
  恢复报告正确、任务/事件/产物零丢失、character 挂接成功。
- 健康端点分层（flask/agent_core/api_reachable ok；GPU/模型如实
  not_monitored/降级声明——不伪造 200 全绿）。

结论：**生命周期与 Character 集成 PASS**。
