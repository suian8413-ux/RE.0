# -*- coding: utf-8 -*-
"""变更清单：对比 v00 基线快照与当前工作树（仅源码范围，不含数据/产物）。"""
from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VERSIONS = os.path.join(ROOT, "ai_iteration_dental", "old_versions")
BASELINE = os.path.join(VERSIONS, "v00_initial_baseline", "manifest.json")
SCAN = ["src", "tests", "scripts", "configs", "run.py", "requirements.txt",
        "pytest.ini", "README.md"]
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git", ".venv"}
SKIP_SUFFIX = {".pyc", ".pyo", ".log", ".sqlite3", ".db"}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    base = {f["path"]: f["sha256"]
            for f in json.load(open(BASELINE, encoding="utf-8"))["files"]}
    current = {}
    for entry in SCAN:
        p = os.path.join(ROOT, entry)
        if os.path.isfile(p):
            current[entry] = sha256(p)
            continue
        for dirpath, dirnames, filenames in os.walk(p):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                if os.path.splitext(name)[1].lower() in SKIP_SUFFIX:
                    continue
                fp = os.path.join(dirpath, name)
                current[os.path.relpath(fp, ROOT).replace("\\", "/")] = sha256(fp)

    modified = sorted(k for k in base if k in current and base[k] != current[k])
    deleted = sorted(k for k in base if k not in current)
    added = sorted(k for k in current if k not in base)
    out = {
        "baseline_files": len(base),
        "current_files": len(current),
        "modified": modified,
        "deleted": deleted,
        "added": added,
        "counts": {"modified": len(modified), "deleted": len(deleted),
                   "added": len(added)},
    }
    path = os.path.join(ROOT, "ai_iteration_dental", "reports",
                        "change_inventory.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(json.dumps(out["counts"], ensure_ascii=False))
    print("modified:", ", ".join(modified))
    print("added:", ", ".join(added))
    print("deleted:", ", ".join(deleted))
    return 0


if __name__ == "__main__":
    sys.exit(main())
