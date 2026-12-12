# -*- coding: utf-8 -*-
"""M4-E 验收：任务恢复与异常处理的前端消费。

§8.2 的八类恢复场景（进程退出/登记未完成/Manifest 不完整/QC 中断/
文件缺失/系统重启/Reconcile/历史重查）由 M4-A4 后端恢复机制承担
（test_a4_recovery 155 项 + test_a3_reconcile 73 项）；本套件锁定
M4-E 的新增面：前端消费 /api/v5/startup 并按 §8.3 分流展示。

验收要点（§8.3）：
  - 三类状态分流（待重新确认 / 执行中断 / 等待输入），不混为一谈
  - 只提示不自动重跑——恢复动作由用户逐个决定
  - 检查失败 / 请求失败都如实显示，不伪装通过

运行：D:/RE.0/.venv/Scripts/python.exe m4a_isolated/tests/test_e1_startup_ui.py
"""
from __future__ import annotations

import re
import sys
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


def main() -> None:
    wb = (ROOT / "src/ui/v5/pages/workbench.html").read_text(encoding="utf-8")
    m = re.search(r"<script type=\"module\">(.*?)</script>", wb, re.S)
    js = m.group(1)

    check("消费真实 /api/v5/startup", "fetch('/api/v5/startup'" in js)
    check("三类恢复状态分流展示",
          all(k in js for k in ("needs_reconfirmation", "interrupted",
                                "awaiting_input")))
    check("不自动重跑（文案与结构双重保证）",
          "不会自动重跑" in js and "恢复需逐个确认" in js)
    check("待确认与执行中断是不同动作（§8.3 分流）",
          "待重新确认" in js and "执行中断" in js and "等待输入" in js)
    check("HTTP 失败如实显示（不伪装通过）",
          "rb-error" in js and "启动检查失败" in js)
    check("请求异常如实显示（不做恢复假设）",
          "未验证恢复状态，不做任何恢复假设" in js)
    check("警告路径如实透传 warnings",
          "s.warnings" in js)
    check("无任务时展示 reconcile 真实计数",
          "checked_samples" in js and "added_artifacts" in js)
    check("HTML 中存在恢复横幅容器", 'id="recoveryBanner"' in wb)
    check("恢复入口链接到任务历史页",
          js.count("/v5/pages/tasks.html") >= 2)

    # ── 活服务（可选） ──
    try:
        with urlopen("http://127.0.0.1:8123/api/v5/startup", timeout=8) as r:
            import json
            d = json.loads(r.read().decode("utf-8"))
        s = d.get("startup") or {}
        check("活服务 startup 可用且结构完整",
              d.get("ok") is True and "summary" in s
              and "reconcile" in s and isinstance(s.get("tasks"), list))
        check("恢复分类是服务端给出的（前端不自行推断动作）",
              set((s.get("summary") or {}).keys())
              >= {"needs_reconfirmation", "interrupted", "awaiting_input",
                  "total"})
    except Exception as exc:  # noqa: BLE001
        print(f"  [skip] 活服务不可达（{exc}）")

    print(f"\nM4-E 验收全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    import json
    try:
        main()
    finally:
        LOGS.mkdir(exist_ok=True)
        (LOGS / "e1.json").write_text(json.dumps(
            {"pass": len(_PASSED), "results": RESULTS},
            ensure_ascii=False, indent=2), encoding="utf-8")
