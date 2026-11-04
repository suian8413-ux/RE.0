"""Skill：codebase-exploration — 基于阶段二检索层的代码证据问答。

依赖：src.agent.retrieval.search / reader（不依赖 ToolRegistry）。
"""

from __future__ import annotations

import re

from src.agent.retrieval.reader import read_lines
from src.agent.retrieval.search import search_code, search_symbols
from src.agent.skills.base import (
    Skill, SkillContext, SkillResult, SkillSpec, StepRecord)

_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
_KEYWORDS = {
    "the", "and", "for", "def", "class", "return", "import", "self",
    "none", "true", "false", "with", "from", "not", "this", "that",
}


class CodebaseExplorationSkill(Skill):
    spec = SkillSpec(
        name="codebase-exploration",
        description="在真实代码里检索符号与实现，给出 path:line 证据",
        tier="P0",
        triggers=["代码", "在哪", "怎么实现", "如何实现", "实现", "函数",
                  "类", "调用", "code", "where", "how"],
        required_inputs=["query（代码问题）"],
        steps=[
            "从 query 提取候选标识符（snake/camel 词）",
            "search_symbols 查符号定义（类/函数）",
            "search_code 查文本命中（限 5 条）",
            "read_lines 抽取首个定义的源码片段作为证据",
        ],
        tool_dependencies=["src.agent.retrieval（库调用，非 registry 工具）"],
        outputs=["definitions（path:lineno）", "text_hits", "snippet", "evidence"],
        error_handling=[
            "query 为空 → blocked",
            "无候选标识符 → 退化为纯文本检索",
            "检索异常 → failed，附异常信息",
        ],
        acceptance=["definitions 含真实 path 与行号", "snippet 可用 read_lines 复核"],
    )

    def run(self, ctx: SkillContext) -> SkillResult:
        query = str(ctx.params.get("query") or "").strip()
        steps = []
        if not query:
            steps.append(StepRecord("解析输入", False, "query 为空"))
            return self._finish(self.spec.name, steps, "blocked")

        steps.append(StepRecord("解析输入", True, f"query={query!r}"))
        root = str(ctx.root_dir)
        tokens = [t for t in _IDENTIFIER.findall(query) if t.lower() not in _KEYWORDS]
        definitions: list[dict] = []
        if tokens:
            seen = set()
            for token in tokens[:4]:
                for item in search_symbols(token, root=root):
                    key = (item["path"], item["name"], item["line"])
                    if key not in seen:
                        seen.add(key)
                        definitions.append({
                            "symbol": item["name"],
                            "kind": item["symbol_kind"],
                            "path": item["path"], "lineno": item["line"],
                            "end_lineno": item.get("end_line"),
                            "evidence": f"{item['path']}:{item['line']}",
                        })
            steps.append(StepRecord(
                "符号检索", True,
                f"tokens={tokens[:4]}，命中 {len(definitions)} 条",
                evidence=[d["evidence"] for d in definitions[:5]]))
        else:
            steps.append(StepRecord("符号检索", True, "无候选标识符，跳过"))

        code = search_code(query, scope="src", limit=5, root=root)
        text_hits = [
            {"path": h["path"], "line": h["line"],
             "evidence": f"{h['path']}:{h['line']}"}
            for h in code["hits"]]
        steps.append(StepRecord(
            "文本检索", True, f"命中 {len(text_hits)} 条"
            + (f"，跳过 {len(code['skipped'])} 个文件" if code["skipped"] else ""),
            evidence=[h["evidence"] for h in text_hits]))

        snippet = None
        if definitions:
            first = definitions[0]
            end = first.get("end_lineno") or first["lineno"] + 8
            try:
                snippet = read_lines(first["path"], start=first["lineno"],
                                     end=min(end, first["lineno"] + 8),
                                     max_lines=9, root=root)
            except Exception as exc:  # noqa: BLE001
                steps.append(StepRecord("片段抽取", False, str(exc)))
            else:
                steps.append(StepRecord(
                    "片段抽取", True,
                    f"{first['path']}:{first['lineno']}-{snippet['end_line']}"))

        status = "completed" if (definitions or text_hits) else "failed"
        if status == "failed":
            steps.append(StepRecord("汇总", False, "无任何命中"))
        return self._finish(self.spec.name, steps, status, {
            "definitions": definitions, "text_hits": text_hits,
            "snippet": snippet,
            "evidence": [d["evidence"] for d in definitions]
                        + [h["evidence"] for h in text_hits],
        })
