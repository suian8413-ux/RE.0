"""Skill：project-onboarding — 项目结构导览（列表 + README 证据）。"""

from __future__ import annotations

from src.agent.retrieval.reader import read_lines
from src.agent.retrieval.search import list_files
from src.agent.skills.base import (
    Skill, SkillContext, SkillResult, SkillSpec, StepRecord)


class ProjectOnboardingSkill(Skill):
    spec = SkillSpec(
        name="project-onboarding",
        description="给出项目顶层结构与 README 导览（全部来自真实文件）",
        tier="P1",
        triggers=["项目结构", "目录", "架构", "介绍项目", "入门",
                  "structure", "overview"],
        required_inputs=["（无：只读导览，不依赖输入）"],
        steps=[
            "list_files 统计顶层目录与其下授权文本文件",
            "read_lines 读取 README 前 60 行",
            "汇总结构概览与入口提示",
        ],
        tool_dependencies=["src.agent.retrieval（库调用）"],
        outputs=["top_dirs", "readme_excerpt", "evidence"],
        error_handling=["README 缺失 → 警告并仅输出目录概览"],
        acceptance=["top_dirs 来自 list_files 真实结果，而非硬编码"],
    )

    def run(self, ctx: SkillContext) -> SkillResult:
        steps: list = []
        root = str(ctx.root_dir)
        warnings: list[str] = []

        # limit 显式提高：默认 200 会被 docs/ 的文档增长吃满，
        # 导致 src/ 从顶层概览中消失（结构性失真，融合回归 G-F01）
        files = list_files(pattern="*", root=root, limit=5000)
        top: dict[str, int] = {}
        for f in files:
            part = f["path"].split("/")[0]
            top[part] = top.get(part, 0) + 1
        top_dirs = dict(sorted(top.items(), key=lambda kv: -kv[1]))
        steps.append(StepRecord(
            "结构扫描", True,
            f"授权文本文件 {len(files)} 个，顶层条目 {len(top_dirs)} 个"))

        readme: list[dict] = []
        try:
            doc = read_lines("README.md", start=1, max_lines=60, root=root)
            readme = doc["lines"]
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"README 读取失败：{exc}")
        steps.append(StepRecord(
            "README", True, f"{len(readme)} 行",
            evidence=["README.md:1"]))

        return self._finish(self.spec.name, steps, "completed", {
            "top_dirs": top_dirs,
            "file_count": len(files),
            "readme_excerpt": [ln["text"] for ln in readme[:40]],
            "evidence": ["README.md:1"],
        }, warnings)
