"""
一键启动牙齿分割服务器。

文件路径: run.py
作用: 启动 Flask 服务，自动打开浏览器
新增文件
依赖: src.server.app, webbrowser
"""

import os
import sys
import time
import webbrowser
import threading

# ── 路径设置 ─────────────────────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
for _p in (PROJECT_ROOT, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from server.app import create_app, get_model

PORT = 8000
URL = f"http://localhost:{PORT}/viewer"


def open_browser():
    """延迟打开浏览器（等待服务器启动）。"""
    time.sleep(1.5)
    webbrowser.open(URL)


def main():
    print("=" * 55)
    print("  牙齿 3D 分割系统")
    print("=" * 55)
    print(f"  项目根目录: {PROJECT_ROOT}")
    print(f"  查看器地址: {URL}")
    print(f"  按 Ctrl+C 停止服务器")
    print("=" * 55)

    # 预加载模型（上下颌各一份，缺哪个就只提示哪个）
    print("\n[*] 正在加载模型（上下颌各一份，首次可能较慢）...")
    missing = []
    for jaw in ("lower", "upper"):
        try:
            get_model(jaw)
        except FileNotFoundError as e:
            missing.append(jaw)
            print(f"[WARN] {jaw} 模型未找到: {e}")
    if len(missing) == 2:
        print("[ERROR] 上下颌权重都不存在，无法启动。")
        print("请把 *_unet_best.pth 放到 models/finetuned/ 下")
        sys.exit(1)
    if missing:
        print(f"[WARN] 缺少 {', '.join(missing)} 权重："
              f"选择该颌上传会返回加载失败。")
    print("[OK] 模型加载完成!\n")

    # 创建应用
    app = create_app()

    # 后台打开浏览器
    threading.Thread(target=open_browser, daemon=True).start()

    # 启动服务器
    try:
        app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False)
    except KeyboardInterrupt:
        print("\n[*] 服务器已停止")


if __name__ == "__main__":
    main()