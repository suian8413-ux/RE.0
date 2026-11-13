# -*- coding: utf-8 -*-
"""M3-B 隔离测试样本生成器。

允许的样本来源（计划书 §五）：
  1. 公开非患者模型（复用 M1 已下载的 three.js 官方示例）
  2. 隔离生成的合成网格（trimesh，真实顶点/面/法线）
  3. 由合成几何构成的「预置产物目录」，用于不依赖 GPU 的契约/QC 测试

禁止：读取 output/、data/raw/、任何病例 ID 文件、任何数据库。

产出目录（全部在 m3b_isolated/ 内）：
  inputs/                       输入侧样本（含 3 个负例）
  output/m3b_ok/                正常样本（2 颗牙，STL+GLB 齐全）
  output/m3b_missing_glb/       产物不完整（缺 1 个 GLB）
  output/m3b_no_manifest/       无 manifest
  output/m3b_failed/            manifest.status=failed（失败任务）
  db/m3b_test.sqlite3           独立产物库

运行： <venv-python> m3b_isolated/prepare.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))

INPUTS = HERE / "inputs"
OUTPUT_ROOT = HERE / "output"
DB_DIR = HERE / "db"
LOGS = HERE / "logs"
M1_ASSETS = REPO / "docs" / "migration" / "v4_to_v5" / "m1_evidence" / "assets"

for _d in (INPUTS, OUTPUT_ROOT, DB_DIR, LOGS):
    _d.mkdir(parents=True, exist_ok=True)

# 与 predictor.FDI_MAP_LOWER 一致的下颌 14 类中的前 2 颗，仅用于合成产物
OK_FDI = (31, 32)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _record(path: Path, kind: str, note: str) -> dict:
    return {"file": path.name, "kind": kind, "note": note,
            "sha256": sha256(path), "size_bytes": path.stat().st_size}


def build_inputs() -> list[dict]:
    """输入样本：2 个可用 + 3 个负例。"""
    import trimesh

    rows: list[dict] = []

    # 公开非患者模型（M1 已下载，来源 three.js 官方示例）
    public = M1_ASSETS / "test_mesh.stl"
    if not public.is_file():
        raise RuntimeError(f"M1 公开样本缺失：{public}")
    shutil.copy2(public, INPUTS / "public_mesh.stl")
    rows.append(_record(INPUTS / "public_mesh.stl",
                        "public_non_patient_model",
                        "three.js 官方示例，非患者数据"))

    # 隔离生成的合成牙弓
    import numpy as np

    arch = trimesh.creation.torus(major_radius=1.0, minor_radius=0.25,
                                 major_segments=48, minor_segments=12)
    arch.apply_translation((0, 0, 0))
    arch.export(INPUTS / "synthetic_arch.stl", file_type="stl")
    rows.append(_record(INPUTS / "synthetic_arch.stl",
                        "synthetic_non_dental",
                        "合成圆环，非真实牙颌；仅用于契约测试"))

    arch.export(INPUTS / "synthetic_arch.obj", file_type="obj")
    rows.append(_record(INPUTS / "synthetic_arch.obj",
                        "synthetic_non_dental", "同上，OBJ 格式"))

    # 负例 1：不支持的格式
    bad_ext = INPUTS / "not_a_mesh.txt"
    bad_ext.write_text("this is not a mesh\n", encoding="utf-8")
    rows.append(_record(bad_ext, "negative_unsupported_format", ".txt 不在白名单"))

    # 负例 2：扩展名对但内容不是网格
    bad_body = INPUTS / "corrupt_mesh.stl"
    bad_body.write_bytes(b"\x00\x01\x02\x03not an stl payload" * 8)
    rows.append(_record(bad_body, "negative_corrupt", "无法解析为三角网格"))

    # 负例 3：0 面片空网格（手写最小 STL，规避 trimesh 空导出限制）
    empty = INPUTS / "empty_mesh.stl"
    empty.write_bytes(b"solid empty\nendsolid empty\n")
    rows.append(_record(empty, "negative_empty_mesh", "0 面片"))
    return rows


def write_manifest(sample_dir: Path, sample_id: str, fdi_ids: list[int],
                   *, status: str = "success",
                   declared_fdi: list[int] | None = None) -> None:
    """用 V4 真实 Manifest 结构生成，保证与 qc.py 兼容。"""
    from src.agent.schemas import Manifest, ToothOutput

    declared = list(declared_fdi if declared_fdi is not None else fdi_ids)
    teeth = [ToothOutput(fdi_id=f,
                         stl_path=str(sample_dir / f"tooth_{f}.stl"),
                         glb_path=str(sample_dir / f"tooth_{f}.glb"))
             for f in declared]
    manifest = Manifest(
        sample_id=sample_id, jaw="lower", mode="no_cut", status=status,
        input={"path": str(INPUTS / "synthetic_arch.stl"), "sha256": "preset"},
        model={"path": "m3b-isolated-preset", "sha256": "preset"},
        re0_git="m3b-isolated",
        fdi_ids=list(fdi_ids), teeth=teeth,
        warnings=["no_annotation", "synthetic_sample"],
    )
    tmp = sample_dir / "manifest.json.tmp"
    tmp.write_text(
        json.dumps(manifest.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8")
    tmp.replace(sample_dir / "manifest.json")


def build_presets() -> list[dict]:
    """预置产物目录：覆盖正常 / 产物不完整 / 无 manifest / 失败任务。"""
    import trimesh

    rows: list[dict] = []

    def one(sample_id: str, fdi_ids: list[int], *, status: str = "success",
            drop_glb: bool = False, no_manifest: bool = False,
            declared_fdi: list[int] | None = None,
            teeth_override: list[int] | None = None) -> dict:
        sample_dir = OUTPUT_ROOT / sample_id
        if sample_dir.exists():
            shutil.rmtree(sample_dir)
        sample_dir.mkdir(parents=True)
        for index, fdi in enumerate(fdi_ids):
            mesh = trimesh.creation.icosphere(subdivisions=2, radius=0.4)
            mesh.apply_translation((index * 1.1, 0, 0))
            mesh.export(sample_dir / f"tooth_{fdi}.stl", file_type="stl")
            if not (drop_glb and index == 0):
                mesh.export(sample_dir / f"tooth_{fdi}.glb", file_type="glb")
        if not no_manifest:
            write_manifest(sample_dir, sample_id, fdi_ids, status=status,
                           declared_fdi=declared_fdi
                           if declared_fdi is not None else teeth_override)
        return {
            "sample_id": sample_id,
            "flags": {"status": status, "drop_glb": drop_glb,
                      "no_manifest": no_manifest},
            "files": sorted(p.name for p in sample_dir.iterdir()),
        }

    rows.append(one("m3b_ok", list(OK_FDI)))
    rows.append(one("m3b_missing_glb", list(OK_FDI), drop_glb=True,
                    declared_fdi=list(OK_FDI)))
    rows.append(one("m3b_no_manifest", list(OK_FDI), no_manifest=True))
    rows.append(one("m3b_failed", list(OK_FDI), status="failed"))
    return rows


def main() -> int:
    inputs = build_inputs()
    presets = build_presets()

    registry = {
        "scope": "m3b_isolated_only",
        "isolated_root": str(HERE),
        "isolated_output_root": str(OUTPUT_ROOT),
        "isolated_db": str(DB_DIR / "m3b_test.sqlite3"),
        "sample_kind": "synthetic",
        "dental_semantics": "NOT_VERIFIED",
        "inputs": inputs,
        "presets": presets,
    }
    path = HERE / "sample_registry.json"
    path.write_text(json.dumps(registry, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    print(f"[ok] inputs={len(inputs)} presets={len(presets)} -> {path}")
    for row in inputs:
        print(f"  input  {row['file']:<22} {row['size_bytes']:>8} B  {row['note']}")
    for row in presets:
        print(f"  preset {row['sample_id']:<18} files={row['files']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
