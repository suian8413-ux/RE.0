# -*- coding: utf-8 -*-
"""RE.0 牙科迭代 —— 快照 / 备份 / 安全回滚工具。

红线 1（工作树安全）的机械化实现：
  * 任何修改前，把涉及文件原样复制到 ai_iteration_dental/old_versions/<round>/ 并记录 SHA-256；
  * 回滚时只恢复「当前 SHA-256 == 本轮修改后 SHA-256」的文件，证明没有外部再次修改；
  * 一旦发现哈希不一致，立即判定 ROLLBACK_CONFLICT 并停止自动回滚，绝不覆盖他人成果。

用法：
    python ai_iteration_dental/tools/snapshot.py snapshot --tag v00_initial_baseline
    python ai_iteration_dental/tools/snapshot.py backup --round r01 --paths src/server/app.py src/config.py
    python ai_iteration_dental/tools/snapshot.py mark-post --round r01
    python ai_iteration_dental/tools/snapshot.py rollback --round r01
    python ai_iteration_dental/tools/snapshot.py verify --tag v00_initial_baseline
    python ai_iteration_dental/tools/snapshot.py list
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # D:\RE.0
ARCHIVE = ROOT / "ai_iteration_dental"
VERSIONS = ARCHIVE / "old_versions"
LOGS = ARCHIVE / "logs"

# 基线源码清单（不备份 data/models/output 等大体积或生成物）
DEFAULT_PATHS = [
    "src",
    "tests",
    "scripts",
    "configs",
    "run.py",
    "requirements.txt",
    "pytest.ini",
    "README.md",
]

EXCLUDE_DIR_NAMES = {
    "__pycache__", ".pytest_cache", ".git", ".venv", ".venv-1",
    "node_modules", ".mypy_cache", ".ruff_cache", ".idea", ".vscode",
}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".log", ".sqlite3", ".db"}


# ──────────────────────────────────────────────────────────────
# 基础
# ──────────────────────────────────────────────────────────────

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_files(paths: list[str]):
    """展开路径列表为 (绝对路径, 相对项目根的 posix 路径)。"""
    for raw in paths:
        p = (ROOT / raw).resolve()
        if not str(p).startswith(str(ROOT)):
            raise SystemExit(f"[FATAL] 路径越界，拒绝处理: {raw}")
        if not p.exists():
            continue
        if p.is_file():
            yield p, p.relative_to(ROOT).as_posix()
            continue
        for dirpath, dirnames, filenames in os.walk(p):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIR_NAMES]
            for name in sorted(filenames):
                if Path(name).suffix.lower() in EXCLUDE_SUFFIXES:
                    continue
                fp = Path(dirpath) / name
                yield fp, fp.relative_to(ROOT).as_posix()


def _manifest_path(tag: str) -> Path:
    return VERSIONS / tag / "manifest.json"


def _read_manifest(tag: str) -> dict:
    p = _manifest_path(tag)
    if not p.is_file():
        raise SystemExit(f"[FATAL] 快照不存在: {tag} ({p})")
    return json.loads(p.read_text(encoding="utf-8"))


def _write_manifest(tag: str, data: dict) -> None:
    p = _manifest_path(tag)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                 encoding="utf-8")


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        os.chmod(dst, stat.S_IWRITE | stat.S_IREAD)
    shutil.copy2(src, dst)


def _set_readonly(path: Path) -> None:
    try:
        os.chmod(path, stat.S_IREAD)
    except OSError:
        pass


# ──────────────────────────────────────────────────────────────
# 命令
# ──────────────────────────────────────────────────────────────

def cmd_snapshot(args) -> int:
    tag = args.tag
    dest = VERSIONS / tag
    if (dest / "manifest.json").exists() and not args.force:
        print(f"[SKIP] 快照 {tag} 已存在（永久只读）。用 --force 才会重建。")
        return 0
    paths = args.paths or DEFAULT_PATHS
    entries = []
    copied = 0
    for src, rel in iter_files(paths):
        dst = dest / "files" / rel
        _copy(src, dst)
        entries.append({
            "path": rel,
            "sha256": sha256_file(src),
            "size": src.stat().st_size,
            "mtime": src.stat().st_mtime,
        })
        copied += 1
    manifest = {
        "tag": tag,
        "kind": "baseline_snapshot",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "project_root": str(ROOT),
        "note": args.note or "",
        "paths": paths,
        "file_count": len(entries),
        "files": entries,
    }
    _write_manifest(tag, manifest)
    # 原始快照永久只读
    for dirpath, _dirnames, filenames in os.walk(dest):
        for name in filenames:
            _set_readonly(Path(dirpath) / name)
    print(f"[OK] 快照 {tag}: {copied} 个文件 → {dest}")
    print(f"     manifest: {_manifest_path(tag)}")
    return 0


def cmd_backup(args) -> int:
    tag = f"round_{args.round_id}"
    manifest = {
        "tag": tag,
        "kind": "round_backup",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "project_root": str(ROOT),
        "objective": args.objective or "",
        "phase": args.phase or "",
        "variable": args.variable or "",
        "files": [],
    }
    n = 0
    for src, rel in iter_files(args.paths):
        dst = VERSIONS / tag / "pre" / rel
        _copy(src, dst)
        manifest["files"].append({
            "path": rel,
            "pre_sha256": sha256_file(src),
            "pre_size": src.stat().st_size,
            "existed": True,
        })
        n += 1
    # 记录明确声明但当前不存在的文件（新建文件回滚时要删除）
    for raw in args.paths:
        p = (ROOT / raw).resolve()
        if p.is_file():
            continue
        rel = Path(raw).as_posix()
        if not any(f["path"] == rel for f in manifest["files"]):
            manifest["files"].append({
                "path": rel, "pre_sha256": None, "pre_size": 0, "existed": False})
    _write_manifest(tag, manifest)
    print(f"[OK] 轮次备份 {tag}: {n} 个既有文件已复制")
    return 0


def cmd_mark_post(args) -> int:
    tag = f"round_{args.round_id}"
    manifest = _read_manifest(tag)
    missing = 0
    for f in manifest["files"]:
        p = ROOT / f["path"]
        if p.is_file():
            f["post_sha256"] = sha256_file(p)
            f["post_size"] = p.stat().st_size
        else:
            f["post_sha256"] = None
            missing += 1
    manifest["post_recorded_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _write_manifest(tag, manifest)
    print(f"[OK] {tag}: 已记录 {len(manifest['files'])} 个文件的修改后哈希"
          f"（{missing} 个被删除）")
    return 0


def cmd_rollback(args) -> int:
    tag = f"round_{args.round_id}"
    manifest = _read_manifest(tag)
    conflicts, restored, removed, skipped = [], [], [], []
    for f in manifest["files"]:
        rel = f["path"]
        target = ROOT / rel
        pre = f.get("pre_sha256")
        post = f.get("post_sha256")
        if post is None and not target.exists():
            # 本轮新建后又已不存在 → 无需回滚
            skipped.append(rel)
            continue
        current = sha256_file(target) if target.is_file() else None
        # 安全门：当前文件必须正是本轮修改后的版本，否则视为外部修改
        if "post_sha256" in f and current != post:
            conflicts.append({"path": rel,
                              "expected_post": post, "current": current})
            continue
        if pre is None:
            # 本轮新建的文件 → 回滚即删除
            if target.is_file():
                os.chmod(target, stat.S_IWRITE | stat.S_IREAD)
                target.unlink()
                removed.append(rel)
            else:
                skipped.append(rel)
            continue
        backup = VERSIONS / tag / "pre" / rel
        if not backup.is_file():
            conflicts.append({"path": rel, "expected_post": post,
                              "current": current,
                              "reason": "backup_missing"})
            continue
        _copy(backup, target)
        ok = sha256_file(target) == pre
        (restored if ok else conflicts).append(
            rel if ok else {"path": rel, "reason": "restore_hash_mismatch"})
    result = {
        "round": args.round_id,
        "restored": restored,
        "removed": removed,
        "skipped": skipped,
        "conflicts": conflicts,
        "status": "ROLLBACK_CONFLICT" if conflicts else "ROLLED_BACK",
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    log = LOGS / f"rollback_{args.round_id}.json"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    if conflicts:
        print(f"[ROLLBACK_CONFLICT] {len(conflicts)} 个文件被外部修改，已停止自动回滚")
        for c in conflicts[:20]:
            print(f"   ! {c}")
        return 3
    print(f"[OK] 回滚完成：恢复 {len(restored)}，删除 {len(removed)}，"
          f"跳过 {len(skipped)} → {log}")
    return 0


def cmd_verify(args) -> int:
    manifest = _read_manifest(args.tag)
    base = VERSIONS / args.tag / "files"
    bad = []
    for f in manifest["files"]:
        p = base / f["path"]
        if not p.is_file():
            bad.append({"path": f["path"], "reason": "missing_in_snapshot"})
            continue
        if sha256_file(p) != f["sha256"]:
            bad.append({"path": f["path"], "reason": "sha_mismatch"})
    print(f"[{'PASS' if not bad else 'FAIL'}] 快照 {args.tag}: "
          f"{manifest['file_count']} 个文件, {len(bad)} 个异常")
    for b in bad[:20]:
        print(f"   ! {b}")
    return 0 if not bad else 2


def cmd_list(args) -> int:
    if not VERSIONS.is_dir():
        print("[EMPTY] 尚无历史快照")
        return 0
    for d in sorted(VERSIONS.iterdir()):
        if not d.is_dir():
            continue
        mp = d / "manifest.json"
        if not mp.is_file():
            print(f"  {d.name:<28} (no manifest)")
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        print(f"  {d.name:<28} {m.get('kind','?'):<18} "
              f"{m.get('file_count', len(m.get('files', []))):>4} files  "
              f"{m.get('created_at','')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RE.0 迭代快照/回滚工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("snapshot")
    p.add_argument("--tag", required=True)
    p.add_argument("--paths", nargs="*")
    p.add_argument("--note", default="")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("backup")
    p.add_argument("--round", dest="round_id", required=True)
    p.add_argument("--paths", nargs="+", required=True)
    p.add_argument("--objective", default="")
    p.add_argument("--phase", default="")
    p.add_argument("--variable", default="")
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("mark-post")
    p.add_argument("--round", dest="round_id", required=True)
    p.set_defaults(func=cmd_mark_post)

    p = sub.add_parser("rollback")
    p.add_argument("--round", dest="round_id", required=True)
    p.set_defaults(func=cmd_rollback)

    p = sub.add_parser("verify")
    p.add_argument("--tag", required=True)
    p.set_defaults(func=cmd_verify)

    sub.add_parser("list").set_defaults(func=cmd_list)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
