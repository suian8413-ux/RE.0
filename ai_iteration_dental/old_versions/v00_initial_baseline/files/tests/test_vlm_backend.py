"""路径 A 后端测试：模型识别 / NF4 开关 / HTTP 接口契约。

自包含，不依赖真实权重、不加载 torch、不占显存。
运行：
    python tests/test_vlm_backend.py
"""
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))

from src.agent.vlm import qwen2vl  # noqa: E402
from src.agent.vlm.client import VLMUnavailable  # noqa: E402
from src.agent.vlm.evaluator import QCEvaluator  # noqa: E402

_PASSED = []
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def check(name, condition):
    assert condition, f"FAILED: {name}"
    _PASSED.append(name)
    print(f"  [ok] {name}")


def make_fake_model(tmp: Path, model_type="qwen3_vl", size=2048) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "config.json").write_text(json.dumps({
        "model_type": model_type,
        "architectures": ["Qwen3VLForConditionalGeneration"],
        "torch_dtype": "bfloat16",
    }), encoding="utf-8")
    (tmp / "model.safetensors").write_bytes(b"\0" * size)
    return tmp


def test_config_layer():
    print("\n[1] 模型识别与量化开关")
    with tempfile.TemporaryDirectory() as td:
        fake = make_fake_model(Path(td) / "Qwen3-VL-4B-Instruct")
        os.environ["RE0_VLM_MODEL"] = str(fake)

        check("路径解析命中 RE0_VLM_MODEL",
              qwen2vl.resolve_model_path() == fake)
        check("model_type 从 config.json 读取",
              qwen2vl.model_type_of() == "qwen3_vl")
        check("权重体积统计", qwen2vl.weight_bytes_of() == 2048)

        check("auto：小权重不量化",
              qwen2vl.resolve_quantize("auto") is False)
        check("强制开：1 / true",
              qwen2vl.resolve_quantize("1") is True
              and qwen2vl.resolve_quantize("true") is True)
        check("强制关：0 / false",
              qwen2vl.resolve_quantize("0") is False
              and qwen2vl.resolve_quantize("false") is False)
        check("布尔值也支持",
              qwen2vl.resolve_quantize(True) is True
              and qwen2vl.resolve_quantize(False) is False)

        try:
            qwen2vl.resolve_quantize("maybe")
            raise AssertionError("非法量化取值应抛异常")
        except VLMUnavailable:
            check("非法取值给出明确异常", True)

        info = qwen2vl.describe()
        check("describe 字段完整",
              info["model_type"] == "qwen3_vl"
              and info["weight_gb"] >= 0
              and "quantize_mode" in info)

        original = qwen2vl.weight_bytes_of
        qwen2vl.weight_bytes_of = lambda path=None: 9 * 1024**3
        try:
            check("auto：>6GiB 自动启用 NF4",
                  qwen2vl.resolve_quantize("auto") is True)
        finally:
            qwen2vl.weight_bytes_of = original

        check("qwen3_vl 映射到正确类名",
              qwen2vl._ARCH_CLASSES["qwen3_vl"]
              == "Qwen3VLForConditionalGeneration")
        check("qwen2_vl 映射到现役类名",
              qwen2vl._ARCH_CLASSES["qwen2_vl"]
              == "Qwen2VLForConditionalGeneration")
        check("视觉塔在量化跳过列表里",
              "visual" in qwen2vl._SKIP_QUANT_MODULES)
        os.environ.pop("RE0_VLM_MODEL", None)

    print("\n[2] 默认模型与 4B 回退")
    # P1 迁移后口径（DSH 接管 T1 校正）：默认为 2B，4B 退居 env 级回退。
    # 旧断言写反了方向（当年默认是 4B），自 a1954c7「4B-NF4 默认后端」起固化，
    # 迁移后必然失败——这里按现役实现重写，仍逐项检验解析/量化/回退链。
    default = Path(qwen2vl._DEFAULT_MODEL)
    fallback = Path(qwen2vl._FALLBACK_MODEL)
    os.environ.pop("RE0_VLM_MODEL", None)
    os.environ.pop("RE0_VLM_QUANTIZE", None)
    if default.is_dir():
        check("默认解析到 2B 权重目录",
              qwen2vl.resolve_model_path() == default)
        check("默认识别为 qwen2_vl",
              qwen2vl.model_type_of() == "qwen2_vl")
        # 2B 权重 4.11GiB 已越过 4GiB auto 阈值，故 auto 必开 NF4（实测常驻 1420MB）。
        check("默认自动启用 NF4（2B 亦超 4GiB 阈值）",
              qwen2vl.resolve_quantize() is True)
        check("显式关量化可让 2B 走 bf16",
              qwen2vl.resolve_quantize("0") is False)
    else:
        print("  [skip] 2B 权重不在本机")
    if fallback.is_dir():
        os.environ["RE0_VLM_MODEL"] = str(fallback)
        check("显式指定 4B 时识别为 qwen3_vl",
              qwen2vl.model_type_of() == "qwen3_vl")
        check("显式指定 4B 时同样自动 NF4",
              qwen2vl.resolve_quantize() is True)
        os.environ.pop("RE0_VLM_MODEL", None)
        original = qwen2vl._CANDIDATES
        qwen2vl._CANDIDATES = [c for c in original
                               if "Qwen2-VL-2B-Instruct" not in c]
        try:
            check("2B 缺失时自动回退 4B",
                  qwen2vl.resolve_model_path() == fallback)
            check("回退后仍自动量化",
                  qwen2vl.resolve_quantize() is True)
        finally:
            qwen2vl._CANDIDATES = original
    else:
        print("  [skip] 4B 权重不在本机")


