"""开发验证服务器（浏览器 E2E 用）：真实 create_app，仅绑定 127.0.0.1。"""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["RE0_VLM_AUTOSTART"] = "0"
port = int(os.environ.get("RE0_DEV_PORT", "8124"))
from src.server.app import create_app
app = create_app()
app.run(host="127.0.0.1", port=port, threaded=True, use_reloader=False)
