"""UI 版本开关：默认入口与回退入口的唯一判定点。

生产默认：V5（`/` → `/v5/pages/overview.html`），V4 保留 `/v4` 与 `/viewer`。
回退：环境变量 `RE0_DEFAULT_UI=v4` 时，`/` 直接指向 `/v4`；无需改代码。
"""
from __future__ import annotations

import os

_V5_ENTRY = "/v5/pages/overview.html"
_V4_ENTRY = "/v4"


def default_ui() -> str:
    value = str(os.environ.get("RE0_DEFAULT_UI", "v5")).strip().lower()
    return "v4" if value in ("v4", "legacy", "old") else "v5"


def ui_info() -> dict:
    ui = default_ui()
    return {
        "default": ui,
        "version": "5.0" if ui == "v5" else "4.x-legacy",
        "v5_entry": _V5_ENTRY,
        "v4_fallback": _V4_ENTRY,
        "switch_env": "RE0_DEFAULT_UI=v4",
    }
