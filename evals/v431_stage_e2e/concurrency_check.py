# -*- coding: utf-8 -*-
"""V4.3.1 并发专项：一个会话分割执行时，其他会话聊天/上传不被阻塞。

用法：RE0_BASE=http://127.0.0.1:8021 \
      D:/RE.0/.venv/Scripts/python.exe evals/v431_stage_e2e/concurrency_check.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = os.environ.get("RE0_BASE", "http://127.0.0.1:8021")
OUT = ROOT / "docs" / "notes" / "v431_concurrency.json"
MESH = (ROOT / "data" / "processed" / "agent_uploads" / "615f8685-eceb-4fc2-"
        "82b7-0827b80a5202" / "c97fd18f" / "00OMSZGW_lower.obj")
TINY_OBJ = (b"v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\n"
            b"f 1 2 3\nf 1 2 4\nf 2 3 4\nf 1 3 4\n")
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


def upload(path: Path | None, conversation: str,
           content: bytes | None = None) -> dict:
    boundary = "----v431concurrency"
    body = [(f"--{boundary}\r\nContent-Disposition: form-data; "
             f"name=\"conversation_id\"\r\n\r\n{conversation}\r\n").encode()]
    name = path.name if path else "tiny.obj"
    payload = path.read_bytes() if path else (content or b"")
    body.append((f"--{boundary}\r\nContent-Disposition: form-data; "
                 f"name=\"file\"; filename=\"{name}\"\r\n"
                 f"Content-Type: application/octet-stream\r\n\r\n").encode()
                + payload + b"\r\n")
    body.append(f"--{boundary}--\r\n".encode())
    request = urllib.request.Request(
        BASE + "/api/files", data=b"".join(body), method="POST",
        headers={"Content-Type":
                 f"multipart/form-data; boundary={boundary}"})
    with _OPENER.open(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    result: dict = {"base": BASE, "ok": False, "timeline": []}

    def mark(event: str, **extra) -> None:
        item = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "event": event}
        item.update(extra)
        result["timeline"].append(item)
        print(f"[{item['ts']}] {event} {extra}")

    conversation = f"conc-{int(time.time())}"
    up = upload(MESH, conversation)
    file_id = up["file"]["file_id"]
    plan_resp = post_json("/agent/v3/chat", {
        "message": "帮我分割这个文件", "file_id": file_id,
        "session_id": conversation})
    task_id = plan_resp["task_id"]
    mark("task_planned", task_id=task_id,
         status=plan_resp.get("status"))
    post_empty(f"/api/tasks/{task_id}/confirm")
    mark("task_confirmed")

    deadline = time.time() + 30
    while time.time() < deadline:
        detail = get(f"/api/tasks/{task_id}")
        if detail.get("status") == "RUNNING":
            break
        time.sleep(0.2)
    mark("task_running", status=detail.get("status"))

    def capability_chat() -> dict:
        started = time.time()
        data = post_json("/agent/v3/chat", {
            "message": "你能帮我分割牙齿吗？", "session_id": "conc-chat"}, 60)
        return {"elapsed": round(time.time() - started, 2),
                "status": data.get("status"),
                "reply_len": len(data.get("reply") or "")}

    def concurrent_upload() -> dict:
        started = time.time()
        data = upload(None, "conc-upload", TINY_OBJ)
        return {"elapsed": round(time.time() - started, 2),
                "code": data.get("code"),
                "file_id": (data.get("file") or {}).get("file_id")}

    started = time.time()
    with ThreadPoolExecutor(max_workers=2) as pool:
        chat_future = pool.submit(capability_chat)
        upload_future = pool.submit(concurrent_upload)
        chat = chat_future.result()
        upload_result = upload_future.result()
    wall = round(time.time() - started, 2)
    mark("probes_done", chat=chat, upload=upload_result, wall=wall)

    during = get(f"/api/tasks/{task_id}")
    mark("main_task_after_probes", status=during.get("status"))
    chat_ok = chat["status"] == "completed" and chat["elapsed"] < 10
    upload_ok = (upload_result["code"] == 0
                 and str(upload_result["file_id"]).startswith("file_")
                 and upload_result["elapsed"] < 15)
    still_running = during.get("status") == "RUNNING"

    deadline = time.time() + 240
    final = during
    while time.time() < deadline:
        final = get(f"/api/tasks/{task_id}")
        if final.get("status") in ("COMPLETED", "FAILED", "INTERRUPTED"):
            break
        time.sleep(3)
    mark("main_task_final", status=final.get("status"))
    sample = (final.get("result") or {}).get("sample_id")
    teeth = (final.get("result") or {}).get("tooth_count")
    result.update({
        "task_id": task_id,
        "chat_probe": chat,
        "upload_probe": upload_result,
        "probe_wall_s": wall,
        "main_still_running": still_running,
        "main_task_final": final.get("status"),
        "sample_id": sample,
        "tooth_count": teeth,
        "ok": (chat_ok and upload_ok and still_running
               and final.get("status") == "COMPLETED" and teeth == 14),
    })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(json.dumps({k: result[k] for k in (
        "ok", "chat_probe", "upload_probe", "main_still_running",
        "main_task_final", "sample_id", "tooth_count")},
        ensure_ascii=False, indent=2))
    if not result["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
