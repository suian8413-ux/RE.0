"""Backend jaw="auto" 回归测试（不跑真实分割/不跑真实模型）。

覆盖：
  - 高置信度：用分类器预测的 jaw，manifest 写 detected；
  - 低置信度：抛 AutoLowConfidence，不继续分割；
  - 分类器权重缺失：抛 AutoNotImplemented；
  - 显式 jaw：行为不变，不写 detected。

运行：
    python tests/test_auto_jaw_backend.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

import src.agent.backends.segmentation as segmentation  # noqa: E402
from src.agent.backends.segmentation import (  # noqa: E402
    AutoLowConfidence,
    AutoNotImplemented,
    SegmentationBackend,
)
from src.agent.schemas import SegmentationRequest  # noqa: E402

# 本测试的输入全在临时目录里，天然在项目根之外。显式声明「这批输入可信」
# 是测试自己的责任（M4-A5）——默认策略不会替它放行。
from src.agent.security.path_guard import InputPolicy  # noqa: E402

_TEST_POLICY = InputPolicy.unrestricted_policy(label="test:auto-jaw")


def _fake_predict_single(**kwargs):
    """在 output_dir 里造一对 tooth_11.stl/glb，避免真推理。"""
    output_dir = Path(kwargs["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    stl = output_dir / "tooth_11.stl"
    glb = output_dir / "tooth_11.glb"
    stl.write_bytes(b"stl")
    glb.write_bytes(b"glb")
    return [{
        "fdi_id": 11,
        "name": "tooth_11.stl",
        "stl_path": str(stl),
        "glb_path": str(glb),
    }]


def _run_with_auto(prediction, input_name="case_upper.obj"):
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_dir = Path(temp_dir)
        input_path = temp_dir / input_name
        input_path.write_text(
            # M4-A5：输入要过「真实类型校验」，一个只有顶点行、
            # 没有面行的 OBJ 不算网格。这里写最小的三角面。
            "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n",
            encoding="utf-8")
        output_dir = temp_dir / "out"
        request = SegmentationRequest(
            input_path=str(input_path),
            jaw="auto",
            mode="auto",
            output_dir=str(output_dir),
        )
        with patch.object(segmentation, "find_annotation", return_value=None), \
                patch.object(segmentation, "predict_single",
                             side_effect=_fake_predict_single), \
                patch("src.agent.tools.jaw_classifier.resolve_auto_jaw",
                      return_value=prediction):
            result = SegmentationBackend(policy=_TEST_POLICY).run(request)
        manifest = json.loads(
            (output_dir / "manifest.json").read_text(encoding="utf-8"))
        return result, manifest


def test_high_confidence_uses_predicted_jaw_and_writes_detected():
    prediction = {
        "jaw": "upper",
        "confidence": 0.99,
        "probabilities": {"lower": 0.01, "upper": 0.99},
        "low_confidence": False,
        "tta": 8,
    }
    result, manifest = _run_with_auto(prediction)
    assert result.jaw == "upper"
    assert result.detected is not None
    assert result.detected.jaw == "upper"
    assert result.detected.jaw_confidence == 0.99
    assert result.detected.mode == "no_cut"
    assert result.detected.mode_source == "no_annotation"
    assert result.detected.low_confidence is False

    assert manifest["jaw"] == "upper"
    assert manifest["detected"]["jaw"] == "upper"
    assert manifest["detected"]["jaw_probabilities"]["upper"] == 0.99
    assert "no_annotation" in manifest["warnings"]


def test_low_confidence_raises_without_segmentation():
    prediction = {
        "jaw": "upper",
        "confidence": 0.55,
        "probabilities": {"lower": 0.45, "upper": 0.55},
        "low_confidence": True,
    }
    try:
        _run_with_auto(prediction)
    except AutoLowConfidence as exc:
        assert exc.predicted_jaw == "upper"
        assert abs(exc.confidence - 0.55) < 1e-9
    else:
        raise AssertionError("低置信度应抛 AutoLowConfidence")


def test_missing_classifier_raises_auto_not_implemented():
    with tempfile.TemporaryDirectory() as temp_dir:
        input_path = Path(temp_dir) / "case_upper.obj"
        input_path.write_text(
            # M4-A5：输入要过「真实类型校验」，一个只有顶点行、
            # 没有面行的 OBJ 不算网格。这里写最小的三角面。
            "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n",
            encoding="utf-8")
        request = SegmentationRequest(
            input_path=str(input_path), jaw="auto", mode="auto",
            output_dir=str(Path(temp_dir) / "out"))
        with patch.object(segmentation, "find_annotation", return_value=None), \
                patch("src.agent.tools.jaw_classifier.resolve_auto_jaw",
                      side_effect=FileNotFoundError("no checkpoint")):
            try:
                SegmentationBackend(policy=_TEST_POLICY).run(request)
            except AutoNotImplemented:
                pass
            else:
                raise AssertionError("权重缺失应抛 AutoNotImplemented")


def test_explicit_jaw_does_not_write_detected():
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_dir = Path(temp_dir)
        input_path = temp_dir / "case_lower.obj"
        input_path.write_text(
            # M4-A5：输入要过「真实类型校验」，一个只有顶点行、
            # 没有面行的 OBJ 不算网格。这里写最小的三角面。
            "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n",
            encoding="utf-8")
        output_dir = temp_dir / "out"
        request = SegmentationRequest(
            input_path=str(input_path), jaw="lower", mode="auto",
            output_dir=str(output_dir))
        with patch.object(segmentation, "find_annotation", return_value=None), \
                patch.object(segmentation, "predict_single",
                             side_effect=_fake_predict_single):
            result = SegmentationBackend(policy=_TEST_POLICY).run(request)
        assert result.jaw == "lower"
        assert result.detected is None
        manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["detected"] is None


def main():
    tests = [
        test_high_confidence_uses_predicted_jaw_and_writes_detected,
        test_low_confidence_raises_without_segmentation,
        test_missing_classifier_raises_auto_not_implemented,
        test_explicit_jaw_does_not_write_detected,
    ]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"  PASS  {test.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL  {test.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {test.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
