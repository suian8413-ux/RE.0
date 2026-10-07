"""跨域差异诊断：训练样本 vs 外部网格，全维度对比报告。

只读诊断——不修改任何管线代码、不触碰 Flask 服务；仅调用现有模块并 dump 结果。
覆盖: [A]网格信息 [B]拓扑 [C]法线朝向 [D]归一化后 [E]体素化后 [F]模型预测 [G]可视化dump

用法（项目根目录）:
  python scripts/diagnose_domain_gap.py
  python scripts/diagnose_domain_gap.py --train-obj <path> --train-json <path> --test-file <path>

默认:
  训练样本 = data/raw/train/lower/0EJBIPTC_lower.obj (+ data/annotations/lower/0EJBIPTC_lower.json)
  测试文件 = 桌面 12.stl
输出:
  标准输出全维度报告（===== 分隔便于截图）
  data/processed/_diag/domain_gap/ 下: 归一化后 PLY ×2、体素 NPZ ×2
"""
import argparse
import json as _json
import os
import sys
import time
from pathlib import Path

import numpy as np

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT / "src", _ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from preprocess.mesh_loader import load_mesh_as_arrays  # noqa: E402
from preprocess.normalization import (  # noqa: E402
    _detect_base_plane,
    normalize_and_align,
)
from preprocess.voxelizer import GRID_SIZE, PITCH, voxelize  # noqa: E402

DEFAULT_TEST = (r"C:\Users\岁安\Desktop\25软工01 厉彦恒  安全护宿 青春同行 "
                r"17862372036\12.stl")


def sep(title):
    print("\n" + "=" * 78)
    print(f"===== {title}")
    print("=" * 78, flush=True)


def weld(verts, faces, decimals=6):
    """按坐标去重（与管线内 weld_mesh_vertices 同思路，做拓扑统计用）。"""
    key = np.round(np.asarray(verts, np.float64), decimals)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    return uniq, inv.reshape(-1)[np.asarray(faces, np.int64)]


# ── [A] 网格基本信息 ─────────────────────────────────────────
def section_a(tag, path, verts, faces):
    sep(f"[A] 网格基本信息 — {tag}")
    sz = os.path.getsize(path) / 2 ** 20 if os.path.exists(path) else float("nan")
    print(f"路径: {path}")
    print(f"文件大小: {sz:.1f} MB")
    print(f"顶点数: {len(verts):,}   面片数: {len(faces):,}")
    print(f"顶点 dtype: {verts.dtype}   面片 dtype: {faces.dtype}")
    bmin, bmax = verts.min(0), verts.max(0)
    span = bmax - bmin
    print(f"包围盒 min: {np.round(bmin, 3)}")
    print(f"包围盒 max: {np.round(bmax, 3)}")
    print(f"各轴跨度: {np.round(span, 3)}   （最大跨度 {span.max():.3f}）")
    print(f"坐标全局范围: min {verts.min():.4f}   max {verts.max():.4f}")
    vw, fw = weld(verts, faces)
    print(f"坐标去重后顶点: {len(vw):,}   去重倍率 {len(verts)/max(len(vw),1):.2f}×"
          f"   （远大于 1 = 顶点不共享的“三角面汤”）")


# ── [B] 拓扑（焊接后网格） ───────────────────────────────────
def section_b(tag, verts, faces):
    sep(f"[B] 拓扑 — {tag}（在坐标去重后的网格上统计）")
    import trimesh

    vw, fw = weld(verts, faces)
    m = trimesh.Trimesh(vertices=vw, faces=fw, process=False)
    print(f"watertight（封闭）: {m.is_watertight}")
    e = np.sort(np.concatenate([fw[:, [0, 1]], fw[:, [1, 2]], fw[:, [2, 0]]]), axis=1)
    eu, cnt = np.unique(e, axis=0, return_counts=True)
    print(f"去重边: {len(eu):,}   非流形边(>2 面共享): {int((cnt > 2).sum()):,}"
          f"   边界边(只 1 面): {int((cnt == 1).sum()):,}")
    deg = np.bincount(fw.ravel(), minlength=len(vw))
    print(f"顶点度数: 平均 {deg.mean():.2f}（最小 {deg.min()} 最大 {deg.max()}）")
    tri = vw[fw].astype(np.float64)
    ar = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    print(f"面片面积: 中位 {np.median(ar):.8f}   p5 {np.percentile(ar, 5):.8f}"
          f"   p95 {np.percentile(ar, 95):.8f}")
    from scipy.spatial import cKDTree
    d, _ = cKDTree(vw).query(vw, k=2)
    nn = d[:, 1]
    print(f"最近邻顶点距离: 中位 {np.median(nn):.6f}   p5 {np.percentile(nn, 5):.6f}"
          f"   p95 {np.percentile(nn, 95):.6f}")
    return vw, fw


