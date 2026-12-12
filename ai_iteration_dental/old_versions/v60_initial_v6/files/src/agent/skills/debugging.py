"""Skill：debugging — 错误/失败排查（代码检索 + 已知问题 + 病例警告）。"""

from __future__ import annotations

import re
from pathlib import Path

from src.agent.retrieval.reader import read_lines
from src.agent.retrieval.search import search_code
from src.agent.skills.base import (
    Skill, SkillContext, SkillResult, SkillSpec, StepRecord)

_ERROR_TOKEN = re.compile(r"[A-Z][A-Za-z]+(?:Error|Exception|NotFound|Denied)\b")
_KNOWN_ISSUES_DOC = "docs/project_kb/05_limitations.md"

# 常见异常类型 → 建议检查项（来自阶段一审计的真实代码事实，非猜测）。
_HINTS: dict[str, list[str]] = {
    "FileNotFoundError": [
        "检查输入文件路径与后缀（.obj/.stl/.ply）",
        "检查权重文件是否存在（src/agent/tools/jaw_classifier.py 的 DEFAULT_MODEL_PATH）",
    ],
    "KeyError": ["检查 manifest/metrics 的键名与工具返回结构是否一致"],
    "RuntimeError": ["检查数据集是否为空（src/train/trainer.py 入口有明确诊断）"],
}


class DebuggingSkill(Skill):
    spec = SkillSpec(
        name="debugging",
        description="对报错/异常做代码级排查：定位抛出点、对照已知问题、给出检查清单",
        tier="P0",
        triggers=["报错", "错误", "失败", "异常", "排查", "debug", "error",
                  "exception", "为什么"],
        required_inputs=["symptom（报错文本/现象描述）"],
        steps=[
            "提取异常类型与关键词",
            "search_code 在 src 内定位异常文本/抛出点",
            "read_lines 读取已知问题文档",
            "提供 sample_id 时读取 manifest 警告",
            "输出候选原因（仅引用检索证据，不猜测）",
        ],
        tool_dependencies=["get_sample_info（READ，可选）",
                           "src.agent.retrieval（库调用）"],
        outputs=["error_types", "code_hits", "known_issues", "hints", "evidence"],
        error_handling=[
            "symptom 为空 → blocked",
            "检索/读文档异常 → 记录后继续其余步骤",
            "无命中 → failed（如实报告，不编造原因）",
        ],
        acceptance=["所有候选原因都有 path:line 证据支撑"],
    )

    def run(self, ctx: SkillContext) -> SkillResult:
        symptom = str(ctx.params.get("symptom") or ctx.params.get("query") or "").strip()
        steps: list = []
        if not symptom:
            steps.append(StepRecord("解析输入", False, "缺少 symptom"))
            return self._finish(self.spec.name, steps, "blocked")
        steps.append(StepRecord("解析输入", True, f"symptom={symptom[:80]!r}"))

        root = str(ctx.root_dir)
        warnings: list[str] = []
        evidence: list[str] = []

        error_types = sorted(set(_ERROR_TOKEN.findall(symptom)))
        keywords = [w for w in re.findall(r"[\w.]{4,}", symptom)][:6]
        steps.append(StepRecord(
            "提取特征", True,
            f"error_types={error_types} keywords={keywords}"))

        code_hits: list[dict] = []
        for term in [symptom] + error_types:
            if not term:
                continue
            try:
                code = search_code(term, scope="src", limit=6, root=root)
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"代码检索失败（{term!r}）：{exc}")
                continue
            for h in code["hits"]:
                entry = {"path": h["path"], "line": h["line"],
                         "evidence": f"{h['path']}:{h['line']}"}
                if entry not in code_hits:
                    code_hits.append(entry)
            if code_hits:
                break
        evidence.extend(h["evidence"] for h in code_hits[:6])
        steps.append(StepRecord(
            "代码定位", True, f"命中 {len(code_hits)} 处",
            evidence=[h["evidence"] for h in code_hits[:5]]))

        known_issues: list[str] = []
        try:
            doc = read_lines(_KNOWN_ISSUES_DOC, start=1, max_lines=80, root=root)
            known_issues = [ln["text"] for ln in doc["lines"]
                            if ln["text"].startswith("#")]
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"已知问题文档读取失败：{exc}")
        if _KNOWN_ISSUES_DOC not in evidence:
            evidence.append(f"{_KNOWN_ISSUES_DOC}:1")
        steps.append(StepRecord(
            "已知问题", True, f"标题 {len(known_issues)} 条",
            evidence=[f"{_KNOWN_ISSUES_DOC}:1"]))

        sample_warnings: list[str] = []
        sample_id = str(ctx.params.get("sample_id") or "").strip()
        if sample_id and ctx.registry is not None:
            ok, info, err = self._call_tool(
                ctx, "get_sample_info", {"sample_id": sample_id})
            if ok and isinstance(info, dict):
                sample_warnings = [str(w) for w in (info.get("warnings") or [])]
                steps.append(StepRecord(
                    "病例警告", True, f"{len(sample_warnings)} 条"))
            else:
                steps.append(StepRecord("病例警告", False, err))
        elif sample_id:
            warnings.append("提供 sample_id 但无 ToolRegistry，跳过 manifest 检查")

        hints: list[str] = []
        for etype in error_types:
            hints.extend(_HINTS.get(etype, []))
        if not hints and not code_hits:
            hints.append("未能在代码中定位该现象，请补充完整堆栈或 sample_id")

        status = "completed" if (code_hits or known_issues or hints) else "failed"
        return self._finish(self.spec.name, steps, status, {
            "error_types": error_types, "keywords": keywords,
            "code_hits": code_hits, "known_issues": known_issues,
            "sample_warnings": sample_warnings, "hints": hints,
            "evidence": evidence,
        }, warnings)
