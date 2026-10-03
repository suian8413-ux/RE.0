"""边界回缩半径 r × 软传播宽度 σ 标定脚本（配合改进方案 1.3/1.4/1.5）。

背景: 模型的牙区比真实牙-龈边界外扩约 2.5 PITCH（训练标签壳膨胀），
对预测类别并集做半径 r 的向内回缩可把边界拉回真实位置附近；但 r 过大
会把预测区削薄、造成漏涂。软传播（KNN 概率加权）的高斯宽度 σ 决定
边界的软硬程度。本脚本在带逐顶点真值的样本上扫描 (映射 × r × σ)，
输出顶点级指标表，并按约束式决策规则给出推荐。

管道与线上 predict_single_enhanced 一致:
  clean_prediction(close=0, fill_holes=False)
  -> shrink_foreground(r) -> restrict_by_mesh_distance
  -> propagate_probs_to_mesh(gate, sigma, conf)   [或硬映射 floor/round]
  -> filter_vertex_components -> (可选锚点过滤+二次软传播) -> smooth

用法（项目根目录，cmd 用 ^ 续行）:
  python scripts\\calibrate_erosion.py ^
      --voxel data\\processed\\train\\0EJBIPTC_lower_voxel.npy ^
      --mesh  data\\raw\\train\\lower\\0EJBIPTC_lower.obj ^
      --json  data\\annotations\\lower\\0EJBIPTC_lower.json ^
      --model-py src\\train\\model.py ^
      --checkpoint models\\finetuned\\lower_unet_best.pth ^
      --jaw lower

可选:
  --radii 0,1.0,1.5,2.0,2.5    扫描的回缩半径（PITCH 单位，0 = 不回缩基线）
  --sigmas 0.5,1.0,1.5         软传播高斯宽度（PITCH；空串=只跑硬映射基线）
  --conf 0.5                   软传播置信度阈值
  --pred PATH                  已保存的 pred npy，跳过模型推理（仅硬映射）
  --max-miss 0.03 --max-wrong 0.08   决策规则的漏涂/错类上限
  --smooth-iters N             默认 2（与线上一致）

注意: 建议在 3~5 个样本上分别标定，取稳健的公共 (r, σ)，避免对单样本过拟合。

文件路径: scripts/calibrate_erosion.py
作用: 1.3/1.4 参数标定，独立运行
"""

import argparse
import os
import sys

import numpy as np

# 与本目录的诊断脚本共用加载/真值实现（保持口径一致）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diagnose_visualization as dv  # noqa: E402

# 线上推理实现（保证与 predict_single_enhanced 同链路）
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from inference.postprocess import (  # noqa: E402
    clean_prediction,
    restrict_by_class_anchors,
    restrict_by_mesh_distance,
    shrink_foreground,
)
from inference.predictor import (  # noqa: E402
    filter_vertex_components,
    propagate_label_to_mesh,
    propagate_probs_to_mesh,
)


def run_inference_probs(unet_cls, checkpoint_path, voxel, device_str=None):
    """加载权重 → 128^3 前向 → (argmax 预测, softmax 概率场)。"""
    import torch

    if device_str is None:
        device_str = "cuda" if torch.cuda.is_available() else "cpu"
    device = torch.device(device_str)

    model = unet_cls(in_channels=1, out_channels=dv.NUM_CLASSES, base_channels=16)
    state = torch.load(checkpoint_path, map_location=device, weights_only=True)
    model.load_state_dict(state)
    model.to(device)
    model.eval()
    print(f"  [推理] checkpoint={checkpoint_path}  device={device}")

    x = torch.from_numpy(voxel.astype(np.float32))[None, None].to(device)
    with torch.inference_mode():
        if device.type == "cuda":
            with torch.amp.autocast("cuda"):
                logits = model(x)
        else:
            logits = model(x)

    probs = torch.softmax(logits.float(), dim=1).squeeze(0)
    pred = probs.argmax(dim=0).cpu().numpy().astype(np.int64)
    probs = probs.cpu().numpy().astype(np.float32)
    return pred, probs