# ── [C] 法线与朝向 ───────────────────────────────────────────
def section_c(tag, vw, fw):
    sep(f"[C] 法线与朝向 — {tag}")
    import trimesh

    m = trimesh.Trimesh(vertices=vw, faces=fw, process=False)
    try:
        print(f"signed volume: {m.volume:.4f}"
              f"   （封闭网格: 正=绕向朝外; 非封闭时仅作参考）")
    except Exception as ex:  # noqa: BLE001
        print(f"signed volume 计算失败: {ex}")

    # 绕向一致性: 每条双面共享的无向边，两个面的方向应相反
    e = np.concatenate([fw[:, [0, 1]], fw[:, [1, 2]], fw[:, [2, 0]]])
    lo = np.minimum(e[:, 0], e[:, 1]); hi = np.maximum(e[:, 0], e[:, 1])
    sign = np.where(e[:, 0] == lo, 1, -1)
    keyv = lo.astype(np.int64) * np.int64(len(vw) + 1) + hi
    order = np.argsort(keyv, kind="stable")
    ks, sg = keyv[order], sign[order]
    bounds = np.flatnonzero(np.r_[True, ks[1:] != ks[:-1]])
    counts = np.diff(np.r_[bounds, len(ks)])
    sums = np.add.reduceat(sg, bounds)
    ok2 = int(((counts == 2) & (sums == 0)).sum())
    bad2 = int(((counts == 2) & (sums != 0)).sum())
    print(f"面片绕向一致性: 双面共享边 {ok2 + bad2:,} 条中"
          f" 一致 {ok2:,} / 不一致 {bad2:,}（{ok2/max(ok2+bad2,1):.1%} 一致）")

    tri = vw[fw].astype(np.float64)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ar = np.linalg.norm(n, axis=1)
    n = n / np.maximum(ar[:, None], 1e-12)
    w = ar / max(ar.sum(), 1e-12)
    for i, ax in enumerate("xyz"):
        print(f"  面积加权 |n·{ax}|: {float((np.abs(n[:, i]) * w).sum()):.3f}"
              f"   （≈1 = 表面几乎全部朝向该轴）")

    c = vw.astype(np.float64) - vw.mean(0)
    ev, evec = np.linalg.eigh(c.T @ c / len(c))
    o = ev.argsort()[::-1]
    print(f"PCA 特征值比: {np.round(ev[o] / ev.sum(), 3).tolist()}")
    print(f"PCA 主轴(最大方差方向): {np.round(evec[:, o[0]], 3)}")


# ── [D] 归一化后 ─────────────────────────────────────────────
def section_d(tag, verts, faces, json_path=None):
    sep(f"[D] 归一化后 — {tag}")
    keep = _detect_base_plane(np.asarray(verts, np.float64))
    rem = 1.0 - keep.mean()
    note = ""
    if rem > 0.7 or rem < 0.02:
        note = "   ← 超出 2%~70% 范围，RANSAC 已回退为“不剔除”"
    print(f"RANSAC 底座平面剔除比例: {rem:.1%}{note}")
    vn, fn = normalize_and_align(verts, faces, jaw="lower")
    vn = np.asarray(vn, np.float64)
    print(f"归一化后包围盒 min: {np.round(vn.min(0), 3)}")
    print(f"归一化后包围盒 max: {np.round(vn.max(0), 3)}")
    clip = int((np.abs(vn) > 0.999).any(axis=1).sum())
    print(f"触及 [-1,1] 盒壁(clip)的顶点: {clip:,} ({clip/len(vn):.2%})"
          f"   （高比例 = 有几何被切平在盒壁上）")
    if json_path and os.path.exists(json_path):
        with open(json_path, encoding="utf-8") as fh:
            raw = np.asarray(_json.load(fh)["labels"], dtype=np.int64)
        raw = np.where(np.isin(raw, [38, 48]), 0, raw)
        fg = raw > 0
        if fg.any():
            tv = vn[fg]
            print(f"牙齿区域(标注)包围盒 min: {np.round(tv.min(0), 3)}"
                  f"   max: {np.round(tv.max(0), 3)}")
            print(f"牙齿区域质心: {np.round(tv.mean(0), 3)}"
                  f"   标注比例: {fg.mean():.1%}")
            print(f"出现的 FDI: {sorted(set(np.unique(raw[fg]).tolist()))}")
    return vn, fn


# ── [E] 体素化后 ─────────────────────────────────────────────
def section_e(tag, voxel):
    sep(f"[E] 体素化后 (128³) — {tag}")
    from scipy import ndimage

    print(f"前景占比: {voxel.mean():.4f} ({voxel.mean():.2%})")
    lab, n = ndimage.label(voxel > 0)
    print(f"前景连通域个数: {n}")
    if n:
        sizes = np.bincount(lab.ravel())[1:]
        top = np.sort(sizes)[::-1][:5]
        print(f"最大连通域体积 top5: {top.tolist()}")
    idx = np.argwhere(voxel > 0)
    if len(idx):
        print(f"前景质心: {idx.mean(0).round(1).tolist()}"
              f"   前景跨度: {(idx.max(0) - idx.min(0)).tolist()}")


