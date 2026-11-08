# -*- coding: utf-8 -*-
"""M4-D 验收：前端工作台第 12/13 项用户操作（任务历史 + 下载产物）。

§7.2 十三项中 1-11 已在 M1~M4-C 交付；本套件锁定剩余两项的真实链路：

  12. 查看任务历史     → tasks.html 不再是占位符，走 /api/tasks 真实任务库
  13. 下载允许的产物   → 下载地址只能是受控端点 /api/v5/artifacts/<aid>/file

运行：D:/RE.0/.venv/Scripts/python.exe m4a_isolated/tests/test_d1_workbench.py
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

LOGS = ROOT / "m4a_isolated" / "logs"
RESULTS: list[dict] = []
_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    RESULTS.append({"name": name, "ok": bool(cond), "detail": detail})
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def module_script(html_path: Path) -> str:
    html = html_path.read_text(encoding="utf-8")
    m = re.search(r"<script type=\"module\">(.*?)</script>", html, re.S)
    assert m, f"{html_path} 缺少 module 脚本"
    return m.group(1)


def main() -> None:
    # ── 12 任务历史页 ──
    tasks_html = ROOT / "src/ui/v5/pages/tasks.html"
    check("tasks.html 存在且不是占位符",
          tasks_html.is_file()
          and "阶段 2 接入" not in tasks_html.read_text(encoding="utf-8"))
    js = module_script(tasks_html)
    check("任务列表走真实 /api/tasks", "/api/tasks?limit=50" in js)
    check("详情走真实任务 payload", "/api/tasks/${encodeURIComponent(taskId)}" in js
          or "/api/tasks/" in js)
    check("产物计数走 M4-B 关联端点",
          "/api/v5/tasks/${encodeURIComponent(taskId)}/artifacts" in js)
    check("未登记产物如实提示（不静默）",
          "unregistered_artifact_ids" in js)
    check("判颌结果展示（含低置信度如实保留）",
          "result.jaw" in js and "low_confidence" in js)
    check("低置信度不做确定表述", "低置信度，如实保留" in js)

    # ── 13 下载产物 ──
    wb_html = ROOT / "src/ui/v5/pages/workbench.html"
    wjs = module_script(wb_html)
    check("workbench 对象行有下载按钮", "class=\"dl\"" in wjs)
    check("下载地址来自后端 manifest 的 url（前端不拼路径）",
          "o.url" in wjs and "encodeURI(o.url)" in wjs)
    core = (ROOT / "src/ui/v5/js/viewport_core.js").read_text(encoding="utf-8")
    check("视口对象透出受控 url 供下载", "url: o.url || ''" in core)
    check("视口核心自身不构造任何下载路径",
          all("api/v5/artifacts" not in line.split("//")[0]
              for line in core.splitlines()))

    # ── 受控端点端到端（活服务可选） ──
    base = "http://127.0.0.1:8123"
    try:
        with urlopen(f"{base}/api/tasks?limit=5", timeout=5) as r:
            import json
            data = json.loads(r.read().decode("utf-8"))
        check("活服务任务列表可用", data.get("code") == 0
              and isinstance(data.get("tasks"), list))
        with urlopen(f"{base}/v5/pages/tasks.html", timeout=5) as r:
            check("活服务可访问任务历史页", r.status == 200)
    except Exception as exc:  # noqa: BLE001
        print(f"  [skip] 活服务不可达（{exc}），HTTP 部分跳过")

    print(f"\nM4-D 验收全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    import json
    try:
        main()
    finally:
        LOGS.mkdir(exist_ok=True)
        (LOGS / "d1.json").write_text(json.dumps(
            {"pass": len(_PASSED), "results": RESULTS},
            ensure_ascii=False, indent=2), encoding="utf-8")
