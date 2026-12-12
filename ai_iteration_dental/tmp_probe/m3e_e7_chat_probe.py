# -*- coding: utf-8 -*-
"""E7 只读探针：真实 HTTP 调 /api/v5/chat，核对 plan.kind 与前端标签口径。"""
import json
import urllib.request

PAYLOAD = {
    "message": "检查病例 000MSZGW_v431_20261105_084830 有没有缺牙",
    "session_id": "probe-e7",
}
req = urllib.request.Request(
    "http://127.0.0.1:8017/api/v5/chat",
    data=json.dumps(PAYLOAD).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST")
with urllib.request.urlopen(req, timeout=180) as resp:
    data = json.loads(resp.read().decode("utf-8"))

plan = (data.get("data") or {}).get("plan") or {}
print("type:", data.get("type"))
print("plan.kind:", plan.get("kind"))
print("steps:", [(s.get("step_id"), s.get("action"), s.get("status"))
                 for s in plan.get("steps") or []])
print("text:", (data.get("text") or "")[:300])
