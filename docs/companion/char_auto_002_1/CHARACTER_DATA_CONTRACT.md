# CHARACTER_DATA_CONTRACT.md — 数据契约（以真实代码为准）

## GET /api/v5/character 响应（实测 schema）
```jsonc
{ "ok": true,
  "runtime_attached": true,
  "snapshot": {        // CharacterManager.snapshot()
    "state": "EXECUTING",          // 10 态枚举词
    "tool": "run_segmentation",    // 当前工具（仅 EXECUTING 保留）
    "task_id": "task_...", "task_status": "RUNNING",  // 任务状态原词保留
    "updated_at": "...", "last_event_id": "...",
    "is_degraded": false, "degrade_reason": "",
    "profile": { "character_id", "display_name", "renderer", "asset_ref" },
    "counters": { "consumed", "duplicates", "unknown", "errors", "protected", "seen" } },
  "adapters": [ { "type": "pet_jsonl", "enabled", "started", "writer_lock",
                  "last_state_word", "wrote_any", "errors": [] },
                { "type": "workbench", "available": true } ],
  "pet": { ...同 pet_jsonl 适配器 },
  "events": [ /* task_events 行 ×80：event_id/task_id/ts/event_type/step_id/status/detail */ ],
  "test": { "snapshot": {...}, "events": [ {ts, event_type, tool, state, target} ×≤30 ] } }
```
字段原则：优先复用既有结构（snapshot/events 原样透传），未机械新增重复字段；契约新增仅 `tool`（P3 播报）/`adapters`/`pet`/`test`（工作台必需）。
