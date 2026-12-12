# -*- coding: utf-8 -*-
"""RE0-GLOBAL-ASSISTANT-VOICE-INTEGRATION-001 · E2E 隔离服务器启动器。

用途：在空闲端口启动完整 Flask 应用（含 voice/avatar/assistant 全部路由），
     与现役 8000 旧进程隔离（旧进程无 voice 路由，会抢答——审计 W1 纪律）。
用法：python evals/assistant/e2e_server.py  (默认 8950；RE0_TEST_PORT 可改)
     VLM(8010)/Provider(8020)/渲染器(8797) 为外部进程，若已健康则直接复用。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.server.app import create_app  # noqa: E402

PORT = int(os.environ.get("RE0_TEST_PORT", "8950"))

if __name__ == "__main__":
    app = create_app()
    print(f"[assistant-e2e] serving on http://127.0.0.1:{PORT} (voice/avatar/assistant routes on)")
    app.run(host="127.0.0.1", port=PORT, debug=False, use_reloader=False, threaded=True)
