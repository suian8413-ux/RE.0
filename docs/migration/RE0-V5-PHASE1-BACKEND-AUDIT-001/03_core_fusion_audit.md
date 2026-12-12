# 03 核心融合审计（Phase 1）

对象：feature/v5-integration @ 2e656f3（工作树 0 dirty）。
方法：14 项交付文档声明 → 逐项与 HEAD 真实代码交叉验证；不信任历史报告。

## 历史报告声称的 9 处修复——HEAD 存在性实测

| # | 修复 | HEAD 验证 | 结果 |
|---|---|---|---|
| F1 | agent_core 终态任务凭据作废 | `TERMINAL` 检查在 confirm_and_continue 消费前 | ✅ |
| F2 | authorization_denied→error 映射 | v5_agent_api `_map_answer` | ✅ |
| F3 | workbench Glass（仅非视口） | VISUAL-001 块在位 | ✅ |
| F4 | 终态拒绝测试 | test_terminal_task_blocks_confirm | ✅ |
| F5 | confirmation.py 删除 | 文件不存在；全仓零 ConfirmationLedger/confirmed_steps/invalidate_plan 残留 | ✅ |
| F6 | 九文件 LF | （提交 ed24874 blob 复核） | ✅ |
| F7 | _CSt 导入修复 | `CharacterState as _CSt` | ✅ |
| F8 | character 路由自举顺序 | 先 `_get_task_service()` 后读 runtime_attached | ✅ |
| F9 | char_full_chain 统一 API 移植 | 24/24（今日复跑） | ✅ |

## G 批次修复（昨日 E2E 期）——HEAD 存在性实测

G-P0-01（service grant_provider ×3 处）/ G-P8-01（匿名降级）/
G-P8-02（find_live）/ G-P8-03（_link_plan_artifacts ×2）/ G-P8-04
（单轮询器 ×5 处）：全部在位 ✅，且经今日运行时复验（见 04/06/07）。

## 遗漏/重复/残留扫描

- main/imaging 关键实现遗漏：与 83c2897 分叉两侧 diff 复核——后端关键面
  （executor 门禁、persistence、GrantAuthority、imaging tools）全部来自
  imaging 线；main 独有后端增量（终态检查）已移植。**无遗漏**。
- 重复实现：确认端点唯一（/api/tasks/<id>/confirm 一个路由 + chat 内
  action=confirm，语义不同、均票据门禁）；无双账本；无重复状态机
  （状态词双形为展示映射问题，已由 states.js 统一出口承接）。
- 旧逻辑残留：全仓 grep 零命中（ConfirmationLedger/confirmed_steps/
  invalidate_plan）。

## 装配顺序与静默异常

- store：`super().__init__`（迁移在 _BaseStore 构造内完成）先于监听器容器
  挂载 ✅（迁移期无监听器，无不完整 schema 风险）。
- app：`_get_task_service` 内 registry → TaskService（同步迁移）→
  character attach → 路由就绪 ✅。
- 静默吞异常清点（11 处 `except Exception`）：逐一核对——
  - 授权/签发路径全部 **fail-closed**（service:287 签发失败→None→门禁拒；
    app 详情签发失败→confirmation=None）；
  - 落库/边/事件类失败不回滚主状态（有注释理由，产物/边可由 reconcile 重建）；
  - agent_core:332 终态查询失败 fail-open 于查询、fail-closed 于授权
    （查询失败不误拒合法用户；票据本身仍需过门禁）——语义可接受，登记
    R-06 观察项。

## 交付文档 vs 生产代码一致性抽查

- 14 报告中的关键代码引用（find_live/_link_plan_artifacts/_grant_provider/
  TaskStore.TERMINAL/门禁三分支）逐一定位核对，**行号级一致**。
- 09 章 E2E 声明的 12 项操作：本审计在今日运行时复测关键 4 项
  （确认链/恢复链/下载/事件重放——见 04/06/07），其余 8 项代码路径
  在位且由回归覆盖。

## 新发现问题（本审计新增）

无 P0/P1。2 个 P3 加固项移入 09 风险册（R-05 task_id 门禁校验缺省、
R-06 终态查询 fail-open），均不阻断切换。