# ── [F] 模型预测 ─────────────────────────────────────────────
def section_f(tag, model, device, voxel, label_npy=None, vn=None, fn=None):
    sep(f"[F] 模型预测 — {tag}")
    from inference.predictor import run_inference
    from preprocess.curvature import build_model_input

    t0 = time.time()
    model_in = build_model_input(voxel, vn, fn) if vn is not None else voxel
    pred, _ = run_inference(model, model_in, device)
    print(f"推理耗时 {time.time()-t0:.1f}s")
    print(f"预测出现的类别: {sorted(np.unique(pred).tolist())}")
    for c in range(1, 15):
        n = int((pred == c).sum())
        if n:
            print(f"  class {c:2d}: {n:,} 体素")
    print(f"预测前景总计: {int((pred > 0).sum()):,} ({float((pred > 0).mean()):.2%})")
    if label_npy and os.path.exists(label_npy):
        lab = np.load(label_npy)
        dices = []
        for c in range(1, 15):
            p, t = pred == c, lab == c
            if t.sum() == 0 and p.sum() == 0:
                continue
            dices.append(2.0 * float((p & t).sum()) / max(int(p.sum() + t.sum()), 1))
        print(f"对已存训练标签 npy 的逐类 voxel Dice 均值: {np.mean(dices):.3f}"
              f"（{len(dices)} 类参与）")


def main():
    ap = argparse.ArgumentParser(description="训练样本 vs 外部网格 全维度诊断")
    ap.add_argument("--train-obj",
                    default=str(_ROOT / "data/raw/train/lower/0EJBIPTC_lower.obj"))
    ap.add_argument("--train-json",
                    default=str(_ROOT / "data/annotations/lower/0EJBIPTC_lower.json"))
    ap.add_argument("--test-file", default=DEFAULT_TEST)
    ap.add_argument("--jaw", default="lower", choices=["lower", "upper"])
    ap.add_argument("--checkpoint",
                    default=str(_ROOT / "models/finetuned/lower_unet_best.pth"))
    ap.add_argument("--out-dir",
                    default=str(_ROOT / "data/processed/_diag/domain_gap"))
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    sep(f"跨域差异诊断报告   train={Path(args.train_obj).name}"
        f"   test={Path(args.test_file).name}")

    cases = {}
    for tag, path in (("训练样本", args.train_obj), ("测试文件", args.test_file)):
        print(f"\n#### 载入 {tag}: {path}")
        t0 = time.time()
        verts, faces = load_mesh_as_arrays(path)
        verts = np.asarray(verts, np.float64)
        faces = np.asarray(faces, np.int64)
        print(f"（载入 {time.time()-t0:.1f}s）")
        section_a(tag, path, verts, faces)
        vw, fw = section_b(tag, verts, faces)
        section_c(tag, vw, fw)
        json_path = args.train_json if tag == "训练样本" else None
        vn, fn = section_d(tag, verts, faces, json_path=json_path)
        print(f"\n（体素化中… voxelize() 自带打印见下）")
        voxel = voxelize(vn, fn, grid_size=GRID_SIZE)
        section_e(tag, voxel)
        cases[tag] = dict(verts=verts, faces=faces, vn=vn, fn=fn, voxel=voxel)

    # ── [F] 模型预测（只加载一次模型）──
    print("\n\n#### 加载模型:", args.checkpoint)
    from inference.predictor import load_model
    model, device = load_model()
    print(f"设备: {device}")
    for tag in cases:
        label_npy = None
        if tag == "训练样本":
            base = Path(args.train_obj).stem
            cand = _ROOT / "data/processed/train" / f"{base}_label.npy"
            label_npy = str(cand) if cand.exists() else None
        section_f(tag, model, device, cases[tag]["voxel"], label_npy=label_npy,
                   vn=cases[tag]["vn"], fn=cases[tag]["fn"])

    # ── [G] 可视化 dump ──
    sep("[G] 可视化 dump")
    import trimesh

    for tag, name in (("训练样本", "train"), ("测试文件", "test")):
        c = cases[tag]
        ply = out_dir / f"{name}_normalized.ply"
        trimesh.Trimesh(vertices=c["vn"], faces=c["fn"], process=False).export(ply)
        npz = out_dir / f"{name}_voxel.npz"
        np.savez(npz, voxel=c["voxel"])
        print(f"{tag}: {ply}")
        print(f"{tag}: {npz}")
    print("\n报告结束。")


if __name__ == "__main__":
    main()
