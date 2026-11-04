"""Skill：model-training — 训练前只读预检（不启动训练）。

边界：本 Skill 只做数据完整性与入口核验（READ 级），绝不启动训练进程；
实际训练需人工在训练环境执行 src/train/trainer.py。
"""

from __future__ import annotations

from pathlib import Path

from src.agent.retrieval.search import search_symbols
from src.agent.skills.base import (
    Skill, SkillContext, SkillResult, SkillSpec, StepRecord)


class ModelTrainingSkill(Skill):
    spec = SkillSpec(
        name="model-training",
        description="训练前预检：数据配对完整性、类别数一致性、训练入口定位（只读）",
        tier="P1",
        triggers=["训练", "train", "微调", "lora", "数据集", "预检"],
        required_inputs=["data_dir（默认 data/processed/train）"],
        steps=[
            "扫描 data_dir 下 *_voxel.npy / *_label.npy / *_curv.npy 并检查配对",
            "search_symbols 定位 batch_preprocess 与 trainer.train 入口",
            "输出预检结论与下一步清单（不启动训练）",
        ],
        tool_dependencies=["src.agent.retrieval（库调用）"],
        outputs=["counts", "pairing_issues", "entrypoints", "preflight_ok"],
        error_handling=[
            "data_dir 不存在 → blocked 并指向 batch_preprocess",
            "配对不齐（如缺 _curv）→ 预检失败，如实列出缺口",
            "数据集为空 → 提示先跑 batch_preprocess",
        ],
        acceptance=["只读；不创建/修改/删除任何数据文件"],
    )

    def run(self, ctx: SkillContext) -> SkillResult:
        steps: list = []
        data_dir = Path(str(ctx.params.get("data_dir")
                            or (ctx.root_dir / "data" / "processed" / "train")))
        data_dir = data_dir if data_dir.is_absolute() else self._resolve_input(
            ctx, data_dir)

        if not data_dir.is_dir():
            steps.append(StepRecord(
                "数据目录", False,
                f"不存在：{data_dir}（先跑 batch_preprocess 生成）"))
            return self._finish(self.spec.name, steps, "blocked",
                                {"data_dir": str(data_dir)},
                                ["训练数据目录不存在"])

        voxels = sorted(data_dir.glob("*_voxel.npy"))
        labels = sorted(data_dir.glob("*_label.npy"))
        curvs = sorted(data_dir.glob("*_curv.npy"))
        subdirs = sorted(p.name for p in data_dir.iterdir() if p.is_dir())
        stems_v = {p.name[: -len("_voxel.npy")] for p in voxels}
        stems_l = {p.name[: -len("_label.npy")] for p in labels}
        stems_c = {p.name[: -len("_curv.npy")] for p in curvs}

        issues: list[str] = []
        for stem in sorted(stems_v - stems_l):
            issues.append(f"{stem}: 有 _voxel 缺 _label")
        if stems_v and stems_l and stems_v != stems_l:
            only_v = sorted(stems_v - stems_l)[:3]
            only_l = sorted(stems_l - stems_v)[:3]
            if only_v:
                issues.append(f"仅 voxel 无 label（前 3）：{only_v}")
            if only_l:
                issues.append(f"仅 label 无 voxel（前 3）：{only_l}")
        if curvs is not None and stems_v and not stems_c:
            issues.append(
                f"{len(stems_v)} 个样本全部缺 _curv.npy"
                "（凹度通道；ToothDataset use_curv=True 时训练集将为空）")
        steps.append(StepRecord(
            "数据配对", True,
            f"voxel={len(stems_v)} label={len(stems_l)} curv={len(stems_c)}，"
            f"问题 {len(issues)} 条"))
        if issues:
            steps[-1].evidence = ["src/train/dataset.py"]
        if subdirs:
            issues.append(
                f"存在子目录（预检不递归，与 ToothDataset 语义一致）：{subdirs[:5]}")

        root = str(ctx.root_dir)
        entrypoints: list[dict] = []
        for name, kind, scope in (("batch_preprocess", None, "src"),
                                  ("train", "function", "src/train")):
            try:
                for item in search_symbols(name, kind=kind, scope=scope,
                                           limit=3, root=root):
                    entrypoints.append({
                        "symbol": item["name"], "kind": item["symbol_kind"],
                        "path": item["path"], "lineno": item["line"],
                        "evidence": f"{item['path']}:{item['line']}"})
            except Exception as exc:  # noqa: BLE001
                steps.append(StepRecord("入口定位", False, str(exc)))
        steps.append(StepRecord(
            "入口定位", True, f"{len(entrypoints)} 个",
            evidence=[e["evidence"] for e in entrypoints[:3]]))

        preflight_ok = bool(stems_v) and not issues
        warnings: list[str] = []
        if not preflight_ok:
            warnings.append("预检未通过：请先解决配对问题再训练")
        warnings.append("本 Skill 为只读预检，训练需人工在训练环境执行")
        status = "completed"
        return self._finish(self.spec.name, steps, status, {
            "data_dir": str(data_dir),
            "counts": {"voxel": len(stems_v), "label": len(stems_l),
                       "curv": len(stems_c)},
            "subdirs": subdirs,
            "pairing_issues": issues,
            "entrypoints": entrypoints,
            "preflight_ok": preflight_ok,
        }, warnings)
