"""牙冠域合成：把带标注的训练扫描切成 12.stl 式“牙冠-only 开放对象”。

用途（增量域对齐第一步）：Teeth3DS 扫描 = 牙冠+牙龈+下方封底大块（多数为实心、
个别天然偏薄）；12.stl = 只有牙冠、下方开放（薄壳）。本脚本把训练数据整形成
12.stl 的形态，混入原 600 例做微调，让模型见过“牙冠世界”。

自包含：仅依赖 numpy；自带 OBJ 读写，不 import 项目其他模块。
切割原理：沿“牙齿朝上”轴（由非牙顶点云的最小方差方向估计——牙龈/封底
平台是薄板，其法线即垂直方向；符号由“牙齿质心在上”修正），在最低牙齿
标注顶点下方 margin 处做平面切，删掉以下面片 → 开放切边（与 12.stl 的
开放边界同形态）；逐顶点 JSON 标注按保留顶点子集化，牙齿标注天然保留。

默认输入:  data/raw/train/lower/*.obj + data/annotations/lower/*.json
默认输出（只保存切好的文件，原文件不动、未切的不产出）:
  data/raw/train/lower_crown/<id>_lower.obj
  data/annotations/lower_crown/<id>_lower.json

用法（项目根目录）：
  python src/preprocess/synth_crown_only.py                    # 默认 150 例
  python src/preprocess/synth_crown_only.py --limit 150 --margin-mm 0.5
  python src/preprocess/synth_crown_only.py --limit 1 \
      --out-mesh data/processed/_diag/crown_smoke/mesh \
      --out-anno data/processed/_diag/crown_smoke/anno         # 冒烟

参数:
  --limit N        处理病例数（按文件名排序取前 N，默认 150）
  --margin-mm M    切面在“最低牙齿顶点”下方保留的牙龈领口深度（默认 0.5；
                   0=齐牙龈沟切，数值越大留越多牙龈）
  --tooth-pct P    牙齿最低点的稳健分位（默认 0.5，抗离群点）
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]  # src/preprocess/ → 项目根
TOOTH_FDI = set(range(11, 49))  # FDI 1x/2x/3x/4x（0=牙龈/背景）
KEEP_FRAC_RANGE = (0.05, 0.98)  # 保留比例护栏：超出视为切割异常，跳过该例


def load_obj(path):
    """极简 OBJ 读取（v/f，n-gon 扇形三角化），返回 (verts, faces)。"""
    verts, faces = [], []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if line.startswith("v "):
                p = line.split()
                verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) - 1 for t in line.split()[1:]]
                for k in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[k], idx[k + 1]))
    return (np.asarray(verts, dtype=np.float64),
            np.asarray(faces, dtype=np.int64))


def write_obj(path, verts, faces):
    with open(path, "w", encoding="utf-8") as f:
        for v in verts:
            f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
        for t in faces:
            f.write(f"f {t[0] + 1} {t[1] + 1} {t[2] + 1}\n")


def estimate_up_axis(verts, tooth_mask):
    """估计“牙齿朝上”方向（原始坐标）。

    非牙顶点云 = 牙龈 + 封底平台 → 近似薄板，最小方差方向 ≈ 垂直轴；
    符号修正：牙齿质心应位于非牙质心的“上方”。
    退化时回退为“牙齿质心 - 非牙质心”方向。
    """
    v_tooth, v_other = verts[tooth_mask], verts[~tooth_mask]
    if len(v_other) >= 50:
        c = v_other - v_other.mean(axis=0)
        ev, evec = np.linalg.eigh(c.T @ c / len(c))
        up = evec[:, 0]  # 最小方差方向
    else:
        d = (v_tooth.mean(axis=0) - v_other.mean(axis=0)
             if len(v_other) else np.array([0.0, 0.0, 1.0]))
        up = d / max(np.linalg.norm(d), 1e-9)
    if np.dot(up, v_tooth.mean(axis=0) - v_other.mean(axis=0)) < 0:
        up = -up
    return up / np.linalg.norm(up)


def trim_crown_only(verts, faces, labels, margin_mm=0.5, tooth_pct=0.5):
    """切割核心（纯函数，供 CLI 与预处理管线共用）。

    输入: verts (N,3) / faces (M,3) / labels (N,) 逐顶点 FDI（0=牙龈）
    返回: (verts2, faces2, labels2, used, info)
      used: 保留顶点在原数组中的索引（供逐顶点字段子集化）
      info: dict(frac, nv_in, nv_out, nf_in, nf_out)
    异常（无标注/保留比例异常）抛出 ValueError，由调用方决定跳过策略。
    """
    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int64)
    labels = np.asarray(labels, dtype=np.int64)
    if len(labels) != len(verts):
        raise ValueError(f"标注数 {len(labels)} != 顶点数 {len(verts)}")

    tooth = np.isin(labels, list(TOOTH_FDI))
    if tooth.sum() < 100:
        raise ValueError("牙齿标注顶点过少，跳过")

    up = estimate_up_axis(verts, tooth)
    proj = verts @ up
    h_low = float(np.percentile(proj[tooth], tooth_pct))
    h_cut = h_low - float(margin_mm)  # 单位随文件坐标（Teeth3DS 为 mm）

    keep_v = proj >= h_cut
    keep_f = keep_v[faces].all(axis=1)
    frac = float(keep_v.mean())
    if not (KEEP_FRAC_RANGE[0] <= frac <= KEEP_FRAC_RANGE[1]):
        raise ValueError(f"保留比例异常 {frac:.1%}（切割方向可能估计错误），跳过")

    used = np.unique(faces[keep_f])
    remap = np.full(len(verts), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    out_verts = verts[used]
    out_faces = remap[faces[keep_f]]
    out_labels = labels[used]
    info = dict(frac=frac, nv_in=len(verts), nv_out=len(used),
                nf_in=len(faces), nf_out=int(keep_f.sum()))
    return out_verts, out_faces, out_labels, used, info


def process_case(obj_path, json_path, out_mesh, out_anno, margin_mm, tooth_pct):
    verts, faces = load_obj(obj_path)
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    labels = np.asarray(data["labels"], dtype=np.int64)

    out_verts, out_faces, _lab, used, info = trim_crown_only(
        verts, faces, labels, margin_mm=margin_mm, tooth_pct=tooth_pct)

    os.makedirs(out_mesh, exist_ok=True)
    os.makedirs(out_anno, exist_ok=True)
    base = Path(obj_path).name  # <id>_lower.obj
    write_obj(os.path.join(out_mesh, base), out_verts, out_faces)

    out_data = {}
    for k, v in data.items():
        if isinstance(v, list) and len(v) == len(verts):
            out_data[k] = [v[i] for i in used]  # 逐顶点字段子集化（labels/instances…）
        else:
            out_data[k] = v                     # 元数据原样保留
    with open(os.path.join(out_anno, base[:-4] + ".json"), "w", encoding="utf-8") as f:
        json.dump(out_data, f)

    return info


def main():
    ap = argparse.ArgumentParser(description="把训练扫描切成 12.stl 式牙冠-only 开放对象")
    ap.add_argument("--limit", type=int, default=150)
    ap.add_argument("--margin-mm", type=float, default=0.5)
    ap.add_argument("--tooth-pct", type=float, default=0.5)
    ap.add_argument("--in-mesh", default=str(ROOT / "data/raw/train/lower"))
    ap.add_argument("--in-anno", default=str(ROOT / "data/annotations/lower"))
    ap.add_argument("--out-mesh", default=str(ROOT / "data/raw/train/lower_crown"))
    ap.add_argument("--out-anno", default=str(ROOT / "data/annotations/lower_crown"))
    args = ap.parse_args()

    objs = sorted(Path(args.in_mesh).glob("*.obj"))[: args.limit]
    print(f"共 {len(objs)} 例待处理  margin={args.margin_mm}mm  "
          f"输出: {args.out_mesh} / {args.out_anno}", flush=True)

    ok, fail, t0 = 0, 0, time.time()
    fr_list = []
    for i, obj in enumerate(objs, 1):
        jp = Path(args.in_anno) / (obj.stem + ".json")
        if not jp.exists():
            print(f"[{i:03d}/{len(objs)}] ✗ {obj.stem}: 缺 JSON")
            fail += 1
            continue
        try:
            st = process_case(str(obj), str(jp), args.out_mesh, args.out_anno,
                              args.margin_mm, args.tooth_pct)
            ok += 1
            fr_list.append(st["frac"])
            print(f"[{i:03d}/{len(objs)}] ✓ {obj.stem}: 顶点 {st['nv_in']:,}→{st['nv_out']:,}"
                  f" ({st['frac']:.0%})  面 {st['nf_in']:,}→{st['nf_out']:,}", flush=True)
        except Exception as ex:  # noqa: BLE001
            fail += 1
            print(f"[{i:03d}/{len(objs)}] ✗ {obj.stem}: {type(ex).__name__}: {ex}", flush=True)

    el = time.time() - t0
    print(f"\n完成: 成功 {ok}  失败 {fail}  用时 {el:.0f}s")
    if fr_list:
        print(f"保留顶点比例: 最小 {min(fr_list):.0%}  平均 {sum(fr_list)/len(fr_list):.0%}  "
              f"最大 {max(fr_list):.0%}")
    print("提示: 抽 2~3 个输出在网格工具里和原文件/12.stl 对照形态，再进入混训。")


if __name__ == "__main__":
    main()
