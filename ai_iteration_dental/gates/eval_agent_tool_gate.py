# -*- coding: utf-8 -*-
"""M3-E 门禁：Agent 牙科只读工具的真实调用 + 真实浏览器验证。

    python ai_iteration_dental/gates/eval_agent_tool_gate.py [--port 8014] [--sample NAME]

与 `eval_ui_gate.py` 的分工：那个门禁守「病例全链路页面」；本门禁守
**Agent 调用链**——用户一句自然语言 → 意图 → 规划 → 统一工具执行 → 结论汇总
→ 答案里的结果页深链在真实浏览器里能渲染出同一份数据。

检查项
------
1. 隔离端口起主服务（不碰 :8000 / 既有门禁端口），健康检查通过；
2. `POST /api/v5/chat` 真实问答：type=task_result、计划步骤 = dental_case_pipeline、
   答复含真实牙数/缺牙计数/免责声明；
3. 工具级审计：本次调用在 `output/_agent/audit.jsonl` 新增记录（G5 回归）；
4. 无头 Chrome 打开**答复里的 ui_link**：结果卡片/缺牙表/无错误面板/无 NaN；
5. 无头 Chrome 打开 `/v5/pages/agent.html`：页面 200 且外壳（rail/topbar）在；
6. 既有 node 前端守卫与基线对比：只允许基线已知失败。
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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "ai_iteration_dental" / "reports"
LOGS = ROOT / "ai_iteration_dental" / "logs"
AUDIT = ROOT / "output" / "_agent" / "audit.jsonl"

# 既有前端守卫的历史失败（与 eval_ui_gate.py 同一基线，不得扩大）
BASELINE_UI_FAILURES = {
    "tests/test_v5_ia_navigation.mjs": ["IA-13"],
    "tests/test_dynamic_island.mjs": ["DI-2"],
    "tests/test_ui_finalization.mjs": ["P1", "P3", "P5"],
}

AGENT_CHAT_DISCLAIMER = "不构成临床诊断"


def _free_port(preferred: int) -> int:
    for port in range(preferred, preferred + 4):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("[FATAL] 没有可用端口")


def _http_json(url: str, timeout: float = 30.0):
    req = urllib.request.Request(url, headers={"Connection": "close"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _http_post(url: str, payload: dict, timeout: float = 120.0):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json", "Connection": "close"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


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
                          encoding="utf-8", errors="replace", timeout=150)
    return proc.stdout or ""


def _audit_count() -> int:
    if not AUDIT.is_file():
        return 0
    try:
        with AUDIT.open("r", encoding="utf-8") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return -1


def pick_sample() -> tuple[str, str] | None:
    """挑一个真实、有 manifest、牙数合理、jaw 明确的病例（只读）。"""
    out = ROOT / "output"
    if not out.is_dir():
        return None
    for sample in sorted(out.iterdir()):
        if not sample.is_dir():
            continue
        manifest_path = sample / "manifest.json"
        if not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        jaw = str(manifest.get("jaw") or "")
        teeth = len(manifest.get("fdi_ids") or [])
        stl = len(list(sample.glob("tooth_*.stl")))
        if jaw in ("lower", "upper") and 9 <= teeth <= 16 and stl == teeth:
            return sample.name, jaw
    return None


def _run_node_tests() -> dict:
    out = {}
    for path in sorted(glob.glob(str(ROOT / "tests" / "*.mjs"))):
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        try:
            proc = subprocess.run(["node", path], cwd=str(ROOT), capture_output=True,
                                  text=True, encoding="utf-8",
                                  errors="replace", timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            out[rel] = {"status": "ERROR", "error": str(exc)}
            continue
        text = (proc.stdout or "") + (proc.stderr or "")
        fails = [f.split()[0] if f.split() else f
                 for f in re.findall(r"\[FAIL\]\s*([^\n]+)", text)]
        out[rel] = {"exit": proc.returncode, "fails": fails,
                    "status": "PASS" if proc.returncode == 0 else "FAIL"}
    return out


def _stop(proc) -> None:
    try:
        proc.terminate()
        proc.wait(timeout=8)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8014)
    ap.add_argument("--sample", default="")
    ap.add_argument("--keep-server", action="store_true")
    args = ap.parse_args(argv)

    chrome = _chrome_path()
    if not chrome:
        print("[FATAL] 未找到 Chrome/Edge")
        return 2
    REPORTS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    port = _free_port(args.port)
    base = f"http://127.0.0.1:{port}"
    report: dict = {"port": port, "chrome": chrome, "checks": {}}

    picked = (args.sample, "") if args.sample else pick_sample()
    if not picked:
        print("[FATAL] 没有可用于验证的已分割病例（output/*/manifest.json）")
        return 2
    sample, jaw = picked
    if not jaw:
        try:
            manifest = json.loads(
                (ROOT / "output" / sample / "manifest.json").read_text(
                    encoding="utf-8"))
            jaw = manifest.get("jaw") or ""
        except (OSError, ValueError):
            jaw = ""
    report["sample"], report["jaw"] = sample, jaw

    log = open(LOGS / f"agent_tool_gate_server_{port}.log", "w", encoding="utf-8")
    env = dict(os.environ, RE0_PORT=str(port), RE0_VLM_AUTOSTART="0",
               RE0_AGENT_BRAIN="off", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen([sys.executable, str(ROOT / "run.py")],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    try:
        deadline = time.time() + 60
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
            report["reason"] = "主服务未在 60s 内就绪"
            return _finish(report, proc, log, args.keep_server)

        # ── 1) 真实问答（默认生产路径：brain=off，规则规划）──────────
        audit_before = _audit_count()
        message = f"检查病例 {sample} 有没有缺牙"
        started = time.time()
        status, body = _http_post(base + "/api/v5/chat",
                                  {"message": message,
                                   "session_id": "gate_m3e_agent"})
        elapsed = round((time.time() - started) * 1000, 1)
        report["chat"] = {"message": message, "http": status,
                          "elapsed_ms": elapsed}
        ok = body.get("ok") is True
        text = str((body.get("message") or {}).get("text") or "")
        plan = body.get("plan") or {}
        steps = plan.get("steps") or []
        actions = [s.get("action") for s in steps]
        data = body.get("data") or {}
        rep = data.get("report") or {}
        summary = ((rep.get("steps") or [{}])[0] or {}).get("summary") or {}
        links = re.findall(r"/v5/pages/pipeline\.html\?[^\s；。]+", text)

        checks = {
            "chat_ok": ok,
            "chat_type_task_result": body.get("type") == "task_result",
            "plan_step_is_dental": actions == ["dental_case_pipeline"],
            "reply_mentions_teeth": "颗牙" in text,
            "reply_has_disclaimer": AGENT_CHAT_DISCLAIMER in text,
            "reply_no_nan": "NaN" not in text,
            "reply_no_undefined": "undefined" not in text,
            "report_completed": rep.get("status") == "completed",
            "summary_tooth_count": int(summary.get("tooth_count") or 0) > 0,
            "summary_has_counts": "missing_summary" in summary,
            "ui_link_in_reply": bool(links),
        }
        report["checks"].update(checks)
        report["summary"] = {
            "tooth_count": summary.get("tooth_count"),
            "missing_summary": summary.get("missing_summary"),
            "gap_count": summary.get("gap_count"),
            "restoration_plan_count": summary.get("restoration_plan_count"),
            "jaw": summary.get("jaw"), "jaw_source": summary.get("jaw_source"),
        }
        audit_after = _audit_count()
        report["checks"]["tool_audit_written"] = (
            audit_after > audit_before if audit_after >= 0 else False)
        report["audit"] = {"before": audit_before, "after": audit_after}

        # ── 2) 真实浏览器：答复里的结果页深链 ───────────────────────
        ui_link = links[0] if links else (
            f"/v5/pages/pipeline.html?sample={sample}&auto=1&jaw={jaw}")
        report["ui_link"] = ui_link
        temp_dir = tempfile.mkdtemp(prefix="re0_agent_gate_")
        try:
            dom = _dump_dom(chrome, base + ui_link, temp_dir)
            agent_dom = _dump_dom(chrome, base + "/v5/pages/agent.html",
                                  temp_dir)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
        report["dom_bytes"] = len(dom)
        interface_checks = {
            "result_page_cards": '<div class="pf-card' in dom,
            "result_page_gap_table": '<div class="pf-gap-row' in dom,
            "result_page_sample_shown": sample in dom,
            "result_page_no_error_panel": '<div class="pf-err"' not in dom,
            "result_page_no_nan": "NaN" not in dom,
            "result_page_no_undefined": "undefined" not in dom,
            "agent_page_shell": ('id="rail"' in agent_dom
                                 or "rail" in agent_dom)
                                and "topbar" in agent_dom,
        }
        report["checks"].update(interface_checks)

        # ── 3) 既有前端守卫：不得新增失败 ───────────────────────────
        node = _run_node_tests()
        new_failures = {}
        for rel, info in node.items():
            extra = sorted(set(info.get("fails") or [])
                           - set(BASELINE_UI_FAILURES.get(rel, [])))
            if extra:
                new_failures[rel] = extra
        report["node_new_failures"] = new_failures
        report["checks"]["node_no_new_failures"] = not new_failures

        report["status"] = "PASS" if all(report["checks"].values()) else "FAIL"
        return _finish(report, proc, log, args.keep_server)
    finally:
        if not args.keep_server:
            _stop(proc)


def _finish(report: dict, proc, log, keep: bool) -> int:
    log.flush()
    path = REPORTS / "agent_tool_gate_latest.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(json.dumps({"status": report.get("status"),
                      "sample": report.get("sample"),
                      "checks": report.get("checks"),
                      "node_new_failures": report.get("node_new_failures")},
                     ensure_ascii=False, indent=2))
    return 0 if report.get("status") == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
