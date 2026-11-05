# -*- coding: utf-8 -*-
"""V4.3.1 HTTP 级真实分割闭环验收。

流程：上传合法 OBJ → 文件卡/可用操作 → 发起分割任务 → 待确认 →
按 task_id 确认 → 轮询真实状态 → 校验 manifest / STL-GLB / QC。

用法（先启动 8020 测试服务）：
  D:/RE.0/.venv/Scripts/python.exe evals/v431_stage_e2e/http_e2e.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = os.environ.get("RE0_BASE", "http://127.0.0.1:8020")
OUT = ROOT / "docs" / "notes" / "v431_http_e2e.json"
MESH = (ROOT / "data" / "processed" / "agent_uploads" / "615f8685-eceb-4fc2-"
        "82b7-0827b80a5202" / "c97fd18f" / "00OMSZGW_lower.obj")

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
    boundary = "----v431boundary"
    body = []
    body.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                f"name=\"conversation_id\"\r\n\r\n{conversation}\r\n"
                .encode("utf-8"))
    body.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                f"name=\"file\"; filename=\"{path.name}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n"
                .encode("utf-8") + path.read_bytes() + b"\r\n")
    body.append(f"--{boundary}--\r\n".encode("utf-8"))
    request = urllib.request.Request(
        BASE + "/api/files", data=b"".join(body), method="POST",
        headers={"Content-Type":
                 f"multipart/form-data; boundary={boundary}"})
    with _OPENER.open(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    results: list[dict] = []

    def record(sid: str, scene: str, ok: bool, detail: str = "") -> None:
        results.append({"id": sid, "scene": scene, "passed": bool(ok),
                        "detail": str(detail)[:400]})
        print(f"[{sid}] {'PASS' if ok else 'FAIL'} :: {str(detail)[:110]}")

    if not MESH.is_file():
        print(f"BLOCKED: 缺少授权测试模型 {MESH}")
        sys.exit(2)

    conversation = f"e2e-{int(time.time())}"
    started = time.time()

    up = upload(MESH, conversation)
    file_card = up.get("file") or {}
    actions = {item["action_id"]: item for item in
               up.get("available_actions") or []}
    record("E1", "上传合法 OBJ 并生成 file_id",
           up.get("code") == 0 and str(file_card.get("file_id", "")).startswith(
               "file_"), f"file_id={file_card.get('file_id')} "
                          f"size={file_card.get('file_size')}")
    record("E2", "文件卡带真实操作入口",
           "segment" in actions and "check" in actions,
           f"actions={list(actions)}")

    file_id = file_card["file_id"]
    plan_resp = post_json("/agent/v3/chat", {
        "message": "帮我分割这个文件", "file_id": file_id,
        "session_id": conversation})
    task_id = plan_resp.get("task_id")
    plan = plan_resp.get("plan") or {}
    seg = next((step for step in plan.get("steps", [])
                if step.get("action") == "run_segmentation"), {})
    seg_args = seg.get("args") or {}
    record("E3", "计划引用真实文件路径",
           plan_resp.get("status") == "needs_confirmation"
           and seg_args.get("input_path", "").endswith(".obj")
           and "agent_uploads" in seg_args.get("input_path", ""),
           f"status={plan_resp.get('status')} input={seg_args.get('input_path')}")
    record("E4", "判颌结果回填到分割参数",
           str(seg_args.get("jaw", "auto")) in ("lower", "upper"),
           f"jaw={seg_args.get('jaw')}")
    record("E5", "分割前生成唯一输出目录（不覆盖）",
           "v431" in str(seg_args.get("output_dir", "")),
           str(seg_args.get("output_dir")))

    confirm = post_empty(f"/api/tasks/{task_id}/confirm")
    record("E6", "按 task_id 确认后进入后台执行",
           confirm.get("status") in ("RUNNING", "COMPLETED"),
           f"task={task_id} status={confirm.get('status')}")
    record("E6b", "确认响应保留 file_id",
           confirm.get("file_id") == file_id,
           f"{confirm.get('file_id')} vs {file_id}")
    try:
        post_empty(f"/api/tasks/{task_id}/confirm")
        record("E6c", "重复确认被拒绝", False, "第二次确认未返回 409")
    except urllib.error.HTTPError as exc:
        record("E6c", "重复确认被拒绝（不会重复分割）", exc.code == 409,
               f"HTTP {exc.code}")

    deadline = time.time() + 8 * 60
    payload = {}
    while time.time() < deadline:
        payload = get(f"/api/tasks/{task_id}")
        status = payload.get("status")
        if status in ("COMPLETED", "FAILED", "CANCELLED"):
            break
        time.sleep(3)
    status = payload.get("status")
    result = payload.get("result") or {}
    verification = payload.get("verification") or {}
    record("E7", "任务到达终态", status in ("COMPLETED", "FAILED"),
           f"status={status} error={payload.get('error')}")
    record("E8", "run_segmentation 真实成功",
           any(step.get("action") == "run_segmentation"
               and step.get("status") == "succeeded"
               for step in (payload.get("plan") or {}).get("steps", [])),
           str(result.get("sample_id")))
    record("E9", "manifest 与产物核验",
           bool(verification.get("ok")),
           json.dumps(verification.get("checks"), ensure_ascii=False)[:300])
    record("E10", "QC 可读取且非 FAIL",
           str(result.get("qc_overall")) in ("PASS", "WARNING"),
           f"qc={result.get('qc_overall')} teeth={result.get('tooth_count')}")
    record("E11", "输出目录与牙位真实存在",
           Path(str(result.get("output_dir", ""))).is_dir()
           and int(result.get("tooth_count") or 0) > 0,
           f"dir={result.get('output_dir')} teeth={result.get('tooth_count')}")

    qc = get(f"/api/qc/{urllib.parse.quote(str(result.get('sample_id')))}")
    record("E12", "QC API 可读四态", qc.get("code") == 0
           and qc.get("overall") in ("PASS", "WARNING", "FAIL",
                                     "NOT_EVALUATED"),
           f"overall={qc.get('overall')}")

    summary = {
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_s": round(time.time() - started, 1),
        "conversation_id": conversation,
        "file_id": file_id,
        "task_id": task_id,
        "sample_id": result.get("sample_id"),
        "output_dir": result.get("output_dir"),
        "tooth_count": result.get("tooth_count"),
        "qc_overall": result.get("qc_overall"),
        "n": len(results),
        "passed": sum(1 for item in results if item["passed"]),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(
        {"summary": summary, "detail": results, "task": payload},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print("summary:", json.dumps(summary, ensure_ascii=False))
    if summary["passed"] != summary["n"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
