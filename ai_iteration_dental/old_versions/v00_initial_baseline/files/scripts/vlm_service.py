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

# P0-B（RE.0 P2）：分配器配置必须先于任何 torch/CUDA 初始化（本模块顶部
# 的 qwen2vl 导入会拉起 torch）。expandable_segments 缓解长期驻留服务的
# reserved 膨胀（M1 实测 4B 服务 lifetime reserved 曾远超权重体积；
# 2B 服务 2026-11-17 实测 reserved 13220MB / allocated 1463MB）。
# 用户显式设置的值永远优先（setdefault 只兜底）。
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

from src.agent.vlm.qwen2vl import (  # noqa: E402
    Qwen2VLClient, describe, resolve_quantize)
# RE0-GPU-GOVERNANCE M4：FairGate（纯标准库）替代裸锁 FIFO 争抢——
# 序列化语义不变（同一时刻仍一个持锁者），但等待者按优先级放行、支持排队超时，
# 且排队/等待指标可在 /metrics 观察。任何导入失败直接崩溃等价于旧版本不可用（同风险级）。
from src.gpu.config import DEFAULT_PRIORITY, QUEUE_TIMEOUT_S  # noqa: E402
from src.gpu.scheduler import FairGate  # noqa: E402

_MAX_BODY_BYTES = 32 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    client: Qwen2VLClient | None = None
    gate = FairGate("vlm")
    lock = threading.Lock()   # 兼容别名：真实互斥已由 gate 承担（序列化语义一致）
    started_at: float = 0.0
    request_count: int = 0
    default_max_pixels: int | None = None
    default_max_new_tokens: int = 512
    quantize_mode: str = "auto"
    # P0-B 空闲释放：最后一次 /generate 的时间与「本空闲段是否已释放」标记。
    last_generate_ts: float = 0.0
    _idle_released: bool = False
    idle_release_stats: dict = {"count": 0, "last_freed_mb": 0, "last_at": 0.0}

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
        if self.path == "/metrics":
            # RE0-GPU-GOVERNANCE M4：进程内治理指标（排队/等待/显存自报）。只读，失败降级。
            payload = {"ok": True, "gate": self.gate.stats(),
                       "uptime_s": round(time.time() - self.started_at, 1),
                       "requests": self.request_count,
                       "idle_release": dict(Handler.idle_release_stats)}
            try:
                import torch
                if self.client is not None and torch.cuda.is_available():
                    payload["cuda"] = {
                        "allocated_mb": round(torch.cuda.memory_allocated() / 1048576),
                        "reserved_mb": round(torch.cuda.memory_reserved() / 1048576),
                        "peak_allocated_mb": round(torch.cuda.max_memory_allocated() / 1048576),
                    }
            except Exception:  # noqa: BLE001 —— torch 不可用时该字段缺省
                pass
            self._send(200, payload)
            return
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
            # 反退化解码参数（可选）：小参数模型在长 JSON 模板上会复读同一批
            # 键，贪婪解码下会一直吐到 max_new_tokens。缺省 None = 不加约束，
            # 与历史行为完全一致。
            repetition_penalty = payload.get("repetition_penalty")
            repetition_penalty = (float(repetition_penalty)
                                  if repetition_penalty is not None else None)
            no_repeat_ngram_size = payload.get("no_repeat_ngram_size")
            no_repeat_ngram_size = (int(no_repeat_ngram_size)
                                    if no_repeat_ngram_size is not None else None)
            # RE0-GPU-GOVERNANCE M4：可选优先级（P0 医学 40 / P1 医学用户 30 /
            # P2 用户交互 20 / P3 后台辅助 10 / P4 预热 5）。缺省 P2，
            # 旧调用方（不带该字段）行为与原先完全一致。
            priority = int(payload.get("priority", DEFAULT_PRIORITY))
            priority = max(0, min(99, priority))
        except (ValueError, TypeError, UnicodeDecodeError,
                json.JSONDecodeError) as exc:
            self._error(400, exc)
            return
        except Exception as exc:  # noqa: BLE001
            self._error(500, exc)
            return

        started = time.time()
        token = self.gate.acquire(priority=priority, label="generate",
                                  timeout_s=QUEUE_TIMEOUT_S)
        if token is None:
            # 排队超时：结构化返回，调用方可重试/降级；不再无限挂起占用线程
            self._send(503, {"ok": False, "error": "gpu queue timeout",
                             "error_type": "GPU_QUEUE_TIMEOUT",
                             "gate": self.gate.stats()})
            return
        # P0-B 空闲释放：新请求进入即刷新空闲计时并复位释放标记
        Handler.last_generate_ts = time.time()
        Handler._idle_released = False
        try:
            if json_mode:
                result = self.client.generate_json(
                    messages, max_new_tokens=max_new_tokens,
                    max_pixels=max_pixels)
                self._send(200, {"ok": True, "payload": result})
            else:
                # 解码抑制参数只在客户端**显式**给出时才转发。
                # 无条件传 None 会让所有未声明这两个关键字的历史 client
                # （测试替身、第三方封装、旧版 http_client）在 **kwargs 上
                # 直接 TypeError → 500，属于对调用方的向后不兼容退化。
                extra = {}
                if repetition_penalty is not None:
                    extra["repetition_penalty"] = repetition_penalty
                if no_repeat_ngram_size is not None:
                    extra["no_repeat_ngram_size"] = no_repeat_ngram_size
                text = self.client.generate(
                    messages, max_new_tokens=max_new_tokens,
                    do_sample=do_sample,
                    temperature=temperature, top_p=top_p,
                    max_pixels=max_pixels, **extra)
                self._send(200, {"ok": True, "text": text})
            Handler.request_count += 1
            print(f"[VLM] generate json={int(json_mode)} "
                  f"max_new_tokens={max_new_tokens} pri={priority} "
                  f"queue_wait={self.gate.stats().get('last_wait_s', 0):.2f}s "
                  f"max_pixels={max_pixels or self.default_max_pixels or 'none'} "
                  f"耗时 {time.time() - started:.2f}s", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[VLM] generate 失败 {type(exc).__name__}: {exc}",
                  flush=True)
            # RE0-GPU-GOVERNANCE M7：CUDA OOM 结构化上报（不再与普通错误混流）
            if "out of memory" in f"{type(exc).__name__}: {exc}".lower():
                try:
                    import torch
                    free_mb = round((torch.cuda.mem_get_info()[0]) / 1048576) \
                        if torch.cuda.is_available() else None
                except Exception:  # noqa: BLE001
                    free_mb = None
                self._send(503, {"ok": False,
                                 "error": f"CUDA OOM: {exc}",
                                 "error_type": "CUDA_OUT_OF_MEMORY",
                                 "gpu_oom": True, "free_mb_hint": free_mb,
                                 "policy": "max-one-retry; unload idle models first"})
                return
            self._error(500, exc)
        finally:
            self.gate.release(token)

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


