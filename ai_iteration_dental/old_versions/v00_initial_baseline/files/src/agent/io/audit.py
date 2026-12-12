"""工具调用审计：JSONL 追加写入 output/_agent/audit.jsonl。"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class AuditLogger:
    """轻量审计日志；不记录患者影像内容，只记工具名/参数/结果。"""

    def __init__(self, output_root: str | Path) -> None:
        self.path = Path(output_root) / "_agent" / "audit.jsonl"

    def log(self, *, audit_id: str, tool: str, permission: str,
            arguments: dict[str, Any], ok: bool,
            error: dict[str, Any] | None = None,
            duration_ms: float | None = None) -> None:
        record = {
            "audit_id": audit_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tool": tool,
            "permission": permission,
            "arguments": arguments,
            "ok": bool(ok),
            "error": error,
            "duration_ms": round(float(duration_ms), 3)
            if duration_ms is not None else None,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False,
                                    default=str) + "\n")


def new_audit_id() -> str:
    import secrets
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}_{secrets.token_hex(3)}"


def default_output_root() -> Path:
    """避免 registry 反向 import paths，保留一个纯函数兜底。"""
    return Path(os.environ.get("RE0_OUTPUT_DIR", "output"))
