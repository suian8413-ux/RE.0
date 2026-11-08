"""
M2 隔离测试样本生成器。

只产出三类允许样本（用户 V5-M2-AUTO-001 §四）：
  1. 公开非患者模型（复制自 M1 已下载的 three.js 官方示例，非患者数据）
  2. 隔离生成的合成网格（trimesh，真实顶点/面/法线）
  3. 由合成几何构成的「预置产物目录」，用于不依赖 GPU 的契约/QC 测试

所有输出写入 m2_isolated/，不读取 output/、data/raw/、任何病例 ID 文件，
不连接任何数据库。

运行： <venv-python> m2_isolated/make_samples.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INPUTS = HERE / "inputs"
# qc.py 的四类检查按 <root_dir>/output/<sample_id> 定位产物，
# 因此隔离根必须是 m2_isolated/ 本身，输出目录为 m2_isolated/output/。
OUTPUT_ROOT = HERE / "output"
ASSETS = HERE / "assets"

# 清理早期误建的 root/output 结构（仅本脚本自建目录，可重建）
_legacy = HERE / "root"
if _legacy.is_dir():
    import shutil as _shutil
    _shutil.rmtree(_legacy)
M1_ASSETS = REPO / "docs" / "migration" / "v4_to_v5" / "m1_evidence" / "assets"

for d in (INPUTS, OUTPUT_ROOT, ASSETS, HERE / "db", HERE / "logs",
          HERE / "screenshots", HERE / "tests"):
    d.mkdir(parents=True, exist_ok=True)

# 下颌 14 类 FDI（与 predictor.FDI_MAP_LOWER 一致），预置产物只用前 4 颗
PRESET_FDI = (31, 32, 41, 42)
WISDOM = (18, 28, 38, 48)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_public_models() -> list[dict]:
    """公开非患者模型：来自 M1 已下载的 three.js 官方示例与隔离生成网格。"""
    out = []
    for name in ("test_mesh.stl", "test_mesh.obj", "test_tooth.glb"):
        src = M1_ASSETS / name
        if not src.is_file():
            raise RuntimeError(f"M1 资产缺失：{src}")
        dst = INPUTS / name
        shutil.copy2(src, dst)
        out.append({"file": name, "kind": "isolated_generated_mesh",
                    "sha256": sha256(dst), "size": dst.stat().st_size})
    # 公开示例模型（非患者）：用于格式覆盖，不作为牙齿语义样本
    src = M1_ASSETS / "LeePerrySmith.glb"
    if src.is_file():
        dst = INPUTS / "public_head.glb"
        shutil.copy2(src, dst)
        out.append({"file": "public_head.glb", "kind": "public_non_patient_model",
                    "source": "threejs.org/examples/models/gltf/LeePerrySmith/LeePerrySmith.glb",
                    "sha256": sha256(dst), "size": dst.stat().st_size})
    return out


def build_synthetic_input() -> list[dict]:
    """合成输入网格：用于分割调用链 smoke，明确不是牙颌几何。"""
    import trimesh

    out = []
    # 牙弓状组合：多个胶囊沿弧线排布，纯粹为几何多样性，无医学语义
    parts = []
    for i in range(6):
        tooth = trimesh.creation.capsule(height=1.4, radius=0.55, count=[16, 8])
        import numpy as np
        ang = -0.9 + i * 0.36
        tooth.apply_translation([2.6 * np.sin(ang), 0.0, 2.6 * np.cos(ang) - 1.2])
        parts.append(tooth)
    arch = trimesh.util.concatenate(parts)
    stl = INPUTS / "synthetic_arch.stl"
    arch.export(stl, file_type="stl")
    out.append({"file": stl.name, "kind": "synthetic_non_dental",
                "vertices": int(len(arch.vertices)), "faces": int(len(arch.faces)),
                "sha256": sha256(stl), "size": stl.stat().st_size})

    # 负例：合法 STL 文件头但 0 个三角面（trimesh 无法导出空网格，直接写二进制 STL）
    empty = INPUTS / "empty_mesh.stl"
    empty.write_bytes(b"\x00" * 80 + (0).to_bytes(4, "little"))
    out.append({"file": empty.name, "kind": "negative_empty_mesh",
                "sha256": sha256(empty), "size": empty.stat().st_size})

    # 负例：后缀合法但内容非网格
    bad = INPUTS / "not_a_mesh.stl"
    bad.write_text("this is definitely not a mesh\n", encoding="utf-8")
    out.append({"file": bad.name, "kind": "negative_corrupt_mesh",
                "sha256": sha256(bad), "size": bad.stat().st_size})
    return out


def write_manifest(sample_dir: Path, sample_id: str, fdi_ids: list[int],
                   *, status: str = "success", extra_warnings: list[str] | None = None) -> None:
    """使用 V4 的真实 Manifest 结构（pydantic）生成，保证与 qc.py 兼容。"""
    sys.path.insert(0, str(REPO))
    from src.agent.schemas import Manifest, ToothOutput

    teeth = [ToothOutput(fdi_id=f, stl_path=str(sample_dir / f"tooth_{f}.stl"),
                         glb_path=str(sample_dir / f"tooth_{f}.glb")) for f in fdi_ids]
    m = Manifest(
        sample_id=sample_id, jaw="lower", mode="no_cut", status=status,
        input={"path": str(INPUTS / "synthetic_arch.stl"), "sha256": "preset"},
        model={"path": "isolated-preset", "sha256": "preset"},
        re0_git="m2-isolated",
        fdi_ids=list(fdi_ids), teeth=teeth,
        warnings=["no_annotation"] + list(extra_warnings or []),
    )
    tmp = sample_dir / "manifest.json.tmp"
    tmp.write_text(json.dumps(m.model_dump(mode="json"), ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(sample_dir / "manifest.json")


def build_preset_products() -> list[dict]:
    """预置合成单牙产物：供不依赖 GPU 的 Artifact/QC/manifest 契约测试。"""
    import trimesh

    out = []

    def one(sample_id: str, fdi_ids: list[int], *, status="success",
            drop_glb: bool = False, add_wisdom: bool = False,
            no_manifest: bool = False, extra_warnings=None) -> dict:
        d = OUTPUT_ROOT / sample_id
        d.mkdir(parents=True, exist_ok=True)
        all_ids = list(fdi_ids) + ([48] if add_wisdom else [])
        for k, f in enumerate(all_ids):
            mesh = trimesh.creation.icosphere(subdivisions=2, radius=0.6 + k * 0.03)
            mesh.export(d / f"tooth_{f}.stl", file_type="stl")
            if not (drop_glb and f == fdi_ids[0]):
                mesh.export(d / f"tooth_{f}.glb", file_type="glb")
        if not no_manifest:
            write_manifest(d, sample_id, fdi_ids, status=status,
                           extra_warnings=extra_warnings)
        # 供前端 manifest 引用的 GLB 副本
        for f in all_ids:
            g = d / f"tooth_{f}.glb"
            if g.is_file():
                shutil.copy2(g, ASSETS / f"{sample_id}_tooth_{f}.glb")
        return {"sample_id": sample_id, "fdi_ids": fdi_ids,
                "flags": {"drop_glb": drop_glb, "add_wisdom": add_wisdom,
                          "no_manifest": no_manifest, "status": status}}

    out.append(one("m2_synthetic_ok", list(PRESET_FDI), extra_warnings=["synthetic_sample"]))
    out.append(one("m2_missing_glb", list(PRESET_FDI), drop_glb=True))
    out.append(one("m2_wisdom_present", list(PRESET_FDI), add_wisdom=True))
    out.append(one("m2_no_manifest", list(PRESET_FDI), no_manifest=True))
    out.append(one("m2_failed_status", list(PRESET_FDI), status="failed"))
    return out


def main() -> int:
    print("=== 隔离样本生成 ===")
    public = copy_public_models()
    synthetic = build_synthetic_input()
    presets = build_preset_products()

    registry = {
        "scope": "m2_isolated_only",
        "statement": "全部样本为公开非患者模型或隔离生成的合成网格；不含真实患者/病例数据，不来自 output/ 正式产物。",
        "dental_semantics": "NOT_VERIFIED —— 合成网格不是牙颌几何，FDI 标签无医学意义，不得作为牙齿分割验收。",
        "public_models": public,
        "synthetic_inputs": synthetic,
        "preset_products": presets,
        "isolated_root": str(HERE),
        "isolated_output_root": str(OUTPUT_ROOT),
        "qc_root_dir": str(HERE),
        "isolated_db": str(HERE / "db" / "m2_test.sqlite3"),
    }
    (HERE / "sample_registry.json").write_text(
        json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")

    for group, items in (("public", public), ("synthetic", synthetic), ("preset", presets)):
        print(f"[{group}] {len(items)} 项")
        for it in items:
            print("   ", json.dumps(it, ensure_ascii=False))
    print(f"=== registry written: {(HERE / 'sample_registry.json').stat().st_size} bytes ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
