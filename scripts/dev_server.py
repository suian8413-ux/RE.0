"""开发验证服务器（CHAR-AUTO-002.1 浏览器 E2E 用）：真实 create_app，仅绑定 127.0.0.1。"""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["RE0_VLM_AUTOSTART"] = "0"
from src.server.app import create_app
app = create_app()
app.run(host="127.0.0.1", port=8123, threaded=True, use_reloader=False)
