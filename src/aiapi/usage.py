# -*- coding: utf-8 -*-
"""调用统计：次数 / token / 延迟 / 费用（可选单价），只记元数据不记正文。"""
from __future__ import annotations

import json
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class UsageRecord:
    ts: str
    task: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    ok: bool
    error_type: str = ""
    cost_usd: float | None = None


@dataclass
class UsageTracker:
    """进程内聚合 + 追加 JSONL（logs/aiapi/usage.jsonl，已 gitignore）。"""
    log_path: Path | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _records: list[UsageRecord] = field(default_factory=list, repr=False)

    def record(self, *, task: str, provider: str, model: str,
               input_tokens: int = 0, output_tokens: int = 0,
               latency_ms: float = 0.0, ok: bool = True,
               error_type: str = "",
               price_in: float | None = None,
               price_out: float | None = None) -> None:
        cost: float | None = None
        if price_in is not None or price_out is not None:
            cost = ((input_tokens / 1_000_000) * (price_in or 0.0)
                    + (output_tokens / 1_000_000) * (price_out or 0.0))
        rec = UsageRecord(
            ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"), task=str(task)[:64],
            provider=str(provider)[:64], model=str(model)[:96],
            input_tokens=max(0, int(input_tokens)),
            output_tokens=max(0, int(output_tokens)),
            latency_ms=round(float(latency_ms), 2), ok=bool(ok),
            error_type=str(error_type)[:80], cost_usd=cost)
        with self._lock:
            self._records.append(rec)
            if self.log_path is not None:
                try:
                    self.log_path.parent.mkdir(parents=True, exist_ok=True)
                    with self.log_path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(rec.__dict__, ensure_ascii=False) + "\n")
                except OSError:
                    pass

    def stats(self) -> dict[str, Any]:
        with self._lock:
            records = list(self._records)
        by_provider: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"calls": 0, "ok": 0, "input_tokens": 0,
                     "output_tokens": 0, "latency_ms": 0.0, "cost_usd": 0.0,
                     "cost_known": True})
        for r in records:
            s = by_provider[r.provider]
            s["calls"] += 1
            s["ok"] += 1 if r.ok else 0
            s["input_tokens"] += r.input_tokens
            s["output_tokens"] += r.output_tokens
            s["latency_ms"] += r.latency_ms
            if r.cost_usd is None:
                s["cost_known"] = False
            else:
                s["cost_usd"] += r.cost_usd
        for s in by_provider.values():
            s["latency_ms"] = round(s["latency_ms"], 2)
            s["cost_usd"] = round(s["cost_usd"], 6)
            if not s["cost_known"]:
                s.pop("cost_usd", None)   # 未知单价不编造费用
        return {"total_calls": len(records),
                "providers": dict(by_provider)}


_tracker: UsageTracker | None = None
_tracker_lock = threading.Lock()


def get_usage_tracker(root: str | Path | None = None) -> UsageTracker:
    global _tracker
    with _tracker_lock:
        if _tracker is None:
            base = Path(root) if root else Path(__file__).resolve().parents[2]
            _tracker = UsageTracker(log_path=base / "logs" / "aiapi" / "usage.jsonl")
        return _tracker
