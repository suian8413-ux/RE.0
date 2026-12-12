"""RE.0 只读 MCP Server（阶段四）。

八个只读工具（任务书第四节第一阶段清单），底层复用阶段二检索层：
  list_project_files / search_project_code / read_project_file / get_file_outline
    —— 直接走 src.agent.retrieval（guard 路径安全生效）。
  get_git_status / get_git_diff
    —— subprocess 只读 git 命令，固定 cwd、禁 shell、超时保护。
  read_training_metrics / list_model_checkpoints
    —— guard 默认拒绝 output/ 与 models/，这两个工具用各自的窄白名单：
    只允许 output/<case>/agent/metrics.json（UTF-8 JSON）与 models/ 下 .pth
    的元数据（名称/大小/mtime），绝不读取权重内容。

安全原则（任务书第十一节）：
  - 全部工具标注 readOnlyHint=True；
  - 不执行任意 Shell；git 只允许两条固定命令与固定参数；
  - 路径越界/敏感目录一律如实返回 denied，不静默降级。
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from src.agent.retrieval import guard
from src.agent.retrieval.outline import extract_outline
from src.agent.retrieval.reader import read_lines
from src.agent.retrieval.search import list_files, search_code, search_symbols

GIT_TIMEOUT_S = 20
MAX_METRICS_BYTES = 256 * 1024
MAX_DIFF_CHARS = 20_000

_GIT_STATUS_ARGS = ("status", "--porcelain=v1")
_GIT_DIFF_ARGS = ("diff", "--stat")  # patch 由工具按需追加 --unified


class McpToolError(Exception):
    """工具层错误，消息会如实返回给客户端。"""


def _tool_error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, guard.PathDenied):
        return {"ok": False, "denied": True, "error": str(exc)}
    if isinstance(exc, guard.FileTooLarge):
        return {"ok": False, "error": str(exc)}
    return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


# ---------------------------------------------------------------- 工具实现


def list_project_files(pattern: str = "*", scope: str = "",
                        limit: int = 200) -> dict[str, Any]:
    """按文件名或相对路径 glob 列出授权目录内的文本文件。"""
    try:
        items = list_files(
            pattern or "*", scope or None, max(1, min(int(limit), 1000)),
            root=None)
        return {"ok": True, "count": len(items), "files": items}
    except Exception as exc:  # noqa: BLE001
        return _tool_error(exc)


def search_project_code(query: str, scope: str = "", regex: bool = False,
                        context: int = 2, limit: int = 50,
                        case_sensitive: bool = False) -> dict[str, Any]:
    """在授权源码/文档中做文本或正则搜索，命中带 path:line 证据。"""
    try:
        if not str(query).strip():
            return {"ok": False, "error": "query 不能为空"}
        result = search_code(
            str(query), scope or None, regex=bool(regex),
            context=max(0, min(int(context), 8)),
            limit=max(1, min(int(limit), 200)),
            case_sensitive=bool(case_sensitive))
        return {"ok": True, **result}
    except Exception as exc:  # noqa: BLE001
        return _tool_error(exc)


def read_project_file(path: str, start: int = 1, end: int = 0,
                      max_lines: int = 200) -> dict[str, Any]:
    """按行读取授权文本文件，返回带 1-based 行号的内容与总行数。"""
    try:
        kwargs: dict[str, Any] = {
            "max_lines": max(1, min(int(max_lines), 500)),
        }
        if int(end) > 0:
            kwargs["end"] = int(end)
        result = read_lines(str(path), start=max(1, int(start)), **kwargs)
        return {"ok": True, **result}
    except Exception as exc:  # noqa: BLE001
        return _tool_error(exc)


def get_file_outline(path: str) -> dict[str, Any]:
    """提取 Python 文件的类/函数/方法结构与行号（模块 docstring 一并返回）。"""
    try:
        result = extract_outline(str(path))
        if result.get("error"):
            return {"ok": False, "error": result["error"]}
        return {"ok": True, **result}
    except Exception as exc:  # noqa: BLE001
        return _tool_error(exc)


def _run_git(args: tuple[str, ...]) -> str:
    try:
        proc = subprocess.run(
            ("git",) + args, cwd=guard.PROJECT_ROOT, shell=False,
            capture_output=True, timeout=GIT_TIMEOUT_S,
            encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as exc:
        raise McpToolError(f"git 命令超时（>{GIT_TIMEOUT_S}s）：{' '.join(args)}") from exc
    if proc.returncode != 0:
        raise McpToolError(
            f"git 失败（exit={proc.returncode}）：{proc.stderr.strip()[:300]}")
    return proc.stdout


def get_git_status() -> dict[str, Any]:
    """返回 `git status --porcelain` 输出（只读）。"""
    try:
        out = _run_git(_GIT_STATUS_ARGS)
        entries = [line for line in out.splitlines() if line.strip()]
        return {"ok": True, "count": len(entries), "entries": entries}
    except Exception as exc:  # noqa: BLE001
        return _tool_error(exc)


def get_git_diff(stat_only: bool = True, unified: int = 3) -> dict[str, Any]:
    """返回未提交改动。stat_only=True 只给 --stat；否则附 patch（截断保护）。"""
    try:
        stat = _run_git(_GIT_DIFF_ARGS)
        result: dict[str, Any] = {"ok": True, "stat": stat.strip()}
        if not stat_only:
            patch = _run_git(("diff", f"--unified={max(0, min(int(unified), 8))}"))
            truncated = len(patch) > MAX_DIFF_CHARS
            result["patch"] = patch[:MAX_DIFF_CHARS]
            result["patch_truncated"] = truncated
        return result
    except Exception as exc:  # noqa: BLE001
        return _tool_error(exc)


def _metrics_candidates() -> list[Path]:
    """output/<case>/agent/metrics.json 的窄白名单枚举（只匹配固定文件名）。"""
    root = guard.PROJECT_ROOT
    out_dir = root / "output"
    found: list[Path] = []
    if out_dir.is_dir():
        for case in sorted(out_dir.iterdir()):
            candidate = case / "agent" / "metrics.json"
            if candidate.is_file():
                found.append(candidate)
    return found


def read_training_metrics(sample_id: str = "") -> dict[str, Any]:
    """读取 output/<case>/agent/metrics.json（确定性 QC 指标，事实来源）。

    sample_id 为空时列出全部病例；给定时精确匹配病例目录名。
    """
    try:
        matches = _metrics_candidates()
        if str(sample_id).strip():
            wanted = guard.normalize_relative(sample_id).strip("/")
            if "/" in wanted or wanted.startswith("."):
                return {"ok": False, "denied": True,
                        "error": f"非法 sample_id：{sample_id}"}
            matches = [p for p in matches if p.parent.parent.name == wanted]
            if not matches:
                return {"ok": False, "error": f"未找到病例 {sample_id} 的 metrics.json"}
        results = []
        for path in matches:
            size = path.stat().st_size
            if size > MAX_METRICS_BYTES:
                results.append({"sample_id": path.parent.parent.name,
                                "ok": False,
                                "error": f"metrics 过大（{size} 字节）"})
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                results.append({"sample_id": path.parent.parent.name,
                                "ok": False,
                                "error": f"{type(exc).__name__}"})
                continue
            results.append({"sample_id": path.parent.parent.name,
                            "ok": True, "metrics": data})
        return {"ok": True, "count": len(results), "results": results}
    except Exception as exc:  # noqa: BLE001
        return _tool_error(exc)


def list_model_checkpoints() -> dict[str, Any]:
    """列出 models/ 下 .pth 权重的元数据（名称/大小/mtime），不读取内容。"""
    try:
        root = guard.PROJECT_ROOT
        items: list[dict[str, Any]] = []
        for sub in ("models/finetuned", "models/agent"):
            base = root / sub
            if not base.is_dir():
                continue
            for path in sorted(base.glob("*.pth")):
                stat = path.stat()
                items.append({
                    "path": f"{sub}/{path.name}",
                    "size_bytes": stat.st_size,
                    "mtime": time.strftime(
                        "%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
                })
        return {"ok": True, "count": len(items), "checkpoints": items}
    except Exception as exc:  # noqa: BLE001
        return _tool_error(exc)


# ---------------------------------------------------------------- Server 装配

_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
_EXEC = ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                        openWorldHint=False)

# 阶段八增强：受限执行工具（谨慎档，经 ProjectToolbox 的
# ToolRegistry 调用——权限校验、审计落盘与本地管道同源）。
_TOOLBOX: dict[str, Any] = {}


def _toolbox_for(root: Path) -> Any:
    key = str(root)
    if key not in _TOOLBOX:
        from src.agent.tools.project_tools import ProjectToolbox
        _TOOLBOX[key] = ProjectToolbox(root_dir=root)
    return _TOOLBOX[key]


def _call_tool(root: Path, name: str, arguments: dict[str, Any]):
    tb = _toolbox_for(root)
    result = tb.registry.call(name, arguments)
    if not result.ok:
        err = result.error
        raise RuntimeError(
            f"{err.code if err else 'tool_error'}: "
            f"{err.message if err else 'unknown'}")
    return result.data


def run_jaw_classifier(input_path: str) -> dict[str, Any]:
    """受限执行：对指定网格运行上下颌分类器（不写文件）。

    input_path 必须位于项目根目录内，支持 .obj/.stl/.ply。
    """
    return _call_tool(guard.PROJECT_ROOT, "detect_jaw",
                      {"input_path": input_path})


def prepare_sample_report(sample_id: str) -> dict[str, Any]:
    """受限执行：生成病例三视图总览与指标报告（写 output/<id>/agent/）。

    不渲单牙多视图；耗时可达数分钟。
    """
    return _call_tool(guard.PROJECT_ROOT, "prepare_report",
                      {"sample_id": sample_id})


def export_sample_report(sample_id: str,
                         include_renders: bool = True) -> dict[str, Any]:
    """受限执行：把病例 manifest/metrics/renders 打包为 zip（写 output/）。

    include_renders=False 时不含渲染图，包体更小。
    """
    return _call_tool(guard.PROJECT_ROOT, "export_report",
                      {"sample_id": sample_id,
                       "include_renders": include_renders})


def build_server(root: str | Path | None = None) -> MCPServer:
    """装配只读 MCP Server；root 仅用于测试注入临时项目根。"""
    if root is not None:
        # 测试场景：把 guard 的项目根指到临时目录。
        guard.PROJECT_ROOT = Path(root).resolve()
    server = MCPServer(
        name="re0-project",
        title="RE.0 项目只读工具",
        description=(
            "RE.0 3D 牙齿分割项目的只读 MCP 工具：文件/代码检索、"
            "结构提取、git 状态、训练指标与模型清单。全部工具只读。"),
        version="0.1.0",
    )
    tools = (
        ("list_project_files", list_project_files),
        ("search_project_code", search_project_code),
        ("read_project_file", read_project_file),
        ("get_file_outline", get_file_outline),
        ("get_git_status", get_git_status),
        ("get_git_diff", get_git_diff),
        ("read_training_metrics", read_training_metrics),
        ("list_model_checkpoints", list_model_checkpoints),
    )
    for name, fn in tools:
        server.add_tool(fn, name=name, description=fn.__doc__.strip(),
                        annotations=_READ_ONLY)
    exec_tools = (
        ("run_jaw_classifier", run_jaw_classifier),
        ("prepare_sample_report", prepare_sample_report),
        ("export_sample_report", export_sample_report),
    )
    for name, fn in exec_tools:
        server.add_tool(fn, name=name, description=fn.__doc__.strip(),
                        annotations=_EXEC)
    return server


def main() -> None:
    """stdio 入口：`python -m src.agent.mcp_server`。"""
    build_server().run()  # 默认 stdio 传输


if __name__ == "__main__":
    main()
