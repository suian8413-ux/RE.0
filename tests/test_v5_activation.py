# -*- coding: utf-8 -*-
"""V5 默认入口 / V4 回退 / 数据隔离专项测试（RE0-V5-FULL-AUTONOMOUS-ACTIVATION-001）。

运行：python tests/test_v5_activation.py
不依赖模型推理；不上传真实病例；所有写入落在临时数据根。
"""
from __future__ import annotations

import hashlib
import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_results = []


def check(name, cond, detail=""):
    _results.append((name, bool(cond), detail if not cond else ""))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    real_db = ROOT / "output" / "agent" / "agent_context.db"
    before = sha256(real_db) if real_db.is_file() else None

    td = Path(tempfile.mkdtemp(prefix="re0_activation_"))
    os.environ["RE0_DATA_ROOT"] = str(td / "data_root")
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(td / "pet")
    os.environ["RE0_COMPANION_DISABLE"] = "0"
    os.environ.pop("RE0_DEFAULT_UI", None)

    from src.server.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    # 1. 默认入口 V5
    r = client.get("/")
    check("A1 默认 / → V5 overview", r.status_code == 302 and r.headers.get("Location", "").endswith("/v5/pages/overview.html"), f"{r.status_code} {r.headers.get('Location')}")
    h = client.get("/health").get_json() or {}
    check("A2 /health UI 版本 = v5", (h.get("ui") or {}).get("default") == "v5", str(h.get("ui")))
    vh = client.get("/api/v5/health").get_json() or {}
    check("A3 /api/v5/health 含 UI 版本", (vh.get("ui") or {}).get("default") == "v5", str(vh.get("ui")))

    # 2. V4 保留
    check("A4 /v4 200", client.get("/v4").status_code == 200)
    check("A5 /viewer 200", client.get("/viewer").status_code == 200)
    check("A6 /v5/ 200", client.get("/v5/").status_code == 200)

    # 3. 回退开关
    os.environ["RE0_DEFAULT_UI"] = "v4"
    r4 = client.get("/")
    check("A7 RE0_DEFAULT_UI=v4 → /v4", r4.status_code == 302 and r4.headers.get("Location") == "/v4", f"{r4.status_code} {r4.headers.get('Location')}")
    check("A8 v4 模式下 V5 仍可达", client.get("/v5/").status_code == 200)
    os.environ.pop("RE0_DEFAULT_UI", None)
    r5 = client.get("/")
    check("A9 移除变量恢复 V5", r5.status_code == 302 and r5.headers.get("Location", "").endswith("/v5/pages/overview.html"))

    # 4. 数据隔离：上传
    data_root = Path(os.environ["RE0_DATA_ROOT"])
    payload = b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
    resp = client.post(
        "/api/v5/files",
        data={"session_id": "activation_test", "files": (io.BytesIO(payload), "activation_test.obj")},
        content_type="multipart/form-data",
    )
    check("A10 隔离上传成功", resp.status_code == 200 and (resp.get_json() or {}).get("ok") is True, resp.get_data(as_text=True)[:200])
    upload_dir = data_root / "data" / "processed" / "v5_uploads" / "activation_test"
    check("A11 上传写入隔离目录", upload_dir.is_dir() and any(upload_dir.iterdir()), str(upload_dir))
    check("A12 隔离任务库已创建", (data_root / "output" / "agent" / "agent_context.db").is_file())
    check("A13 正式 output 无本测试上传", not (ROOT / "data" / "processed" / "v5_uploads" / "activation_test").exists())

    # 5. 隔离统计
    stats = client.get("/api/v5/stats").get_json() or {}
    check("A14 隔离 stats tasks=0", (stats.get("tasks") or {}).get("total") == 0, str((stats.get("tasks") or {}).get("total")))
    check("A15 隔离 stats cases=0", (stats.get("cases") or {}).get("total") == 0, str((stats.get("cases") or {}).get("total")))

    # 6. 正式 DB 未被写入
    after = sha256(real_db) if real_db.is_file() else None
    check("A16 正式 DB 哈希未变", before == after, f"{before} -> {after}")

    passed = sum(1 for _, ok, _ in _results if ok)
    failed = len(_results) - passed
    for name, ok, detail in _results:
        print(("[PASS] " if ok else "[FAIL] ") + name + ("" if ok else " — " + detail))
    print("=" * 60)
    print(f"passed: {passed}  failed: {failed}  total: {len(_results)}")
    print("=" * 60)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
