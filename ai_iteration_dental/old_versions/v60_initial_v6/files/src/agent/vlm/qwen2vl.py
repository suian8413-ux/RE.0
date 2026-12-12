"""VLM 客户端：Qwen2-VL / Qwen3-VL，支持可选 NF4 4bit 量化。

对外接口保持稳定（`Qwen2VLClient` / `resolve_model_path` 名称与第一位置参数不变），
因此 `src/server/app.py`、`src/agent/cli.py`、`evaluator.py` 与 `HttpVLMClient`
都无需修改。

权重路径解析顺序（**RE0-SYSTEM-WIDE-AUDIT-001 P1 起默认 2B，缺失时回退 4B**）：
  1. 构造参数
  2. 环境变量 `RE0_VLM_MODEL`
  3. `D:\\RE.0_vlm_spike\\models\\Qwen2-VL-2B-Instruct`（默认，中央智能迁移 P1）
  4. `<project>/models/vlm/Qwen2-VL-2B-Instruct`
  5. `D:\\RE.0_vlm_spike\\models\\Qwen3-VL-4B-Instruct`（回退，资产保留不删）
  6. `<project>/models/vlm/Qwen3-VL-4B-Instruct`（回退）

量化开关 `RE0_VLM_QUANTIZE`：
  - `auto`（默认）：权重文件大于 4 GiB 时自动启用 NF4（8GB 卡共存适配，P1 实测口径）
  - `1/true/yes/on`：强制启用 NF4
  - `0/false/no/off`：强制关闭
默认 2B（4.42 GB）在 auto 下走 NF4（实测 1420MB 常驻，与 UNet 双颌共存达标）；
显式 `RE0_VLM_QUANTIZE=0` 可切 bf16（4110MB，仅独占场景）；需要 4B 时设
`RE0_VLM_MODEL` 指向 4B 目录即可（auto 同样 NF4）。

依赖：torch / transformers / accelerate / qwen-vl-utils；量化时另需 bitsandbytes。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .client import VLMError, VLMUnavailable
from .validators import extract_json

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_MODEL = r"D:\RE.0_vlm_spike\models\Qwen2-VL-2B-Instruct"
_FALLBACK_MODEL = r"D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct"
_CANDIDATES = [
    _DEFAULT_MODEL,
    str(_PROJECT_ROOT / "models" / "vlm" / "Qwen2-VL-2B-Instruct"),
    _FALLBACK_MODEL,
    str(_PROJECT_ROOT / "models" / "vlm" / "Qwen3-VL-4B-Instruct"),
]

# auto 共存适配（P1 迁移后口径）：8GB 卡上 2B bf16（4.42GB）+ UNet 双颌常驻 +
# 医学推理预留已把空闲挤到 <1.3GB，实测共存不达标；>4GiB 权重一律 auto-NF4。
# 2B 文件 4.42GB → NF4（实测 1420MB 常驻）；4B → NF4；更小模型才允许 bf16。
_AUTO_QUANTIZE_THRESHOLD = 4 * 1024**3
_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}
_SKIP_QUANT_MODULES = [
    "visual", "vision_tower", "multi_modal_projector", "lm_head",
]
_ARCH_CLASSES = {
    "qwen2_vl": "Qwen2VLForConditionalGeneration",
    "qwen2_5_vl": "Qwen2_5_VLForConditionalGeneration",
    "qwen3_vl": "Qwen3VLForConditionalGeneration",
}


def resolve_model_path(path: str | Path | None = None) -> Path:
    candidates = ([path] if path else []) + [
        os.environ.get("RE0_VLM_MODEL")] + _CANDIDATES
    for candidate in candidates:
        if not candidate:
            continue
        model_path = Path(candidate).expanduser()
        if model_path.is_dir() and (model_path / "config.json").is_file():
            return model_path
    raise VLMUnavailable(
        "找不到 VLM 权重目录（需含 config.json）。请设置 RE0_VLM_MODEL，"
        f"或把 4B 权重放到 {_DEFAULT_MODEL}，"
        f"或保留现役 2B 权重 {_FALLBACK_MODEL}。")


def _config_of(model_path: Path) -> dict[str, Any]:
    try:
        return json.loads(
            (model_path / "config.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VLMUnavailable(
            f"无法读取 {model_path / 'config.json'}：{exc}") from exc


def model_type_of(path: str | Path | None = None) -> str:
    """只读 config.json，不加载权重、不占显存。"""
    return str(_config_of(resolve_model_path(path)).get("model_type") or "")


def weight_bytes_of(path: str | Path | None = None) -> int:
    """统计权重文件体积，用于 auto 量化判定。"""
    model_path = resolve_model_path(path)
    for pattern in ("*.safetensors", "*.bin"):
        total = sum(p.stat().st_size for p in model_path.glob(pattern))
        if total:
            return total
    return 0


def resolve_quantize(quantize: str | bool | None = None,
                     path: str | Path | None = None) -> bool:
    """解析量化开关。返回 True 表示启用 NF4。"""
    value = quantize
    if value is None:
        value = os.environ.get("RE0_VLM_QUANTIZE", "auto")
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in _TRUE_VALUES:
        return True
    if normalized in _FALSE_VALUES:
        return False
    if normalized != "auto":
        raise VLMUnavailable(
            f"RE0_VLM_QUANTIZE 取值无效：{value!r}；"
            "应为 auto / 1 / 0 / true / false。")
    return weight_bytes_of(path) > _AUTO_QUANTIZE_THRESHOLD


def describe(path: str | Path | None = None,
             quantize: str | bool | None = None) -> dict[str, Any]:
    """模型自检信息：不加载权重，供 /health 与状态接口使用。"""
    model_path = resolve_model_path(path)
    config = _config_of(model_path)
    size = weight_bytes_of(model_path)
    enabled = resolve_quantize(quantize, model_path)
    return {
        "model_path": str(model_path),
        "model_type": config.get("model_type"),
        "architectures": config.get("architectures"),
        "weight_bytes": size,
        "weight_gb": round(size / 1024**3, 2),
        "quantize_requested": enabled,
        "quantize_mode": str(quantize if quantize is not None
                             else os.environ.get("RE0_VLM_QUANTIZE", "auto")),
        "auto_threshold_gb": round(_AUTO_QUANTIZE_THRESHOLD / 1024**3, 2),
    }


class Qwen2VLClient:
    """兼容 Qwen2-VL / Qwen3-VL 的本地客户端（类名沿用历史名称）。"""

    def __init__(self, model_path: str | Path | None = None,
                 device: str | None = None,
                 max_new_tokens: int = 512,
                 quantize: str | bool | None = None,
                 default_max_pixels: int | None = None) -> None:
        try:
            import torch
            import transformers
            from transformers import AutoProcessor
            from qwen_vl_utils import process_vision_info
        except ImportError as exc:
            raise VLMUnavailable(
                f"VLM 依赖缺失：{exc}。请安装 transformers/"
                f"accelerate/qwen-vl-utils。") from exc

        self.torch = torch
        self.transformers = transformers
        self.process_vision_info = process_vision_info
        self.model_path = resolve_model_path(model_path)
        self.device = torch.device(
            device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.device_name = (
            torch.cuda.get_device_name(self.device)
            if self.device.type == "cuda" else "CPU")
        self.max_new_tokens = int(max_new_tokens)
        self.default_max_pixels = (
            int(default_max_pixels) if default_max_pixels else None)

        self.model_type = model_type_of(self.model_path)
        self.quantize = resolve_quantize(quantize, self.model_path)
        if self.quantize and self.device.type != "cuda":
            raise VLMUnavailable(
                "NF4 量化只能在 CUDA 设备上使用；当前设备为 CPU。"
                "请设置 RE0_VLM_QUANTIZE=0 关闭量化。")

        quantization_config = None
        if self.quantize:
            quantization_config = self._build_quantization_config(transformers)

        self.processor = AutoProcessor.from_pretrained(str(self.model_path))
        dtype = torch.bfloat16 if self.device.type == "cuda" else torch.float32
        model_cls = self._resolve_model_class(transformers)
        load_kwargs: dict[str, Any] = {
            "torch_dtype": dtype,
            "device_map": {"": 0} if self.quantize else (
                "cuda" if self.device.type == "cuda" else "cpu"),
            "attn_implementation": "sdpa",
        }
        if quantization_config is not None:
            load_kwargs["quantization_config"] = quantization_config
        try:
            self.model = model_cls.from_pretrained(
                str(self.model_path), **load_kwargs)
        except Exception as exc:  # noqa: BLE001
            hint = ""
            if "OutOfMemory" in type(exc).__name__:
                hint = "；可尝试调小图片分辨率或关闭其他占显存的程序"
            raise VLMUnavailable(
                f"加载 {self.model_path.name} 失败（{self.model_type}, "
                f"quantize={self.quantize}）：{type(exc).__name__}: {exc}{hint}"
            ) from exc
        self.model.eval()

    def _build_quantization_config(self, transformers: Any) -> Any:
        try:
            import bitsandbytes  # noqa: F401
        except ImportError as exc:
            raise VLMUnavailable(
                "启用 NF4 需要 bitsandbytes。请在 VLM 的 venv 里执行：\n"
                "  D:\\RE.0_vlm_spike\\.venv\\Scripts\\python.exe -m pip "
                "install bitsandbytes\n"
                "装完用 `python -m bitsandbytes` 确认 native 库已加载。") from exc
        try:
            return transformers.BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=self.torch.bfloat16,
                bnb_4bit_use_double_quant=True,
                llm_int8_skip_modules=list(_SKIP_QUANT_MODULES),
            )
        except Exception as exc:  # noqa: BLE001
            raise VLMUnavailable(
                f"构造 NF4 量化配置失败：{type(exc).__name__}: {exc}") from exc

    def _resolve_model_class(self, transformers: Any) -> Any:
        name = _ARCH_CLASSES.get(self.model_type)
        if name and hasattr(transformers, name):
            return getattr(transformers, name)
        if hasattr(transformers, "AutoModelForImageTextToText"):
            return transformers.AutoModelForImageTextToText
        raise VLMUnavailable(
            f"当前 transformers {self.transformers.__version__} 不支持 "
            f"model_type={self.model_type!r}，请升级 transformers。")

    @classmethod
    def available(cls, model_path: str | Path | None = None,
                  quantize: str | bool | None = None) -> bool:
        try:
            resolve_model_path(model_path)
            import torch  # noqa: F401
            import transformers  # noqa: F401
            import qwen_vl_utils  # noqa: F401
            if resolve_quantize(quantize, model_path):
                import bitsandbytes  # noqa: F401
            return True
        except Exception:  # noqa: BLE001
            return False

    @property
    def info(self) -> dict[str, Any]:
        """供 /health 暴露的运行时元数据。"""
        allocated = None
        if self.device.type == "cuda":
            try:
                allocated = round(
                    self.torch.cuda.memory_allocated() / 1024**3, 2)
            except Exception:  # noqa: BLE001
                pass
        return {
            "model_path": str(self.model_path),
            "model_type": self.model_type,
            "model_class": type(self.model).__name__,
            "quantize": self.quantize,
            "quantize_mode": os.environ.get("RE0_VLM_QUANTIZE", "auto"),
            "device": str(self.device),
            "device_name": self.device_name,
            "dtype": "bfloat16" if self.device.type == "cuda" else "float32",
            "default_max_pixels": self.default_max_pixels,
            "vram_allocated_gb": allocated,
            "transformers": self.transformers.__version__,
        }

    def _prepare_inputs(self, messages: list[dict[str, Any]],
                        max_pixels: int | None) -> Any:
        text = self.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True)
        image_inputs, video_inputs = self.process_vision_info(messages)
        kwargs: dict[str, Any] = {
            "text": [text],
            "images": image_inputs,
            "videos": video_inputs,
            "padding": True,
            "return_tensors": "pt",
        }
        pixels = int(max_pixels or self.default_max_pixels or 0) or None
        if pixels:
            kwargs["max_pixels"] = pixels
        try:
            return self.processor(**kwargs).to(self.device)
        except TypeError:
            # 个别 processor 不接受 max_pixels：退化为不限制分辨率。
            if "max_pixels" not in kwargs:
                raise
            reduced = dict(kwargs)
            reduced.pop("max_pixels")
            return self.processor(**reduced).to(self.device)

    def generate(self, messages: list[dict[str, Any]],
                 max_new_tokens: int | None = None,
                 do_sample: bool = False,
                 temperature: float | None = None,
                 top_p: float | None = None,
                 max_pixels: int | None = None,
                 repetition_penalty: float | None = None,
                 no_repeat_ngram_size: int | None = None) -> str:
        """生成文本。

        repetition_penalty / no_repeat_ngram_size 默认 None（= 不加约束，
        与历史行为逐字一致，不改变既有调用方）。小参数模型（2B）在长
        JSON 模板上会出现「复读同一批键」的退化，贪婪解码下尤其明显：
        一旦进入循环就会一直吐到 max_new_tokens 才停，表现为几十秒的
        无意义等待。由调用方按需开启（见 v5 brain client）。
        """
        torch = self.torch
        inputs = self._prepare_inputs(messages, max_pixels)
        kwargs: dict[str, Any] = {
            "max_new_tokens": int(max_new_tokens or self.max_new_tokens),
            "do_sample": bool(do_sample),
        }
        if do_sample:
            kwargs["temperature"] = float(
                temperature if temperature is not None else 0.7)
            kwargs["top_p"] = float(top_p if top_p is not None else 0.9)
        if repetition_penalty is not None and float(repetition_penalty) > 1.0:
            kwargs["repetition_penalty"] = float(repetition_penalty)
        if no_repeat_ngram_size is not None and int(no_repeat_ngram_size) > 0:
            kwargs["no_repeat_ngram_size"] = int(no_repeat_ngram_size)
        with torch.inference_mode():
            output_ids = self.model.generate(**inputs, **kwargs)
        new_ids = output_ids[:, inputs.input_ids.shape[1]:]
        return self.processor.batch_decode(
            new_ids, skip_special_tokens=True,
            clean_up_tokenization_spaces=False)[0]

    def generate_json(self, messages: list[dict[str, Any]],
                      max_new_tokens: int | None = None,
                      max_pixels: int | None = None) -> dict[str, Any]:
        raw = self.generate(messages, max_new_tokens=max_new_tokens,
                            max_pixels=max_pixels)
        try:
            return extract_json(raw)
        except VLMError:
            repair = list(messages) + [{
                "role": "user",
                "content": "上一次输出不是合法 JSON。请只输出一个 JSON 对象，"
                           "不要解释，不要 Markdown 代码块。",
            }]
            raw2 = self.generate(repair, max_new_tokens=max_new_tokens,
                                 max_pixels=max_pixels)
            return extract_json(raw2)

    def unload(self) -> None:
        try:
            del self.model
            del self.processor
            if self.torch.cuda.is_available():
                self.torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass
