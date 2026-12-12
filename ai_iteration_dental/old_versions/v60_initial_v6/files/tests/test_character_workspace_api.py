# -*- coding: utf-8 -*-
"""Character 工作台数据接口测试（CHAR-AUTO-002.1 Phase 3）。

真实 create_app 装配链（临时 root，不碰生产数据）：
GET /api/v5/character 快照/事件/Adapter 报告 + POST /api/v5/character/test
隔离测试 Agent（不污染真实状态）+ 事件时间线数据源（recent_events）。
退出码 0=全通过。
"""
from __future__ import annotations
import sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_results = []
def eq(n, a, e):
    _results.append((n, a == e, "" if a == e else f"actual={a!r} expected={e!r}"))

def main() -> int:
    import os
    td = tempfile.mkdtemp(prefix="re0_ws_api_")
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(Path(td) / "pet")
    os.environ["RE0_COMPANION_DISABLE"] = "0"
    # 数据根隔离：任务库/上传/产物写入临时目录，不污染正式 output。
    os.environ["RE0_DATA_ROOT"] = str(Path(td) / "data_root")
    import src.server.app as appmod
    from src.server.app import create_app, _get_task_service
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    # 1 快照端点（首访触发懒加载装配）
    r = client.get("/api/v5/character")
    eq("W1 端点 200", r.status_code, 200)
    d = r.get_json()
    eq("W2 runtime 已挂接", d["runtime_attached"], True)
    assert appmod._character_runtime is not None
    snap = d.get("snapshot") or {}
    eq("W3 快照含 state", "state" in snap, True)
    eq("W4 初始状态合法（持久 DB resync 语义）",
       snap.get("state") in {"IDLE", "THINKING", "EXECUTING", "WAITING_CONFIRMATION"}, True)
    eq("W5 Adapter 报告非空", len(d.get("adapters") or []) >= 1, True)
    pet = d.get("pet") or {}
    eq("W6 桌宠 Adapter 健康报告", pet.get("type"), "pet_jsonl")
    eq("W7 测试 Agent 快照初始 IDLE", (d.get("test") or {}).get("snapshot", {}).get("state"), "IDLE")

    # 2 事件时间线数据源（真实业务事件流经监听器 + recent_events）
    # 生产/持久 DB 可能含历史活跃任务（resync 会重演等待态）——受控序列前
    # 清空测试进程内状态基线，使后续断言不依赖 DB 现状（合并后 main 实测修复）
    appmod._character_runtime.manager.reset()
    svc = _get_task_service()
    ws_task = f"task_ws_{time.time_ns()}"
    svc.tasks.create(task_id=ws_task, conversation_id="", file_id="",
                     goal="g", kind="workflow", status="CREATED",
                     plan={"goal": "g", "steps": []})
    svc.tasks.add_event(ws_task, "task_started", status="RUNNING")
    svc.tasks.add_event(ws_task, "step_started", step_id="s1", detail="run_segmentation")
    r = client.get("/api/v5/character")
    d = r.get_json()
    evs = d.get("events") or []
    eq("W8 时间线含真实事件", any(e["event_type"] == "task_started" for e in evs), True)
    eq("W9 时间线含 tool 线索（detail）",
       any(e.get("detail") == "run_segmentation" for e in evs), True)
    snap = d.get("snapshot") or {}
    eq("W10 Manager 已推进（EXECUTING + tool，与 DB 现状无关）",
       (snap.get("state"), snap.get("tool")), ("EXECUTING", "run_segmentation"))

    # 3 隔离测试 Agent（不污染真实状态）
    r = client.post("/api/v5/character/test", json={"target": "ERROR"})
    eq("T1 测试目标生效", r.get_json().get("test", {}).get("snapshot", {}).get("state"), "ERROR")
    r = client.get("/api/v5/character")
    d = r.get_json()
    eq("T2 测试不污染真实状态（reset 基线上仍为 EXECUTING）",
       (d.get("snapshot") or {}).get("state"), "EXECUTING")
    eq("T3 测试事件环记录", len((d.get("test") or {}).get("events") or []) >= 1, True)
    r = client.post("/api/v5/character/test", json={"target": "BOGUS"})
    eq("T4 非法目标 400", r.status_code, 400)
    r = client.post("/api/v5/character/test", json={"action": "reset"})
    eq("T5 reset 生效", r.get_json().get("test", {}).get("snapshot", {}).get("state"), "IDLE")
    eq("T6 reset 清空事件环", (r.get_json().get("test") or {}).get("events"), [])
    # tool 播报：EXECUTING + tool
    r = client.post("/api/v5/character/test", json={"target": "EXECUTING", "tool": "run_segmentation"})
    eq("T7 测试 tool 播报", (r.get_json().get("test") or {}).get("snapshot", {}).get("tool"), "run_segmentation")

    # 4 桌宠健康报告（DISABLE=0 → started）
    r = client.get("/api/v5/character")
    pet = (r.get_json().get("pet") or {})
    eq("P1 桌宠通道已启动", pet.get("started"), True)
    eq("P2 写者锁持有", pet.get("writer_lock"), True)
    os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)
    print("=" * 60)
    for n, ok, msg in _results:
        print(f"[{'PASS' if ok else 'FAIL'}] {n}" + (f"  <- {msg}" if msg else ""))
    print("=" * 60)
    passed = sum(1 for _, ok, _ in _results if ok); failed = len(_results) - passed
    print(f"passed: {passed}  failed: {failed}  total: {len(_results)}")
    print("=" * 60)
    return 0 if failed == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
