"""Skill：dental-domain — FDI 牙位与牙科知识（工具 + 知识文档双证据）。"""

from __future__ import annotations

import re

from src.agent.retrieval.reader import read_lines
from src.agent.skills.base import (
    Skill, SkillContext, SkillResult, SkillSpec, StepRecord)

_FDI_DOC = "docs/project_kb/04_fdi.md"


class DentalDomainSkill(Skill):
    spec = SkillSpec(
        name="dental-domain",
        description="解释 FDI 牙位（象限/牙名/是否在模型 15 类内），引用知识文档",
        tier="P1",
        triggers=["fdi", "牙位", "磨牙", "切牙", "尖牙", "前磨牙", "智齿",
                  "象限", "牙齿知识"],
        required_inputs=["tooth_id（11-48 的 FDI 编号）"],
        steps=[
            "解析 tooth_id（缺省时从 query 提取 11-48 的两位数）",
            "registry.call('explain_fdi', {tooth_id})（可选）",
            "read_lines 读取 docs/project_kb/04_fdi.md 作为文档证据",
        ],
        tool_dependencies=["explain_fdi（READ，可选）"],
        outputs=["tooth_id", "explain（工具结果）", "doc_headings", "evidence"],
        error_handling=[
            "无 tooth_id 且 query 中无可识别编号 → blocked",
            "explain_fdi 失败 → 降级为纯文档证据并警告",
            "文档缺失 → 警告并继续",
        ],
        acceptance=["FDI 编号越界（如 99）被拒绝或如实报告"],
    )

    def run(self, ctx: SkillContext) -> SkillResult:
        steps: list = []
        tooth_id = ctx.params.get("tooth_id")
        if tooth_id is None:
            query = str(ctx.params.get("query") or "")
            for token in re.findall(r"\b(\d{2})\b", query):
                n = int(token)
                if 11 <= n <= 48 and n % 10 != 0:
                    tooth_id = n
                    break
        if tooth_id is None:
            steps.append(StepRecord("解析输入", False, "无法确定 tooth_id"))
            return self._finish(self.spec.name, steps, "blocked")
        tooth_id = int(tooth_id)
        if not (11 <= tooth_id <= 48):
            steps.append(StepRecord("解析输入", False,
                                    f"FDI 编号越界：{tooth_id}（合法 11-48）"))
            return self._finish(self.spec.name, steps, "blocked")
        steps.append(StepRecord("解析输入", True, f"tooth_id={tooth_id}"))

        warnings: list[str] = []
        evidence: list[str] = []
        explain = None
        if ctx.registry is not None:
            ok, data, err = self._call_tool(
                ctx, "explain_fdi", {"tooth_id": tooth_id})
            if ok:
                explain = data
                evidence.append("src/agent/tools/project_tools.py")
                steps.append(StepRecord("explain_fdi", True, f"raw={data!r}"))
            else:
                warnings.append(f"explain_fdi 失败：{err}")
                steps.append(StepRecord("explain_fdi", False, err))
        else:
            warnings.append("无 ToolRegistry，跳过 explain_fdi，仅用文档证据")
            steps.append(StepRecord("explain_fdi", True, "跳过（无 registry）"))

        doc_headings: list[str] = []
        try:
            doc = read_lines(_FDI_DOC, start=1, max_lines=60,
                             root=str(ctx.root_dir))
            doc_headings = [ln["text"] for ln in doc["lines"]
                            if ln["text"].startswith("#")]
            evidence.append(f"{_FDI_DOC}:1")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"知识文档读取失败：{exc}")
        steps.append(StepRecord(
            "知识文档", True, f"标题 {len(doc_headings)} 条",
            evidence=[f"{_FDI_DOC}:1"]))

        return self._finish(self.spec.name, steps, "completed", {
            "tooth_id": tooth_id, "explain": explain,
            "doc_headings": doc_headings, "evidence": evidence,
        }, warnings)
