# M6-B 模块契约矩阵 + M6-C 冲突登记 + M6-D 集成验证 + M6-E 回归

> 2026-11-08 · 契约核查方式：源码定位（行号级）+ 本轮回归套件锁定。

## 一、模块契约矩阵（M6-B）

历史暴露过的六类契约断裂点，全部已修复并有测试锁定：

| # | 契约点 | 断裂史 | 现状（行号级证据） | 锁定测试 |
|---|---|---|---|---|
| 1 | 分割结果牙数字段 | 执行器只认 `teeth`/`tooth_count`，真实字段是 `fdi_ids` → 真实成功被判失败 | `executor_v5.py:220` 三来源兼容 `teeth ‖ tooth_count ‖ fdi_ids` | G3-11（真实推理）+ tool_executor_v5 27 |
| 2 | collect 结果携带 QC/manifest 明细 | collect 只回 sample_id，M4-C 渲染依据全无 | `executor_v5.py:287-303` 带 `qc.types` + `viewport_manifest` | G3-33~35 |
| 3 | task_artifacts 表写入 | M4-A2 建表后全项目零调用（表真、边假） | `agent_core.py:475,491` `_sync_task_artifacts` 在 collect 成功后写边 | G3-38/39/40 |
| 4 | 产物 URL 签发 | `default_url_builder` 生成 `/m2-assets/...` 死链 | `contracts.py:33` 单一模板 `ARTIFACT_FILE_URL_TEMPLATE`；imaging_tools.py:306 生产签发；`_safe_url` 兜底 | C1 56（14/14 URL 逐个取字节） |
| 5 | 前端回调时序 | `createViewport` onState 在 `wbViewport` TDZ 期触发 → 模块顶层崩溃 | `workbench.html:676` `if (!vpReady) return` 守卫；783/831 生命周期 | 无头 Chrome 渲染实测 |
| 6 | 任务状态枚举两侧一致 | — | `app.py:691` 映射表 ↔ `tasks.html:65` `ST_CLS` 双向覆盖全部 8 态 | D1 13（live 24 任务渲染） |

### 字段/枚举/错误码一致性

| 维度 | 核查结论 |
|---|---|
| 字段名 | `artifact_id/sample_id/task_id/fdi_id/rel_path/sha256` 在 store→tools→API→前端四层一致（B1/C1/G3 断言锁定） |
| 枚举值 | QC 四态（PASS/WARNING/FAIL/NOT_EVALUATED）+ `qc_summary` 取最差、NOT_EVALUATED 不升级——`qc_adapter.py:14` 顺序表与前端 `QC_CLS` 一致 |
| 错误码 | 受控端点语义：404 未登记 / 403 归属不符 / 409 数据不一致 / 400 参数非法——B1/C1/M5-C 逐码断言 |
| 状态转换 | 任务 8 态由 taskstore 终态集驱动；`INTERRUPTED` 附加 `artifact_state`（service.py:322）|
| 数据库模型 | fact 库 v6 / 派生库 v3，WAL；ADR-001 边界未破坏 |
| 事务边界 | 「viewport manifest 文件先于派生库」顺序不变量（A3 R2-3 顺序断言）|
| API 兼容 | V4 路由（/api/files、/api/tasks、/output）零改动保留；V5 全部新增路由 |

## 二、冲突登记（M6-C）

| 编号 | 类型 | 内容 | 处置 |
|---|---|---|---|
| C-1 | 类型 C | `store.py`：character 事件监听器（+66 纯增量）vs 迁移 TaskStore 重构 | **兼容可合**；合流方案见 `M6_branch_inventory.md` §3；本分支不执行合并（类型 E 保护） |
| C-2 | 类型 B | `app.py`：character 可选运行时挂接（+28）vs 迁移路由调整 | 兼容；挂接点相邻不重叠 |
| C-3 | 类型 E | 其他 8 个 AI 分支各有 3-23 独立提交 | 不覆盖、不重置；无文件级交集（inventory §2） |

**无类型 D（数据结构）冲突**：本分支对派生库的全部变更为版本化迁移（v1→v3）+ 可重建设计；无不可逆操作。

## 三、前后端集成验证（M6-D）

| 检查项 | 结果 |
|---|---|
| API 返回字段与前端消费一致 | ✅（D1 13 项 live 断言 + M5-E 13 端点 200）|
| 错误状态正确显示 | ✅（E1 rb-error 路径 + C1 409/404 渲染分支）|
| 分页与过滤 | ✅（B1 D2 三页并集/越界 offset/limit=0 拒绝）|
| 下载受控 | ✅（下载字节 SHA 对账 live）|
| Manifest 与视口一致 | ✅（C2：84 对象逐个字节校验）|
| 任务历史与任务库一致 | ✅（24 条真实任务渲染）|
| 启动恢复与 Reconcile 一致 | ✅（重启演练 reconcile 零增量）|
| 用户确认与后端状态转换一致 | ✅（M3-C 104 + M3-D 52；export_report 票据流程全链）|
| 牙位过滤 UI | 暂缓（I-7，后端已支持，M6-D 评估成本 0.5 天）|

## 四、集成回归（M6-E）

集成改动面 = M5 全部代码变更（qc_adapter/adapter/reconcile/project_tools/v5_agent_api/前端）。
**回归策略：M5-F 全量（本轮重跑）+ 受影响套件变更后复跑**：

| 时点 | 套件 | 结果 |
|---|---|---|
| M5-C 代码变更后 | A3/A4/故障注入/B1/C2/QC | 73/155/77/83/10/15 全 0 FAIL |
| M3-D 审计更新后 | M3-D 全套 | 52/0 |
| 票据测试修正后 | agent_tools | 2/2 |
| 全部变更后 | G3 下颌真实链路 | 41/0（87.9s）|
| 全部变更后 | M5-A/B 活服务 | 36/0（2 NOT_TESTED）|

**结论：集成后关键业务链路全部通过；无未解释的核心冲突；其他 AI 工作零触碰；全部变更可追踪（本分支 Git 提交链）；未合并 main、未推送远程。**

M6 完成标准逐项满足（计划 §5.7）。
