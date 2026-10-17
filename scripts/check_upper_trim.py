"""上颌预处理"保留比例异常"诊断（只读，不改任何文件）。

用法（在项目根目录）:
    python scripts/check_upper_trim.py                 # 抽查前 5 个上颌样本
    python scripts/check_upper_trim.py 0EJBIPTC        # 指定样本基名
    python scripts/check_upper_trim.py path/to/x.obj   # 指定文件

输出每个样本的：数据真实路径、网格尺度/单位、标注背景占比、up 轴、
投影分布、keep_frac，以及一句话结论。
"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
import trimesh

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_ROOT, os.path.join(_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 不依赖云端 synth_crown_only.py 的版本：常量/up 轴估计在本脚本内自包含。
# 云端那份文件可能较旧（实测缺 TOOTH_FDI），只把 trim_crown_only 作为可选项。
TOOTH_FDI = set(range(11, 49))
KEEP_FRAC_RANGE = (0.05, 0.98)
try:
    from preprocess.synth_crown_only import trim_crown_only  # noqa: E402
except Exception:  # noqa: BLE001
    trim_crown_only = None


def estimate_up_axis(verts, tooth_mask):
    """与 synth_crown_only.estimate_up_axis 同式（本地自包含副本）。"""
    v_tooth, v_other = verts[tooth_mask], verts[~tooth_mask]
    if len(v_other) >= 50:
        c = v_other - v_other.mean(axis=0)
        _, evec = np.linalg.eigh(c.T @ c / len(c))
        up = evec[:, 0]
    else:
        d = (v_tooth.mean(axis=0) - v_other.mean(axis=0)
             if len(v_other) else np.array([0.0, 0.0, 1.0]))
        up = d / max(np.linalg.norm(d), 1e-9)
    if np.dot(up, v_tooth.mean(axis=0) - v_other.mean(axis=0)) < 0:
        up = -up
    return up / np.linalg.norm(up)


def _norm_base(name):
    base = os.path.splitext(os.path.basename(str(name)))[0]
    for suf in ("_upper", "_lower", ".obj", ".stl", ".ply"):
        base = base.replace(suf, "")
    return base


def _find_pair(raw_dir, anno_dir, name):
    base = _norm_base(name)
    if os.path.isfile(str(name)):
        obj = str(name)
        base = _norm_base(obj)
    else:
        obj = None
        for ext in (".obj", ".stl", ".ply"):
            cand = os.path.join(raw_dir, f"{base}_upper{ext}")
            if os.path.isfile(cand):
                obj = cand
                break
    js = os.path.join(anno_dir, f"{base}_upper.json")
    if obj is None or not os.path.isfile(obj):
        return base, None, js if os.path.isfile(js) else None
    return base, obj, js if os.path.isfile(js) else None


def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_one(base, obj, js, raw_dir, anno_dir):
    print("=" * 78)
    print(f"样本 {base}")
    print(f"  mesh : {os.path.realpath(obj) if obj else '(缺失)'}")
    print(f"  json : {os.path.realpath(js) if js else '(缺失)'}")
    if obj is None:
        print("  结论：找不到 .obj，跳过")
        return
    if js is None:
        print("  结论：找不到同名 JSON，无法切割（会被记为“无 JSON”）")
        return

    m = trimesh.load(obj, process=False)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(
            [g for g in m.geometry.values() if isinstance(g, trimesh.Trimesh)])
    v = np.asarray(m.vertices, dtype=np.float64)
    f = np.asarray(m.faces, dtype=np.int64)
    raw = np.asarray(json.load(open(js, encoding="utf-8"))["labels"], dtype=np.int64)

    tooth = np.isin(raw, list(TOOTH_FDI))
    n = len(v)
    extent = v.max(axis=0) - v.min(axis=0)
    zero_frac = float((raw == 0).mean())

    print(f"  V={n:,}  F={len(f):,}  labels={len(raw):,}")
    print(f"  bbox extent = {np.round(extent, 3)}  (max={extent.max():.3f})")
    print(f"  标注背景占比 = {zero_frac:.1%}   tooth_verts = {int(tooth.sum()):,} "
          f"({tooth.mean():.1%})")
    print(f"  FDI 取值 = {sorted(set(raw.tolist()))[:20]}")

    if tooth.sum() < 100:
        print("  结论：牙齿标注顶点 <100，会报“牙齿标注顶点过少”")
        return

    up = estimate_up_axis(v, tooth)
    proj = v @ up
    h_low = float(np.percentile(proj[tooth], 0.5))
    keep = proj >= (h_low - 0.5)
    keep_frac = float(keep.mean())
    below = proj[~tooth] < h_low if (~tooth).any() else np.zeros(0, bool)
    print(f"  up = {np.round(up, 3)}   tooth proj min/max = "
          f"{proj[tooth].min():.2f}/{proj[tooth].max():.2f}")
    print(f"  非牙顶点低于“最低牙-0.5”的比例 = {below.mean():.1%}"
          if len(below) else "  无非牙顶点")
    print(f"  keep_frac @ margin=0.5 = {keep_frac:.4f}  "
          f"(允许范围 {KEEP_FRAC_RANGE})")

    # 结论判定（按证据强弱排序）
    reasons = []
    if extent.max() < 1.0:
        reasons.append("网格尺度像米/厘米而不是毫米（0.5mm margin 失真）")
    if zero_frac < 0.01:
        reasons.append("标注几乎没有背景（像是全牙/牙冠-only 标签）")
    if len(below) and below.mean() < 0.01:
        reasons.append("非牙顶点几乎都不低于最低牙顶点（网格可能已是牙冠域）")
    if keep_frac > KEEP_FRAC_RANGE[1]:
        reasons.append(f"keep_frac={keep_frac:.1%} 超过上限 {KEEP_FRAC_RANGE[1]:.0%}，触发护栏")
    if not reasons:
        reasons.append("正常，可以切割")
    print("  结论：" + "；".join(reasons))

    # 用真实函数复跑一遍，确认报错一致（云端模块导入失败则跳过）
    if trim_crown_only is None:
        print("  trim_crown_only -> 云端模块导入失败，跳过复跑（不影响上面的统计）")
        return
    try:
        _, _, _, _, info = trim_crown_only(v, f, raw)
        print(f"  trim_crown_only -> 成功: {info}")
    except ValueError as e:
        print(f"  trim_crown_only -> ValueError: {e}")


def main():
    ap = argparse.ArgumentParser(description="上颌预处理保留比例诊断（只读）")
    ap.add_argument("names", nargs="*", help="样本基名或 .obj 路径（缺省抽查前 5 个）")
    ap.add_argument("--raw", default=os.path.join(_ROOT, "data/raw/train/upper"))
    ap.add_argument("--anno", default=os.path.join(_ROOT, "data/annotations/upper"))
    ap.add_argument("--limit", type=int, default=5)
    args = ap.parse_args()

    print("=" * 78)
    print(f"raw_dir  -> {os.path.realpath(args.raw)}")
    print(f"anno_dir -> {os.path.realpath(args.anno)}")
    sc = os.path.join(_ROOT, "src/preprocess/synth_crown_only.py")
    if os.path.isfile(sc):
        print(f"synth_crown_only.py md5 = {_md5(sc)}")
    print("=" * 78)

    if not os.path.isdir(args.raw):
        print(f"找不到上颌目录: {args.raw}")
        return
    names = list(args.names)
    if not names:
        names = sorted(
            fn[:-4] for fn in os.listdir(args.raw)
            if fn.lower().endswith((".obj", ".stl", ".ply")))[: args.limit]
    for name in names:
        base, obj, js = _find_pair(args.raw, args.anno, name)
        check_one(base, obj, js, args.raw, args.anno)
    print("=" * 78)
    print("完成。把上面每个样本的“结论”那几行发回来即可。")


if __name__ == "__main__":
    main()
