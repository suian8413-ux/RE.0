"""用 ast 提取函数 / 类 / 方法结构（只读、不执行代码）。

输出带 1-based 行号，供证据引用与阶段四 `get_file_outline` 使用。
语法错误或非 UTF-8 文件不抛给调用方，而是在结果里如实记录 `error`。
"""

from __future__ import annotations

import ast
from typing import Any

from . import guard


def _arg_text(args: ast.arguments) -> str:
    """构造可读参数列表，避免依赖 ast.unparse(arguments) 的行为差异。"""
    parts: list[str] = []
    positional = list(getattr(args, "posonlyargs", [])) + list(args.args)
    defaults = list(args.defaults)
    offset = len(positional) - len(defaults)
    for index, arg in enumerate(positional):
        item = arg.arg
        if arg.annotation is not None:
            item += ": " + ast.unparse(arg.annotation)
        if index >= offset:
            item += " = " + ast.unparse(defaults[index - offset])
        parts.append(item)
    if args.vararg is not None:
        parts.append("*" + args.vararg.arg)
    elif args.kwonlyargs:
        parts.append("*")
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        item = arg.arg
        if arg.annotation is not None:
            item += ": " + ast.unparse(arg.annotation)
        if default is not None:
            item += " = " + ast.unparse(default)
        parts.append(item)
    if args.kwarg is not None:
        parts.append("**" + args.kwarg.arg)
    return ", ".join(parts)


def _symbol(node: ast.AST, kind: str, parent: str | None) -> dict[str, Any]:
    signature = getattr(node, "name", "")
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        returns = ""
        if node.returns is not None:
            returns = " -> " + ast.unparse(node.returns)
        signature = f"{node.name}({_arg_text(node.args)}){returns}"
        prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
        signature = f"{prefix} {signature}"
    doc = ast.get_docstring(node) or ""
    return {
        "name": getattr(node, "name", ""),
        "kind": kind,
        "parent": parent,
        "lineno": int(getattr(node, "lineno", 0) or 0),
        "end_lineno": int(getattr(node, "end_lineno", 0) or 0),
        "signature": signature,
        "doc": doc.strip().splitlines()[0] if doc.strip() else "",
    }


def extract_outline(relative: str, *, root: str | None = None) -> dict[str, Any]:
    """返回 {path, module_doc, symbols, error}。路径仍需通过 guard 校验。"""
    relative = guard.normalize_relative(relative)
    result: dict[str, Any] = {
        "path": relative,
        "module_doc": "",
        "symbols": [],
        "error": None,
    }
    if not relative.endswith(".py"):
        result["error"] = "仅支持 .py 文件的结构提取"
        return result
    try:
        source = guard.read_text(relative, root=root)
        tree = ast.parse(source, filename=relative)
    except (guard.RetrievalError, SyntaxError, ValueError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result

    module_doc = ast.get_docstring(tree) or ""
    result["module_doc"] = module_doc.strip().splitlines()[0] if module_doc.strip() else ""

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result["symbols"].append(_symbol(node, "function", None))
        elif isinstance(node, ast.ClassDef):
            result["symbols"].append(_symbol(node, "class", None))
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result["symbols"].append(
                        _symbol(child, "method", node.name))
    return result


def find_symbols(outline: dict[str, Any], name: str,
                 kind: str | None = None) -> list[dict[str, Any]]:
    """在单文件 outline 里按名称（子串、大小写不敏感）与类型过滤。"""
    needle = name.lower()
    return [
        item for item in outline.get("symbols", [])
        if needle in str(item.get("name", "")).lower()
        and (kind is None or item.get("kind") == kind)
    ]