def propagate_hard(verts_norm, pred_voxel, mapping):
    """vertex->voxel 硬映射，直接调用线上 propagate_label_to_mesh。"""
    return propagate_label_to_mesh(
        verts_norm, pred_voxel,
        grid_size=dv.GRID_SIZE,
        min_bound=dv.MIN_BOUND,
        max_bound=dv.MAX_BOUND,
        index_mapping=mapping,
    )


def vertex_metrics(vl, raw_cls, boundary_mask):
    fg = raw_cls > 0
    n_fg, n_bg = int(fg.sum()), int((~fg).sum())
    acc_all = float((vl == raw_cls).mean())
    acc_fg = float((vl[fg] == raw_cls[fg]).mean()) if n_fg else float("nan")
    miss = float(((raw_cls > 0) & (vl == 0)).sum() / max(n_fg, 1))
    wrong = float(((raw_cls > 0) & (vl > 0) & (vl != raw_cls)).sum() / max(n_fg, 1))
    fp = float(((raw_cls == 0) & (vl > 0)).sum() / max(n_bg, 1))
    acc_b = (float((vl[boundary_mask] == raw_cls[boundary_mask]).mean())
             if boundary_mask.any() else float("nan"))
    return acc_all, acc_fg, miss, wrong, fp, acc_b


def low_recall_teeth(vl, raw_cls, thresh=0.85):
    """逐牙（类）顶点召回：破碎/被邻牙吞掉的直接体现。返回低于阈值的类。"""
    out = []
    for c in range(1, dv.NUM_CLASSES):
        m = raw_cls == c
        n = int(m.sum())
        if n == 0:
            continue
        rec = float((vl[m] == c).mean())
        if rec < thresh:
            out.append((c, rec))
    return out


def phantom_counts(vl, raw_cls):
    """幻影类：真值里没有、却被涂出来的类（缺牙位误涂，记 0 分的来源）。"""
    out = []
    for c in range(1, dv.NUM_CLASSES):
        pred_n = int((vl == c).sum())
        if pred_n > 0 and int((raw_cls == c).sum()) == 0:
            out.append((c, pred_n))
    return out


