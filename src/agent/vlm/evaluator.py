"""QC Evaluator：单牙多视图 + 指标 → QCReport JSON。

只评估，不修改 3D；输出写到 <sample>/agent/qc_report.json + patient_note.txt。
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.agent.vlm.client import VLMClient, VLMError
from src.agent.vlm.prompts import (
    qc_messages,
    sample_analysis_messages,
    sample_plain_messages,
)
from src.agent.vlm.validators import (
    validate_qc_payload,
    validate_sample_analysis_payload,
)

_EXPECTED_FDI = {
    "lower": [31, 32, 33, 34, 35, 36, 37, 41, 42, 43, 44, 45, 46, 47],
    "upper": [11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27],
}
_METRIC_FIELDS = (
    "fdi_id", "boundary_loops", "extra_boundary_loops",
    "open_boundary_chains", "non_manifold_edges",
    "components", "island_count", "island_face_count",
    "island_face_ratio", "component_face_sizes",
    "largest_loop_is_margin", "distance_p99",
)


def _island_count(tooth: dict[str, Any]) -> int:
    explicit = tooth.get("island_count")
    if explicit is not None:
        return int(explicit)
    return max(int(tooth.get("components") or 1) - 1, 0)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _compact_metrics(payload: dict[str, Any]) -> dict[str, Any]:
    """只保留模型判断需要的指标字段，控制 prompt 体积。"""
    jaw = payload.get("jaw")
    teeth = [
        {key: item.get(key) for key in _METRIC_FIELDS}
        for item in payload.get("teeth", [])
        if isinstance(item, dict)
    ]
    present = sorted({
        int(item["fdi_id"]) for item in teeth
        if item.get("fdi_id") is not None
    })
    expected = _EXPECTED_FDI.get(str(jaw), [])
    summary = dict(payload.get("summary") or {})
    if "teeth_with_islands" not in summary:
        summary["teeth_with_islands"] = [
            int(tooth["fdi_id"]) for tooth in teeth
            if _island_count(tooth) > 0
        ]
    return {
        "sample_id": payload.get("sample_id"),
        "jaw": jaw,
        "tooth_count": len(teeth),
        "fdi_ids": present,
        "expected_fdi_ids": expected,
        "missing_fdi_ids": sorted(set(expected) - set(present)),
        "summary": summary,
        "teeth": teeth,
    }


class QCEvaluator:
    def __init__(self, client: VLMClient, max_new_tokens: int = 768,
                 max_pixels: int | None = None) -> None:
        self.client = client
        self.max_new_tokens = int(max_new_tokens)
        # 分辨率策略统一交给 VLM 客户端 / 服务层：默认不限制（原图）。
        # 需要降本时延设 RE0_VLM_MAX_PIXELS，或在构造时显式传 max_pixels。
        if max_pixels is None:
            raw = os.environ.get("RE0_VLM_MAX_PIXELS")
            max_pixels = int(raw) if raw and raw.isdigit() else None
        self.max_pixels = int(max_pixels) if max_pixels else None

    def evaluate_tooth(self, sample_id: str, tooth_id: int,
                       collage_path: str | Path,
                       metrics: dict[str, Any]) -> dict[str, Any]:
        image_path = Path(collage_path).expanduser().resolve()
        if not image_path.is_file():
            raise VLMError(f"拼图不存在：{image_path}")
        messages = qc_messages(metrics, str(image_path), tooth_id=tooth_id)
        payload = self.client.generate_json(
            messages, max_new_tokens=self.max_new_tokens)
        report, notes = validate_qc_payload(payload, metrics)
        report.update({
            "sample_id": sample_id,
            "tooth_id": int(tooth_id),
            "collage_path": str(image_path),
            "validation_notes": notes,
        })
        return report

    def analyze_sample(self, sample_dir: str | Path,
                       image_path: str | Path | None = None,
                       write: bool = True) -> dict[str, Any]:
        """看图 + 指标，给样本级分割效果分析。"""
        sample_dir = Path(sample_dir).expanduser().resolve()
        agent_dir = sample_dir / "agent"
        metrics_path = agent_dir / "metrics.json"
        summary_path = agent_dir / "render_summary.json"
        if not metrics_path.is_file():
            raise VLMError(f"缺少 agent/metrics.json：{metrics_path}")
        metrics_payload = json.loads(
            metrics_path.read_text(encoding="utf-8"))
        summary_payload: dict[str, Any] = {}
        if summary_path.is_file():
            summary_payload = json.loads(
                summary_path.read_text(encoding="utf-8"))

        image = image_path or (summary_payload.get("overview") or {}).get(
            "path")
        if not image or not Path(image).is_file():
            raise VLMError("缺少三视图总览，请先运行 prepare_report")
        image = Path(image).expanduser().resolve()

        report_path = agent_dir / "sample_analysis.json"
        metrics_sha = _sha256_file(metrics_path)
        image_sha = _sha256_file(image)
        if write and report_path.is_file():
            # 三视图、指标和分辨率策略都没变才复用。
            # 旧缓存没有 max_pixels 字段（那时硬编码 512²），一律视为过期。
            try:
                cached = json.loads(report_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                cached = {}
            inputs = cached.get("inputs") or {}
            if (inputs.get("metrics_sha256") == metrics_sha
                    and inputs.get("image_sha256") == image_sha
                    and "max_pixels" in inputs
                    and inputs.get("max_pixels") == self.max_pixels):
                cached["cached"] = True
                return cached

        compact = _compact_metrics(metrics_payload)
        notes: list[str] = []
        try:
            messages = sample_analysis_messages(
                compact, str(image), sample_id=sample_dir.name)
            # 默认不再硬编码 512²：4B-NF4 实测从 512² 放开到原图
            # 视觉信息 +55%，代价仅约 +0.7 s / +0.75 GB 显存。
            # 512 个新 token 足够输出 3 条以内的发现。
            payload = self.client.generate_json(
                messages, max_new_tokens=512, max_pixels=self.max_pixels)
            report, notes = validate_sample_analysis_payload(payload, compact)
        except VLMError as exc:
            # 模型偶尔把规则复述进字符串导致 JSON 不合法：改问一次
            # 纯自然语言分析，保证用户一定拿到文字结论。
            plain_text = ""
            try:
                plain_messages = sample_plain_messages(
                    compact, str(image), sample_id=sample_dir.name)
                plain_text = self.client.generate(
                    plain_messages, max_new_tokens=384,
                    max_pixels=self.max_pixels).strip()
            except Exception:  # noqa: BLE001
                plain_text = ""
            if not plain_text:
                raise
            report = {
                "schema_version": "1.0",
                "overall": {"status": "warn", "score": 0.5},
                "summary": plain_text,
                "findings": [],
                "limitations": ["结构化 JSON 输出失败，已改为自然语言分析。"],
                "patient_text": ("以上仅为技术质检信息，不构成临床诊断；"
                                 "具体请以医生检查为准。"),
                "fallback": "plain_text",
            }
            notes = [str(exc)]
        report.update({
            "sample_id": sample_dir.name,
            "jaw": compact.get("jaw"),
            "image_path": str(image),
            "metrics_path": str(metrics_path),
            "inputs": {
                "metrics_sha256": metrics_sha,
                "image_sha256": image_sha,
                "max_pixels": self.max_pixels,
            },
            "metrics": {
                "tooth_count": compact.get("tooth_count"),
                "missing_fdi_ids": compact.get("missing_fdi_ids"),
                "teeth_with_extra_loops":
                    (compact.get("summary") or {}).get(
                        "teeth_with_extra_loops", []),
                "teeth_with_non_manifold":
                    (compact.get("summary") or {}).get(
                        "teeth_with_non_manifold", []),
                "teeth_with_islands":
                    (compact.get("summary") or {}).get(
                        "teeth_with_islands", []),
            },
            "validation_notes": notes,
        })
        if write:
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8")
            report["report_path"] = str(report_path)
        return report

    def evaluate_sample(self, sample_dir: str | Path,
                        max_teeth: int | None = None,
                        write: bool = True) -> dict[str, Any]:
        sample_dir = Path(sample_dir).expanduser().resolve()
        agent_dir = sample_dir / "agent"
        metrics_path = agent_dir / "metrics.json"
        render_path = agent_dir / "render_summary.json"
        if not metrics_path.is_file():
            raise VLMError(f"缺少 agent/metrics.json：{metrics_path}")
        if not render_path.is_file():
            raise VLMError(f"缺少 agent/render_summary.json：{render_path}")
        metrics_payload = json.loads(metrics_path.read_text(encoding="utf-8"))
        render_payload = json.loads(render_path.read_text(encoding="utf-8"))
        sample_id = sample_dir.name

        tooth_metrics = {
            int(item["fdi_id"]): item
            for item in metrics_payload.get("teeth", [])
            if item.get("fdi_id") is not None
        }
        collages = {
            int(item["fdi_id"]): item.get("collage_diag")
            for item in render_payload.get("teeth", [])
            if item.get("fdi_id") is not None
        }
        tooth_ids = sorted(tooth_metrics)
        if max_teeth:
            tooth_ids = tooth_ids[:int(max_teeth)]

        reports = []
        errors = []
        for tooth_id in tooth_ids:
            collage = collages.get(tooth_id)
            if not collage or not Path(collage).is_file():
                errors.append(f"FDI {tooth_id}: 缺少 collage_diag")
                continue
            try:
                reports.append(self.evaluate_tooth(
                    sample_id, tooth_id, collage, tooth_metrics[tooth_id]))
            except VLMError as exc:
                errors.append(f"FDI {tooth_id}: {exc}")

        statuses = [report.get("overall", {}).get("status", "warn")
                    for report in reports]
        if "fail" in statuses:
            overall_status = "fail"
        elif "warn" in statuses:
            overall_status = "warn"
        elif statuses:
            overall_status = "pass"
        else:
            overall_status = "warn"
        scores = [float(report.get("overall", {}).get("score", 0.5))
                  for report in reports]
        overall_score = round(sum(scores) / len(scores), 4) if scores else 0.0

        limitations = [
            "单牙 STL 为开放壳，牙颈缘是预期边界，不计为缺陷。",
            "本报告只基于渲染图与确定性指标，不构成临床诊断。",
        ]
        for report in reports:
            for item in report.get("limitations", []):
                if item not in limitations:
                    limitations.append(item)
        if errors:
            limitations.extend(errors)

        patient_texts = [
            report.get("patient_text", "").strip()
            for report in reports if report.get("patient_text")
        ]
        patient_text = "；".join(dict.fromkeys(patient_texts))
        if not patient_text:
            patient_text = ("以上仅为技术质检信息，不构成临床诊断；"
                            "具体请以医生检查为准。")

        payload = {
            "schema_version": "1.0",
            "sample_id": sample_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "overall": {"status": overall_status, "score": overall_score},
            "teeth": reports,
            "limitations": limitations,
            "patient_text": patient_text,
            "errors": errors,
        }
        if write:
            agent_dir.mkdir(parents=True, exist_ok=True)
            qc_path = agent_dir / "qc_report.json"
            temporary = qc_path.with_suffix(".json.tmp")
            temporary.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8")
            temporary.replace(qc_path)
            (agent_dir / "patient_note.txt").write_text(
                patient_text + "\n", encoding="utf-8")
        return payload


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="VLM QC 评估（Qwen2-VL / Qwen3-VL）")
    parser.add_argument("--sample-dir", required=True,
                        help="output/<sample> 目录")
    parser.add_argument("--tooth-id", type=int, default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--max-teeth", type=int, default=None)
    parser.add_argument("--max-pixels", type=int, default=None,
                        help="图片像素上限；默认不限制（或读 RE0_VLM_MAX_PIXELS）")
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()

    def _local_qc():
        from src.agent.vlm.qwen2vl import Qwen2VLClient
        return Qwen2VLClient(args.model)

    # QC 图像理解：云端优先；患者影像外发受隐私闸门约束（默认拒绝）。
    from src.agent.vlm.cloud import resolve_vlm_client
    client = resolve_vlm_client(task="vlm.qc", local_factory=_local_qc)
    evaluator = QCEvaluator(client, max_pixels=args.max_pixels)
    sample_dir = Path(args.sample_dir)
    if args.tooth_id is not None:
        metrics_path = sample_dir / "agent" / "metrics.json"
        render_path = sample_dir / "agent" / "render_summary.json"
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        renders = json.loads(render_path.read_text(encoding="utf-8"))
        tooth_metrics = next(
            item for item in metrics["teeth"]
            if int(item["fdi_id"]) == args.tooth_id)
        collage = next(
            item["collage_diag"] for item in renders["teeth"]
            if int(item["fdi_id"]) == args.tooth_id)
        report = evaluator.evaluate_tooth(
            sample_dir.name, args.tooth_id, collage, tooth_metrics)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        payload = evaluator.evaluate_sample(
            sample_dir, max_teeth=args.max_teeth,
            write=not args.no_write)
        print(json.dumps({
            "sample_id": payload["sample_id"],
            "overall": payload["overall"],
            "teeth": len(payload["teeth"]),
            "errors": payload["errors"],
        }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
