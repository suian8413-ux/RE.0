"""Agent Router 门面：分类 → 调度 → 检索回退 → 结果整理。

三层路由策略（任务书阶段五）：
  1. 命中唯一 Skill（或按消解规则可定）→ 调度执行；
  2. 并列命中且无消解规则 → 返回 candidates 请用户选择，不擅自猜测；
  3. 无命中 → 只读检索回退：search_project_code / 项目知识检索，
     带证据回答，明确说明「未触发 Skill，以下为检索结果」。

确认语义：SAFE_ACTION 写操作在确认回调缺失时返回 needs_confirmation，
绝不静默执行；失败恢复建议来自 dispatcher.RECOVERY_BY_CODE。
本包不接入 src/server/app.py（整合属阶段八），不修改现有聊天路由。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from src.agent.router.classifier import Classification, classify
from src.agent.router.dispatcher import DispatchOutcome, run_skill
from src.agent.router.mcp_bridge import MCPBridge
from src.agent.skills.base import SkillRegistry
from src.agent.skills import build_skill_registry

ConfirmCallback = Callable[[str, dict[str, Any]], bool]

# 文本型输入：缺省时用用户原话自动填充（如 codebase-exploration 的 query、
# debugging 的 symptom）。其余输入（input_path / sample_id / tooth_id）不可猜。
AUTO_FILL_KEYS = ("query", "symptom")


@dataclass
class RouteResult:
    """一次路由的完整记录（步骤/证据可审计）。"""

    status: str          # completed / needs_confirmation / blocked / failed / cancelled / ambiguous / retrieved
    query: str
    classification: Classification | None = None
    dispatch: DispatchOutcome | None = None
    fallback: dict[str, Any] = field(default_factory=dict)
    steps: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)

    def summary(self) -> str:
        head = f"[router] {self.status}"
        if self.classification and self.classification.skill:
            head += f" skill={self.classification.skill}"
        if self.dispatch and self.dispatch.recovery:
            head += f"（恢复建议 {len(self.dispatch.recovery)} 条）"
        return head


def _extract_evidence_from_dispatch(outcome: DispatchOutcome) -> list[str]:
    evidence: list[str] = []
    if outcome.result is None:
        return evidence
    for step in outcome.result.steps:
        evidence.extend(step.evidence)
    for item in outcome.result.data.get("evidence", []) or []:
        if isinstance(item, str):
            evidence.append(item)
        elif isinstance(item, dict) and item.get("evidence"):
            evidence.append(str(item["evidence"]))
    return list(dict.fromkeys(evidence))


def _retrieval_fallback(query: str, bridge: MCPBridge,
                        limit: int = 5) -> dict[str, Any]:
    """unknown 时的只读检索回退：代码搜索为主，附文件名匹配。"""
    result = bridge.search_code(query, limit=limit)
    payload: dict[str, Any] = {
        "search": result,
        "note": "未触发任何 Skill；以下为只读检索结果，非模型生成结论",
    }
    evidence = []
    if result.get("ok"):
        for hit in result.get("hits", [])[:limit]:
            evidence.append(f"{hit['path']}:{hit['line']}")
    payload["evidence"] = evidence
    return payload


class AgentRouter:
    """统一入口：route(query, params=..., confirm=...)。"""

    # ── 阶段八增强：sample_id 直调规则 ────────────────────

    _SAMPLE_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{4,}")
    _METRIC_WORDS = ("指标", "dice", "质量", "怎么样", "检测结果", "评分")
    _RENDER_WORDS = ("拼图", "问题牙", "渲染", "render")

    def _detect_sample_query(self, query: str) -> tuple[str, list[str]] | None:
        """查询含 output/ 下真实 sample_id 时，返回 (sample_id, 工具列表)。

        仅匹配真实存在的目录，且避开 skill/ambiguous 分类前执行，
        让"01343APK 的检测结果怎么样"这类查询直接读数据而非检索兜底。
        """
        text = query or ""
        out_root = self.root_dir / "output"
        if not out_root.is_dir():
            return None
        tokens = sorted(set(self._SAMPLE_TOKEN_RE.findall(text)),
                        key=len)
        sample_id = None
        for token in tokens:
            token = token.strip(".,!?;:，。？")
            if len(token) < 5 or token.lower() in ("output", "agent",
                                                   "manifest", "render"):
                continue
            if (out_root / token).is_dir():
                sample_id = token
                break
        if sample_id is None:
            return None
        lower = text.lower()
        tools = ["get_sample_info"]
        if any(w in lower for w in self._METRIC_WORDS):
            tools.append("get_metrics")
        if any(w in lower for w in self._RENDER_WORDS):
            tools.append("get_render_summary")
        return sample_id, tools

    def _route_sample(self, query: str, steps: list[str]) -> "RouteResult":
        sample_id, tools = self._detect_sample_query(query)
        steps.append(f"命中 sample_id 直调规则：{sample_id} → {'+'.join(tools)}")
        results = []
        ok_all = True
        for name in tools:
            tr = self.tool_registry.call(name, {"sample_id": sample_id})
            results.append(tr)
            ok_all = ok_all and tr.ok
            steps.append(f"工具 {name}: {'ok' if tr.ok else tr.error}")
        evidence = [f"{sample_id}/manifest.json", f"{sample_id}/agent/metrics.json"]
        return RouteResult(
            status="completed" if ok_all else "failed",
            query=query,
            steps=steps,
            evidence=evidence,
            fallback={"sample_id": sample_id,
                      "tool_results": [
                          {"tool": t.tool, "ok": t.ok,
                           "data": t.data, "error": (t.error.model_dump()
                                                     if t.error else None)}
                          for t in results]},
            )

    def __init__(self, root_dir: str | Path, *,
                 tool_registry: Any | None = None,
                 skill_registry: SkillRegistry | None = None,
                 confirm_callback: ConfirmCallback | None = None,
                 bridge: MCPBridge | None = None) -> None:
        self.root_dir = Path(root_dir)
        self.tool_registry = tool_registry
        self.skill_registry = skill_registry or build_skill_registry(self.root_dir)
        self.confirm_callback = confirm_callback
        self.bridge = bridge or MCPBridge()

    # ------------------------------------------------------------------

    def route(self, query: str, params: dict[str, Any] | None = None,
              confirm: bool = False) -> RouteResult:
        params = dict(params or {})
        steps: list[str] = []
        steps.append(f"分类查询：{query!r}")

        # 阶段八增强：sample_id 直调旁路（优先于 Skill 分类）
        if self.tool_registry is not None:
            detected = self._detect_sample_query(query)
            if detected:
                return self._route_sample(query, steps)

        classification = classify(query, self.skill_registry.match_query)
        steps.append(f"分类结果：{classification.kind} {classification.reason}")

        if classification.kind == "ambiguous":
            return RouteResult(
                status="ambiguous", query=query, classification=classification,
                steps=steps,
                evidence=[c["skill"] for c in classification.candidates])

        if classification.kind == "skill":
            steps.append(f"调度 Skill：{classification.skill}")
            from src.agent.router.dispatcher import required_keys
            for key in required_keys(self.skill_registry,
                                     classification.skill):
                if key in AUTO_FILL_KEYS and key not in params:
                    params[key] = query
                    steps.append(f"自动填充 {key} ← 用户原话")
            outcome = run_skill(
                self.skill_registry, classification.skill, self.root_dir,
                params, registry=self.tool_registry, confirm=confirm,
                confirm_callback=self.confirm_callback)
            steps.append(f"调度状态：{outcome.status}")
            result = RouteResult(
                status=outcome.status, query=query,
                classification=classification, dispatch=outcome,
                steps=steps,
                evidence=_extract_evidence_from_dispatch(outcome))
            if outcome.status == "blocked":
                result.evidence = list(outcome.missing_inputs)
            return result

        # unknown → 只读检索回退。
        steps.append("无 Skill 命中；转入只读检索回退")
        fallback = _retrieval_fallback(query, self.bridge)
        steps.append(f"检索命中 {len(fallback.get('evidence', []))} 处")
        return RouteResult(status="retrieved", query=query,
                           classification=classification,
                           fallback=fallback, steps=steps,
                           evidence=list(fallback.get("evidence", [])))
