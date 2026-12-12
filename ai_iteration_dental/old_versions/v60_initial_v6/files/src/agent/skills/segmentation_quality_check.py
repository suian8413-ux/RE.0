"""Skill：segmentation-quality-check — 分割结果 QC（指标 + 可选 VLM 评估）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.skills.base import (
    Skill, SkillContext, SkillResult, SkillSpec, StepRecord)


class SegmentationQualityCheckSkill(Skill):
    spec = SkillSpec(
        name="segmentation-quality-check",
        description="读取 metrics/render_summary 做确定性 QC；提供 VLM evaluator 时附加评估",
        tier="P0",
        triggers=["qc", "质量", "质检", "检查结果", "评估结果", "指标", "问题牙"],
        required_inputs=["sample_id"],
        steps=[
            "registry.call('get_metrics', {sample_id})",
            "registry.call('get_render_summary', {sample_id})",
            "提供 evaluator（QCEvaluator）且样本目录存在时执行 analyze_sample",
            "汇总确定性标志、问题牙与（可选）VLM 结论",
        ],
        tool_dependencies=["get_metrics（READ）", "get_render_summary（READ）",
                           "QCEvaluator.analyze_sample（可选，注入）"],
        outputs=["metrics", "render_summary", "vlm_analysis（可选）", "conclusion"],
        error_handling=[
            "缺少 sample_id → blocked",
            "无 ToolRegistry → blocked",
            "指标文件缺失 → failed（如实报告，不编造）",
            "evaluator 异常 → 降级为仅确定性 QC 并警告",
        ],
        acceptance=["VLM 未运行时明确标注，不把确定性结果说成模型结论"],
    )

    def run(self, ctx: SkillContext) -> SkillResult:
        steps: list = []
        if ctx.registry is None:
            steps.append(StepRecord("前置检查", False, "无 ToolRegistry"))
            return self._finish(self.spec.name, steps, "blocked")
        sample_id = str(ctx.params.get("sample_id") or "").strip()
        if not sample_id:
            steps.append(StepRecord("校验输入", False, "缺少 sample_id"))
            return self._finish(self.spec.name, steps, "blocked")
        steps.append(StepRecord("校验输入", True, f"sample_id={sample_id}"))

        warnings: list[str] = []

        ok, metrics, err = self._call_tool(
            ctx, "get_metrics", {"sample_id": sample_id})
        if not ok:
            steps.append(StepRecord("读取指标", False, err))
            return self._finish(self.spec.name, steps, "failed",
                                {"error_code": (metrics or {}).get("error_code")},
                                [err])
        steps.append(StepRecord("读取指标", True,
                                f"keys={sorted(metrics)[:8] if isinstance(metrics, dict) else type(metrics).__name__}"))

        ok, render, err = self._call_tool(
            ctx, "get_render_summary", {"sample_id": sample_id})
        if not ok:
            warnings.append(f"render_summary 不可用：{err}")
            render = None
            steps.append(StepRecord("读取渲染摘要", False, err))
        else:
            steps.append(StepRecord("读取渲染摘要", True, "ok"))

        problem_teeth = self._extract_problem_teeth(render)
        conclusion = {
            "metrics_available": True,
            "render_summary_available": render is not None,
            "problem_teeth": problem_teeth,
        }
        if problem_teeth:
            warnings.append(f"渲染摘要标记问题牙：{problem_teeth}")

        vlm_analysis = self._run_vlm_qc(ctx, sample_id, steps, warnings)
        conclusion["vlm_qc_ran"] = vlm_analysis is not None
        if vlm_analysis is None:
            warnings.append("本次仅做确定性 QC，未运行 VLM 评估")

        return self._finish(self.spec.name, steps, "completed", {
            "metrics": metrics, "render_summary": render,
            "vlm_analysis": vlm_analysis, "conclusion": conclusion,
        }, warnings)

    @staticmethod
    def _extract_problem_teeth(render: Any) -> list[str]:
        """从 render_summary 里提取问题牙（键名做防御式兼容）。"""
        if not isinstance(render, dict):
            return []
        for key in ("problem_teeth", "problematic", "issues"):
            value = render.get(key)
            if isinstance(value, list):
                return [str(v) for v in value[:20]]
        return []

    def _run_vlm_qc(self, ctx: SkillContext, sample_id: str,
                    steps: list, warnings: list[str]) -> dict | None:
        evaluator = ctx.params.get("evaluator")
        if evaluator is None:
            return None
        sample_dir = Path(str(ctx.params.get("sample_dir")
                              or (ctx.root_dir / "output" / sample_id / "agent")))
        if not sample_dir.is_dir():
            warnings.append(f"样本目录不存在，跳过 VLM QC：{sample_dir}")
            steps.append(StepRecord("VLM QC", False, f"目录不存在：{sample_dir}"))
            return None
        try:
            analysis = evaluator.analyze_sample(sample_dir)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"VLM QC 执行失败：{type(exc).__name__}: {exc}")
            steps.append(StepRecord("VLM QC", False, str(exc)))
            return None
        steps.append(StepRecord("VLM QC", True,
                                f"analyze_sample({sample_dir}) 完成"))
        return analysis if isinstance(analysis, dict) else {"raw": analysis}
