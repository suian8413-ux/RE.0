# -*- coding: utf-8 -*-
"""M3-C 隔离环境准备：Agent 调用链 E2E 所需的输入、预置产物与产物库。

与 M3-B 的关系：
  M3-B 验证的是 **工具层**（ToolSpec 契约 + 直接 registry.call）；
  M3-C 验证的是 **Agent 层**（自然语言 → 意图 → 计划 → 授权 → 执行 → 反馈）。
  因此本目录需要一份「已登记进产物库」的样本，让 READ 类工具
  （list_artifacts / get_qc_report / export_artifacts）在 Agent 路径下
  有真实数据可读，而不是靠 Mock。

样本来源（与 M3-B 同口径，全部非患者数据）：
  1. M1 已下载的 three.js 官方示例网格（公开非患者模型）
  2. trimesh 隔离生成的合成圆环（非牙颌几何）
  3. 由合成几何构成的预置产物目录

禁止：读取 output/、data/raw/、任何病例 ID 文件、任何生产数据库。

产出：
  m3c_isolated/inputs/            6 个输入（2 可用 + 3 负例 + 1 大文件占位）
  m3c_isolated/output/m3c_ok/     正常样本（2 颗牙，STL+GLB 齐全）
  m3c_isolated/output/m3c_broken/ 产物不完整（缺 1 个 GLB）
  m3c_isolated/db/m3c_test.sqlite3  独立产物库（含已登记产物）

运行： <venv-python> m3c_isolated/prepare.py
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
DB_PATH = DB_DIR / "m3c_test.sqlite3"
M1_ASSETS = REPO / "docs" / "migration" / "v4_to_v5" / "m1_evidence" / "assets"

for _d in (INPUTS, OUTPUT_ROOT, DB_DIR, LOGS):
    _d.mkdir(parents=True, exist_ok=True)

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
    import trimesh

    rows: list[dict] = []

    public = M1_ASSETS / "test_mesh.stl"
    if not public.is_file():
        raise RuntimeError(f"M1 公开样本缺失：{public}")
    shutil.copy2(public, INPUTS / "public_mesh.stl")
    rows.append(_record(INPUTS / "public_mesh.stl",
                        "public_non_patient_model",
                        "three.js 官方示例，非患者数据"))

    arch = trimesh.creation.torus(major_radius=1.0, minor_radius=0.25,
                                  major_segments=48, minor_segments=12)
    arch.export(INPUTS / "synthetic_arch.stl", file_type="stl")
    rows.append(_record(INPUTS / "synthetic_arch.stl",
                        "synthetic_non_dental",
                        "合成圆环，非真实牙颌；仅用于契约测试"))

    arch.export(INPUTS / "synthetic_arch.obj", file_type="obj")
    rows.append(_record(INPUTS / "synthetic_arch.obj",
                        "synthetic_non_dental", "同上，OBJ 格式"))

    bad_ext = INPUTS / "not_a_mesh.txt"
    bad_ext.write_text("this is not a mesh\n", encoding="utf-8")
    rows.append(_record(bad_ext, "negative_unsupported_format",
                        ".txt 不在白名单"))

    bad_body = INPUTS / "corrupt_mesh.stl"
    bad_body.write_bytes(b"\x00\x01\x02\x03not an stl payload" * 8)
    rows.append(_record(bad_body, "negative_corrupt", "无法解析为三角网格"))

    empty = INPUTS / "empty_mesh.stl"
    empty.write_bytes(b"solid empty\nendsolid empty\n")
    rows.append(_record(empty, "negative_empty_mesh", "0 面片"))
    return rows


def write_manifest(sample_dir: Path, sample_id: str, fdi_ids: list[int],
                   *, status: str = "success") -> None:
    """用 V4 真实 Manifest 结构生成，保证与 qc.py / manifest_adapter 兼容。"""
    from src.agent.schemas import Manifest, ToothOutput

    teeth = [ToothOutput(fdi_id=f,
                         stl_path=str(sample_dir / f"tooth_{f}.stl"),
                         glb_path=str(sample_dir / f"tooth_{f}.glb"))
             for f in fdi_ids]
    manifest = Manifest(
        sample_id=sample_id, jaw="lower", mode="no_cut", status=status,
        input={"path": str(INPUTS / "synthetic_arch.stl"), "sha256": "preset"},
        model={"path": "m3c-isolated-preset", "sha256": "preset"},
        re0_git="m3c-isolated",
        fdi_ids=list(fdi_ids), teeth=teeth,
        warnings=["no_annotation", "synthetic_sample"],
    )
    tmp = sample_dir / "manifest.json.tmp"
    tmp.write_text(
        json.dumps(manifest.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8")
    tmp.replace(sample_dir / "manifest.json")


def build_presets() -> list[dict]:
    import trimesh

    rows: list[dict] = []

    def one(sample_id: str, fdi_ids: list[int], *, drop_glb: bool = False
            ) -> dict:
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
        write_manifest(sample_dir, sample_id, fdi_ids)
        return {"sample_id": sample_id, "drop_glb": drop_glb,
                "files": sorted(p.name for p in sample_dir.iterdir())}

    rows.append(one("m3c_ok", list(OK_FDI)))
    rows.append(one("m3c_broken", list(OK_FDI), drop_glb=True))
    return rows


def register_artifacts() -> dict:
    """把 m3c_ok 真实登记进产物库（走统一 ToolExecutor + 服务端票据）。"""
    from src.agent.tools.registry import ToolRegistry
    from src.agent.tools.imaging_tools import register_imaging_tools
    from src.agent.v5.authorization import get_authority, reset_authority

    reset_authority()
    registry = ToolRegistry()
    register_imaging_tools(registry, HERE, db_path=DB_PATH,
                           sample_kind="synthetic")

    authority = get_authority()
    args = {"sample_id": "m3c_ok",
            "input_path": "inputs/synthetic_arch.stl"}
    grant = authority.issue(principal="prepare", conversation_id="prepare",
                            plan_id="prepare", plan_version=1, step_id="s1",
                            tool_id="collect_imaging_result", arguments=args,
                            task_id="prepare")
    # 票据绑定校验需要完整上下文（plan/version/step/task 全部参与比对）
    grant_ctx = {"principal": "prepare", "conversation_id": "prepare",
                 "plan_id": "prepare", "plan_version": 1, "step_id": "s1",
                 "task_id": "prepare"}
    result = registry.call(
        "collect_imaging_result", args, confirmation_token=grant.token,
        grant_context=grant_ctx)
    if not result.ok:
        raise RuntimeError(f"登记 m3c_ok 失败：{result.error}")
    data = result.data or {}

    # 视口 manifest 由 collect 写入 output/m3c_ok/agent/viewport_manifest.json
    manifest_path = OUTPUT_ROOT / "m3c_ok" / "agent" / "viewport_manifest.json"
    return {"status": data.get("status"),
            "artifact_count": data.get("artifact_count"),
            "qc_overall": (data.get("qc") or {}).get("overall"),
            "viewport_manifest": str(manifest_path),
            "viewport_manifest_exists": manifest_path.is_file()}


def main() -> int:
    if DB_PATH.exists():
        DB_PATH.unlink()
    inputs = build_inputs()
    presets = build_presets()
    reg = register_artifacts()

    record = {
        "scope": "m3c_isolated_only",
        "isolated_root": str(HERE),
        "isolated_output_root": str(OUTPUT_ROOT),
        "isolated_db": str(DB_PATH),
        "sample_kind": "synthetic",
        "dental_semantics": "NOT_VERIFIED",
        "inputs": inputs,
        "presets": presets,
        "artifact_registration": reg,
    }
    path = HERE / "sample_registry.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    print(f"[ok] inputs={len(inputs)} presets={len(presets)} "
          f"artifacts={reg['artifact_count']} qc={reg['qc_overall']}")
    for row in presets:
        print(f"  preset {row['sample_id']:<14} files={row['files']}")
    print(f"  viewport_manifest={reg['viewport_manifest_exists']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
