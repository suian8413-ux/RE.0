"""对话记忆：当前病例 + 最近若干轮 + 简单偏好。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ChatMemory:
    current_sample: str | None = None
    current_file_path: str | None = None
    current_file_name: str | None = None
    preflight: dict | None = None
    turns: list[dict[str, str]] = field(default_factory=list)
    preferences: dict[str, Any] = field(default_factory=dict)
    max_turns: int = 12

    def set_sample(self, sample_id: str | None) -> None:
        self.current_sample = sample_id or None

    def set_file(self, path: str | None, name: str | None = None,
                 preflight: dict | None = None) -> None:
        self.current_file_path = path or None
        self.current_file_name = name or None
        self.preflight = preflight

    def add_turn(self, user: str, assistant: str) -> None:
        self.turns.append({"user": user, "assistant": assistant})
        if len(self.turns) > self.max_turns:
            self.turns = self.turns[-self.max_turns:]

    def recent(self, count: int = 4) -> list[dict[str, str]]:
        return self.turns[-count:]

    def to_dict(self) -> dict[str, Any]:
        return {
            "current_sample": self.current_sample,
            "current_file_path": self.current_file_path,
            "current_file_name": self.current_file_name,
            "preflight": self.preflight,
            "turns": self.turns,
            "preferences": self.preferences,
            "max_turns": self.max_turns,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ChatMemory":
        return cls(
            current_sample=payload.get("current_sample"),
            current_file_path=payload.get("current_file_path"),
            current_file_name=payload.get("current_file_name"),
            preflight=payload.get("preflight"),
            turns=list(payload.get("turns", []))[-int(payload.get("max_turns", 12)):],
            preferences=dict(payload.get("preferences", {})),
            max_turns=int(payload.get("max_turns", 12)),
        )

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
        temporary.replace(path)

    @classmethod
    def load(cls, path: str | Path) -> "ChatMemory":
        path = Path(path)
        if not path.is_file():
            return cls()
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            return cls()
