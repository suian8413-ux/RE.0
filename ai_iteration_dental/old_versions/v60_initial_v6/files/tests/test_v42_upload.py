# -*- coding: utf-8 -*-
"""V4.3.1 文件上下文回归：真实保存 + 网格校验 + 可用操作 + 会话关联。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_v42_upload.py
说明：用 Werkzeug test_client（真实 app 栈，无需起服务器）。
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.server.app import app  # noqa: E402
from src.agent.context.store import FileStore  # noqa: E402

app.config["TESTING"] = True
client = app.test_client()

_PASSED: list[str] = []

VALID_OBJ = (
    b"v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\n"
    b"f 1 2 3\nf 1 2 4\nf 2 3 4\nf 1 3 4\n"
)
VALID_PLY = (
    b"ply\nformat ascii 1.0\n"
    b"element vertex 4\n"
    b"property float x\nproperty float y\nproperty float z\n"
    b"element face 4\n"
    b"property list uchar int vertex_indices\n"
    b"end_header\n"
    b"0 0 0\n1 0 0\n0 1 0\n0 0 1\n"
    b"3 0 1 2\n3 0 1 3\n3 1 2 3\n3 0 2 3\n"
)


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def upload(data: bytes, filename: str, conversation: str = "test-conv"):
    return client.post("/api/files", data={
        "conversation_id": conversation,
        "file": (io.BytesIO(data), filename),
    }, content_type="multipart/form-data")


def chat_upload(data: bytes, filename: str, message: str):
    return client.post("/agent/v3/chat", data={
        "message": message, "session_id": "test-conv",
        "file": (io.BytesIO(data), filename),
    }, content_type="multipart/form-data")


def main() -> None:
    real_stl = (ROOT / "output" / "00OMSZGW" / "tooth_31.stl")
    real_bytes = real_stl.read_bytes() if real_stl.is_file() else b""

    # 1 合法 OBJ → 200 + file_id + 可用操作
    r = upload(VALID_OBJ, "case.obj")
    j = r.get_json()
    card = j.get("file") or {}
    actions = {a["action_id"] for a in j.get("available_actions") or []}
    check("合法 OBJ 上传成功并有 file_id",
          r.status_code == 200 and j.get("code") == 0
          and str(card.get("file_id", "")).startswith("file_"),
          str(j)[:160])
    check("上传后返回真实可用操作", {"segment", "check"} <= actions,
          str(actions))

    # 2 合法 STL → 200
    if real_bytes:
        r = upload(real_bytes, "case.stl")
        check("合法 STL 上传成功",
              r.status_code == 200
              and r.get_json().get("file", {}).get("file_type") == "stl",
              str(r.get_json())[:120])

    # 2b 合法 PLY → 200
    r = upload(VALID_PLY, "case.ply", "conv-ply")
    check("合法 PLY 上传成功",
          r.status_code == 200
          and r.get_json().get("file", {}).get("file_type") == "ply",
          str(r.get_json())[:120])

    # 2c 不同会话文件隔离
    a = upload(VALID_OBJ, "a.obj", "conv-A").get_json()["file"]
    b = upload(VALID_OBJ, "b.obj", "conv-B").get_json()["file"]
    store = FileStore(ROOT)
    last_a = store.get_last_for_conversation("conv-A") or {}
    last_b = store.get_last_for_conversation("conv-B") or {}
    check("不同会话的最近文件互相隔离",
          a["file_id"] != b["file_id"]
          and last_a.get("file_id") == a["file_id"]
          and last_b.get("file_id") == b["file_id"],
          f"{last_a.get('file_id')} vs {last_b.get('file_id')}")

    # 3 伪网格（无面片）→ 400，不进入上下文
    r = upload(b"solid x\nendsolid x\n", "bad.obj")
    check("空壳 OBJ 被网格校验拒绝", r.status_code == 400
          and "网格" in r.get_json().get("msg", ""),
          str(r.get_json())[:120])

    # 4 不支持格式
    r = upload(b"x", "evil.exe")
    check(".exe 拒绝 400", r.status_code == 400
          and "不支持" in r.get_json().get("msg", ""),
          str(r.get_json())[:120])

    # 5 空文件
    r = upload(b"", "empty.stl")
    check("空文件拒绝 400", r.status_code == 400
          and "为空" in r.get_json().get("msg", ""),
          str(r.get_json())[:120])

    # 6 路径穿越文件名 → 存储名净化，且不影响上下文
    r = upload(VALID_OBJ, "..\\..\\evil.obj")
    j = r.get_json()
    name = (j.get("file") or {}).get("original_filename", "")
    check("路径穿越文件名被净化/拒绝",
          r.status_code in (200, 400) and "..\\" not in name,
          f"{r.status_code} {name}")

    # 7 纯文件消息 → 快速返回 waiting_for_user + 文件卡（不触发分割）
    fid = (upload(VALID_OBJ, "only.obj").get_json() or {}).get(
        "file", {}).get("file_id")
    r = client.post("/agent/v3/chat", json={
        "message": "", "file_id": fid, "session_id": "test-conv"})
    j = r.get_json()
    check("纯文件返回 waiting_for_user", r.status_code == 200
          and j.get("status") == "waiting_for_user"
          and (j.get("file") or {}).get("file_id") == fid,
          str(j)[:160])
    check("纯文件不生成分割任务", not j.get("task_id"), str(j.get("task_id")))

    # 8 文件 + 文字 → 计划里带真实 storage 路径（不是用户文本）
    r = chat_upload(VALID_OBJ, "plan.obj", "分割这个文件并检查质量")
    j = r.get_json()
    plan = j.get("plan") or {}
    seg = next((s for s in plan.get("steps", [])
                if s["action"] == "run_segmentation"), {})
    path = (seg.get("args") or {}).get("input_path", "")
    check("文件路径进入计划步骤", path.endswith(".obj")
          and "agent_uploads" in path, str(seg.get("args"))[:160])

    # 9 两次上传 file_id / 存储不同（uuid 隔离）
    a = upload(VALID_OBJ, "same.obj").get_json().get("file", {})
    b = upload(VALID_OBJ, "same.obj").get_json().get("file", {})
    check("重复上传生成不同 file_id",
          a.get("file_id") and b.get("file_id")
          and a["file_id"] != b["file_id"],
          f"{a.get('file_id')} vs {b.get('file_id')}")

    # 11 先文字（无文件）→ waiting_for_input；上传后再说"分割这个文件"→计划
    conv_order = "conv-order"
    r = client.post("/agent/v3/chat", json={
        "message": "我要分割这个下颌模型", "session_id": conv_order})
    j = r.get_json()
    check("先文字无文件 → waiting_for_input",
          j.get("status") == "needs_input", str(j)[:120])
    upload(real_bytes if real_bytes else VALID_OBJ, "order.stl"
           if real_bytes else "order.obj", conv_order)
    r = client.post("/agent/v3/chat", json={
        "message": "分割这个文件", "session_id": conv_order})
    j = r.get_json()
    plan = j.get("plan") or {}
    seg = next((s for s in plan.get("steps", [])
                if s["action"] == "run_segmentation"), {})
    check("先文字后文件仍能关联并生成分割计划",
          bool(seg) and "agent_uploads" in (
              seg.get("args") or {}).get("input_path", ""),
          str(seg)[:160])

    # 12 无消息无文件 → 400
    r = client.post("/agent/v3/chat", data={},
                    content_type="multipart/form-data")
    check("无消息无文件 → 400", r.status_code == 400, str(r.status_code))

    print(f"\n文件上下文回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
