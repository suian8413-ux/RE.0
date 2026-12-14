# -*- coding: utf-8 -*-
"""V5Brain 模型客户端：HttpVLMClient 的决策专用薄封装。

- 复用既有独立 VLM 服务（Qwen3-VL-4B，127.0.0.1:8010）；
- 贪婪解码（确定性决策）；
- 每次调用记录延迟与原始输出（可追溯）；
- 服务不可用/输出不合法 → 抛 BrainUnavailable / 返回 None，由调用方
  回退规则规划器（fail-closed，绝不静默降级成假决策）。
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

DEFAULT_VLM_URL = "http://127.0.0.1:8010"


class BrainUnavailable(RuntimeError):
    """模型服务不可达或连续输出不合法——调用方应回退规则层。"""


def _select_decision(raw_text: str,
                     meta: "BrainCallMeta",
                     known: set[str] | None = None) -> dict[str, Any] | None:
    """从模型输出里挑出**真正带 action 的那个** JSON 对象。

    2B 实测会把一个决策拆成两个对象（头 {"type":"decision",...} 只有
    goal_understanding/reasoning，体 {"type":"plan","plan_steps":[...]}
    才有 action）。只取第一个对象会把可用决策丢掉。这里按语义挑选：
    优先带合法 action 的对象；都没有才退回第一个可解析对象。
    """
    from src.agent.v5.brain.contract import DECISION_ACTIONS
    from src.agent.vlm.validators import extract_json, extract_json_objects

    objects = extract_json_objects(raw_text)
    if objects:
        meta.extra["n_json_objects"] = len(objects)
        for obj in objects:
            action = obj.get("action")
            if isinstance(action, str) and action in DECISION_ACTIONS:
                meta.extra["selected_object"] = objects.index(obj)
                return _normalize_decision(
                    _merge_split_objects(objects, obj), meta, known)
        merged = _merge_split_objects(objects, objects[0])
        meta.extra["selected_object"] = 0
        return _normalize_decision(merged, meta, known)
    try:
        payload = extract_json(raw_text)
    except Exception:  # noqa: BLE001
        meta.extra["parse_error"] = "extract_json 失败"
        return None
    if isinstance(payload, dict):
        return _normalize_decision(payload, meta, known)
    meta.extra["parse_error"] = "载荷不是对象"
    return None


def _merge_split_objects(objects: list[dict[str, Any]],
                         primary: dict[str, Any]) -> dict[str, Any]:
    """把被拆开的决策对象合并成一份（primary 优先，其余补空缺字段）。"""
    if len(objects) == 1:
        return primary
    merged = dict(primary)
    for obj in objects:
        if obj is primary:
            continue
        for key, value in obj.items():
            if key == "type":
                continue
            if key not in merged or merged[key] in (None, "", [], {}):
                merged[key] = value
    return merged


_STEP_KEY_ALIASES = ("tool_id", "toolId", "tool_ids", "toollist", "tool",
                     "action", "name")
_WHY_KEY_ALIASES = ("why", "reason", "purpose", "description")


def _normalize_step(step: Any) -> dict[str, Any] | None:
    """把一个 plan_step 归一成 {"tool_id","args","why"}。

    只做**形状**归一，绝不猜工具：拿不到字符串 tool_id 就返回 None，
    由上层把该步丢弃（丢步比编造工具安全）。tool_id 是列表时只接受
    长度为 1 的列表——多元素列表是模型在「一步干多件事」，语义不明，
    不能替它拆成多步（那等于替模型做决策）。
    """
    if not isinstance(step, dict):
        return None
    raw_id: Any = None
    for key in _STEP_KEY_ALIASES:
        if key in step:
            raw_id = step[key]
            break
    if isinstance(raw_id, list):
        raw_id = raw_id[0] if len(raw_id) == 1 else None
    if not isinstance(raw_id, str):
        return None
    tool_id = raw_id.strip()
    if not tool_id:
        return None
    args = step.get("args")
    if args is None:
        args = step.get("arguments")
    if not isinstance(args, dict):
        args = {}
    why = ""
    for key in _WHY_KEY_ALIASES:
        value = step.get(key)
        if isinstance(value, str) and value.strip():
            why = value.strip()[:300]
            break
    return {"tool_id": tool_id, "args": args, "why": why}


def _normalize_step_list(steps: list[Any],
                         known: set[str] | None) -> list[dict[str, Any]]:
    """归一 plan_steps；把「一步多工具」的列表展开成多步。

    2B 实测常写 {"tool_id":["check_mesh","run_segmentation"]}——这是模型
    自己提出的两个工具，展开成两步**忠实于它的意图**，不新增任何工具。
    展开时只保留 known 里逐字存在的 id；一个都不剩就丢弃该步。
    若没给 known（调用方未提供目录），则只在列表长度为 1 时接受，
    多元素一律丢弃——宁可不做，也不猜。
    """
    out: list[dict[str, Any]] = []
    for step in steps:
        norm = _normalize_step(step)
        if norm is not None:
            out.append(norm)
            continue
        if not isinstance(step, dict):
            continue
        raw: Any = None
        for key in _STEP_KEY_ALIASES:
            if key in step:
                raw = step[key]
                break
        if not isinstance(raw, list) or len(raw) < 2:
            continue
        if known is None:
            continue
        why = ""
        for key in _WHY_KEY_ALIASES:
            value = step.get(key)
            if isinstance(value, str) and value.strip():
                why = value.strip()[:300]
                break
        args = step.get("args")
        if not isinstance(args, dict):
            args = {}
        for item in raw:
            if isinstance(item, str) and item.strip() in known:
                out.append({"tool_id": item.strip(), "args": dict(args),
                            "why": why})
    return out


def _normalize_decision(payload: dict[str, Any],
                        meta: "BrainCallMeta",
                        known: set[str] | None = None) -> dict[str, Any]:
    """对模型输出做**保守**结构归一，只修形状，不改语义、不补工具。

    实测 2B 的稳定畸形（都是格式问题，不是能力问题）：
      a) plan_steps[1] 的 tool_id 为空 / 键名写成 toolId、toollist；
      b) action 被嵌套成 {"plan":[...]} 而不是字符串 "plan"；
      c) 一步里塞多个工具（tool_id 是列表）。
    这些若直接交给 validate_decision 会被整体判废，进而静默回退规则层
    ——用户看到的就是「AI 没生效」。这里只把能无歧义还原的还原，
    还原不了的一律保持原样，让 validate_decision 照常拒绝（fail-closed）。
    """
    out = dict(payload)
    changes: list[str] = []

    action = out.get("action")
    if isinstance(action, dict) and len(action) == 1:
        key = next(iter(action))
        from src.agent.v5.brain.contract import DECISION_ACTIONS
        if key in DECISION_ACTIONS:
            inner = action[key]
            out["action"] = key
            if (key == "plan" and isinstance(inner, list)
                    and not out.get("plan_steps")):
                out["plan_steps"] = inner
            changes.append("action_dict_unwrapped")

    if out.get("action") == "plan" and isinstance(out.get("plan_steps"), list):
        kept = _normalize_step_list(out["plan_steps"], known)
        if len(kept) != len(out["plan_steps"]):
            changes.append(
                f"steps_reshaped:{len(out['plan_steps'])}->{len(kept)}")
        if kept:
            out["plan_steps"] = kept

    if changes:
        meta.extra["normalized"] = changes
    return out


@dataclass
class BrainCallMeta:
    latency_ms: float = 0.0
    raw_text: str = ""
    retries: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


class BrainClient:
    def __init__(self, base_url: str | None = None,
                 timeout: float = 300.0,
                 max_new_tokens: int = 768,
                 repetition_penalty: float | None = None,
                 no_repeat_ngram_size: int | None = None) -> None:
        self.base_url = (base_url
                         or os.environ.get("RE0_VLM_URL")
                         or DEFAULT_VLM_URL).rstrip("/")
        self.timeout = float(timeout)
        self.max_new_tokens = int(
            os.environ.get("RE0_BRAIN_MAX_NEW_TOKENS", max_new_tokens))
        # 反退化：2B 在长 JSON 模板上会复读同一批键，贪婪解码下不退，一直
        # 吐到 max_new_tokens 才停（实测 512 token = 173–205s，且整段不可
        # 解析）。默认开启 repetition_penalty=1.15 与 no_repeat_ngram=8；
        # 设 RE0_BRAIN_DECODE_GUARD=0 可完全恢复旧行为（A/B 对照用）。
        # max_new_tokens 从 512 提到 768：反退化生效后模型会正常写完 JSON，
        # 但中文 reasoning 一长就会在 512 处被截断（实测 499 字符缺右括号），
        # 留出余量让结构闭合；提示词侧另加篇幅约束，正常输出远小于此值。
        guard = (os.environ.get("RE0_BRAIN_DECODE_GUARD") or "1").strip().lower()
        guard_on = guard not in ("0", "false", "off", "no")
        self.repetition_penalty = (
            float(os.environ.get("RE0_BRAIN_REPETITION_PENALTY", 1.15))
            if guard_on else None)
        self.no_repeat_ngram_size = (
            int(os.environ.get("RE0_BRAIN_NO_REPEAT_NGRAM", 8))
            if guard_on else None)
        if repetition_penalty is not None:
            self.repetition_penalty = float(repetition_penalty)
        if no_repeat_ngram_size is not None:
            self.no_repeat_ngram_size = int(no_repeat_ngram_size)
        self._client: Any | None = None

    # ── 惰性客户端 ───────────────────────────────────────

    def _http(self) -> Any:
        if self._client is None:
            # 统一 API 优先（brain.decide 任务路由）；未配置时保留本地 VLM 链路。
            from src.agent.vlm.cloud import resolve_vlm_client

            def _local():
                from src.agent.vlm.http_client import HttpVLMClient
                return HttpVLMClient(self.base_url, timeout=self.timeout)

            self._client = resolve_vlm_client(
                task="brain.decide", local_url=self.base_url,
                local_factory=_local)
        return self._client

    def health(self) -> dict[str, Any] | None:
        try:
            return self._http().health()
        except Exception:  # noqa: BLE001
            return None

    # ── 决策调用 ─────────────────────────────────────────

    def decide_raw(self, system_prompt: str,
                   user_message: str,
                   known_tool_ids: set[str] | None = None,
                   ) -> tuple[dict[str, Any] | None, BrainCallMeta]:
        """调用模型拿原始 JSON dict；失败返回 (None, meta)。

        known_tool_ids：可选的真实目录集合，只用于把模型「一步塞多个
        工具」的列表展开成多步时过滤掉不存在的 id——不传则列表一律不展开。
        """
        meta = BrainCallMeta()
        start = time.perf_counter()
        try:
            raw_text = self._http().generate(
                [{"role": "system", "content": system_prompt},
                 {"role": "user", "content": [
                     {"type": "text", "text": user_message}]}],
                max_new_tokens=self.max_new_tokens,
                do_sample=False,
                repetition_penalty=self.repetition_penalty,
                no_repeat_ngram_size=self.no_repeat_ngram_size)
        except Exception as exc:  # noqa: BLE001
            meta.extra["error"] = f"{type(exc).__name__}: {exc}"[:300]
            meta.latency_ms = (time.perf_counter() - start) * 1000
            return None, meta
        meta.latency_ms = (time.perf_counter() - start) * 1000
        meta.raw_text = raw_text
        payload = _select_decision(raw_text, meta, known_tool_ids)
        return payload, meta

    def decide(self, system_prompt: str, user_message: str, *,
               max_attempts: int = 2,
               known_tool_ids: set[str] | None = None,
               ) -> tuple[dict[str, Any] | None, BrainCallMeta]:
        """带一次重试的决策调用（两轮都不合法 → None，调用方回退）。"""
        aggregated: BrainCallMeta | None = None
        for attempt in range(1, max_attempts + 1):
            payload, meta = self.decide_raw(
                system_prompt, user_message, known_tool_ids)
            meta.retries = attempt - 1
            if aggregated is None:
                aggregated = meta
            else:
                aggregated.retries = meta.retries
                aggregated.extra.update(
                    {f"attempt{attempt}_{k}": v
                     for k, v in meta.extra.items()})
                aggregated.latency_ms += meta.latency_ms
                if meta.raw_text:
                    aggregated.raw_text = meta.raw_text
            if payload is not None:
                return payload, aggregated
        return None, aggregated or BrainCallMeta()
