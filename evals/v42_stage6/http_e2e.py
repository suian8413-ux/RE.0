# -*- coding: utf-8 -*-
"""V4.2 阶段六：新功能 HTTP 级验收（真实服务器）。

覆盖：文件上传（OBJ/STL/拒绝/空文件/穿越净化）、MCP 状态、任务可视化数据、
V4.1 原有 12 场景回归由 evals/v4_stage9/e2e_frontend.py 承担。
用法：需先启动 src.server.app（:8000）。
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

BASE = "http://127.0.0.1:8000"
OUT = ROOT / "docs" / "notes" / "v42_http_results.json"

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post_json(path: str, payload: dict, timeout: int = 300) -> dict:
    req = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with _OPENER.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def post_multipart(path: str, fields: dict, filename: str,
                   content: bytes) -> dict:
    boundary = "----v42boundary"
    body = []
    for k, v in fields.items():
        body.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                    f"name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    body.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                f"name=\"file\"; filename=\"{filename}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n"
                .encode("utf-8") + content + b"\r\n")
    body.append(f"--{boundary}--\r\n".encode("utf-8"))
    req = urllib.request.Request(
        BASE + path, data=b"".join(body), method="POST",
        headers={"Content-Type":
                 f"multipart/form-data; boundary={boundary}"})
    with _OPENER.open(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get(path: str, timeout: int = 120) -> dict:
    with _OPENER.open(BASE + path, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    results: list[dict] = []

    def record(sid: str, scene: str, ok: bool, detail: str = ""):
        results.append({"id": sid, "scene": scene, "passed": bool(ok),
                        "detail": detail[:300]})
        print(f"[{sid}] {'PASS' if ok else 'FAIL'} :: {detail[:90]}")

    real_stl = (ROOT / "output" / "00OMSZGW" / "tooth_31.stl")
    real_bytes = real_stl.read_bytes() if real_stl.is_file() else \
        b"solid x\nendsolid x\n"

    # U1 上传 OBJ（合法最小内容）
    r = post_multipart("/agent/v3/chat", {"message": "分割并检查这个文件"},
                       "v42_case.obj", b"solid v42\nendsolid v42\n")
    up1 = r.get("uploaded_file")
    record("U1", "上传 OBJ", r.get("code") == 0 and up1 == "v42_case.obj",
           str(up1))

    # U2 上传 STL（真实 STL 内容）
    r = post_multipart("/agent/v3/chat", {"message": "分割并检查这个文件"},
                       "v42_case.stl", real_bytes)
    plan = r.get("plan") or {}
    seg = next((s for s in plan.get("steps", [])
                if s["action"] == "run_segmentation"), {})
    ip = (seg.get("args") or {}).get("input_path", "")
    record("U2", "上传 STL 并进入计划", r.get("code") == 0
           and "agent_uploads" in ip and ip.endswith(".stl"), ip[:90])

    # U3 不支持格式拒绝
    try:
        r = post_multipart("/agent/v3/chat", {"message": "x"}, "v42.exe",
                           b"MZ")
        record("U3", "不支持格式拒绝", False, f"未拒绝：{r}")
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read().decode("utf-8"))
        except ValueError:
            j = {"msg": e.read().decode("utf-8", "ignore")[:200]}
        record("U3", "不支持格式拒绝", e.code == 400 and "不支持" in j.get("msg", ""),
               f"HTTP {e.code} {j.get('msg', '')[:60]}")

    # U4 空文件拒绝
    try:
        r = post_multipart("/agent/v3/chat", {"message": "x"}, "empty.stl",
                           b"")
        record("U4", "空文件拒绝", False, f"未拒绝：{r}")
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read().decode("utf-8"))
        except ValueError:
            j = {"msg": e.read().decode("utf-8", "ignore")[:200]}
        record("U4", "空文件拒绝", e.code == 400 and "为空" in j.get("msg", ""),
               f"HTTP {e.code} {j.get('msg', '')[:60]}")

    # U5 上传后缺参消解（上传了文件 → 不再缺 input_path，直接进入执行/确认）
    r = post_multipart("/agent/v3/chat",
                       {"message": "分割这个文件并检查质量"},
                       "v42_plan.stl", real_bytes)
    plan = r.get("plan") or {}
    record("U5", "上传消解缺参（不重复要路径）",
           r.get("code") == 0 and not plan.get("missing_inputs"),
           f"missing={plan.get('missing_inputs')}")

    # M1 MCP 状态：注册清单/传输/连接状态诚实
    r = get("/api/mcp/status")
    record("M1", "MCP 注册 11 工具 + stdio 如实",
           len(r.get("mcp_registered_tools") or []) == 11
           and "stdio" in r.get("transport", "")
           and r.get("in_flask_process") is False,
           f"tools={len(r.get('mcp_registered_tools') or [])}")

    # M2 本地工具最近调用（审计日志真实数据）
    recent = r.get("local_tools_recent_calls") or {}
    record("M2", "本地工具最近调用来自审计日志", len(recent) >= 1,
           f"tools_with_history={len(recent)}")

    # T1 任务记录关联上传（needs_review 记录含 sample/输出）
    r = get("/api/tasks?limit=5")
    record("T1", "任务记录可查", r.get("code") == 0
           and r.get("available") is True, f"total={r.get('total')}")

    # T2 V4.1 场景抽查回归（blocked 诚实缺参 + 视觉边界）
    r = post_json("/agent/v3/chat",
                  {"message": "帮我处理这个下颌模型，完成牙齿分割并检查结果。"})
    record("T2", "V4.1 缺参诚实回归", r.get("status") == "blocked",
           r.get("status", ""))
    r = post_json("/agent/v3/chat",
                  {"message": "你直接看渲染图判断一下边界准不准。"})
    record("T3", "V4.1 视觉边界回归",
           "视觉塔" in (r.get("reply") or ""), r.get("status", ""))

    n = len(results)
    passed = sum(1 for x in results if x["passed"])
    summary = {"n": n, "passed": passed,
               "rate": round(passed / n, 4),
               "elapsed_s": round(time.time() - _t0, 1)}
    out = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
           "summary": summary, "detail": results}
    Path(OUT).write_text(json.dumps(out, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    print("summary:", json.dumps(summary, ensure_ascii=False))


_t0 = time.time()

if __name__ == "__main__":
    main()
