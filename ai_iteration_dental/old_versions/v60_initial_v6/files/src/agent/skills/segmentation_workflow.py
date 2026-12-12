"""Skill：segmentation-workflow — 分割全流程（判颌 → 分割 → 产物核验）。

SAFE_ACTION 语义：run_segmentation 需要 confirm=True，未确认时返回
needs_confirmation 而不是继续执行。
"""

from __future__ import annotations

from typing import Any

from src.agent.skills.base import (
    Skill, SkillContext, SkillResult, SkillSpec, StepRecord)

_ALLOWED_SUFFIXES = {".obj", ".stl", ".ply"}


class SegmentationWorkflowSkill(Skill):
    spec = SkillSpec(
        name="segmentation-workflow",
        description="输入网格 → （auto 时先判颌）→ run_segmentation → 核验产物",
        tier="P0",
        triggers=["分割", "segment", "切分", "跑一个分割", "牙齿分割"],
        required_inputs=["input_path（.obj/.stl/.ply）",
                         "jaw（auto/upper/lower，默认 auto）"],
        steps=[
            "校验 input_path 存在且后缀合法",
            "jaw=auto 时调用 detect_jaw（失败降级为 auto 并警告）",
            "registry.call('run_segmentation', confirm=ctx.confirm)",
            "从结果或 get_sample_info 核验 teeth/warnings",
        ],
        tool_dependencies=["detect_jaw（READ）", "run_segmentation（SAFE_ACTION，需确认）",
                           "get_sample_info（READ，可选）"],
        outputs=["jaw_used", "teeth", "warnings", "raw"],
        error_handling=[
            "文件不存在/后缀非法 → blocked",
            "confirmation_required → status=needs_confirmation，停止等待用户",
            "工具失败 → failed，透传错误码",
        ],
        acceptance=["未确认时不执行写操作", "产物核验读真实 manifest 而非假设"],
    )

    def run(self, ctx: SkillContext) -> SkillResult:
        steps: list = []
        if ctx.registry is None:
            steps.append(StepRecord("前置检查", False, "无 ToolRegistry"))
            return self._finish(self.spec.name, steps, "blocked")
        raw = ctx.params.get("input_path")
        jaw = str(ctx.params.get("jaw") or "auto").lower()
        if jaw not in ("auto", "upper", "lower"):
            steps.append(StepRecord("校验输入", False, f"非法 jaw={jaw!r}"))
            return self._finish(self.spec.name, steps, "blocked")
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

        warnings: list[str] = []
        jaw_used = jaw
        if jaw == "auto":
            ok, data, err = self._call_tool(
                ctx, "detect_jaw", {"input_path": str(path)})
            if ok and isinstance(data, dict) and data.get("jaw"):
                jaw_used = str(data["jaw"])
                steps.append(StepRecord(
                    "自动判颌", True, f"jaw={jaw_used} raw={data!r}"))
            else:
                warnings.append(
                    f"自动判颌未成功（{err or '返回缺 jaw'}），保留 jaw=auto 交给后端")
                steps.append(StepRecord("自动判颌", False, err or "返回缺 jaw"))
            if jaw_used == "auto":
                warnings.append("未获得明确颌位，将由分割后端自行处理 auto 口径")

        ok, data, err = self._call_tool(ctx, "run_segmentation", {
            "input_path": str(path), "jaw": jaw_used,
            "mode": ctx.params.get("mode", "auto"),
            "overwrite": bool(ctx.params.get("overwrite", False)),
        })
        if not ok:
            code = (data or {}).get("error_code", "?")
            if code == "confirmation_required":
                steps.append(StepRecord(
                    "执行分割", True,
                    "等待用户确认（SAFE_ACTION；confirm=True 后重跑）"))
                return self._finish(self.spec.name, steps,
                                    "needs_confirmation", {"error_code": code})
            steps.append(StepRecord("执行分割", False, err))
            return self._finish(self.spec.name, steps, "failed",
                                {"error_code": code}, warnings)
        steps.append(StepRecord("执行分割", True, f"jaw={jaw_used} raw={data!r}"))

        teeth, sample_warnings = self._verify_outputs(ctx, data, steps)
        warnings.extend(sample_warnings)
        return self._finish(self.spec.name, steps, "completed", {
            "jaw_used": jaw_used, "teeth": teeth,
            "raw": data, "next": ["render_sample", "prepare_report"],
        }, warnings)

    def _verify_outputs(self, ctx: SkillContext, seg_data: Any,
                        steps: list) -> tuple[int | None, list[str]]:
        """优先用分割返回值，其次 get_sample_info 核验真实产物。"""
        warnings: list[str] = []
        if isinstance(seg_data, dict) and seg_data.get("teeth") is not None:
            try:
                teeth = int(seg_data["teeth"])
            except (TypeError, ValueError):
                teeth = None
            if teeth is not None:
                steps.append(StepRecord(
                    "产物核验", True, f"分割返回 teeth={teeth}"))
                if teeth == 0:
                    warnings.append("分割得到 0 颗牙，请检查输入网格与口径")
                return teeth, warnings

        sample_id = None
        if isinstance(seg_data, dict):
            sample_id = seg_data.get("sample_id")
        if not sample_id:
            steps.append(StepRecord(
                "产物核验", True, "返回值无 sample_id，跳过 manifest 复核"))
            return None, warnings

        ok, info, err = self._call_tool(
            ctx, "get_sample_info", {"sample_id": str(sample_id)})
        if not ok:
            warnings.append(f"manifest 复核失败：{err}")
            steps.append(StepRecord("产物核验", False, err))
            return None, warnings
        teeth = info.get("teeth") if isinstance(info, dict) else None
        manifest_warnings = info.get("warnings") if isinstance(info, dict) else None
        if manifest_warnings:
            warnings.extend(str(w) for w in manifest_warnings)
        steps.append(StepRecord(
            "产物核验", True,
            f"manifest teeth={teeth} warnings={len(manifest_warnings or [])}"))
        return teeth if teeth is None else int(teeth), warnings