def main():
    parser = argparse.ArgumentParser(
        description="1.3/1.4 参数标定（映射 × 回缩 r × 软传播 σ 扫描）")
    parser.add_argument("--voxel", required=True)
    parser.add_argument("--mesh", required=True)
    parser.add_argument("--json", required=True)
    parser.add_argument("--pred", default=None,
                        help="已保存的 pred npy，跳过模型推理（此时仅硬映射）")
    parser.add_argument("--model-py", default=None)
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--jaw", default="lower", choices=["lower", "upper"])
    parser.add_argument("--radii", default="0,1.0,1.5,2.0,2.5",
                        help="逗号分隔的回缩半径列表（PITCH 单位）")
    parser.add_argument("--sigmas", default="0.5,1.0,1.5",
                        help="逗号分隔的软传播 σ 列表（PITCH；空串=跳过软传播）")
    parser.add_argument("--conf", type=float, default=0.5)
    parser.add_argument("--close-iters", type=int, default=0)
    parser.add_argument("--fill-holes", action="store_true",
                        help="形态学填洞（线上增强路径默认关闭）")
    parser.add_argument("--max-mesh-dist", type=float, default=0.03)
    parser.add_argument("--anchor-dist", type=float, default=0.03)
    parser.add_argument("--min-frac", type=float, default=0.02)
    parser.add_argument("--no-refine", action="store_true",
                        help="关闭锚点过滤+二次软传播")
    parser.add_argument("--max-miss", type=float, default=0.03,
                        help="决策规则: 漏涂率上限")
    parser.add_argument("--max-wrong", type=float, default=0.08,
                        help="决策规则: 错类率上限")
    parser.add_argument("--smooth-iters", type=int, default=2)
    parser.add_argument("--no-thin-protect", action="store_true",
                        help="关闭回缩的端区薄保护（A/B 对比均匀回缩）")
    parser.add_argument("--thin-free", type=float, default=2.5,
                        help="端区保护: 局部半厚 <= 此值(PITCH)的结构不回缩")
    parser.add_argument("--end-zone", type=float, default=0.65,
                        help="端区范围: |t| > 此值才启用薄保护")
    parser.add_argument("--device", default=None)
    args = parser.parse_args()

    radii = [float(x) for x in args.radii.split(",") if x.strip()]
    sigmas = [float(x) for x in args.sigmas.split(",") if x.strip()]
    fdi_map = dv.FDI_TO_CLASS_LOWER if args.jaw == "lower" else dv.FDI_TO_CLASS_UPPER

    # ── 数据（与诊断脚本同一套加载/归一化/真值映射）──────────
    voxel = np.load(args.voxel)
    dv._check_128("voxel", voxel)

    verts_raw, faces = dv.load_mesh(args.mesh)
    verts_norm, faces = dv.normalize_and_align(verts_raw, faces, jaw=args.jaw)
    verts_norm = np.asarray(verts_norm, dtype=np.float64)

    import json as _json
    with open(args.json, "r", encoding="utf-8") as fh:
        anno = _json.load(fh)
    raw_fdi = np.asarray(anno["labels"], dtype=np.int64)
    if len(raw_fdi) != len(verts_norm):
        raise ValueError(f"JSON 标签数 ({len(raw_fdi)}) != 顶点数 ({len(verts_norm)})")
    raw_fdi = np.where(np.isin(raw_fdi, [38, 48]), 0, raw_fdi)
    raw_cls = np.zeros(len(raw_fdi), dtype=np.int64)
    for fdi, cls in fdi_map.items():
        raw_cls[raw_fdi == fdi] = cls

    # 真实牙-龈边界顶点（网格边两端类别不同）
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    diff = raw_cls[edges[:, 0]] != raw_cls[edges[:, 1]]
    boundary_mask = np.zeros(len(raw_cls), dtype=bool)
    boundary_mask[edges[diff][:, 0]] = True
    boundary_mask[edges[diff][:, 1]] = True

    # ── 推理一次，之后只做后处理扫描 ─────────────────────────
    probs = None
    if args.pred is not None:
        pred_raw = np.load(args.pred).astype(np.int64)
        dv._check_128("pred", pred_raw)
        sigmas = []  # 无概率场，仅硬映射
    else:
        if not args.model_py or not args.checkpoint:
            parser.error("未给 --pred 时必须提供 --model-py 和 --checkpoint")
        unet_cls = dv.load_unet_class(args.model_py)
        pred_raw, probs = run_inference_probs(unet_cls, args.checkpoint, voxel,
                                              device_str=args.device)

    print("\n[预处理] clean_prediction(close=%d, fill_holes=%s) ..."
          % (args.close_iters, args.fill_holes))
    cleaned = clean_prediction(pred_raw.copy(),
                               close_iterations=args.close_iters,
                               keep_largest=True,
                               fill_holes=args.fill_holes)

    # ── 扫描 (映射 × r × σ) ─────────────────────────────────
    configs = []   # (tag, r, sigma_or_None, mapping_or_None)
    for r in radii:
        for mapping in ("floor", "round"):
            configs.append((f"hard-{mapping}", r, None, mapping))
        for s in sigmas:
            configs.append((f"soft-s{s:g}", r, s, None))

    print(f"[扫描] {len(configs)} 组配置  radii={radii}  sigmas={sigmas}  "
          f"conf={args.conf}  refine={not args.no_refine}  "
          f"smooth_iters={args.smooth_iters}\n")
    header = ("  配置            r(PITCH)   前景体素   消失类别   整体准确率  牙齿准确率   "
              "漏涂率    错类率    误涂率   边界准确率   低召回牙(<0.85)        幻影类")
    print(header)
    print("  " + "-" * (len(header) - 2))

    rows = []
    for tag, r, sigma, mapping in configs:
        pred_r = shrink_foreground(cleaned, r,
                                   protect_thin=not args.no_thin_protect,
                                   thin_free=args.thin_free,
                                   end_zone=args.end_zone)
        pred_r = restrict_by_mesh_distance(pred_r, verts_norm,
                                           max_distance=args.max_mesh_dist)

        if mapping is not None:
            vl = propagate_hard(verts_norm, pred_r, mapping)
        else:
            vl, conf = propagate_probs_to_mesh(
                verts_norm, probs, gate=pred_r,
                sigma_pitches=sigma, conf_thresh=args.conf,
            )
            vl = filter_vertex_components(vl, faces, min_frac=args.min_frac,
                                          verts=verts_norm)
            if not args.no_refine:
                pred_r = restrict_by_class_anchors(
                    pred_r, verts_norm, vl,
                    max_distance=args.anchor_dist,
                    anchor_conf=conf, min_conf=args.conf,
                )
                vl, conf = propagate_probs_to_mesh(
                    verts_norm, probs, gate=pred_r,
                    sigma_pitches=sigma, conf_thresh=args.conf,
                )
                vl = filter_vertex_components(vl, faces,
                                              min_frac=args.min_frac,
                                              verts=verts_norm)

        if args.smooth_iters > 0:
            vl = dv.smooth_vertex_labels(vl, faces,
                                         iterations=args.smooth_iters)
        acc_all, acc_fg, miss, wrong, fp, acc_b = vertex_metrics(
            vl, raw_cls, boundary_mask)
        fg_vox = int((pred_r > 0).sum())
        lost = sum(1 for c in range(1, dv.NUM_CLASSES)
                   if (cleaned == c).any() and (pred_r == c).sum() == 0)
        low = low_recall_teeth(vl, raw_cls)
        ph = phantom_counts(vl, raw_cls)
        low_str = ",".join(f"{c}:{rec:.2f}" for c, rec in low) if low else "-"
        ph_str = ",".join(f"{c}:{n}" for c, n in ph) if ph else "-"
        rows.append((tag, r, sigma, mapping, acc_fg, acc_all, miss, wrong, fp, acc_b,
                     low, ph))
        r_str = f"{r:5.1f}" if r > 0 else "  0.0"
        print(f"  {tag:14s} {r_str}   {fg_vox:8,}   {lost:6d}   "
              f"{100.0 * acc_all:8.2f}%  {100.0 * acc_fg:8.2f}%  "
              f"{100.0 * miss:6.2f}%  {100.0 * wrong:6.2f}%  "
              f"{100.0 * fp:6.2f}%  {100.0 * acc_b:8.2f}%   "
              f"{low_str:22s} {ph_str}")

    # ── 推荐（约束式决策规则）─────────────────────────────────
    # 规则（2026-10 标定后修订）: 满足 漏涂/错类 上限的配置中，
    # 先最小化误涂（当前主要痛点），牙齿准确率做次级排序。
    # 原规则只看牙齿准确率会推荐 r=0（误涂最重），与目标背离。
    ok = [row for row in rows
          if row[6] <= args.max_miss and row[7] <= args.max_wrong
          and np.isfinite(row[4])]
    print()
    if ok:
        best = min(ok, key=lambda x: (round(x[8], 4), -x[4]))
        print(f"[推荐] 满足 漏涂≤{args.max_miss:.0%}、错类≤{args.max_wrong:.0%} 中误涂最低:")
        print(f"       {best[0]}  r={best[1]}  "
              f"牙齿准确率={100.0 * best[4]:.2f}%  漏涂={100.0 * best[6]:.2f}%  "
              f"错类={100.0 * best[7]:.2f}%  误涂={100.0 * best[8]:.2f}%")
        if best[2] is not None:
            print(f"       → 线上参数: erode_pitches={best[1]}, "
                  f"sigma_pitches={best[2]}, conf_thresh={args.conf}, "
                  f"propagate_mode='soft'")
        else:
            print(f"       → 线上参数: erode_pitches={best[1]}, "
                  f"index_mapping='{best[3]}', propagate_mode='hard'")
    else:
        print(f"[警告] 无配置满足 漏涂≤{args.max_miss:.0%}、错类≤{args.max_wrong:.0%}，"
              f"放宽约束或检查模型")
        best = max(rows, key=lambda x: (x[4] if np.isfinite(x[4]) else -1))
        print(f"       （当前牙齿准确率最高: {best[0]} r={best[1]} "
              f"acc={100.0 * best[4]:.2f}%）")

    best_b = max(rows, key=lambda x: (x[9] if np.isfinite(x[9]) else -1))
    print(f"       边界准确率最优: {best_b[0]} r={best_b[1]} "
          f"(acc_b={100.0 * best_b[9]:.2f}%)")
    print("  提示: 漏涂/错类随 r 增大而升、误涂随 r 增大而降；σ 越小边界越硬。")
    print("        建议 3~5 个样本复标后取公共 (r, σ)。")


if __name__ == "__main__":
    main()
