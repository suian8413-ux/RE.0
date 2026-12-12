"""统一的证据引用格式。

阶段二建立、供阶段三～五复用：任何检索结果都必须能还原成
`相对路径:行号` 并可据此 read_lines 复核，不允许只给摘要不给出处。
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

VALID_KINDS = frozenset({"file", "code", "symbol", "doc", "config"})


@dataclass(frozen=True)
class Evidence:
    path: str                      # 项目相对路径（POSIX）
    line: int | None = None        # 1-based
    end_line: int | None = None
    kind: str = "file"
    snippet: str = ""

    def __post_init__(self) -> None:
        if self.kind not in VALID_KINDS:
            raise ValueError(f"未知证据类型：{self.kind}")
        if self.line is not None and self.line < 1:
            raise ValueError("行号必须 >= 1")

    def cite(self) -> str:
        """人类可读引用，例如 `src/agent/vlm/router.py:40-69`。"""
        if self.line is None:
            return self.path
        if self.end_line and self.end_line != self.line:
            return f"{self.path}:{self.line}-{self.end_line}"
        return f"{self.path}:{self.line}"

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["cite"] = self.cite()
        return data


def from_hit(hit: dict[str, Any], kind: str = "code",
             snippet_key: str = "text") -> Evidence:
    """把 search/read 返回的命中转成证据对象。"""
    return Evidence(
        path=str(hit.get("path", "")),
        line=hit.get("line") or hit.get("lineno"),
        end_line=hit.get("end_line") or hit.get("end_lineno"),
        kind=kind,
        snippet=str(hit.get(snippet_key, ""))[:400],
    )


def format_citations(evidences: list[Evidence], limit: int = 20) -> str:
    """生成可贴进回答的「证据」段落。"""
    lines = [f"- `{e.cite()}`" + (f"  {e.snippet}" if e.snippet else "")
             for e in evidences[:limit]]
    if len(evidences) > limit:
        lines.append(f"- ...另有 {len(evidences) - limit} 条")
    return "\n".join(lines)
