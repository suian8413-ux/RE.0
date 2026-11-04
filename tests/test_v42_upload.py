# -*- coding: utf-8 -*-
"""V4.2 阶段二回归：专业版文件上传（功能 + 安全 10 项）。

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

app.config["TESTING"] = True
client = app.test_client()

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def _upload(data: bytes, filename: str, message: str = "分割并检查这个文件"):
    return client.post("/agent/v3/chat", data={
        "message": message, "file": (io.BytesIO(data), filename),
    }, content_type="multipart/form-data")


def main() -> None:
    # 真实小 STL（合法二进制头）
    real_stl = (ROOT / "output" / "00OMSZGW" / "tooth_31.stl")
    real_bytes = real_stl.read_bytes() if real_stl.is_file() else b""

    # 1 OBJ 扩展名接受（内容空壳会进计划但分割失败——此处只验证接收）
    r = _upload(b"solid x\nendsolid x\n", "case.obj")
    j = r.get_json()
    check("OBJ 上传被接受（进入管道）", r.status_code == 200
          and j.get("code") == 0 and j.get("uploaded_file") == "case.obj",
          str(j)[:120])

    # 2 STL 上传接受
    if real_bytes:
        r = _upload(real_bytes, "case.stl")
        j = r.get_json()
        check("STL 上传被接受", r.status_code == 200
              and j.get("uploaded_file") == "case.stl", str(j)[:120])

    # 3 不支持格式拒绝
    r = _upload(b"x", "evil.exe")
    check(".exe 拒绝 400", r.status_code == 400
          and "不支持" in r.get_json().get("msg", ""), str(r.get_json()))

    # 4 空文件拒绝 + 清理
    r = _upload(b"", "empty.stl")
    check("空文件拒绝 400", r.status_code == 400
          and "为空" in r.get_json().get("msg", ""), str(r.get_json()))

    # 5 路径穿越文件名（secure_filename 应净化）
    r = _upload(b"solid x\nendsolid x\n", "..\\..\\evil.obj")
    j = r.get_json()
    if r.status_code == 200:
        check("路径穿越文件名被净化",
              ".." not in (j.get("uploaded_file") or ""),
              j.get("uploaded_file"))
    else:
        check("路径穿越文件名被拒绝", r.status_code == 400, str(j)[:100])

    # 6 上传后 QC 任务（文件+质检意图 → QC 不需要文件也成立，验证不串）
    r = _upload(b"solid x\nendsolid x\n", "case2.stl",
                message="帮我分割这个文件并检查质量")
    j = r.get_json()
    plan = j.get("plan") or {}
    seg = next((s for s in plan.get("steps", [])
                if s["action"] == "run_segmentation"), {})
    check("上传文件路径进入计划步骤（非用户文本拼接）",
          (seg.get("args") or {}).get("input_path", "").endswith(".stl")
          and "agent_uploads" in (seg.get("args") or {}).get("input_path", ""),
          str(seg.get("args"))[:140])

    # 7 无文件且无消息 → 400
    r = client.post("/agent/v3/chat", data={},
                    content_type="multipart/form-data")
    check("无消息无文件 → 400", r.status_code == 400, str(r.status_code))

    # 8 上传目录隔离（agent_uploads/v3/<hash>）
    r = _upload(b"solid x\nendsolid x\n", "iso.stl")
    j = r.get_json()
    tr = client.post("/agent/v3/chat", data={
        "message": "分割并检查这个文件",
        "file": (io.BytesIO(b"solid y\nendsolid y\n"), "iso.stl"),
    }, content_type="multipart/form-data").get_json()
    seg_a = next((s for s in (j.get("plan") or {}).get("steps", [])
                  if s["action"] == "run_segmentation"), {})
    seg_b = next((s for s in (tr.get("plan") or {}).get("steps", [])
                  if s["action"] == "run_segmentation"), {})
    pa = (seg_a.get("args") or {}).get("input_path", "")
    pb = (seg_b.get("args") or {}).get("input_path", "")
    check("两次上传保存目录不同（uuid 隔离）",
          pa != pb and "agent_uploads" in pa and "agent_uploads" in pb,
          f"{pa} vs {pb}")

    print(f"\n文件上传回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
