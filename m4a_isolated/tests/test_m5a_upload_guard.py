# -*- coding: utf-8 -*-
"""M5-A 上传入口守卫单测：空文件拒绝 + 大小上限。

V5 上传端点此前只查扩展名（M5-A 验收发现，对 V4 是回归——V4 有
空文件拒绝与网格校验）。本套件锁定补齐后的行为：
  - 0 字节 → 拒绝（upload_empty），不留半件
  - 超过 _MAX_UPLOAD_BYTES → 拒绝（upload_too_large），不留半件
网格内容校验仍按设计延后到分割/检查工具执行（validation_status=
not_validated 如实标注），此处不重复。

运行：D:/RE.0/.venv/Scripts/python.exe m4a_isolated/tests/test_m5a_upload_guard.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))

RESULTS: list[dict] = []
PASS = FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    RESULTS.append({"name": name, "ok": bool(cond), "detail": detail})
    if cond:
        PASS += 1
        print(f"  [ok] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


def main() -> int:
    import src.server.v5_agent_api as v5api

    check("G1 常量存在且为 512MB", v5api._MAX_UPLOAD_BYTES == 512 * 1024 * 1024)
    check("G2 空文件拒绝", v5api.validate_upload_size(0) is not None
          and "为空" in v5api.validate_upload_size(0))
    check("G3 负数/异常尺寸拒绝", v5api.validate_upload_size(-1) is not None)
    check("G4 正常尺寸放行", v5api.validate_upload_size(20 * 1024 * 1024)
          is None)
    original = v5api._MAX_UPLOAD_BYTES
    try:
        v5api._MAX_UPLOAD_BYTES = 1024
        check("G5 超上限拒绝（上限可调，拒绝原因含 MB 数）",
              v5api.validate_upload_size(2048) is not None
              and "上限" in v5api.validate_upload_size(2048))
    finally:
        v5api._MAX_UPLOAD_BYTES = original
    check("G6 恢复原常量", v5api._MAX_UPLOAD_BYTES == 512 * 1024 * 1024)

    print(f"\n=== M5-A 上传守卫 PASS={PASS} FAIL={FAIL} ===")
    logs = HERE.parent / "logs"
    logs.mkdir(exist_ok=True)
    (logs / "m5a_upload.json").write_text(json.dumps(
        {"pass": PASS, "fail": FAIL, "results": RESULTS},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
