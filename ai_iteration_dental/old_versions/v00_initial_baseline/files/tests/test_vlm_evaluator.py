"""Day 8 QC Evaluator 测试（FakeVLM，不加载真实模型）。

运行：
    python tests/test_vlm_evaluator.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

from src.agent.vlm.client import VLMError  # noqa: E402
from src.agent.vlm.evaluator import QCEvaluator  # noqa: E402
from src.agent.vlm.validators import (  # noqa: E402
    extract_json,
    validate_qc_payload,
    validate_sample_analysis_payload,
)


class FakeVLMClient:
    def __init__(self, payload):
        self.payload = payload

    def generate(self, messages, max_new_tokens=512, max_pixels=None):
        return "{}"

    def generate_json(self, messages, max_new_tokens=512, max_pixels=None):
        return self.payload


class FallbackClient:
    def __init__(self, answer):
        self.answer = answer

    def generate(self, messages, max_new_tokens=512, max_pixels=None):
        return self.answer

    def generate_json(self, messages, max_new_tokens=512, max_pixels=None):
        raise VLMError("VLM JSON 解析失败")


def _payload(extra_loops=1):
    return {
        "schema_version": "1.0",
        "overall": {"status": "warn", "score": 0.8},
        "defects": [{
            "type": "hole", "severity": "warn", "tooth_id": 16,
            "location": {"view": "pos_z", "bbox": [1, 2, 3, 4]},
            "evidence": {"views": ["collage_diag"], "cue": "背景穿透"},
            "metric_support": {"extra_boundary_loops": extra_loops},
            "confidence": 0.8, "recommendation": "建议临床复核",
        }],
        "limitations": [],
        "patient_text": "从三维模型看，16 号牙局部有一处小开口，建议临床复核。",
    }


def _write_sample(root: Path) -> Path:
    sample = root / "case_upper"
    agent = sample / "agent"
    agent.mkdir(parents=True)
    image = agent / "collage_diag.png"
    image.write_bytes(b"png")
    (agent / "metrics.json").write_text(json.dumps({
        "teeth": [{"fdi_id": 16, "extra_boundary_loops": 1,
                   "non_manifold_edges": 0, "largest_loop_is_margin": True}],
    }), encoding="utf-8")
    (agent / "render_summary.json").write_text(json.dumps({
        "teeth": [{"fdi_id": 16, "collage_diag": str(image)}],
    }), encoding="utf-8")
    return sample


def test_validator_drops_hole_without_extra_loop():
    report, notes = validate_qc_payload(_payload(extra_loops=1), {
        "extra_boundary_loops": 0,
        "non_manifold_edges": 0,
        "largest_loop_is_margin": True,
    })
    assert report["defects"] == []
    assert notes


def test_validator_drops_non_manifold_contradiction():
    payload = _payload()
    payload["defects"][0]["type"] = "non_manifold"
    payload["defects"][0]["metric_support"] = {"non_manifold_edges": 1}
    report, notes = validate_qc_payload(payload, {
        "extra_boundary_loops": 1,
        "non_manifold_edges": 0,
        "largest_loop_is_margin": True,
    })
    assert report["defects"] == []
    assert notes


def test_patient_text_sanitized():
    payload = _payload()
    payload["patient_text"] = "这颗牙确诊有问题，必须治疗。"
    report, _ = validate_qc_payload(payload, {
        "extra_boundary_loops": 1,
        "non_manifold_edges": 0,
        "largest_loop_is_margin": True,
    })
    assert "确诊" not in report["patient_text"]
    assert "临床" in report["patient_text"]


def _write_overview_sample(root: Path, extra_ids=(42,),
                           island_ids=()) -> Path:
    sample = root / "case_lower"
    agent = sample / "agent"
    image = agent / "renders" / "overview" / "three_view.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"png")
    fdi_ids = [31, 32, 33, 34, 35, 36, 37,
               41, 42, 43, 44, 45, 46, 47]
    extra_ids = set(extra_ids)
    island_ids = set(island_ids)
    (agent / "metrics.json").write_text(json.dumps({
        "sample_id": "case_lower",
        "jaw": "lower",
        "teeth": [{
            "fdi_id": fdi, "boundary_loops": 1,
            "extra_boundary_loops": 1 if fdi in extra_ids else 0,
            "open_boundary_chains": 0, "non_manifold_edges": 0,
            "components": 2 if fdi in island_ids else 1,
            "island_count": 1 if fdi in island_ids else 0,
            "island_face_count": 100 if fdi in island_ids else 0,
            "island_face_ratio": 0.03 if fdi in island_ids else 0.0,
            "component_face_sizes": ([900, 100] if fdi in island_ids
                                     else [1000]),
            "largest_loop_is_margin": True, "distance_p99": 0.01,
        } for fdi in fdi_ids],
        "summary": {"tooth_count": len(fdi_ids),
                    "teeth_with_extra_loops": sorted(extra_ids),
                    "teeth_with_non_manifold": [],
                    "teeth_with_islands": sorted(island_ids)},
    }), encoding="utf-8")
    (agent / "render_summary.json").write_text(json.dumps({
        "overview": {"path": str(image)},
    }), encoding="utf-8")
    return sample


def test_extract_json_ignores_trailing_text():
    text = ('{"schema_version":"1.0","overall":{"status":"pass"}}\n'
            '补充说明：{"second":1}')
    payload = extract_json(text)
    assert payload["overall"]["status"] == "pass"


def test_sample_analysis_grounded_in_metrics():
    payload = {
        "schema_version": "1.0",
        "overall": {"status": "pass", "score": 0.0},
        "summary": "整体形态良好。",
        "findings": [
            {"type": "extra_loop", "severity": "warn", "tooth_ids": [42],
             "evidence": {"views": ["occlusal"], "cue": "牙间红色闭环"},
             "metric_support": {"extra_boundary_loops": 1},
             "recommendation": "复核 42"},
            {"type": "extra_loop", "severity": "warn", "tooth_ids": [41],
             "evidence": {"views": ["occlusal"], "cue": "疑似"},
             "metric_support": {"extra_boundary_loops": 0}},
            {"type": "missing_tooth", "severity": "warn", "tooth_ids": [47],
             "evidence": {"views": ["occlusal"], "cue": "看起来少一颗"}},
        ],
        "limitations": ["..."],
        "patient_text": "...",
    }
    with tempfile.TemporaryDirectory() as temp_dir:
        sample = _write_overview_sample(Path(temp_dir))
        evaluator = QCEvaluator(FakeVLMClient(payload))
        report = evaluator.analyze_sample(sample)
        # 有 warn finding 时 status 不能仍是 pass。
        assert report["overall"]["status"] == "warn"
        assert 0.4 <= report["overall"]["score"] <= 0.8
        assert len(report["findings"]) == 1
        assert report["findings"][0]["tooth_ids"] == [42]
        assert report["limitations"] == []
        assert "临床" in report["patient_text"]
        assert (sample / "agent" / "sample_analysis.json").is_file()
        # 三视图/指标没变时第二次直接复用，不再调用模型。
        cached = evaluator.analyze_sample(sample)
        assert cached.get("cached") is True


def test_sample_analysis_adds_unreported_metric_findings():
    payload = {
        "overall": {"status": "warn", "score": 0.6},
        "summary": "42 号牙有额外边界环。",
        "findings": [{
            "type": "extra_loop", "severity": "warn", "tooth_ids": [42],
            "evidence": {"views": ["occlusal"], "cue": "牙间闭环"},
            "metric_support": {"extra_boundary_loops": 1},
            "recommendation": "复核 42",
        }],
        "limitations": [],
        "patient_text": "建议临床复核。",
    }
    with tempfile.TemporaryDirectory() as temp_dir:
        sample = _write_overview_sample(Path(temp_dir), extra_ids=(42, 46))
        report = QCEvaluator(FakeVLMClient(payload)).analyze_sample(sample)
        ids = sorted(tooth for item in report["findings"]
                     if item["type"] == "extra_loop"
                     for tooth in item["tooth_ids"])
        assert ids == [42, 46]


def test_sample_analysis_adds_island_findings():
    payload = {
        "overall": {"status": "pass", "score": 0.9},
        "summary": "整体形态良好。",
        "findings": [],
        "limitations": [],
        "patient_text": "建议临床复核。",
    }
    with tempfile.TemporaryDirectory() as temp_dir:
        sample = _write_overview_sample(
            Path(temp_dir), extra_ids=(), island_ids=(42,))
        report = QCEvaluator(FakeVLMClient(payload)).analyze_sample(sample)
        islands = [item for item in report["findings"]
                   if item["type"] == "island"]
        assert len(islands) == 1
        assert islands[0]["tooth_ids"] == [42]
        assert islands[0]["metric_support"]["island_count"] == 1
        assert report["overall"]["status"] == "warn"


def test_sample_analysis_falls_back_to_plain_text():
    with tempfile.TemporaryDirectory() as temp_dir:
        sample = _write_overview_sample(Path(temp_dir))
        evaluator = QCEvaluator(FallbackClient(
            "整体形态良好，42 号牙有额外边界环，建议临床复核。"))
        report = evaluator.analyze_sample(sample)
        assert report["fallback"] == "plain_text"
        assert "42" in report["summary"]
        assert (sample / "agent" / "sample_analysis.json").is_file()


def test_evaluate_tooth_and_sample():
    with tempfile.TemporaryDirectory() as temp_dir:
        sample = _write_sample(Path(temp_dir))
        image = sample / "agent" / "collage_diag.png"
        metrics = {"fdi_id": 16, "extra_boundary_loops": 1,
                   "non_manifold_edges": 0, "largest_loop_is_margin": True}
        evaluator = QCEvaluator(FakeVLMClient(_payload()))
        report = evaluator.evaluate_tooth("case_upper", 16, image, metrics)
        assert report["sample_id"] == "case_upper"
        assert report["tooth_id"] == 16
        assert report["defects"][0]["type"] == "hole"

        payload = evaluator.evaluate_sample(sample, write=True)
        assert payload["sample_id"] == "case_upper"
        assert len(payload["teeth"]) == 1
        assert (sample / "agent" / "qc_report.json").is_file()
        assert (sample / "agent" / "patient_note.txt").is_file()


def main():
    tests = [
        test_validator_drops_hole_without_extra_loop,
        test_validator_drops_non_manifold_contradiction,
        test_patient_text_sanitized,
        test_extract_json_ignores_trailing_text,
        test_sample_analysis_grounded_in_metrics,
        test_sample_analysis_adds_unreported_metric_findings,
        test_sample_analysis_adds_island_findings,
        test_sample_analysis_falls_back_to_plain_text,
        test_evaluate_tooth_and_sample,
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
