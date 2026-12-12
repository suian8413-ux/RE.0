"""Skills 层：RE.0 专业工作流的触发与执行单元（任务书阶段三）。

用法：
    from src.agent.skills import build_skill_registry
    reg = build_skill_registry(root_dir)
    hits = reg.match_query("帮我跑一个分割")     # 触发匹配
    result = reg.get("segmentation-workflow").run(ctx)
"""

from __future__ import annotations

from pathlib import Path

from src.agent.skills.base import (
    Skill, SkillContext, SkillRegistry, SkillResult, SkillSpec, StepRecord)
from src.agent.skills.codebase_exploration import CodebaseExplorationSkill
from src.agent.skills.debugging import DebuggingSkill
from src.agent.skills.dental_domain import DentalDomainSkill
from src.agent.skills.jaw_classification import JawClassificationSkill
from src.agent.skills.model_training import ModelTrainingSkill
from src.agent.skills.project_onboarding import ProjectOnboardingSkill
from src.agent.skills.segmentation_quality_check import (
    SegmentationQualityCheckSkill)
from src.agent.skills.segmentation_workflow import SegmentationWorkflowSkill

__all__ = [
    "Skill", "SkillContext", "SkillRegistry", "SkillResult",
    "SkillSpec", "StepRecord",
    "build_skill_registry",
]

_SKILL_CLASSES = (
    CodebaseExplorationSkill,
    JawClassificationSkill,
    SegmentationWorkflowSkill,
    SegmentationQualityCheckSkill,
    DebuggingSkill,
    DentalDomainSkill,
    ProjectOnboardingSkill,
    ModelTrainingSkill,
)


def build_skill_registry(root_dir: str | Path) -> SkillRegistry:
    """构建包含全部 8 个内置 Skill 的注册表。"""
    registry = SkillRegistry()
    for cls in _SKILL_CLASSES:
        registry.register(cls())
    return registry