class FakeClient:
    def __init__(self, model_path):
        self.model_path = Path(model_path)
        self.device = "cuda"
        self.device_name = "Fake GPU"
        self.calls = []

    @property
    def info(self):
        return {
            "model_path": str(self.model_path),
            "model_type": "qwen3_vl",
            "model_class": "Qwen3VLForConditionalGeneration",
            "quantize": True,
            "quantize_mode": "auto",
            "device": "cuda",
            "device_name": "Fake GPU",
            "dtype": "bfloat16",
            "default_max_pixels": None,
            "vram_allocated_gb": 3.5,
            "transformers": "5.20.2",
        }

    def generate(self, messages, max_new_tokens=512, do_sample=False,
                 temperature=None, top_p=None, max_pixels=None):
        self.calls.append(("text", max_new_tokens, max_pixels))
        return "你好"

    def generate_json(self, messages, max_new_tokens=512, max_pixels=None):
        self.calls.append(("json", max_new_tokens, max_pixels))
        return {"action": "answer", "confidence": 0.9}

    def unload(self):
        pass


def load_service_module():
    path = _ROOT / "scripts" / "vlm_service.py"
    spec = importlib.util.spec_from_file_location("vlm_service_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_http_contract():
    print("\n[3] HTTP 接口契约（FakeClient，不加载模型）")
    svc = load_service_module()
    with tempfile.TemporaryDirectory() as td:
        fake_model = make_fake_model(Path(td) / "Qwen3-VL-4B-Instruct")
        os.environ["RE0_VLM_MODEL"] = str(fake_model)
        client = FakeClient(fake_model)
        svc.Handler.client = client
        svc.Handler.started_at = time.time()
        svc.Handler.request_count = 0
        svc.Handler.default_max_pixels = None
        svc.Handler.default_max_new_tokens = 512
        svc.Handler.quantize_mode = "auto"

        server = ThreadingHTTPServer(("127.0.0.1", 0), svc.Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"
        try:
            def get(path):
                with _OPENER.open(base + path, timeout=5) as r:
                    return r.status, json.loads(r.read().decode("utf-8"))

            def post(payload):
                req = urllib.request.Request(
                    base + "/generate",
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json"}, method="POST")
                try:
                    with _OPENER.open(req, timeout=5) as r:
                        return r.status, json.loads(r.read().decode("utf-8"))
                except urllib.error.HTTPError as exc:
                    return exc.code, json.loads(exc.read().decode("utf-8"))

            status, health = get("/health")
            check("/health 200 + 旧字段保持",
                  status == 200 and health["ok"] is True
                  and health["model_path"] == str(fake_model)
                  and health["device"] == "cuda"
                  and health["device_name"] == "Fake GPU")
            check("/health 新增模型元数据",
                  health["model"]["quantize"] is True
                  and health["model"]["model_type"] == "qwen3_vl"
                  and "config" in health and "uptime_s" in health)

            status, model = get("/model")
            check("/model 可用", status == 200 and model["ok"] is True)

            status, body = post({
                "messages": [{"role": "user", "content": "hi"}],
                "max_new_tokens": 32, "json_mode": False})
            check("/generate 文本模式契约",
                  status == 200 and body == {"ok": True, "text": "你好"})
            check("文本模式参数透传", client.calls[-1][1] == 32)

            status, body = post({
                "messages": [{"role": "user", "content": "hi"}],
                "max_new_tokens": 64, "json_mode": True,
                "max_pixels": 512 * 512})
            check("/generate JSON 模式契约",
                  status == 200 and body["ok"] is True
                  and body["payload"]["action"] == "answer")
            check("max_pixels 透传", client.calls[-1][2] == 512 * 512)

            status, body = post({"messages": "not-a-list"})
            check("非法 messages 返回 400", status == 400
                  and body["ok"] is False and "error_type" in body)

            status, body = post({
                "messages": [{"role": "user", "content": "hi"}],
                "max_new_tokens": 99999})
            check("越界 max_new_tokens 返回 400", status == 400)

            try:
                get("/not-exist")
                raise AssertionError("未知路径应 404")
            except urllib.error.HTTPError as exc:
                check("未知路径 404", exc.code == 404)

            print("\n[4] 主服务 HttpVLMClient 端到端（模拟系统代理）")
            proxy_keys = ("http_proxy", "HTTP_PROXY",
                          "https_proxy", "HTTPS_PROXY")
            saved = {k: os.environ.get(k) for k in proxy_keys}
            for key in proxy_keys:
                os.environ[key] = "http://127.0.0.1:1"
            try:
                from src.agent.vlm.http_client import HttpVLMClient
                cli = HttpVLMClient(base, timeout=5)
                check("代理环境下 /health 仍可达",
                      cli.health().get("ok") is True)
                check("代理环境下 generate 正常",
                      cli.generate([{"role": "user", "content": "hi"}],
                                   max_new_tokens=16) == "你好")
                check("代理环境下 generate_json 正常",
                      cli.generate_json(
                          [{"role": "user", "content": "hi"}],
                          max_new_tokens=16)["action"] == "answer")
            finally:
                for key, value in saved.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
        finally:
            server.shutdown()
            server.server_close()
            svc.Handler.client = None
            os.environ.pop("RE0_VLM_MODEL", None)


class RecordingClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def generate(self, messages, max_new_tokens=512, max_pixels=None):
        self.calls.append(("text", max_pixels))
        return "{}"

    def generate_json(self, messages, max_new_tokens=512, max_pixels=None):
        self.calls.append(("json", max_pixels))
        return self.payload


def _mini_sample(root: Path) -> Path:
    sample = root / "case_lower"
    agent = sample / "agent"
    image = agent / "renders" / "overview" / "three_view.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"png")
    (agent / "metrics.json").write_text(json.dumps({
        "sample_id": "case_lower", "jaw": "lower",
        "teeth": [], "summary": {}}), encoding="utf-8")
    (agent / "render_summary.json").write_text(json.dumps({
        "overview": {"path": str(image)}}), encoding="utf-8")
    return sample


def test_resolution_policy():
    print("\n[5] 样本级分辨率默认放开与缓存失效")
    payload = {
        "overall": {"status": "pass", "score": 0.9},
        "summary": "未见明显异常。", "findings": [], "limitations": [],
        "patient_text": "建议临床复核。",
    }
    with tempfile.TemporaryDirectory() as td:
        sample = _mini_sample(Path(td))
        os.environ.pop("RE0_VLM_MAX_PIXELS", None)

        client = RecordingClient(payload)
        evaluator = QCEvaluator(client)
        check("QCEvaluator 默认 max_pixels=None（原图）",
              evaluator.max_pixels is None)
        evaluator.analyze_sample(sample, write=False)
        check("analyze_sample 不再硬编码 512²",
              client.calls[-1][1] is None)

        os.environ["RE0_VLM_MAX_PIXELS"] = "262144"
        try:
            client2 = RecordingClient(payload)
            evaluator2 = QCEvaluator(client2)
            check("RE0_VLM_MAX_PIXELS 可覆盖",
                  evaluator2.max_pixels == 262144)
            evaluator2.analyze_sample(sample, write=False)
            check("显式上限透传到 client", client2.calls[-1][1] == 262144)
        finally:
            os.environ.pop("RE0_VLM_MAX_PIXELS", None)

        QCEvaluator(RecordingClient(payload)).analyze_sample(sample,
                                                            write=True)
        cache_path = sample / "agent" / "sample_analysis.json"
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        check("新缓存记录 max_pixels",
              "max_pixels" in (cached.get("inputs") or {}))
        cached["inputs"].pop("max_pixels", None)
        cache_path.write_text(json.dumps(cached), encoding="utf-8")
        client3 = RecordingClient(payload)
        result = QCEvaluator(client3).analyze_sample(sample, write=True)
        check("旧格式缓存（512² 时代）被判过期",
              result.get("cached") is not True and len(client3.calls) > 0)


def main():
    test_config_layer()
    test_http_contract()
    test_resolution_policy()
    print(f"\n全部通过：{len(_PASSED)} 项")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
