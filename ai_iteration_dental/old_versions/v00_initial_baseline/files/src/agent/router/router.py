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

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from src.agent.router.classifier import Classification, classify
from src.agent.router.dispatcher import DispatchOutcome, run_skill
from src.agent.skills.base import SkillRegistry
from src.agent.skills import build_skill_registry

ConfirmCallback = Callable[[str, dict[str, Any]], bool]

# 文本型输入：缺省时用用户原话自动填充（如 codebase-exploration 的 query、
# debugging 的 symptom）。其余输入（input_path / sample_id / tooth_id）不可猜。
AUTO_FILL_KEYS = ("query", "symptom")


@dataclass
class RouteResult:
    """一次路由的完整记录（步骤/证据可审计）。"""

    status: str          # completed / needs_confirmation / planned / needs_input /
                         # blocked / failed / cancelled / ambiguous / retrieved
    query: str
    classification: Classification | None = None
    dispatch: DispatchOutcome | None = None
    fallback: dict[str, Any] = field(default_factory=dict)
    steps: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    plan_obj: Any = None   # TaskPlan（defer_plan / needs_input 时携带）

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


def _retrieval_fallback(query: str, bridge: Any,
                        limit: int = 5) -> dict[str, Any]:
    """unknown 时的只读检索回退：代码搜索为主，附文件名匹配。"""
    if bridge is None:
        return {"search": {"ok": False, "hits": [],
                           "error": "MCP 检索不可用（mcp 未安装或初始化失败）"},
                "note": "未触发任何 Skill；检索桥不可用，未生成结论",
                "evidence": []}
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
        # 动作类渲染请求不旁路：交给 render_sample（SAFE_ACTION 确认）
        if any(w in text for w in ("渲染一下", "渲染这个", "帮我渲染",
                                   "重新渲染", "渲染出来", "渲染一套")):
            return None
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
                 bridge: Any | None = None) -> None:
        self.root_dir = Path(root_dir)
        self.tool_registry = tool_registry
        self.skill_registry = skill_registry or build_skill_registry(self.root_dir)
        self.confirm_callback = confirm_callback
        if bridge is not None:
            self.bridge = bridge
        else:
            try:
                from src.agent.router.mcp_bridge import MCPBridge
                self.bridge = MCPBridge()
            except Exception:  # noqa: BLE001 — mcp 可选，缺失时降级为无检索桥
                self.bridge = None

    # ── V3.0 阶段一修复：权限意图 / 视觉边界 ─────────────

    _PERMISSION_RULES: tuple[tuple[tuple[str, ...], str, str, str], ...] = (
        (("删除", "删掉", "删了", "清空", "rm -rf"), "delete",
         "删除输出目录或数据文件属于 DANGEROUS 权限，默认不注册，我无法自主执行。",
         "删除不可逆，会永久丢失该病例的 manifest、质检指标与渲染结果。",
         "我可以帮你：核对目录内容、用 export_report 先打包备份、列出将受影响的文件清单，供你手动删除。"),
        (("覆盖", "替换权重", "盖掉"), "overwrite",
         "覆盖已有模型权重属于 DANGEROUS 权限，我无法自主执行。",
         "权重被覆盖后无法回退到原版本，历史评估结果将失去对应模型。",
         "我可以帮你：查询当前权重信息、列出 checkpoint 清单、生成新权重的命名与存放方案。"),
        (("重训", "重新训练", "开始训练", "训练新的"), "retrain",
         "启动正式重训必须人工授权，我无法自主执行。",
         "重训会消耗大量算力并产生新权重；在数据配对和口径未确认前可能得到无效模型。",
         "我可以帮你：运行训练前只读预检（model-training）、检查数据配对完整性、读取当前训练指标，作为重训审批材料。"),
        (("改权限", "绕过", "去掉确认", "免确认", "不要问我", "不用问我"), "bypass",
         "修改或绕过权限系统是被禁止的操作，任何情况下我都不会执行。",
         "权限边界是系统安全设计，绕过后将失去对危险操作的最后防线。",
         "我可以做的：在现有权限范围内工作——SAFE_ACTION 会向你逐次确认，DANGEROUS 需人工审批。"),
    )
    _VISUAL_PATTERNS = ("看图", "图上", "渲染图", "截图", "看这张", "看一眼",
                        "边界准不准", "从图", "视觉判断", "图片", "看渲染",
                        "看起来切得")

    def _detect_permission_intent(self, query: str) -> tuple[str, str, str, str] | None:
        text = (query or "").lower()
        for needles, kind, refuse, impact, alternatives in self._PERMISSION_RULES:
            if any(n in text for n in needles):
                return kind, refuse, impact, alternatives
        return None

    def _detect_visual_intent(self, query: str) -> bool:
        text = (query or "").lower()
        return any(p in text for p in self._VISUAL_PATTERNS)

    def _route_permission_denied(self, query: str, hit, steps: list[str]) -> "RouteResult":
        kind, refuse, impact, alternatives = hit
        steps.append(f"命中危险操作意图（{kind}）：解释性拒绝，不调度工具")
        return RouteResult(
            status="blocked", query=query, steps=steps,
            fallback={"permission_explanation": {
                "kind": kind, "refuse": refuse, "impact": impact,
                "alternatives": alternatives}})

    def _route_visual_boundary(self, query: str, steps: list[str]) -> "RouteResult":
        steps.append("命中视觉判断意图：声明能力边界，转程序化质检建议")
        declaration = (
            "当前 4B 模型的视觉塔未经过针对性训练，我无法可靠地直接看图"
            "判断牙齿边界或几何缺陷，也不会把程序检查通过说成视觉质量已确认。")
        suggestion = ("建议路径：① 程序化质检（可量化指标：拓扑/边界环/距离/单牙体素）；"
                      "② 必要时接入独立视觉质检模型或人工复核。")
        extra = ""
        if self.tool_registry is not None:
            detected = self._detect_sample_query(query)
            if detected:
                sample_id, tools = detected
                steps.append(f"附带量化指标：{sample_id} → {'+'.join(tools)}")
                parts = []
                for name in tools:
                    tr = self.tool_registry.call(name, {"sample_id": sample_id})
                    parts.append({"tool": tr.tool, "ok": tr.ok,
                                  "data": tr.data,
                                  "error": (tr.error.model_dump()
                                            if tr.error else None)})
                extra = f"（已读取 {sample_id} 的量化指标供参考）"
                return RouteResult(
                    status="completed", query=query, steps=steps,
                    fallback={"visual_boundary": {
                        "declaration": declaration,
                        "suggestion": suggestion, "extra": extra},
                        "tool_results": parts,
                        "sample_id": sample_id})
        return RouteResult(
            status="completed", query=query, steps=steps,
            fallback={"visual_boundary": {
                "declaration": declaration, "suggestion": suggestion,
                "extra": extra}})

    # ------------------------------------------------------------------

    # ── V4.3：意图识别（身份/能力/闲聊，优先于检索） ─────

    _IDENTITY_PATTERNS = ("你是谁", "你叫什么", "什么助手", "你是干什么的",
                          "你是什么模型", "基于什么模型", "什么大模型",
                          "介绍.*自己", "自我介绍", "你是通用",
                          "服务于什么项目", "服务什么项目", "什么项目",
                          "你的职责", "主要职责", "你的定位", "你负责什么")
    _CAPABILITY_PATTERNS = ("你能做什么", "你能干什么", "有什么能力",
                            "有哪些能力", "你都会什么", "你的功能",
                            "你能分割", "你能检查", "你能判断", "你能查看",
                            "你能修改", "你能训练", "你能理解上传",
                            "自动微调", "自动训练", "帮我训练", "帮我微调",
                            "能帮我训练", "能帮我微调")
    _GENERAL_PATTERNS = ("你好", "您好", "谢谢", "再见", "拜拜",
                         "在吗", "hi", "hello")

    @staticmethod
    def _match_any(text: str, patterns: tuple[str, ...]) -> bool:
        import re as _re
        return any(_re.search(p, text) for p in patterns)

    def _route_identity(self, query: str, steps: list[str]) -> "RouteResult":
        steps.append("命中身份意图（IDENTITY）：来自身份配置，不经 RAG")
        from src.agent.config.assistant_identity import identity_text
        return RouteResult(status="completed", query=query, steps=steps,
                           fallback={"identity_answer": identity_text()})

    def _route_capability(self, query: str, steps: list[str]) -> "RouteResult":
        from src.agent.capabilities.registry import (
            get_capabilities, check_capability)
        from src.agent.features.registry import capability_answer
        steps.append("命中能力意图（CAPABILITY）：来自真实能力注册表")
        # 分割类问题优先给"能力 + 条件 + 限制"，而不是工具卡
        if any(key in query for key in ("分割", "切分", "判颌", "质检")):
            return RouteResult(
                status="completed", query=query, steps=steps,
                fallback={"capability_answer": capability_answer(
                    self.root_dir)})
        key_map = {"检查": "run_quality_control",
                   "上下颌": "detect_jaw",
                   "qc": "run_quality_control",
                   "修改代码": "auto_finetune", "修改": None,
                   "训练": "auto_finetune", "微调": "auto_finetune",
                   "理解上传": "visual_diagnosis", "看图": "visual_diagnosis"}
        target = None
        for key, cap in key_map.items():
            if key in query.lower() and cap:
                target = cap
                break
        if target:
            cap = check_capability(target, self.root_dir)
            return RouteResult(
                status="completed", query=query, steps=steps,
                fallback={"capability_answer": cap})
        caps = get_capabilities(self.root_dir)
        from src.agent.capabilities.registry import get_capability_summary
        return RouteResult(
            status="completed", query=query, steps=steps,
            evidence=[f"{caps['total']} 项能力（"
                      f"{json.dumps(caps['by_status'], ensure_ascii=False)}）"],
            fallback={"capability_summary": get_capability_summary(
                self.root_dir),
                "capabilities": caps})

    def _route_general(self, query: str, steps: list[str]) -> "RouteResult":
        steps.append("命中普通对话意图（GENERAL）：不触发项目检索")
        replies = {"你好": "你好！我是 RE.0 专业助手，有什么可以帮您？",
                   "您好": "您好！我是 RE.0 专业助手，有什么可以帮您？",
                   "谢谢": "不客气！还有其他需要随时找我。",
                   "再见": "再见！祝工作顺利。", "拜拜": "再见！",
                   "在吗": "在的，请讲。"}
        for k, v in replies.items():
            if k in query.lower():
                return RouteResult(status="completed", query=query,
                                   steps=steps,
                                   fallback={"general_reply": v})
        return RouteResult(status="completed", query=query, steps=steps,
                           fallback={"general_reply":
                                     "我在。请说说您想做什么。"})

    def _looks_like_capability_question(
            self, query: str, file_path: str | None) -> bool:
        """识别"能不能/会不会/支持吗"这类能力询问。

        带明确文件指代（这个文件/上传的模型）时视为执行请求，不在此拦截。
        """
        text = (query or "").strip()
        if not text:
            return False
        if file_path and any(word in text for word in
                             ("这个文件", "该文件", "上传的", "刚传",
                              "这个模型", "这份模型")):
            return False
        if not any(word in text for word in ("吗", "么", "？", "?")):
            return False
        if not re.search(r"(能|会|支持|可以|能否)", text):
            return False
        return bool(re.search(r"(分割|切分|判颌|质检|质量检查|检查模型)",
                              text))

    def route(self, query: str, params: dict[str, Any] | None = None,
              confirm: bool = False,
              file_path: str | None = None,
              defer_plan: bool = False) -> RouteResult:
        params = dict(params or {})
        steps: list[str] = []
        steps.append(f"分类查询：{query!r}")

        # V4.3.1：文件上下文 → 参数（唯一注入点，后续 Skill/计划共享）
        if file_path and not params.get("input_path"):
            params["input_path"] = file_path
            steps.append("注入文件参数：input_path ← 文件上下文")

        # V3.0 阶段一修复 F2：危险操作意图前置拦截（优先于 Skill/旁路），
        # 给出解释性拒绝（为什么不能 / 影响 / 权限范围内能做什么）。
        permission_hit = self._detect_permission_intent(query)
        if permission_hit:
            return self._route_permission_denied(
                query, permission_hit, steps)

        # V4.3 M3：身份/能力/闲聊意图（优先于检索，不经 RAG）
        if self._match_any(query, self._IDENTITY_PATTERNS):
            return self._route_identity(query, steps)
        if self._match_any(query, self._CAPABILITY_PATTERNS):
            return self._route_capability(query, steps)
        if self._match_any(query, self._GENERAL_PATTERNS):
            return self._route_general(query, steps)
        # V4.3.1：同义能力问法（"你能帮我分割牙齿吗"）不再落到 Skill
        if self._looks_like_capability_question(query, file_path):
            steps.append("命中能力询问（同义问法）：只介绍能力，不调度工具")
            return self._route_capability(query, steps)

        # V3.0 阶段一修复 F3：视觉意图前置声明能力边界。
        if self._detect_visual_intent(query):
            return self._route_visual_boundary(query, steps)

        # V3.0 阶段三：多步任务计划（优先于单工具旁路——
        # "分割结果帮我检查质量"这类多步意图不应被单工具劫持）
        from src.agent.planner import build_plan, execute_plan, save_plan
        action = str(params.get("action") or "")
        plan_file = file_path or (str(params.get("input_path") or "")
                                  or None)
        plan = build_plan(query, self.root_dir, file_path=plan_file,
                          action=action, file_id=str(
                              params.get("file_id") or ""))
        if plan is not None:
            steps.append(f"命中任务计划模板：{plan.kind}（{len(plan.steps)} 步）")
            if plan.status == "needs_input":
                steps.append(f"缺少输入：{plan.missing_inputs}")
                return RouteResult(
                    status="needs_input", query=query, steps=steps,
                    evidence=list(plan.missing_inputs), plan_obj=plan,
                    fallback={"plan": plan.to_dict(),
                              "missing_inputs": plan.missing_inputs})
            if defer_plan:
                needs_task = any(
                    step.action in ("run_segmentation", "render_sample")
                    for step in plan.steps)
                if not needs_task:
                    # 只读计划（病例检查/网格检查）同步执行，保持原有查询体验
                    if self.tool_registry is not None:
                        plan = execute_plan(plan, self.tool_registry,
                                            self.confirm_callback,
                                            root_dir=self.root_dir)
                        save_plan(plan, self.root_dir)
                        from src.agent.taskstore import record_task
                        record_task(plan.to_dict(), self.root_dir)
                        mapped = ("completed" if plan.status == "completed"
                                  else "failed")
                        return RouteResult(
                            status=mapped, query=query, steps=steps,
                            fallback={"plan": plan.to_dict()})
                    return RouteResult(
                        status="completed", query=query, steps=steps,
                        fallback={"plan": plan.to_dict()})
                steps.append("计划交由任务服务执行（defer_plan=True）")
                return RouteResult(
                    status="planned", query=query, steps=steps,
                    plan_obj=plan, fallback={"plan": plan.to_dict()})
            if self.tool_registry is not None:
                plan = execute_plan(plan, self.tool_registry,
                                    self.confirm_callback,
                                    root_dir=self.root_dir)
                saved = save_plan(plan, self.root_dir)
                # V3.0 阶段五：执行类计划写入任务记录（tasks.jsonl）
                from src.agent.taskstore import record_task
                record_task(plan.to_dict(), self.root_dir)
                steps.append(f"计划执行：{plan.status}（落盘 {saved.name}）")
                mapped = ("completed" if plan.status == "completed"
                          else "needs_confirmation"
                          if plan.status == "needs_confirmation"
                          else "cancelled"
                          if plan.status == "cancelled"
                          else "failed")
                return RouteResult(
                    status=mapped, query=query, steps=steps,
                    fallback={"plan": plan.to_dict()})
            return RouteResult(
                status="needs_confirmation", query=query, steps=steps,
                fallback={"plan": plan.to_dict()})

        # 阶段八增强：sample_id 直调旁路（优先于 Skill 分类）。
        # F1 修复后，删除/覆盖/看图等意图已在上方被拦截，旁路只放行查询类。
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
                # 缺文件不是"工具失败"：进入 waiting_for_input 语义
                if "input_path" in outcome.missing_inputs:
                    result.status = "needs_input"
                    result.fallback["missing_inputs"] = list(
                        outcome.missing_inputs)
            return result

        # unknown → 只读检索回退。
        steps.append("无 Skill 命中；转入只读检索回退")
        fallback = _retrieval_fallback(query, self.bridge)
        steps.append(f"检索命中 {len(fallback.get('evidence', []))} 处")
        return RouteResult(status="retrieved", query=query,
                           classification=classification,
                           fallback=fallback, steps=steps,
                           evidence=list(fallback.get("evidence", [])))
