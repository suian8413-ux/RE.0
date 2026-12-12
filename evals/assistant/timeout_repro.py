# -*- coding: utf-8 -*-
"""RE0-FILE-REQUEST-TIMEOUT-AND-BUG-AUDIT-001 · M1 真实复现脚本。

对 8950 隔离实例（当前全量代码）做带时间戳的全链路计时：
  A) 纯文字 chat 基线
  B) 故障同款文件（20MB obj 只读副本）上传 + chat
  C) 两个 chat 并发（模拟用户重试）→ 验证 8010 GPU 锁排队理论
  D) 8010 /generate 直连探针（推理延迟基线）
只读复用用户文件副本；不改任何用户数据。
"""
from __future__ import annotations

import json
import shutil
import threading
import time
import urllib.request
import uuid

BASE = "http://127.0.0.1:8950"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
SRC = r"D:\RE.0\data\processed\v5_uploads\s_b84d067b\df768b00_00OMSZGW_lower.obj"
TEST_DIR = r"D:\RE.0\data\processed\v5_uploads\_audit_repro"


def now() -> float:
    return time.time()


def ts(t: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(t)) + f".{int(t*1000)%1000:03d}"


def post_json(path: str, body: dict, timeout: float = 600):
    data = json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"})
    t0 = now()
    with OPENER.open(req, timeout=timeout) as r:
        payload = json.loads(r.read().decode())
    return t0, now(), payload


def upload(path: str, session: str, timeout: float = 300):
    boundary = uuid.uuid4().hex
    with open(path, "rb") as f:
        content = f.read()
    body = (f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="session_id"\r\n\r\n{session}\r\n'
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="files"; filename="{path.split(chr(92))[-1]}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + content + \
        f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(BASE + "/api/v5/files", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    t0 = now()
    with OPENER.open(req, timeout=timeout) as r:
        payload = json.loads(r.read().decode())
    return t0, now(), payload


def vlm_probe(tag: str, out: list):
    """直连 8010 /generate 小探针：测推理延迟与锁排队。"""
    body = json.dumps({"messages": [{"role": "user", "content": "回答一个字：好"}],
                       "max_new_tokens": 8}).encode()
    req = urllib.request.Request("http://127.0.0.1:8010/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = now()
    try:
        with OPENER.open(req, timeout=400) as r:
            json.loads(r.read().decode())
        out.append((tag, round(now() - t0, 2)))
    except Exception as e:
        out.append((tag, f"ERR {type(e).__name__} {e}"))


def chat_flow(tag: str, session: str, text: str, file_ids=None, results: dict | None = None):
    """一次 chat 全程计时（无前端超时限制，测后端真实耗时）。"""
    body = {"message": text, "session_id": session,
            "client_msg_id": f"cm_{uuid.uuid4().hex[:8]}"}
    if file_ids:
        body["file_ids"] = file_ids
    t0, t1, payload = post_json("/api/v5/chat", body)
    rec = {"tag": tag, "start": ts(t0), "end": ts(t1), "dur_s": round(t1 - t0, 1),
           "type": payload.get("type"), "ok": payload.get("ok"),
           "text_head": str((payload.get("message") or {}).get("text") or (payload.get("data") or {}).get("text") or "")[:60],
           "error": payload.get("error_message") or payload.get("error")}
    print(f"[{tag}] start={rec['start']} end={rec['end']} dur={rec['dur_s']}s type={rec['type']} ok={rec['ok']}")
    print(f"         text: {rec['text_head']}")
    if results is not None:
        results[tag] = rec
    return rec


if __name__ == "__main__":
    results: dict = {}
    import os
    os.makedirs(TEST_DIR, exist_ok=True)
    # 只读复制故障同款文件（不改原文件）
    repro_obj = os.path.join(TEST_DIR, "repro_00OMSZGW_lower.obj")
    shutil.copyfile(SRC, repro_obj)
    print(f"file copy: {os.path.getsize(repro_obj)} bytes")

    session = f"s_audit_{uuid.uuid4().hex[:6]}"
    print(f"session: {session}")

    # D) 8010 推理基线（空闲态）
    probe_out: list = []
    th = threading.Thread(target=vlm_probe, args=("D-idle-probe", probe_out))
    th.start(); th.join()
    print("VLM idle probe:", probe_out)

    # A) 纯文字 chat 基线
    chat_flow("A-text-only", session, "有哪些工具和能力", results=results)

    # B) 故障同款文件：上传 + chat
    u0, u1, up = upload(repro_obj, session)
    print(f"[B-upload] dur={round(u1-u0,2)}s files={[(f.get('filename'), f.get('file_size')) for f in up.get('files', [])]} errors={up.get('errors')}")
    fid = (up.get("files") or [{}])[0].get("file_id")
    # chat 期间并发打 VLM 探针（观察锁排队）
    probe_out.clear()
    th = threading.Thread(target=vlm_probe, args=("D-during-chat", probe_out))
    th.start()
    chat_flow("B-file-chat", session, "（上传了病例文件，请检查该文件并给出下一步建议）", file_ids=[fid], results=results)
    th.join()
    print("VLM during-chat probe (排队+推理总时长):", probe_out)

    # C) 两个 chat 并发（模拟用户 40s 超时后重试一次的叠加）
    probe_out.clear()
    threads = [threading.Thread(target=chat_flow, args=(f"C-concurrent-{i}", session,
               "检查这个病例的质量", [fid], results)) for i in (1, 2)]
    th = threading.Thread(target=vlm_probe, args=("D-during-2chat", probe_out))
    for t in threads + [th]:
        t.start()
    for t in threads + [th]:
        t.join()
    print("VLM during-2chat probe:", probe_out)

    print("\n=== SUMMARY ===")
    for k, r in results.items():
        print(f"{k}: {r['dur_s']}s start={r['start']} type={r['type']}")
