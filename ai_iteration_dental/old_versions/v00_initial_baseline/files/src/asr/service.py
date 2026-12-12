# -*- coding: utf-8 -*-
"""RE0-SYSTEM-WIDE-AUDIT-001 P3 —— 本地 ASR 服务（sherpa-onnx Paraformer-zh int8）。

架构沿袭被移除的旧 Voice Provider 的进程纪律（独立进程 / stdlib ThreadingHTTPServer /
失败不阻断主链路），但只做「语音转文字」一件事；不建第二套 Agent，
识别文本一律交回既有 V5 对话链路（浏览器录音 → 本服务 → Flask 代理 → 对话台输入框）。

启动（独立 venv，不污染主环境）：
    D:\\RE.0_asr\\.venv\\Scripts\\python.exe src/asr/service.py
环境变量：
    RE0_ASR_PORT      监听端口（默认 8021）
    RE0_ASR_MODEL     模型目录（默认 D:\\RE.0_asr\\models\\sherpa-onnx-paraformer-zh-2023-03-28）
端点：
    GET  /health     → {"ok": true, "model": ..., "loaded": bool}
    POST /transcribe → body=audio/wav 原始字节（16-bit PCM；采样率任意，内部重采样 16k）
                     → {"ok": true, "text": "...", "duration_ms": ...}
约束：
    - 纯 CPU / 纯 stdlib HTTP；无 GPU、无第三方 web 框架；
    - 单 worker 串行（ASR 模型非线程安全，队列语义与旧 Provider 一致）；
    - 懒加载：/health 不加载模型（主服务探活零负担），首次 /transcribe 才加载；
    - 不落盘音频（内存消费，不留用户语音副本）。
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("RE0_ASR_PORT", "8021"))
MODEL_DIR = os.environ.get(
    "RE0_ASR_MODEL",
    r"D:\RE.0_asr\models\sherpa-onnx-paraformer-zh-2023-03-28")

_lock = threading.Lock()          # 模型加载 + 推理串行化
_recognizer = None                # 懒加载的 OfflineRecognizer


def _load_recognizer():
    """懒加载 Paraformer int8（首次转录时执行；失败抛异常由调用方转 503）。"""
    global _recognizer
    if _recognizer is not None:
        return _recognizer
    import sherpa_onnx

    model = os.path.join(MODEL_DIR, "model.int8.onnx")
    tokens = os.path.join(MODEL_DIR, "tokens.txt")
    if not (os.path.isfile(model) and os.path.isfile(tokens)):
        raise FileNotFoundError(f"模型不完整：{MODEL_DIR}（需 model.int8.onnx + tokens.txt）")
    # sherpa-onnx>=2.0：工厂方法构造（构造函数不再接受 config 位置参数）
    _recognizer = sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=model,
        tokens=tokens,
        num_threads=2,
        provider="cpu",
    )
    return _recognizer


def _read_wav_to_float(data: bytes):
    """解析 16-bit PCM wav 字节 → (samples[int16 交错], sample_rate)。多声道取第一声道。"""
    with wave.open(io.BytesIO(data), "rb") as w:
        rate = w.getframerate()
        channels = w.getnchannels()
        width = w.getsampwidth()
        frames = w.readframes(w.getnframes())
    if width != 2:
        raise ValueError(f"仅支持 16-bit PCM wav（收到 sampwidth={width}）")
    import array
    a = array.array("h")
    a.frombytes(frames)
    if channels > 1:
        a = a[::channels]
    return a, rate


def transcribe(data: bytes) -> dict:
    """单条转写：懒加载 → 重采样 → 解码。永不写盘。"""
    t0 = time.time()
    rec = _load_recognizer()
    samples, rate = _read_wav_to_float(data)
    if not len(samples):
        return {"ok": False, "error": "empty-audio", "text": ""}
    with _lock:
        import numpy as np  # sherpa-onnx 自带 numpy 依赖
        if rate != 16000:
            # 线性插值重采样到 16k（录音频源为语音，精度足够；避免引入 soxr/scipy）
            x = np.asarray(samples, dtype=np.float32)
            n_out = max(1, int(len(x) * 16000.0 / rate))
            idx = np.clip(np.linspace(0, len(x) - 1, n_out), 0, len(x) - 1)
            x = np.interp(idx, np.arange(len(x)), x).astype(np.float32)
        else:
            x = np.asarray(samples, dtype=np.float32)
        s = rec.create_stream()
        s.accept_waveform(16000, x)
        rec.decode_stream(s)
        text = (s.result.text or "").strip()
    return {"ok": True, "text": text,
            "duration_ms": round((time.time() - t0) * 1000, 1)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # 静默默认访问日志（保留错误日志）
        pass

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            loaded = _recognizer is not None
            return self._json(200, {"ok": True, "loaded": loaded,
                                    "model": os.path.basename(MODEL_DIR),
                                    "port": PORT})
        return self._json(404, {"ok": False, "error": "not-found"})

    def do_POST(self):
        if self.path != "/transcribe":
            return self._json(404, {"ok": False, "error": "not-found"})
        try:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0 or length > 32 * 1024 * 1024:
                return self._json(400, {"ok": False, "error": "bad-length"})
            data = self.rfile.read(length)
            return self._json(200, transcribe(data))
        except FileNotFoundError as e:
            return self._json(503, {"ok": False, "error": f"model-missing: {e}"})
        except Exception as e:  # noqa: BLE001 —— 服务契约：错误转结构化响应
            return self._json(500, {"ok": False, "error": str(e)[:200]})


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"[ASR] sherpa-onnx service on http://127.0.0.1:{PORT}")
    print(f"[ASR] model: {MODEL_DIR}（首次转录时懒加载）")
    server.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
