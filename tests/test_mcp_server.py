"""阶段四测试：只读 MCP Server。

分两层：
  1) 工具函数单测（临时项目根）：8 个工具的逻辑、窄白名单与路径安全；
  2) 协议冒烟（子进程 stdio）：真实 JSON-RPC 的 initialize / tools/list /
     tools/call，含越界拒绝。协议层失败会如实报告。

运行：python tests/test_mcp_server.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import anyio  # noqa: E402
import pytest  # noqa: E402

from src.agent.mcp_server.server import (  # noqa: E402
    build_server, get_file_outline, get_git_diff, get_git_status,
    list_model_checkpoints, list_project_files, read_project_file,
    read_training_metrics, search_project_code)
from src.agent.retrieval import guard  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


DEMO_PY = '''"""演示模块。"""


class Widget:
    """组件。"""

    def spin(self, rounds: int) -> str:
        return "spun"


def locate(widget: Widget) -> int:
    return 1
'''

METRICS_JSON = json.dumps({"dice": 0.91, "teeth_detected": 14}, ensure_ascii=False)


def make_project(tmp: Path) -> None:
    (tmp / "src").mkdir(parents=True)
    (tmp / "src" / "demo.py").write_text(DEMO_PY, encoding="utf-8")
    (tmp / "README.md").write_text("# demo\n", encoding="utf-8")
    (tmp / "docs").mkdir()
    (tmp / "docs" / "guide.md").write_text("# 指南\n正文\n", encoding="utf-8")
    (tmp / ".workbuddy").mkdir()
    (tmp / ".workbuddy" / "secret.txt").write_text("x", encoding="utf-8")
    (tmp / "output" / "CASE01" / "agent").mkdir(parents=True)
    (tmp / "output" / "CASE01" / "agent" / "metrics.json").write_text(
        METRICS_JSON, encoding="utf-8")
    (tmp / "models" / "finetuned").mkdir(parents=True)
    (tmp / "models" / "finetuned" / "demo_unet_best.pth").write_bytes(b"\x00" * 64)


def with_temp_root(fn):
    """把 guard.PROJECT_ROOT 指到临时项目，测完恢复。"""
    saved = guard.PROJECT_ROOT
    try:
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            make_project(tmp)
            guard.PROJECT_ROOT = tmp.resolve()
            fn(tmp)
    finally:
        guard.PROJECT_ROOT = saved


@pytest.fixture
def tmp():
    """pytest 入口：本文件遮蔽 conftest 的通用 tmp。

    这些用例断言的是「临时项目里的窄白名单行为」（只认 CASE01、只认
    demo_unet_best.pth、非 git 目录如实报错），因此必须像 main() 那样
    先 make_project() 建好夹具项目，并把 guard.PROJECT_ROOT 指过去；
    用 conftest 的空临时目录会读到真实仓库，断言必然失败。
    """
    saved = guard.PROJECT_ROOT
    with tempfile.TemporaryDirectory(prefix="re0_mcp_") as d:
        base = Path(d)
        make_project(base)
        guard.PROJECT_ROOT = base.resolve()
        try:
            yield base
        finally:
            guard.PROJECT_ROOT = saved


# ---------------------------------------------------------------- 单测


def test_list_and_search(tmp: Path) -> None:
    print("\n[1] list_project_files / search_project_code")
    r = list_project_files("*.py", "src")
    check("src/*.py 命中 demo.py", r["ok"] and
          any(f["path"] == "src/demo.py" for f in r["files"]), str(r)[:120])
    r = list_project_files("*.pth")
    check("权重文件不在授权清单", r["ok"] and r["count"] == 0, str(r)[:120])
    r = search_project_code("def locate")
    check("代码搜索命中并带行号", r["ok"] and any(
        h["path"] == "src/demo.py" and h["line"] == 11
        for h in r.get("hits", [])), str(r)[:200])
    r = search_project_code("   ")
    check("空 query 报错", not r["ok"])


def test_read_and_outline(tmp: Path) -> None:
    print("\n[2] read_project_file / get_file_outline 安全与结构")
    r = read_project_file("src/demo.py", start=10, end=12)
    check("读取 10-12 行", r["ok"] and r["lines"][0]["no"] == 10
          and any("def locate" in ln["text"] for ln in r["lines"]),
          str(r)[:160])
    r = read_project_file("../escape.py")
    check("穿越拒绝 denied=True", r.get("denied") is True, str(r)[:120])
    r = read_project_file(".workbuddy/secret.txt")
    check("敏感目录拒绝", r.get("denied") is True, str(r)[:120])
    r = read_project_file("models/finetuned/demo_unet_best.pth")
    check("二进制后缀拒绝", r.get("denied") is True, str(r)[:120])
    r = get_file_outline("src/demo.py")
    names = {s["name"]: s for s in r["symbols"]}
    check("outline 含 Widget 类与 locate 函数",
          r["ok"] and "Widget" in names and "locate" in names, str(r)[:160])
    check("类带行号范围", names["Widget"]["lineno"] == 4
          and names["Widget"]["end_lineno"] == 8, str(names.get("Widget"))[:120])
    r = get_file_outline("docs/guide.md")
    check("非 py 文件如实报错", not r["ok"], str(r)[:120])


def test_git_tools(tmp: Path) -> None:
    print("\n[3] get_git_status / get_git_diff（非 git 目录如实报错）")
    r = get_git_status()
    check("非 git 目录返回 ok=False", not r["ok"], str(r)[:140])
    r = get_git_diff(stat_only=True)
    check("diff 同样如实报错", not r["ok"], str(r)[:140])


def test_metrics_and_checkpoints(tmp: Path) -> None:
    print("\n[4] read_training_metrics / list_model_checkpoints 窄白名单")
    r = read_training_metrics()
    check("列出全部病例指标", r["ok"] and r["count"] == 1
          and r["results"][0]["sample_id"] == "CASE01", str(r)[:160])
    check("指标内容完整", r["results"][0]["metrics"]["dice"] == 0.91)
    r = read_training_metrics("CASE01")
    check("按病例读取", r["ok"] and r["count"] == 1, str(r)[:140])
    r = read_training_metrics("../etc")
    check("非法 sample_id 拒绝", r.get("denied") is True, str(r)[:120])
    r = read_training_metrics("NOPE")
    check("未知病例如实报错", not r["ok"], str(r)[:120])
    r = list_model_checkpoints()
    items = r["checkpoints"]
    check("只列元数据", r["ok"] and len(items) == 1
          and items[0]["path"] == "models/finetuned/demo_unet_best.pth"
          and items[0]["size_bytes"] == 64, str(r)[:160])
    check("不含权重内容字段", "weights" not in items[0] and "data" not in items[0])


def test_tool_annotations() -> None:
    print("\n[5] 全部工具标注 readOnly")
    server = build_server()
    import anyio

    async def collect():
        return await server.list_tools()

    tools = anyio.run(collect)
    names = {t.name for t in tools}
    check("工具数量为 11", len(tools) == 11, str(names))
    check("工具名与任务书一致（含阶段八受限执行 3 个）", {
        "list_project_files", "search_project_code", "read_project_file",
        "get_file_outline", "get_git_status", "get_git_diff",
        "read_training_metrics", "list_model_checkpoints",
        "run_jaw_classifier", "prepare_sample_report",
        "export_sample_report"} == names)
    check("受限执行工具 readOnlyHint=False", all(
        t.annotations is not None and t.annotations.read_only_hint is False
        for t in tools if t.name in (
            "run_jaw_classifier", "prepare_sample_report",
            "export_sample_report")))
    check("只读 8 工具 readOnlyHint=True", all(
        t.annotations.read_only_hint for t in tools if t.name not in (
            "run_jaw_classifier", "prepare_sample_report",
            "export_sample_report")))


# ---------------------------------------------------------------- 协议冒烟


def test_stdio_protocol() -> None:
    print("\n[6] stdio 协议冒烟（子进程，真实 JSON-RPC）")

    async def scenario() -> dict:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(
            command=sys.executable, args=["-m", "src.agent.mcp_server"],
            cwd=str(ROOT))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                tools = await session.list_tools()
                call1 = await session.call_tool(
                    "list_model_checkpoints", {})
                call2 = await session.call_tool(
                    "read_project_file", {"path": "README.md"})
                call3 = await session.call_tool(
                    "read_project_file", {"path": "../escape.py"})
                return {"init": init, "tools": tools,
                        "checkpoints": call1, "read": call2, "denied": call3}

    result = anyio.run(scenario)
    info = result["init"]
    check("initialize 返回 re0-project", info.server_info.name == "re0-project",
          str(info.server_info))
    tools = result["tools"].tools
    check("tools/list 返回 11 个工具", len(tools) == 11,
          str([t.name for t in tools]))

    def payload(call_result) -> dict:
        for block in call_result.content:
            text = getattr(block, "text", None)
            if text:
                return json.loads(text)
        return {}

    ck = payload(result["checkpoints"])
    check("call_tool 列出真实权重", ck.get("ok") and any(
        "upper_unet_best.pth" in c["path"] for c in ck["checkpoints"]),
        str(ck)[:160])
    rd = payload(result["read"])
    check("call_tool 读取 README", rd.get("ok") and rd["total_lines"] >= 1,
          str(rd)[:140])
    dn = payload(result["denied"])
    check("call_tool 越界返回 denied", dn.get("denied") is True, str(dn)[:140])


def main() -> int:
    tests = [
        test_list_and_search,
        test_read_and_outline,
        test_git_tools,
        test_metrics_and_checkpoints,
        test_tool_annotations,
        test_stdio_protocol,
    ]
    for fn in tests:
        if fn.__code__.co_argcount:  # 需要 tmp 的单测
            with_temp_root(fn)
        else:
            fn()
    print(f"\n阶段四测试全部通过：{len(_PASSED)} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
