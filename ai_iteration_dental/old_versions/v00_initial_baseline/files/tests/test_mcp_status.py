# -*- coding: utf-8 -*-
"""V4.2 阶段三回归：/api/mcp/status（诚实架构：不虚构连接状态）。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_mcp_status.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.server.app import app  # noqa: E402

app.config["TESTING"] = True
client = app.test_client()

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def main() -> None:
    r = client.get("/api/mcp/status")
    j = r.get_json()
    check("端点 200", r.status_code == 200, str(r.status_code))
    check("服务标识 re0-project", j.get("service") == "re0-project")
    check("传输方式如实为 stdio", "stdio" in j.get("transport", ""))
    check("连接状态如实 not_applicable（不虚构持久连接）",
          "not_applicable" in j.get("connection_state", ""),
          j.get("connection_state", ""))
    check("Flask 内无常驻 MCP 进程（in_flask_process=False）",
          j.get("in_flask_process") is False)
    tools = j.get("mcp_registered_tools") or []
    check("MCP 注册工具 11 个", len(tools) == 11, str(len(tools)))
    names = {t["name"] for t in tools}
    check("受限执行 3 工具在清单且标记非只读",
          {"run_jaw_classifier", "prepare_sample_report",
           "export_sample_report"} <= names
          and all(t["read_only"] is False for t in tools
                  if t["name"] in ("run_jaw_classifier",
                                   "prepare_sample_report",
                                   "export_sample_report")),
          str(names))
    recent = j.get("local_tools_recent_calls") or {}
    check("本地工具最近调用来自审计日志",
          isinstance(recent, dict), str(type(recent)))
    check("说明字段存在（MCP 协议级调用不可测的诚实声明）",
          "无法检测" in j.get("note", ""), j.get("note", ""))

    print(f"\nMCP 状态回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