def _idle_release_tick(idle_s: float) -> float | None:
    """P0-B：单次空闲释放检查（循环体抽出以便直接单测）。

    条件全部满足才执行 torch.cuda.empty_cache()：gate 空闲、本空闲段
    未释放过、空闲时长 ≥ idle_s、CUDA 可用。返回本次回收的 MB；未触发
    返回 None。任何异常不外抛（服务稳定优先），并把段标记置位防止
    异常后高频重试。
    """
    try:
        stats = Handler.gate.stats()
        if stats.get("busy") or stats.get("waiting"):
            return None
        if Handler._idle_released:
            return None
        idle_for = time.time() - Handler.last_generate_ts
        if idle_for < idle_s:
            return None
        import torch
        if not torch.cuda.is_available():
            return None
        before = torch.cuda.memory_reserved() / 1048576
        torch.cuda.empty_cache()
        after = torch.cuda.memory_reserved() / 1048576
        freed = round(before - after, 1)
        Handler._idle_released = True
        Handler.idle_release_stats.update({
            "count": Handler.idle_release_stats["count"] + 1,
            "last_freed_mb": freed,
            "last_at": round(time.time(), 1)})
        print(f"[VLM] 空闲释放：reserved {before:.0f}MB → {after:.0f}MB"
              f"（回收 {freed}MB，空闲 {idle_for:.0f}s）", flush=True)
        return freed
    except Exception as exc:  # noqa: BLE001 —— 释放失败不影响服务
        print(f"[VLM] 空闲释放失败 {type(exc).__name__}: {exc}", flush=True)
        Handler._idle_released = True   # 防止异常后高频重试
        return None


def _start_idle_releaser(idle_s: int) -> threading.Thread | None:
    """P0-B：空闲超时释放 PyTorch 缓存分配器持有的显存。

    为什么：M2 否决的是「每请求清缓存」（重复分配开销+碎片加剧）；
    本机制是**空闲期一次性释放**——服务无请求达到 idle_s 秒且 gate
    空闲时才 empty_cache()，把缓存分配器长期驻留的 reserved（2026-11-17
    实测 13220MB，远超 allocated 1463MB，经 WDDM 溢出推高系统显存水位）
    归还给驱动。下一个请求到来时按需重新分配（首次延迟为分配成本，
    空闲 ≥2 分钟后才可能发生，对交互无感）。RE0_VLM_IDLE_RELEASE_S=0 关闭。
    """
    if idle_s <= 0:
        print(f"[VLM] 空闲释放：关闭（RE0_VLM_IDLE_RELEASE_S={idle_s}）",
              flush=True)
        return None
    Handler.last_generate_ts = time.time()

    def _loop() -> None:
        while True:
            time.sleep(15)
            _idle_release_tick(idle_s)

    thread = threading.Thread(target=_loop, name="vlm-idle-release",
                              daemon=True)
    thread.start()
    print(f"[VLM] 空闲释放：已启用（阈值 {idle_s}s，检查间隔 15s）",
          flush=True)
    return thread


def main() -> int:
    # P0-B：空闲释放阈值。直接 int 解析以保留 0=关闭 语义（_env_int 会把
    # ≤0 折叠成 None，与本开关契约冲突）。
    try:
        _idle_default = int(os.environ.get("RE0_VLM_IDLE_RELEASE_S", "120"))
    except ValueError:
        _idle_default = 120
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
    parser.add_argument(
        "--idle-release", type=int, default=_idle_default,
        help="空闲 N 秒后释放缓存分配器显存（默认 120；0=关闭）")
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
    _start_idle_releaser(args.idle_release)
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
