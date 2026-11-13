"""
M1 独立浏览器验收服务（仅测试用，不是产品服务）。

安全约束（用户 2026-11-08 M1 要求 B-2 / B-3）：
  - 只监听 127.0.0.1，不监听 0.0.0.0，不暴露局域网/公网。
  - 只服务两个白名单目录：src/ui/v5/ 与 m1_evidence/assets/。
  - 不导入/不启动产品的 app.py、run.py，不连接任何数据库，
    不读取 output/、data/raw/、tasks.jsonl、plans/ 或任何病例数据。
  - 不修改任何业务代码。

运行：
  <venv-python> docs/migration/v4_to_v5/m1_evidence/serve_test.py --port 8099

访问：
  http://127.0.0.1:8099/v5/pages/viewer.html?manifest=/test-assets/manifest.json
"""
from __future__ import annotations

import argparse
import mimetypes
import sys
from pathlib import Path

from flask import Flask, abort, jsonify, send_from_directory

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]                      # -> worktree root
UI_V5 = REPO / "src" / "ui" / "v5"
ASSETS = HERE / "assets"

for ext, mime in {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".glb": "model/gltf-binary",
    ".stl": "application/octet-stream",
    ".obj": "text/plain; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
}.items():
    mimetypes.add_type(mime.split(";")[0], ext)

app = Flask(__name__, static_folder=None)


@app.after_request
def no_store(resp):
    # 验收要求：刷新后重新真实加载，状态不得来自缓存伪造。
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    resp.headers["X-RE0-M1-Test-Server"] = "isolated"
    return resp


@app.route("/favicon.ico")
def favicon():
    # 避免浏览器自动请求产生 404 噪声，干扰「无 JS 异常 / 无网络失败」断言。
    return ("", 204)


@app.route("/")
def index():
    return "RE.0 M1 isolated viewer test server (127.0.0.1 only)"


@app.route("/v5/<path:filename>")
def v5_static(filename):
    # send_from_directory 自带路径规范化与根目录约束
    target = (UI_V5 / filename).resolve()
    if not str(target).startswith(str(UI_V5.resolve())):
        abort(403)
    return send_from_directory(UI_V5, filename)


@app.route("/api/v5/<path:rest>", methods=["GET", "POST", "PUT", "DELETE"])
def business_api_stub(rest):
    # M1 只验收三维视口，不提供任何业务 API。明确返回 501 且 ok=false，
    # 前端会如实显示「服务不可达/降级」，绝不返回伪造的成功数据。
    return jsonify({
        "ok": False,
        "error": "M1 isolated viewer test server does not provide business API",
        "scope": "viewport-only",
        "requested": "/" + rest,
    }), 501


@app.route("/test-assets/<path:filename>")
def test_assets(filename):
    target = (ASSETS / filename).resolve()
    if not str(target).startswith(str(ASSETS.resolve())):
        abort(403)
    return send_from_directory(ASSETS, filename)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8099)
    args = ap.parse_args()
    if not UI_V5.is_dir() or not ASSETS.is_dir():
        print(f"ERROR UI_V5={UI_V5} exists={UI_V5.is_dir()} ASSETS={ASSETS} exists={ASSETS.is_dir()}")
        return 1
    print(f"[M1-TEST] UI_V5   = {UI_V5}", flush=True)
    print(f"[M1-TEST] ASSETS  = {ASSETS}", flush=True)
    print(f"[M1-TEST] binding = 127.0.0.1:{args.port} (loopback only)", flush=True)
    app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False, threaded=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
