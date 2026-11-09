# RE0-V5-UI-MORPHICONS-AUTONOMOUS-001 · E2E 验证服务器启动器
# 用途：在空闲端口（默认 8944）启动与生产完全相同的 Flask 应用（含 /api/v5/* 与 /v5/* 静态 UI）。
# 为什么存在：src/server/app.py 主块把端口硬编码为 8000，而 8000/8124/8125/8126 已被
#   旧进程占用（见 memory: re0-stale-flask-servers），旧代码会抢答。本启动器不修改任何
#   src/ 文件，仅复用同一应用对象换端口启动，验证完即停。
# 用法：python tools/serve_ui_test.py [port]
import sys

sys.path.insert(0, "D:/RE.0")

from src.server.app import app  # noqa: E402  （导入即完成蓝图注册；模型按需懒加载）

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8944
    print(f"[mico-e2e] UI 验证服务器启动：http://127.0.0.1:{port}/v5/")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
