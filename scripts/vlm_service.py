"""独立 VLM 服务（在 Day 1 的 spike venv 里启动）。

主服务（项目 .venv）通过 HTTP 调这里，避免主服务承担 transformers/torch 依赖。
**HTTP 契约保持不变**：`/generate` 的请求/响应字段与 `HttpVLMClient` 完全兼容，
`/health` 在原有字段基础上追加模型元数据。

用法：
    D:\\RE.0_vlm_spike\\.venv\\Scripts\\python.exe scripts\\vlm_service.py
    ... --port 8010 --model D:\\models\\Qwen3-VL-4B-Instruct

环境变量（run.py 会自动继承给子进程）：
    RE0_VLM_MODEL       权重目录
    RE0_VLM_QUANTIZE    auto（默认，>6GiB 自动 NF4） / 1 / 0
    RE0_VLM_PORT        默认 8010
    RE0_VLM_MAX_PIXELS  可选，请求未指定时使用的图片像素上限

接口：
    GET  /health                 模型未加载 503，就绪 200（含完整元数据）
    GET  /model                  只读模型配置（不额外占显存）
    POST /generate               {"messages":[...], "max_new_tokens":512,
                                  "json_mode":false, "do_sample":false,
                                  "temperature":null, "top_p":null,
                                  "max_pixels":null}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.agent.vlm.qwen2vl import (  # noqa: E402
    Qwen2VLClient, describe, resolve_quantize)

_MAX_BODY_BYTES = 32 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    client: Qwen2VLClient | None = None
    lock = threading.Lock()
    started_at: float = 0.0
    request_count: int = 0
    default_max_pixels: int | None = None
    default_max_new_tokens: int = 512
    quantize_mode: str = "auto"

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, exc: Exception | str) -> None:
        detail = str(exc)
        error_type = type(exc).__name__ if isinstance(exc, Exception) else "Error"
        self._send(status, {"ok": False, "error": detail,
                            "error_type": error_type})

    def do_GET(self):  # noqa: N802
        if self.path in ("/health", "/model"):
            if self.client is None:
                self._send(503, {"ok": False, "error": "model not loaded"})
                return
            info = self.client.info
            payload = {
                "ok": True,
                "model_path": info["model_path"],
                "device": info["device"],
                "device_name": info["device_name"],
            }
            if self.path == "/health":
                try:
                    static = describe(self.client.model_path,
                                      self.quantize_mode)
                except Exception as exc:  # noqa: BLE001
                    static = {"error": f"{type(exc).__name__}: {exc}"}
                payload.update({
                    "model": info,
                    "weights": static,
                    "config": {
                        "port": self.server.server_address[1],
                        "default_max_pixels": self.default_max_pixels,
                        "default_max_new_tokens": self.default_max_new_tokens,
                        "quantize_mode": self.quantize_mode,
                    },
                    "uptime_s": round(time.time() - self.started_at, 1),
                    "requests": self.request_count,
                })
            else:
                payload["model"] = info
            self._send(200, payload)
            return
        self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):  # noqa: N802
        if self.path != "/generate":
            self._send(404, {"ok": False, "error": "not found"})
            return
        if self.client is None:
            self._send(503, {"ok": False, "error": "model not loaded"})
            return
        try:
            raw_length = self.headers.get("Content-Length", "0")
            length = int(raw_length)
            if length <= 0 or length > _MAX_BODY_BYTES:
                raise ValueError(
                    f"Content-Length 非法或超过 {_MAX_BODY_BYTES} 字节")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("请求体必须是 JSON 对象")
            messages = payload.get("messages")
            if not isinstance(messages, list) or not messages:
                raise ValueError("messages 必须是非空数组")
            max_new_tokens = int(payload.get(
                "max_new_tokens", self.default_max_new_tokens))
            if max_new_tokens <= 0 or max_new_tokens > 8192:
                raise ValueError("max_new_tokens 必须在 1..8192 之间")
            json_mode = bool(payload.get("json_mode", False))
            do_sample = bool(payload.get("do_sample", False))
            temperature = payload.get("temperature")
            top_p = payload.get("top_p")
            max_pixels = payload.get("max_pixels")
            max_pixels = int(max_pixels) if max_pixels else None
        except (ValueError, TypeError, UnicodeDecodeError,
                json.JSONDecodeError) as exc:
            self._error(400, exc)
            return
        except Exception as exc:  # noqa: BLE001
            self._error(500, exc)
            return

        started = time.time()
        try:
            with self.lock:
                if json_mode:
                    result = self.client.generate_json(
                        messages, max_new_tokens=max_new_tokens,
                        max_pixels=max_pixels)
                    self._send(200, {"ok": True, "payload": result})
                else:
                    text = self.client.generate(
                        messages, max_new_tokens=max_new_tokens,
                        do_sample=do_sample,
                        temperature=temperature, top_p=top_p,
                        max_pixels=max_pixels)
                    self._send(200, {"ok": True, "text": text})
            Handler.request_count += 1
            print(f"[VLM] generate json={int(json_mode)} "
                  f"max_new_tokens={max_new_tokens} "
                  f"max_pixels={max_pixels or self.default_max_pixels or 'none'} "
                  f"耗时 {time.time() - started:.2f}s", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[VLM] generate 失败 {type(exc).__name__}: {exc}",
                  flush=True)
            self._error(500, exc)

    def log_message(self, fmt, *args):  # noqa: A003
        print(f"[VLM] {fmt % args}", flush=True)


def _env_int(name: str) -> int | None:
    raw = os.environ.get(name)
    if not raw:
        return None
    try:
        value = int(raw)
        return value if value > 0 else None
    except ValueError:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Qwen2-VL / Qwen3-VL 独立服务（HTTP 契约兼容 HttpVLMClient）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int,
                        default=int(os.environ.get("RE0_VLM_PORT", "8010")))
    parser.add_argument("--model", default=os.environ.get("RE0_VLM_MODEL"))
    parser.add_argument(
        "--quantize", default=os.environ.get("RE0_VLM_QUANTIZE", "auto"),
        help="auto（默认，权重 >6GiB 自动 NF4）/ 1 / 0 / true / false")
    parser.add_argument(
        "--max-pixels", type=int, default=_env_int("RE0_VLM_MAX_PIXELS"),
        help="请求未指定 max_pixels 时使用的上限；默认不限制")
    parser.add_argument("--max-new-tokens", type=int, default=512)
    args = parser.parse_args()

    try:
        resolved = describe(args.model, args.quantize)
        print(f"[VLM] 目标模型 : {resolved['model_path']}", flush=True)
        print(f"[VLM] 架构     : {resolved['model_type']} / "
              f"{resolved['architectures']}", flush=True)
        print(f"[VLM] 权重体积 : {resolved['weight_gb']} GB", flush=True)
        print(f"[VLM] 量化模式 : {resolved['quantize_mode']} → "
              f"NF4={'开' if resolved['quantize_requested'] else '关'}",
              flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"[VLM] 模型自检失败：{type(exc).__name__}: {exc}", flush=True)
        return 2

    print("[VLM] 加载模型中 ...", flush=True)
    try:
        client = Qwen2VLClient(
            args.model,
            quantize=args.quantize,
            max_new_tokens=args.max_new_tokens,
            default_max_pixels=args.max_pixels)
    except Exception as exc:  # noqa: BLE001
        print(f"[VLM] 模型加载失败：{type(exc).__name__}: {exc}", flush=True)
        return 3

    Handler.client = client
    Handler.started_at = time.time()
    Handler.default_max_pixels = args.max_pixels
    Handler.default_max_new_tokens = args.max_new_tokens
    Handler.quantize_mode = str(args.quantize)
    info = client.info
    print(f"[VLM] 模型就绪  : {info['model_class']} | "
          f"quantize={info['quantize']} | {info['device_name']} | "
          f"显存 {info['vram_allocated_gb']} GB", flush=True)

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"[VLM] 服务地址  : http://{args.host}:{args.port}  "
          f"(/health /model /generate)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        client.unload()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
