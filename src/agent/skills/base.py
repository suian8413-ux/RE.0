"""Skills 层基础设施：SkillSpec / SkillResult / Skill 基类 / SkillRegistry。

设计约束（任务书阶段三）：
  - 每个 Skill 必须声明：触发条件、输入、操作步骤、工具依赖、输出、异常处理、验收标准；
  - Skill 的执行步骤一律通过 ToolRegistry.call() 调用项目工具，
    保留 READ / SAFE_ACTION / DANGEROUS 权限与确认语义，不绕过审计；
  - 代码/文档证据通过 src.agent.retrieval 获取（带 path:line）；
  - 无 registry 或缺少必要输入时返回 blocked / failed，不编造结果；
  - 本层不接入聊天 Router（阶段五），不建 MCP（阶段四）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "SkillSpec",
    "StepRecord",
    "SkillResult",
    "SkillContext",
    "Skill",
    "SkillRegistry",
]


@dataclass
class SkillSpec:
    """Skill 的静态声明：七要素 + 优先级。"""

    name: str
    description: str
    tier: str                       # "P0" 核心 / "P1" 辅助
    triggers: list[str]             # 触发关键词（小写包含匹配）
    required_inputs: list[str]
    steps: list[str]                # 声明式步骤（供人读与验收）
    tool_dependencies: list[str]
    outputs: list[str]
    error_handling: list[str]
    acceptance: list[str]


@dataclass
class StepRecord:
    step: str
    ok: bool
    detail: str = ""
    evidence: list[str] = field(default_factory=list)


@dataclass
class SkillResult:
    skill: str
    ok: bool
    status: str                     # completed / needs_confirmation / blocked / failed
    steps: list[StepRecord] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> str:
        """单行摘要，供上层聊天/Rozter 直接展示。"""
        head = f"[{self.skill}] {self.status}"
        if self.warnings:
            head += f"（{len(self.warnings)} 条警告）"
        return head


@dataclass
class SkillContext:
    """Skill 运行时上下文。

    registry : ToolRegistry 实例；为 None 时依赖工具的 Skill 返回 blocked。
    confirm  : 是否代表用户确认了 SAFE_ACTION 工具（透传给 registry.call）。
    params   : Skill 输入参数（如 sample_id / input_path / query）。
    """

    root_dir: Path
    registry: Any | None = None
    confirm: bool = False
    params: dict[str, Any] = field(default_factory=dict)


class Skill:
    """Skill 基类：子类提供 spec 与 run()。"""

    spec: SkillSpec

    def match(self, query: str) -> tuple[int, list[str]]:
        """返回 (命中数, 命中关键词)。0 表示不触发。"""
        q = (query or "").lower()
        hits = [t for t in self.spec.triggers if t in q]
        return len(hits), hits

    def run(self, ctx: SkillContext) -> SkillResult:
        raise NotImplementedError(
            f"{type(self).__name__} 未实现 run()")

    # ── 子类共用工具 ──────────────────────────────────────

    def _call_tool(self, ctx: SkillContext, name: str,
                   args: dict[str, Any]) -> tuple[bool, Any, str]:
        """经 ToolRegistry 调工具；返回 (ok, data, error_message)。

        无 registry → (False, None, "skill 需要 ToolRegistry")；
        工具缺失/参数错/执行失败 → 沿用 ToolResult.error 的 code+message。
        """
        if ctx.registry is None:
            return False, {"error_code": "no_registry"}, \
                "本 Skill 需要 ToolRegistry（未提供）"
        result = ctx.registry.call(name, args, confirm=ctx.confirm)
        if result.ok:
            return True, result.data, ""
        err = result.error
        code = err.code if err is not None else "unknown"
        msg = err.message if err is not None else "未知错误"
        return False, {"error_code": code}, f"{code}: {msg}"

    def _resolve_input(self, ctx: SkillContext, raw: str | Path) -> Path:
        """把输入路径解析为绝对路径（相对路径基于项目根）。"""
        p = Path(raw)
        return p if p.is_absolute() else (ctx.root_dir / p)

    @staticmethod
    def _finish(skill: str, steps: list[StepRecord],
                status: str, data: dict[str, Any] | None = None,
                warnings: list[str] | None = None) -> SkillResult:
        ok = status in ("completed", "needs_confirmation")
        return SkillResult(skill=skill, ok=ok, status=status,
                           steps=steps, data=data or {},
                           warnings=warnings or [])


class SkillRegistry:
    """Skill 注册与触发匹配。"""

    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> None:
        name = skill.spec.name
        if name in self._skills:
            raise ValueError(f"Skill 已注册：{name}")
        self._skills[name] = skill

    def get(self, name: str) -> Skill:
        return self._skills[name]

    def names(self) -> list[str]:
        return sorted(self._skills)

    def specs(self) -> list[dict[str, Any]]:
        """给上层（Router/system prompt）看的声明清单。"""
        return [vars(s.spec) | {} for s in self._skills.values()]

    def match_query(self, query: str) -> list[dict[str, Any]]:
        """对所有 Skill 做触发匹配，按命中数降序；只返回 score>0。"""
        scored = []
        for skill in self._skills.values():
            score, hits = skill.match(query)
            if score > 0:
                scored.append({"skill": skill.spec.name,
                               "tier": skill.spec.tier,
                               "score": score, "hits": hits})
        scored.sort(key=lambda x: (-x["score"], x["skill"]))
        return scored
