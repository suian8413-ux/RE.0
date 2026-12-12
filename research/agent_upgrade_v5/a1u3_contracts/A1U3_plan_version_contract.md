# A1U3 Plan 版本持久化契约（A1U3_plan_version_contract.md）· v1.0

**日期**：2026-11-06 · **对应差异项**：D4 · **代码证据**：planner_v5.py:110-158、runtime/service.py:215-245、src/agent/planner.py（save_plan）、store.py:48-63。

## 1. 现状核实（计划书 §6.1/§6.2 逐项）

| 核实项 | 现场结论 | 代码位置 |
|---|---|---|
| 当前版本存储 | tasks.plan_version（INTEGER）+ tasks.plan_json（TEXT）——**仅当前版**，每次 update 覆盖 | store.py:55-56、service.py:224/241 |
| 版本历史 | **仅内存**（WorkspaceContext.current_plan；replan docstring 自述"历史版本留存在 context"） | planner_v5.py:116 |
| V4 快照机制 | **已存在**：任务结束时 `save_plan(plan, self.root)` 将最终计划快照写入 plans/ 目录（生产 198 个文件） | service.py:243-245、planner.py save_plan |
| replan 版本规则 | plan_version+1；**plan_id 新分配**（_new_plan 生成新 plan_…id）；succeeded 步骤按原 step_id 保留（status/result 原样）；failed/skipped/needs_confirmation/pending/running → 重建为 pending；drop_steps 移除 | planner_v5.py:110-158 |
| 刷新/重启恢复 | plan_json 经 tasks 表恢复当前版（执行中由 _on_event 同步快照，service.py:213-218）——**中间版本不可恢复** | service.py:213-218 |

**结论**：当前版持久化已满足；**历史版本追溯缺失**（D4 确认）。不创建第三套任务存储：历史版本在现有 SQLite 库内以新表承载。

## 2. 目标设计：plan_snapshots 表（A1 实施项）

```sql
CREATE TABLE IF NOT EXISTS plan_snapshots (
    snapshot_id  TEXT PRIMARY KEY,           -- snap_<uuid4hex12>
    plan_id      TEXT NOT NULL,              -- 该版本所属计划链的最新 plan_id
    version      INTEGER NOT NULL,
    task_id      TEXT NOT NULL DEFAULT '',   -- 关联任务（可为空：规划未建任务）
    goal         TEXT NOT NULL DEFAULT '',
    plan_json    TEXT NOT NULL,              -- 完整 TaskPlan 快照
    change_reason TEXT NOT NULL DEFAULT '',  -- 变更原因（initial/failed_replan/goal_changed/…）
    kept_steps   TEXT NOT NULL DEFAULT '[]', -- JSON：保留的 step_id 列表
    dropped_steps TEXT NOT NULL DEFAULT '[]',-- JSON：被移除的 step_id 列表
    created_at   TEXT NOT NULL,
    UNIQUE(plan_id, version)                 -- 同一计划链版本唯一
);
CREATE INDEX IF NOT EXISTS idx_plan_snap_task ON plan_snapshots(task_id, version);
```

与既有机制的关系：**tasks.plan_json/plan_version 保持"当前执行版"权威指针不变**（零改动 V4 语义）；plan_snapshots 只增不改（append-only 历史）；V4 的 plans/ 目录 save_plan 兼容保留（任务完成时快照），两处不冲突（目录为完成态存档，表为过程全历史）。

## 3. 版本规则（冻结）

1. **递增**：每次有效重规划 +1（v1→v2→v3…）。"有效"= 计划内容实际变化（goal 变更、步骤增删、失败重规划）；纯查询/确认不产生新版本。
2. **关联**：新版本携带新 plan_id（现状，planner_v5.py:119），plan_snapshots.task_id 提供跨版本链（同 task_id 下按 version 排序即全历史）；replan 事件的 detail 记录 previous_plan_id。
3. **只读查询**：历史版本一律只读；`GET /api/v5/plans/<plan_id>`（A0 端点）返回当前版 + 版本列表；版本内容按 snapshot_id 查询。
4. **变更原因**：change_reason ∈ {initial, goal_changed, failed_replan, capability_drop}；用户留言记入 metadata（detail）。
5. **succeeded 保留**：replan 已实现（同 step_id/action/args/result 原样保留，planner_v5.py:126-133）——历史执行证据不因重规划删除。
6. **失败 Step**：重建为 pending（保留原 step_id 与 args），旧失败原因留存于旧版本快照（plan_json.steps[].error），新版本不携带。
7. **被取消步骤**：drop_steps 移除（不入新版本）；移除证据 = plan_snapshots.dropped_steps + plan_revised 事件 detail。
8. **当前执行计划唯一确定**：tasks.plan_version + tasks.plan_json（服务端权威）；前端不自行拼装"当前计划"。

## 4. 动态重规划示例（契约语义演示）

```text
Plan v1（initial）：inspect → jaw → segment(需确认) → qc → export
  执行：inspect ✓ succeeded，jaw ✓ succeeded，segment 等待确认
用户改目标："分割后还要导出对比报告" → replan(goal_changed)
Plan v2：
  inspect（succeeded 保留，不重跑）→ jaw（succeeded 保留）
  → segment（pending，继承确认要求）→ qc（pending）→ export（新增，depends_on=qc）
  快照记录：kept=[inspect,jaw,segment,qc]，dropped=[]，reason=goal_changed
  事件：plan_revised（detail 含 v1→v2 摘要）
  前端：计划卡显示 "v2 · 已保留 2 个已完成步骤"（A0 §3.2 既有设计）
```

纪律：不删除历史执行记录；不将旧成功步骤伪装为新版本重新执行（succeeded 直通跳过，executor_v5.py:71-73 已实现）。

## 5. 版本与 Event 关联

| 时刻 | 快照动作 | 事件 |
|---|---|---|
| 首次规划 | snapshot v1（reason=initial） | plan_created |
| 重规划 | snapshot v(n+1)（reason + kept/dropped） | plan_revised |
| 任务完成 | save_plan 兼容快照（plans/ 目录） | task_finished |

## 6. 迁移方案

1. 幂等建表（_ensure_schema 模式）+ 迁移前备份 agent_context.db（同 conversation 契约 §9）。
2. 存量任务（生产 38 条）**不回填快照**：历史任务保持现状（plan_json 单版本），仅新任务产生快照——避免改写历史（生产保护红线）。
3. 回滚：`DROP TABLE IF EXISTS plan_snapshots;`（纯新增表，零生产数据损失）。
4. 生产执行时机：用户授权 A1 后，测试库验证先行。

## 7. 测试方案（A1 执行）

| # | 用例 | 验收 |
|---|---|---|
| P1 | 首次规划 | v1 快照落库，reason=initial |
| P2 | replan 一次 | v2 快照、version=2、plan_id 新、task_id 相同 |
| P3 | succeeded 保留 | v2 中 succeeded 步骤 step_id/result 与 v1 一致 |
| P4 | drop_steps | dropped_steps 记录 + 新版本无该步骤 |
| P5 | 历史查询 | 按 task_id 取全版本，v1 内容与创建时一致（不被覆盖） |
| P6 | 刷新恢复 | 重启后当前版（plan_json）与最新快照一致 |
| P7 | 纯确认不升版本 | confirm 前后 plan_version 不变 |
| P8 | 生产兼容 | 存量 38 条任务查询行为零变化 |

**冻结确认**：经用户审查确认后冻结。
