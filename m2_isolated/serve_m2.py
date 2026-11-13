"""M2 独立浏览器验收服务（仅测试，非生产入口）。

只监听 127.0.0.1:8100；只服务 M1 前端静态目录与 M2 隔离资产目录；
业务 API 明确返回 501 + ok:false（前端如实降级，不伪造成功）。

运行： <venv-python> m2_isolated/serve_m2.py
访问： http://127.0.0.1:8100/v5/pages/viewer.html?manifest=/m2-assets/viewport_manifest.json
"""
from __future__ import annotations

import mimetypes
import sys
from pathlib import Path

from flask import Flask, abort, jsonify, send_from_directory

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
UI_V5 = REPO / "src" / "ui" / "v5"
ASSETS = HERE / "assets"
PORT = 8100

for ext, mime in {
    ".js": "text/javascript", ".mjs": "text/javascript",
    ".json": "application/json", ".glb": "model/gltf-binary",
    ".stl": "application/octet-stream", ".obj": "text/plain",
    ".css": "text/css", ".html": "text/html",
}.items():
    mimetypes.add_type(mime, ext)

app = Flask(__name__, static_folder=None)


@app.after_request
def no_store(resp):
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    resp.headers["X-RE0-M2-Test-Server"] = "isolated"
    return resp


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


@app.route("/")
def index():
    return "RE.0 M2 isolated test server (127.0.0.1 only)"


@app.route("/v5/<path:filename>")
def v5_static(filename):
    target = (UI_V5 / filename).resolve()
    if not str(target).startswith(str(UI_V5.resolve())):
        abort(403)
    return send_from_directory(UI_V5, filename)


@app.route("/m2-assets/<path:filename>")
def m2_assets(filename):
    target = (ASSETS / filename).resolve()
    if not str(target).startswith(str(ASSETS.resolve())):
        abort(403)
    return send_from_directory(ASSETS, filename)


@app.route("/api/v5/<path:rest>", methods=["GET", "POST", "PUT", "DELETE"])
def business_api_stub(rest):
    return jsonify({
        "ok": False,
        "error": "M2 isolated test server does not provide business API",
        "scope": "viewport-manifest-contract-only",
        "requested": "/" + rest,
    }), 501


def main() -> int:
    if not UI_V5.is_dir() or not ASSETS.is_dir():
        print(f"ERROR UI_V5={UI_V5.exists()} ASSETS={ASSETS.exists()}")
        return 1
    print(f"[M2-TEST] UI_V5  = {UI_V5}", flush=True)
    print(f"[M2-TEST] ASSETS = {ASSETS}", flush=True)
    print(f"[M2-TEST] binding = 127.0.0.1:{PORT} (loopback only)", flush=True)
    app.run(host="127.0.0.1", port=PORT, debug=False,
            use_reloader=False, threaded=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
