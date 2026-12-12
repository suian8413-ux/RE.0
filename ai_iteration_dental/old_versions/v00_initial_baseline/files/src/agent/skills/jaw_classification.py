"""Skill：jaw-classification — 上下颌判别工作流（经 ToolRegistry）。"""

from __future__ import annotations

from src.agent.skills.base import (
    Skill, SkillContext, SkillResult, SkillSpec, StepRecord)

_ALLOWED_SUFFIXES = {".obj", ".stl", ".ply"}
_LOW_CONFIDENCE = 0.70


class JawClassificationSkill(Skill):
    spec = SkillSpec(
        name="jaw-classification",
        description="调用 detect_jaw 判断输入网格是上颌还是下颌，并解读置信度",
        tier="P0",
        triggers=["上颌", "下颌", "判颌", "颌位", "jaw", "upper", "lower"],
        required_inputs=["input_path（.obj/.stl/.ply 网格）"],
        steps=[
            "校验 input_path 存在且后缀合法",
            "registry.call('detect_jaw', {input_path})",
            "解读 jaw 与 confidence；低于 0.70 标记需人工复核",
        ],
        tool_dependencies=["detect_jaw（READ）"],
        outputs=["jaw", "confidence", "raw", "warnings"],
        error_handling=[
            "文件不存在/后缀非法 → blocked",
            "无 ToolRegistry → blocked",
            "工具缺失或失败 → failed，透传错误码",
        ],
        acceptance=["低置信度产生 warning", "不绕过 registry 权限与审计"],
    )

    def run(self, ctx: SkillContext) -> SkillResult:
        steps: list = []
        if ctx.registry is None:
            steps.append(StepRecord("前置检查", False, "无 ToolRegistry"))
            return self._finish(self.spec.name, steps, "blocked")
        raw = ctx.params.get("input_path")
        if not raw:
            steps.append(StepRecord("校验输入", False, "缺少 input_path"))
            return self._finish(self.spec.name, steps, "blocked")

        path = self._resolve_input(ctx, raw)
        if not path.is_file():
            steps.append(StepRecord("校验输入", False, f"文件不存在：{path}"))
            return self._finish(self.spec.name, steps, "blocked")
        if path.suffix.lower() not in _ALLOWED_SUFFIXES:
            steps.append(StepRecord(
                "校验输入", False,
                f"后缀 {path.suffix} 不受支持（{sorted(_ALLOWED_SUFFIXES)}）"))
            return self._finish(self.spec.name, steps, "blocked")
        steps.append(StepRecord("校验输入", True, str(path)))

        ok, data, err = self._call_tool(
            ctx, "detect_jaw", {"input_path": str(path)})
        if not ok:
            code = (data or {}).get("error_code", "?")
            steps.append(StepRecord("判颌", False, err))
            return self._finish(self.spec.name, steps, "failed",
                                {"error_code": code}, [err])
        steps.append(StepRecord("判颌", True, f"raw={data!r}"))

        jaw = data.get("jaw") or data.get("label") if isinstance(data, dict) else None
        confidence = None
        if isinstance(data, dict):
            for key in ("confidence", "probability", "score"):
                if key in data:
                    confidence = data[key]
                    break
        warnings: list[str] = []
        if jaw is None:
            warnings.append("detect_jaw 返回缺少 jaw 字段，需人工确认")
        elif confidence is not None and float(confidence) < _LOW_CONFIDENCE:
            warnings.append(
                f"置信度 {confidence} 低于 {_LOW_CONFIDENCE}，建议人工复核")
        steps.append(StepRecord(
            "解读结果", True,
            f"jaw={jaw} confidence={confidence}，warnings={len(warnings)}"))

        return self._finish(self.spec.name, steps, "completed", {
            "jaw": jaw, "confidence": confidence, "raw": data,
            "evidence": ["src/agent/tools/jaw_classifier.py"],
        }, warnings)
