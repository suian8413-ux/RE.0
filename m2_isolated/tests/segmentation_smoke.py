"""
M2-B 真实分割调用链 smoke（**仅隔离测试，不是生产执行入口**）。

目的：验证 V4 的 `SegmentationBackend` → `predictor.predict_single` 能在
「不修改任何保护文件」的前提下，于独立输出目录被安全调用，并产出
可被 M2-B 适配层消费的 manifest / 单牙产物。

严格边界：
  - 不经过 ToolExecutor / ToolRegistry，不设 confirm=True，不启动 Flask，不注册 CLI/路由；
  - 输入为隔离生成的合成网格（非牙颌几何），输出写入 m2_isolated/output/；
  - 结果的 FDI 标签**没有医学意义**，dental_semantics 恒为 NOT_VERIFIED；
  - 任何异常如实记录为 failed，不伪造成功。

运行： <venv-python> m2_isolated/tests/segmentation_smoke.py
输出： m2_isolated/logs/segmentation_smoke.json + .log
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

INPUT = ISO / "inputs" / "synthetic_arch.stl"
OUTPUT = ISO / "output" / "m2_smoke_synthetic"
LOG = ISO / "logs"
LOG.mkdir(parents=True, exist_ok=True)

lines: list[str] = []


def log(msg: str) -> None:
    print(msg, flush=True)
    lines.append(msg)


def main() -> int:
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    t0 = time.time()
    result: dict = {
        "scope": "m2_isolated_test_only",
        "started_at": started,
        "input": str(INPUT),
        "output_dir": str(OUTPUT),
        "dental_semantics": "NOT_VERIFIED",
        "statement": "合成非牙颌网格；FDI 标签无医学意义，不得作为牙齿分割验收通过",
        "status": "not_started",
    }

    # 隔离前置断言
    try:
        assert INPUT.is_file(), f"输入样本不存在：{INPUT}"
        assert str(OUTPUT).startswith(str(ISO)), "输出目录不在隔离根内"
        assert REPO.name == "RE.0_imaging_migration", "不是隔离 worktree"
        OUTPUT.mkdir(parents=True, exist_ok=True)
        existing = list(OUTPUT.iterdir())
        assert not existing, f"输出目录非空，拒绝覆盖：{[p.name for p in existing][:5]}"
        log("[OK] 隔离前置断言通过")
    except Exception as exc:  # noqa: BLE001
        result["status"] = "failed"
        result["error"] = f"isolation_precheck: {exc}"
        _write(result)
        return 1

    try:
        from src.agent.backends.segmentation import SegmentationBackend
        from src.agent.schemas import SegmentationRequest

        req = SegmentationRequest(
            input_path=str(INPUT),
            jaw="lower",          # 显式，避免隔离样本触发不确定判颌
            mode="auto",          # 无同名标注 → no_cut + warnings
            output_dir=str(OUTPUT),   # ★ 显式隔离输出；RE0_OUTPUT_DIR 不控制它
            overwrite=False,
        )
        log(f"[INFO] SegmentationRequest = {req.model_dump(mode='json')}")
        backend = SegmentationBackend()
        seg = backend.run(req)
        payload = seg.model_dump(mode="json")
        result["segmentation_result"] = payload
        result["status"] = "success" if payload.get("status") == "success" else "failed"

        # 产物与 manifest 一致性（真实磁盘扫描）
        manifest_path = OUTPUT / "manifest.json"
        result["manifest_exists"] = manifest_path.is_file()
        prod = sorted(p.name for p in OUTPUT.iterdir() if p.is_file())
        result["files"] = prod
        result["tooth_stl"] = sorted(p.name for p in OUTPUT.glob("tooth_*.stl"))
        result["tooth_glb"] = sorted(p.name for p in OUTPUT.glob("tooth_*.glb"))
        if manifest_path.is_file():
            m = json.loads(manifest_path.read_text(encoding="utf-8"))
            result["manifest_fdi_ids"] = m.get("fdi_ids")
            result["manifest_warnings"] = m.get("warnings")
            result["manifest_mode"] = m.get("mode")
            result["manifest_status"] = m.get("status")
            result["disk_matches_manifest"] = (
                sorted(m.get("fdi_ids") or []) ==
                sorted(int(p.stem.split("_")[1]) for p in OUTPUT.glob("tooth_*.stl"))
            )
        log(f"[INFO] status={result['status']} fdi_ids={payload.get('fdi_ids')} "
            f"warnings={payload.get('warnings')}")
        log(f"[INFO] files={prod}")
    except Exception as exc:  # noqa: BLE001
        result["status"] = "failed"
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["traceback"] = traceback.format_exc()
        log(f"[FAIL] {result['error']}")

    result["elapsed_s"] = round(time.time() - t0, 2)
    result["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _write(result)
    log(f"[RESULT] status={result['status']} elapsed={result['elapsed_s']}s")
    # 失败不隐藏，但也不把「合成样本推理失败」当作整个 M2 失败：由报告单独判定
    return 0 if result["status"] == "success" else 2


def _write(result: dict) -> None:
    (LOG / "segmentation_smoke.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (LOG / "segmentation_smoke.log").write_text("\n".join(lines) + "\n",
                                                 encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
