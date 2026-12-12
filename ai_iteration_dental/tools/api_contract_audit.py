# -*- coding: utf-8 -*-
"""前后端契约审计：扫描 V5 前端调用的 API，逐一对照 Flask 路由表。

产物：`ai_iteration_dental/reports/api_contract_audit.json`
  * unmatched_calls : 前端调用但后端没有的路由（真实断链）
  * unused_routes   : 后端提供但前端未调用（信息，不一定是缺陷）
  * missing_assets  : 页面引用了不存在的 js/css/html
  * dev_surface     : 页面上疑似开发者信息的痕迹（技术 ID / 日志 / 调试字样）
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

UI_DIR = os.path.join(ROOT, "src", "ui", "v5")
OUT = os.path.join(ROOT, "ai_iteration_dental", "reports",
                   "api_contract_audit.json")

_CALL_RE = re.compile(
    r"""["'`](/api/[A-Za-z0-9_./${}?&=:\-]+)["'`]""")
_FETCH_RE = re.compile(
    r"""fetch\(\s*[`'"](/api/[^`'"]+)[`'"]""")
_ASSET_RE = re.compile(
    r"""(?:href|src)\s*=\s*["']([^"'#?]+\.(?:html|js|css|mjs))["']""")
_DEV_RE = re.compile(
    r"(console\.(log|debug)|debugger|TODO|FIXME|task_[0-9a-f]{6,}|"
    r"traceback|stack trace|jsonl|\.db\b|sqlite)", re.IGNORECASE)


def route_patterns(app):
    """Flask 路由 → (正则, 方法集合)。"""
    out = []
    for rule in app.url_map.iter_rules():
        path = str(rule.rule)
        pat = re.sub(r"<[^>]+>", r"[^/]+", path)
        pat = pat.replace("/", r"/")
        methods = {m for m in rule.methods if m not in ("HEAD", "OPTIONS")}
        out.append((re.compile("^" + pat + "$"), methods, path))
    return out


def normalize_call(raw: str) -> str:
    """把 JS 模板/编码表达式归一化为单个路径段。"""
    s = re.sub(r"\$\{[^}]*\}", "*", raw)
    s = s.split("?")[0]
    return s.rstrip("/") or "/"


def match_call(path: str, patterns) -> tuple[bool, str | None]:
    cand = path
    if "*" in path:
        cand = path.replace("*", "x")
    for pat, _methods, rule in patterns:
        if pat.match(cand):
            return True, rule
    return False, None


def scan_frontend():
    calls = defaultdict(set)      # path -> files
    assets = []
    dev = []
    for dirpath, dirnames, filenames in os.walk(UI_DIR):
        dirnames[:] = [d for d in dirnames
                       if d not in {"vendor", "__pycache__"}]
        for name in filenames:
            if not name.endswith((".js", ".html", ".mjs")):
                continue
            fp = os.path.join(dirpath, name)
            rel = os.path.relpath(fp, ROOT).replace("\\", "/")
            try:
                text = open(fp, encoding="utf-8").read()
            except (OSError, UnicodeDecodeError):
                continue
            for m in list(_CALL_RE.finditer(text)) + list(_FETCH_RE.finditer(text)):
                calls[normalize_call(m.group(1))].add(rel)
            for m in _ASSET_RE.finditer(text):
                target = m.group(1)
                if target.startswith(("http", "//", "data:")):
                    continue
                base = dirpath
                resolved = os.path.normpath(os.path.join(base, target))
                if target.startswith("/v5/"):
                    resolved = os.path.join(UI_DIR, target[len("/v5/"):])
                elif target.startswith("/"):
                    resolved = os.path.join(ROOT, target.lstrip("/"))
                if not os.path.exists(resolved):
                    assets.append({"from": rel, "target": target})
            for m in _DEV_RE.finditer(text):
                dev.append({"file": rel, "match": m.group(0)[:40]})
    return calls, assets, dev


def main() -> int:
    from src.server.app import app

    patterns = route_patterns(app)
    calls, assets, dev = scan_frontend()

    unmatched = []
    matched = {}
    for path, files in sorted(calls.items()):
        ok, rule = match_call(path, patterns)
        if ok:
            matched[path] = rule
        else:
            unmatched.append({"call": path, "files": sorted(files)})

    all_routes = {r for _p, _m, r in patterns}
    used_rules = set(matched.values())
    unused = sorted(all_routes - used_rules)

    report = {
        "ui_dir": os.path.relpath(UI_DIR, ROOT).replace("\\", "/"),
        "routes_total": len(all_routes),
        "frontend_calls_total": len(calls),
        "matched_calls": len(matched),
        "unmatched_calls": unmatched,
        "unused_routes": unused,
        "missing_assets": assets,
        "dev_surface_hits": dev[:120],
        "dev_surface_count": len(dev),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(json.dumps({
        "routes_total": report["routes_total"],
        "frontend_calls_total": report["frontend_calls_total"],
        "matched": report["matched_calls"],
        "unmatched": len(unmatched),
        "missing_assets": len(assets),
        "dev_surface_count": report["dev_surface_count"],
    }, ensure_ascii=False))
    for item in unmatched[:20]:
        print("  UNMATCHED", item["call"], item["files"][:2])
    for item in assets[:10]:
        print("  MISSING ASSET", item)
    return 0


if __name__ == "__main__":
    sys.exit(main())
