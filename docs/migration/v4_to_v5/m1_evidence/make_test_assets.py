"""
M1 隔离测试资产生成脚本（仅用于三维加载/格式验收，非患者数据、非产物数据）。

用途：
- 生成真实可解析的 GLB / STL / OBJ 网格文件，供三种 loader 验收。
- 生成 manifest.json（前端不拼路径，URL 由后端提供）。
- 校验外部公开真实模型（three.js 官方示例）的 GLB 头。

资产来源（均非患者数据、非 output/ 正式产物）：
  * 静态致密公开模型：Nefertiti.glb、LeePerrySmith.glb  —— threejs.org 官方示例，curl 下载
  * 骨骼动画公开模型：Flamingo.glb、Horse.glb、Parrot.glb —— 保留用于 GLTFLoader 兼容性验证
  * 隔离生成网格：test_tooth.glb / test_mesh.stl / test_mesh.obj —— trimesh 生成，真实顶点/面/法线

运行：
  <venv-python> docs/migration/v4_to_v5/m1_evidence/make_test_assets.py

输出目录：同目录 assets/
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

# 主验收样本（静态、几何致密、视觉清晰）
PUBLIC_STATIC_GLB = ("Nefertiti.glb", "LeePerrySmith.glb")
# 兼容性样本（骨骼动画模型，静态姿态下几何稀疏，仅验证解析能力）
EXTERNAL_ANIM_GLB = ("Flamingo.glb", "Horse.glb", "Parrot.glb")
ALL_EXTERNAL_GLB = PUBLIC_STATIC_GLB + EXTERNAL_ANIM_GLB


def check_glb(path: Path) -> int:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise RuntimeError(f"不是有效 GLB：{path}")
    version, length = struct.unpack_from("<II", data, 4)
    if version != 2 or length != len(data):
        raise RuntimeError(f"GLB 头不一致：{path} version={version} length={length} size={len(data)}")
    return len(data)


def build_meshes() -> dict[str, int]:
    """用 trimesh 生成真实三角网格（真实顶点/面/法线），导出 GLB / STL / OBJ。"""
    import trimesh

    sizes: dict[str, int] = {}

    # 对象：胶囊状致密网格（近似牙冠几何，纯合成，不含任何患者信息）
    tooth = trimesh.creation.capsule(height=1.5, radius=0.72, count=[32, 16])
    glb_path = ASSETS / "test_tooth.glb"
    tooth.export(glb_path, file_type="glb")
    sizes[glb_path.name] = glb_path.stat().st_size
    sizes["__glb_faces__"] = int(len(tooth.faces))
    sizes["__glb_vertices__"] = int(len(tooth.vertices))

    # 对象：细分二十面体（闭合曲面，带法线）
    sphere = trimesh.creation.icosphere(subdivisions=3, radius=1.0)
    stl_path = ASSETS / "test_mesh.stl"
    sphere.export(stl_path, file_type="stl")
    sizes[stl_path.name] = stl_path.stat().st_size
    sizes["__stl_faces__"] = int(len(sphere.faces))
    sizes["__stl_vertices__"] = int(len(sphere.vertices))

    # 对象：圆环（带孔拓扑，验证非平凡几何）
    torus = trimesh.creation.torus(major_radius=1.0, minor_radius=0.35,
                                   major_sections=48, minor_sections=16)
    obj_path = ASSETS / "test_mesh.obj"
    torus.export(obj_path, file_type="obj")
    sizes[obj_path.name] = obj_path.stat().st_size
    sizes["__obj_faces__"] = int(len(torus.faces))
    sizes["__obj_vertices__"] = int(len(torus.vertices))
    return sizes


def write_manifest(sizes: dict[str, int]) -> None:
    objects = []
    primary_glb = list(PUBLIC_STATIC_GLB) + ["test_tooth.glb"]
    palette = ("#14b8a6", "#06b6d4", "#0d9488")
    for i, name in enumerate(primary_glb):
        objects.append({
            "id": f"glb-{i + 1:02d}",
            "name": name.removesuffix(".glb"),
            "url": f"/test-assets/{name}",
            "format": "glb",
            "color": palette[i % len(palette)],
            "fdi": None,
        })
    objects.append({
        "id": "stl-01", "name": "test_mesh (STL)",
        "url": "/test-assets/test_mesh.stl", "format": "stl",
        "color": "#e8b45c", "fdi": None,
    })
    objects.append({
        "id": "obj-01", "name": "test_mesh (OBJ)",
        "url": "/test-assets/test_mesh.obj", "format": "obj",
        "color": "#a78bfa", "fdi": None,
    })

    manifest = {
        "schema": "re0.viewport.manifest/v1",
        "source": "m1-isolated-test-assets",
        "note": "静态公开示例模型 + 隔离环境生成的测试网格；非患者数据、非 output/ 正式产物。fdi 恒为 null，不伪造牙位。",
        "objects": objects,
        "external_anim_models_for_compat": [
            {"name": n, "url": f"/test-assets/{n}"} for n in EXTERNAL_ANIM_GLB
        ],
        "geometry_facts": {k: v for k, v in sizes.items() if k.startswith("__")},
    }
    (ASSETS / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    print("=== 校验外部公开真实 GLB ===")
    for name in ALL_EXTERNAL_GLB:
        p = ASSETS / name
        if not p.is_file():
            print(f"MISSING {name}")
            return 1
        print(f"OK {name} {check_glb(p)} bytes")

    print("=== 生成 GLB / STL / OBJ 真实网格 ===")
    sizes = build_meshes()
    for k, v in sizes.items():
        print(f"{k}: {v}")

    write_manifest(sizes)
    print(f"=== manifest: {(ASSETS / 'manifest.json').stat().st_size} bytes ===")
    print("=== assets ===")
    for p in sorted(ASSETS.iterdir()):
        print(f"{p.stat().st_size:>10} {p.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
