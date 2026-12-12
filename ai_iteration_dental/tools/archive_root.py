# -*- coding: utf-8 -*-
"""根目录净化：只把**确认无用**的临时文件移动到 quarantine_archive（不删除）。

红线：未知用途文件不移动、不删除，只登记为「待核查」。
每次移动记录 SHA-256 / 原路径 / 理由，写入 quarantine_archive/root_<date>/manifest.json。

    python ai_iteration_dental/tools/archive_root.py            # 只审计（dry-run）
    python ai_iteration_dental/tools/archive_root.py --apply    # 执行移动
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ARCHIVE = os.path.join(ROOT, "ai_iteration_dental", "quarantine_archive")

# (相对路径, 理由) —— 仅限「确认无用」的日志/编辑器临时文件
CANDIDATES = [
    ("logs_asr_stderr.log", "ASR 进程遗留 stderr 日志（0 字节，无内容可保留）"),
    ("logs_asr_stdout.log", "ASR 进程遗留 stdout 日志（临时运行输出）"),
    ("logs_flask_stderr.log", "Flask 进程遗留 stderr 日志（临时运行输出）"),
    ("logs_flask_stdout.log", "Flask 进程遗留 stdout 日志（临时运行输出）"),
    ("tempCodeRunnerFile.py", "VS Code Code Runner 临时文件（20 字节，非项目代码）"),
]

# 仅登记、不移动（用途不明确或仍可能被引用）
PENDING_REVIEW = [
    ("verify-cases-scroll.json", "UI 验收快照，可能被前端证据引用"),
    ("verify-fixes.json", "UI 验收快照"),
    ("verify-nested-scroll.json", "UI 验收快照"),
    ("verify-reverse-veil.json", "UI 验收快照"),
    ("modelzoo.txt", "模型动物园清单，可能被脚本文档引用"),
    ("modelzoo_models.json", "模型动物园数据，可能被脚本引用"),
    ("meshsegnet_LICENSE.txt", "第三方许可证，必须保留"),
    ("分割进展汇报.doc", "科研汇报材料，保留"),
    ("组会报告_牙齿分割进展_2026-10-01至10-07.docx", "科研汇报材料，保留"),
    ("组会报告_牙齿分割进展_2026-10-01至10-20.docx", "科研汇报材料，保留"),
]


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    stamp = time.strftime("%Y%m%d")
    dest_root = os.path.join(ARCHIVE, f"root_{stamp}")
    manifest = {
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "apply" if args.apply else "dry_run",
        "moved": [],
        "pending_review": [],
        "skipped": [],
    }
    for rel, reason in PENDING_REVIEW:
        p = os.path.join(ROOT, rel)
        manifest["pending_review"].append({
            "path": rel, "exists": os.path.isfile(p), "reason": reason})
    for rel, reason in CANDIDATES:
        src = os.path.join(ROOT, rel)
        if not os.path.isfile(src):
            manifest["skipped"].append({"path": rel, "reason": "not_found"})
            continue
        entry = {"path": rel, "sha256": sha256(src),
                 "size": os.path.getsize(src), "reason": reason}
        if args.apply:
            dst = os.path.join(dest_root, rel.replace("\\", "/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            entry["moved_to"] = os.path.relpath(dst, ROOT).replace("\\", "/")
        manifest["moved"].append(entry)

    if args.apply:
        os.makedirs(dest_root, exist_ok=True)
        with open(os.path.join(dest_root, "manifest.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
