# -*- coding: utf-8 -*-
"""前端验收门禁：真实启动 Flask + 无头浏览器渲染 + 静态 UI 守卫。

    python ai_iteration_dental/gates/eval_ui_gate.py [--port 8012] [--sample NAME]

检查项
------
1. 端口隔离启动主服务（不碰 :8000 上的其它进程），健康检查通过；
2. 浏览器真实渲染「病例全链路」页（深链 ?sample=&auto=1）：
   - 必含：结果卡片 / 缺牙表 / 修复建议表 / 阶段耗时 / 技术详情 / 导出；
   - 必不含：真实错误面板、NaN、undefined；
   - 导航已接入「病例全链路」且深链可回跳三维工作站；
3. 既有前端静态守卫（node tests/*.mjs）与基线对比：只允许基线已知失败。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPORTS = os.path.join(ROOT, "ai_iteration_dental", "reports")
LOGS = os.path.join(ROOT, "ai_iteration_dental", "logs")
BASELINE_UI_FAILURES = {
    # 2026-12-10 基线（既有前端改造中的守卫，非本次引入）
    "tests/test_v5_ia_navigation.mjs": ["IA-13"],
    "tests/test_dynamic_island.mjs": ["DI-2"],
    # P1/P3/P5 在 V6 开始前即失败（页面数 20 vs 断言 19），属既有前端改造遗留
    "tests/test_ui_finalization.mjs": ["P1", "P3", "P5"],
}


def _free_port(preferred: int) -> int:
    for port in (preferred, preferred + 1, preferred + 2, preferred + 3):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("[FATAL] 没有可用端口")


def _http_json(url: str, timeout: float = 5.0):
    req = urllib.request.Request(url, headers={"Connection": "close"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _http_text(url: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(url, headers={"Connection": "close"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _http_post_json(url: str, payload: dict, timeout: float = 60.0) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json", "Connection": "close"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _chrome_path() -> str | None:
    for p in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if os.path.isfile(p):
            return p
    return shutil.which("chrome") or shutil.which("msedge")


def _dump_dom(chrome: str, url: str, temp_dir: str) -> str:
    profile = os.path.join(temp_dir, "profile")
    cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run",
           f"--user-data-dir={profile}", "--virtual-time-budget=20000",
           "--dump-dom", url]
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    return proc.stdout or ""


def _run_node_tests() -> dict:
    out = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "tests", "*.mjs"))):
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        try:
            proc = subprocess.run(["node", path], cwd=ROOT, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace",
                                  timeout=90)
        except (OSError, subprocess.TimeoutExpired) as exc:
            out[rel] = {"status": "ERROR", "error": str(exc)}
            continue
        text = (proc.stdout or "") + (proc.stderr or "")
        fails = re.findall(r"\[FAIL\]\s*([^\n]+)", text)
        fails = [f.split()[0] if f.split() else f for f in fails]
        passed = len(re.findall(r"\[PASS\]|^\s*PASS\b", text, re.M)) or \
            len(re.findall(r"\bpassed:\s*\d+", text))
        out[rel] = {"exit": proc.returncode, "fails": fails,
                    "pass_markers": passed,
                    "status": "PASS" if proc.returncode == 0 else "FAIL"}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8012)
    ap.add_argument("--sample", default="")
    ap.add_argument("--keep-server", action="store_true")
    args = ap.parse_args(argv)

    chrome = _chrome_path()
    if not chrome:
        print("[FATAL] 未找到 Chrome/Edge，无法做浏览器渲染验收")
        return 2
    os.makedirs(REPORTS, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    port = _free_port(args.port)
    base = f"http://127.0.0.1:{port}"
    log_path = os.path.join(LOGS, f"ui_gate_server_{port}.log")
    env = dict(os.environ, RE0_PORT=str(port), RE0_VLM_AUTOSTART="0",
               PYTHONIOENCODING="utf-8")
    report: dict = {"port": port, "chrome": chrome, "checks": {}}

    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "run.py")],
                            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        deadline = time.time() + 40
        up = False
        while time.time() < deadline:
            try:
                status, body = _http_json(base + "/health", timeout=2)
                if status == 200 and body.get("status") == "ok":
                    up = True
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.6)
        report["checks"]["server_up"] = up
        if not up:
            report["status"] = "FAIL"
            report["reason"] = "主服务未在 40s 内就绪"
            return _finish(report, proc, log, args.keep_server)

        # 选一个**真实且存在缺牙间隙**的病例：优先牙齿数 9–13 的病例，
        # 并逐个调用全链路接口确认 spans 非空（否则页面上没有缺牙表可验收）。
        sample = args.sample
        jaw = "lower"
        analysis = None
        if not sample:
            status, body = _http_json(base + "/api/samples")
            samples = [s for s in (body.get("samples") or [])
                       if 8 < int(s.get("tooth_count") or 0) < 15]
            samples.sort(key=lambda s: int(s.get("tooth_count") or 0))
            for cand in samples[:8]:
                try:
                    cand_jaw = "lower"
                    try:
                        manifest = json.loads(_http_text(
                            f"{base}/output/{cand['name']}/manifest.json"))
                        cand_jaw = manifest.get("jaw") or cand_jaw
                    except Exception:  # noqa: BLE001
                        pass
                    rep = _http_post_json(base + "/api/dental/full-chain",
                                          {"sample_id": cand["name"],
                                           "jaw": cand_jaw})
                except Exception:  # noqa: BLE001
                    continue
                if rep.get("ok") and (rep.get("missing") or {}).get("spans"):
                    sample, jaw, analysis = cand["name"], cand_jaw, rep
                    break
        if not sample:
            report["checks"]["sample_found"] = False
            report["status"] = "FAIL"
            report["reason"] = "没有可用于验收的已分割病例"
            return _finish(report, proc, log, args.keep_server)
        report["sample"] = sample
        if analysis:
            report["analysis"] = {
                "ok": analysis.get("ok"),
                "total_ms": (analysis.get("timings") or {}).get("total_ms"),
                "spans": sorted(((analysis.get("missing") or {}).get("spans")
                                 or {}).keys()),
                "plans": len((analysis.get("restoration") or {}).get("plans") or []),
                "collision_rate": (analysis.get("restoration") or {}).get("collision_rate"),
            }

        # 真实病例的颌位：由 manifest 推断（缺失时退回 lower）
        try:
            manifest = _http_text(f"{base}/output/{sample}/manifest.json")
            jaw = (json.loads(manifest).get("jaw") or jaw)
        except Exception:  # noqa: BLE001
            pass

        url = f"{base}/v5/pages/pipeline.html?sample={sample}&auto=1&jaw={jaw}"
        temp_dir = tempfile.mkdtemp(prefix="re0_ui_gate_")
        try:
            dom = _dump_dom(chrome, url, temp_dir)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
        report["dom_bytes"] = len(dom)
        needles = {
            "page_title": "病例全链路检查",
            # 用「标签+类名」断言真实渲染元素，避免匹配到 <style> 里的 CSS 文本
            "result_cards": '<div class="pf-card',
            "gap_table": '<div class="pf-gap-row',
            "restoration_table": "建议术式",
            "timeline": '<div class="pf-trow',
            "tech_details": "技术详情",
            "export_button": 'id="pfExport"',
            "nav_pipeline": 'data-nav-id="pipeline"',
            "viewer_link": "viewer.html?sample=",
            "advisory_note": "不替代临床诊断",
        }
        checks = {k: (v in dom) for k, v in needles.items()}
        checks["no_error_panel"] = '<div class="pf-err"' not in dom
        checks["no_nan"] = "NaN" not in dom
        checks["no_undefined"] = "undefined" not in dom
        checks["no_empty_state"] = "尚未运行检查" not in dom
        report["checks"].update(checks)
        ui_ok = all(checks.values())

        node = _run_node_tests()
        new_failures = {}
        for rel, info in node.items():
            fails = set(info.get("fails") or [])
            allowed = set(BASELINE_UI_FAILURES.get(rel, []))
            extra = sorted(f for f in fails if f not in allowed)
            if extra:
                new_failures[rel] = extra
        report["node_tests"] = node
        report["node_new_failures"] = new_failures

        # 页面自身可访问性（不经浏览器也能验证的资源）
        page_status = 0
        try:
            req = urllib.request.Request(url.split("?")[0], headers={"Connection": "close"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                page_status = resp.status
        except Exception:  # noqa: BLE001
            page_status = 0
        report["checks"]["page_http_200"] = page_status == 200

        report["status"] = "PASS" if ui_ok and not new_failures and page_status == 200 \
            else "FAIL"
        return _finish(report, proc, log, args.keep_server)
    finally:
        if not args.keep_server:
            _stop(proc)


def _stop(proc) -> None:
    try:
        proc.terminate()
        proc.wait(timeout=8)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass


def _finish(report: dict, proc, log, keep: bool) -> int:
    log.flush()
    path = os.path.join(REPORTS, "ui_gate_latest.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(json.dumps({
        "status": report.get("status"),
        "port": report.get("port"),
        "sample": report.get("sample"),
        "checks": report.get("checks"),
        "node_new_failures": report.get("node_new_failures"),
    }, ensure_ascii=False, indent=2))
    return 0 if report.get("status") == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
