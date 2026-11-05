# -*- coding: utf-8 -*-
"""V4.3.1 服务重启/中断任务专项验收。

流程：真实上传 → 生成计划 → 确认执行 → 等 run_segmentation 进入 running
      → 强制终止服务 → 记录 DB 状态 → 重启服务 → 查询原任务
      → 核验 INTERRUPTED / 产物检查 / 无重复输出 / 无残留 worker。

用法：D:/RE.0/.venv/Scripts/python.exe evals/v431_stage_e2e/restart_recovery.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
PORT = 8022
BASE = f"http://127.0.0.1:{PORT}"
OUT = ROOT / "docs" / "notes" / "v431_restart_recovery.json"
MESH = (ROOT / "data" / "processed" / "agent_uploads" / "615f8685-eceb-4fc2-"
        "82b7-0827b80a5202" / "c97fd18f" / "00OMSZGW_lower.obj")
LOG = ROOT / "docs" / "notes" / "v431_restart_server.log"

SERVER_CODE = (
    "import sys; sys.path.insert(0,'D:/RE.0'); "
    "sys.path.insert(0,'D:/RE.0/src'); "
    "from server.app import create_app; "
    f"create_app().run(host='127.0.0.1', port={PORT}, threaded=True, "
    "debug=False, use_reloader=False)")

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post_json(path: str, payload: dict, timeout: int = 120) -> dict:
    request = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with _OPENER.open(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def post_empty(path: str, timeout: int = 30) -> dict:
    request = urllib.request.Request(BASE + path, data=b"", method="POST")
    with _OPENER.open(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def get(path: str, timeout: int = 30) -> dict:
    with _OPENER.open(BASE + path, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def upload(path: Path, conversation: str) -> dict:
    boundary = "----v431restart"
    body = [
        (f"--{boundary}\r\nContent-Disposition: form-data; "
         f"name=\"conversation_id\"\r\n\r\n{conversation}\r\n").encode(),
        (f"--{boundary}\r\nContent-Disposition: form-data; "
         f"name=\"file\"; filename=\"{path.name}\"\r\n"
         f"Content-Type: application/octet-stream\r\n\r\n").encode()
        + path.read_bytes() + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    request = urllib.request.Request(
        BASE + "/api/files", data=b"".join(body), method="POST",
        headers={"Content-Type":
                 f"multipart/form-data; boundary={boundary}"})
    with _OPENER.open(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def start_server():
    LOG.parent.mkdir(parents=True, exist_ok=True)
    handle = open(LOG, "ab")
    env = dict(os.environ)
    env["RE0_VLM_AUTOSTART"] = "0"
    process = subprocess.Popen(
        [PY, "-c", SERVER_CODE], cwd=str(ROOT), env=env,
        stdout=handle, stderr=subprocess.STDOUT)
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            get("/", timeout=2)
            return process, handle
        except Exception:  # noqa: BLE001
            if process.poll() is not None:
                raise RuntimeError("服务启动失败，见 v431_restart_server.log")
            time.sleep(0.3)
    raise TimeoutError("服务 60s 内未就绪")


def stop_server(process) -> None:
    if process is None or process.poll() is not None:
        return
    subprocess.run(["taskkill", "/PID", str(process.pid), "/F", "/T"],
                   capture_output=True, check=False)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()


def main() -> None:
    if not MESH.is_file():
        print(f"BLOCKED: 缺少测试模型 {MESH}")
        sys.exit(2)
    # 端口占用检查
    try:
        get("/", timeout=1)
        print(f"BLOCKED: {PORT} 已有服务，请先停止")
        sys.exit(2)
    except Exception:  # noqa: BLE001
        pass

    timeline: list[dict] = []

    def mark(event: str, **extra) -> None:
        item = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "event": event}
        item.update(extra)
        timeline.append(item)
        print(f"[{item['ts']}] {event} {extra}")

    server = None
    handle = None
    results: dict = {"ok": False, "port": PORT, "mesh": str(MESH)}
    try:
        server, handle = start_server()
        mark("server_started", pid=server.pid)

        up = upload(MESH, f"restart-{int(time.time())}")
        file_id = up["file"]["file_id"]
        plan_resp = post_json("/agent/v3/chat", {
            "message": "帮我分割这个文件", "file_id": file_id,
            "session_id": "restart-test"})
        task_id = plan_resp["task_id"]
        plan = plan_resp.get("plan") or {}
        seg = next(step for step in plan["steps"]
                   if step["action"] == "run_segmentation")
        output_dir = (seg.get("args") or {}).get("output_dir", "")
        mark("task_planned", task_id=task_id, status=plan_resp.get("status"),
             output_dir=output_dir)

        confirm = post_empty(f"/api/tasks/{task_id}/confirm")
        mark("confirmed", status=confirm.get("status"))

        running = None
        deadline = time.time() + 40
        while time.time() < deadline:
            detail = get(f"/api/tasks/{task_id}")
            steps = (detail.get("plan") or {}).get("steps", [])
            seg_step = next((step for step in steps
                             if step["action"] == "run_segmentation"), {})
            if detail.get("status") == "RUNNING" \
                    and seg_step.get("status") == "running":
                running = detail
                break
            time.sleep(0.2)
        if running is None:
            raise RuntimeError("任务未进入 run_segmentation.running，无法做中断测试")
        mark("segmentation_running", status=running.get("status"),
             step_status="running")
        # 给模型加载/输出目录创建留一点时间，制造"可能已有部分产物"
        time.sleep(4)

        pre_kill = get(f"/api/tasks/{task_id}")
        mark("pre_kill_status", status=pre_kill.get("status"))

        killed_pid = server.pid
        stop_server(server)
        server = None
        if handle:
            handle.close()
            handle = None
        mark("server_killed", pid=killed_pid)

        # 停服后直接读 DB，确认不是"假完成"
        from src.agent.context.store import TaskStore
        store = TaskStore(ROOT)
        db_after_kill = store.get(task_id)
        mark("db_after_kill", status=db_after_kill.get("status"))
        events_before = len(store.events(task_id))

        # 记录中断前的输出目录快照，用于重复产物检查
        out_path = Path(output_dir)
        snapshot_before = sorted(
            [p.name for p in (ROOT / "output").glob(out_path.name + "*")]
        ) if output_dir else []

        server, handle = start_server()
        mark("server_restarted", pid=server.pid)

        # 第一次任务查询触发 TaskService 恢复
        detail = get(f"/api/tasks/{task_id}")
        mark("post_restart_status", status=detail.get("status"),
             error=(detail.get("error") or "")[:160])
        artifact = detail.get("artifact_state") or {}
        events_after = len(store.events(task_id))

        snapshot_after = sorted(
            [p.name for p in (ROOT / "output").glob(out_path.name + "*")]
        ) if output_dir else []
        duplicate = bool(set(snapshot_after) - set(snapshot_before))
        listeners = [
            line for line in subprocess.check_output(
                ["netstat", "-ano"]).decode("mbcs", errors="ignore").splitlines()
            if f":{PORT}" in line and "LISTENING" in line
        ]
        residual = len(listeners) > 1

        results.update({
            "file_id": file_id,
            "task_id": task_id,
            "output_dir": output_dir,
            "pre_kill_status": pre_kill.get("status"),
            "db_after_kill_status": db_after_kill.get("status"),
            "post_restart_status": detail.get("status"),
            "post_restart_error": detail.get("error"),
            "artifact_state": artifact,
            "events_before_restart": events_before,
            "events_after_restart": events_after,
            "output_snapshot_before": snapshot_before,
            "output_snapshot_after": snapshot_after,
            "duplicate_output": duplicate,
            "residual_worker": residual,
            "listener_count": len(listeners),
            "timeline": timeline,
            "ok": (pre_kill.get("status") == "RUNNING"
                   and db_after_kill.get("status") == "RUNNING"
                   and detail.get("status") == "INTERRUPTED"
                   and "未自动重跑" in (detail.get("error") or "")
                   and not duplicate and not residual),
        })
    finally:
        stop_server(server)
        if handle:
            handle.close()
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        print(json.dumps({
            "ok": results.get("ok"),
            "pre_kill": results.get("pre_kill_status"),
            "db_after_kill": results.get("db_after_kill_status"),
            "post_restart": results.get("post_restart_status"),
            "artifact": results.get("artifact_state", {}).get("summary"),
            "duplicate_output": results.get("duplicate_output"),
        }, ensure_ascii=False, indent=2))

    if not results.get("ok"):
        sys.exit(1)


if __name__ == "__main__":
    main()
