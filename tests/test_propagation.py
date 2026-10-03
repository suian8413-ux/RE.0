"""新传播/过滤函数的单元测试（合成数据，不依赖 GPU）。

运行: python tests/test_propagation.py
"""

import os
import sys

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.postprocess import (  # noqa: E402
    postprocess_pipeline,
    restrict_by_class_anchors,
    shrink_foreground,
)
from inference.predictor import (  # noqa: E402
    filter_vertex_components,
    propagate_probs_to_mesh,
    propagate_probs_trilinear,
    refine_seams_by_crease,
    weld_mesh_vertices,
)

GRID = 32
MIN_B, MAX_B = -1.0, 1.0
PITCH = (MAX_B - MIN_B) / GRID


def _voxel_center(i):
    return MIN_B + (i + 0.5) * PITCH


def test_soft_propagation_subvoxel_boundary():
    """软传播的决策边界应落在概率分界处 ±0.5 体素内，边界处置信度低。"""
    probs = np.zeros((3, GRID, GRID, GRID), dtype=np.float32)
    # class1 占据 i < 16 的半空间，class2 占据 i >= 16
    probs[1, :16] = 1.0
    probs[2, 16:] = 1.0

    mid_x = 0.5 * (_voxel_center(15) + _voxel_center(16))

    # 边界两侧 ±0.5 PITCH 内的采样点应在概率分界处完成 1->2 切换
    xs = mid_x + np.array([-0.5, -0.3, 0.3, 0.5]) * PITCH
    verts = np.stack([xs, np.zeros_like(xs), np.zeros_like(xs)], axis=1)
    labels, conf = propagate_probs_to_mesh(
        verts, probs, sigma_pitches=0.5, conf_thresh=0.5)
    assert (labels[:2] == 1).all(), f"边界左侧应 class1, got {labels[:2]}"
    assert (labels[2:] == 2).all(), f"边界右侧应 class2, got {labels[2:]}"

    # 精确中点: 两侧票数接近 -> 置信度明显低于远离边界处
    verts_mid = np.array([[mid_x, 0.0, 0.0]], dtype=np.float64)
    _, conf_mid = propagate_probs_to_mesh(verts_mid, probs, sigma_pitches=1.0)
    verts_far = np.array([[_voxel_center(5), 0.0, 0.0],
                          [_voxel_center(25), 0.0, 0.0]], dtype=np.float64)
    labels_far, conf_far = propagate_probs_to_mesh(
        verts_far, probs, sigma_pitches=1.0, conf_thresh=0.5)
    assert labels_far[0] == 1 and labels_far[1] == 2, f"got {labels_far}"
    assert conf_far.min() > 0.9, f"远边界应高置信, got {conf_far}"
    assert conf_mid[0] < 0.75, f"边界中点应低置信, got {conf_mid[0]:.2f}"


def test_soft_propagation_gate():
    """gate==0 的体素不参与投票。"""
    probs = np.zeros((3, GRID, GRID, GRID), dtype=np.float32)
    probs[1, :16] = 1.0
    probs[2, 16:] = 1.0
    gate = np.ones((GRID, GRID, GRID), dtype=np.int64)
    gate[10:13] = 0  # class1 一侧被后处理删掉一条带

    # 落在被删带中心的顶点：有效票全在 class2 一侧很远 → 应置 0（无票）
    #   被删带只占 3 体素宽，3x3x3 邻域内仍有 class1 票 → 改测全删场景
    gate2 = np.zeros((GRID, GRID, GRID), dtype=np.int64)  # 全删
    verts = np.array([[_voxel_center(8), 0.0, 0.0]], dtype=np.float64)
    labels, _ = propagate_probs_to_mesh(verts, probs, gate=gate2)
    assert labels[0] == 0, "gate 全删时应无票置 0"

    # 被删带内的顶点: class1 票被压制，argmax 应偏向 class2 或低置信
    verts = np.array([[_voxel_center(11), 0.0, 0.0]], dtype=np.float64)
    labels, conf = propagate_probs_to_mesh(
        verts, probs, gate=gate, sigma_pitches=0.5, conf_thresh=0.5)
    assert labels[0] != 1 or conf[0] < 0.9, \
        f"被 gate 压制后 class1 不应再高置信, got {labels[0]} conf={conf[0]:.2f}"


def test_filter_vertex_components():
    """孤立小碎块清零，主连通块保留。"""
    # 两个分离的四面体: 主块 4 顶点 class1，碎块 2 顶点 class1
    faces = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]], dtype=np.int64)
    # 碎块: 顶点 4-5 由一条边连接（伪造一个面）
    faces = np.concatenate([faces, [[4, 5, 4]]], axis=0)
    labels = np.array([1, 1, 1, 1, 1, 1], dtype=np.int64)

    out = filter_vertex_components(labels, faces, min_frac=0.5)
    assert out[:4].sum() == 4, f"主块应保留, got {out}"
    assert out[4:].sum() == 0, f"碎块应清零, got {out}"

    # 全部同类单连通 → 原样保留
    out2 = filter_vertex_components(labels[:4], faces[:4], min_frac=0.2)
    assert (out2 == 1).all()


def test_filter_vertex_components_unwelded():
    """STL 三角面汤（顶点不共享）不得被整网格清零（2026-10 12.stl bug）。

    每个三角面 3 个独立顶点，无焊接时邻接图全是孤立小块，
    min_frac 阈值会把所有顶点当碎块删除。
    """
    # 一个四面体，4 个面 × 3 顶点 = 12 个独立顶点
    base_faces = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]], dtype=np.int64)
    corners = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0],
                        [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    verts = []
    faces = []
    for f in base_faces:
        i = len(verts)
        verts.extend(corners[f])
        faces.append([i, i + 1, i + 2])
    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int64)
    labels = np.ones(len(verts), dtype=np.int64)

    # 无 verts 参数（旧行为）→ 孤立三角形 (3 顶点) 全部低于阈值被清零
    out_naive = filter_vertex_components(labels.copy(), faces, min_frac=0.5)
    # 传 verts（新行为）→ 焊接后为单连通块，全部保留
    out = filter_vertex_components(labels.copy(), faces, min_frac=0.5, verts=verts)
    assert out_naive.sum() == 0, "无 verts 时三角面汤会被误清零（bug 复现）"
    assert (out == 1).all(), f"焊接后主块应保留, got {out}"

    # 焊接函数: 12 顶点 -> 4，面片重映射且无退化面
    vw, fw, _, inv = weld_mesh_vertices(verts, faces)
    assert len(vw) == 4, f"焊接后应 4 顶点, got {len(vw)}"
    assert len(fw) == 4 and (fw < 4).all(), f"面片应重映射到 4 顶点, got {fw}"
    assert inv.shape == (12,)


def test_restrict_by_class_anchors():
    """类体素必须靠近同类锚点，否则清零；无锚点整类清零。"""
    preds = np.zeros((GRID, GRID, GRID), dtype=np.int64)
    preds[8, 16, 16] = 1
    preds[24, 16, 16] = 1   # 远离锚点的 class1 碎片
    preds[24, 16, 17] = 2   # class2，无锚点

    verts = np.array([[_voxel_center(8), _voxel_center(16), _voxel_center(16)]],
                     dtype=np.float64)
    anchors = np.array([1], dtype=np.int64)

    out = restrict_by_class_anchors(preds, verts, anchors, max_distance=0.03)
    assert out[8, 16, 16] == 1, "近锚点体素应保留"
    assert out[24, 16, 16] == 0, "远锚点体素应清零"
    assert out[24, 16, 17] == 0, "无锚点类别应整类清零"

    # 高置信锚点优先: conf 低的锚点被忽略后近体素也会被清
    conf = np.array([0.2], dtype=np.float64)
    out2 = restrict_by_class_anchors(preds, verts, anchors,
                                     max_distance=0.03,
                                     anchor_conf=conf, min_conf=0.5)
    # 无高置信锚点 → 退回全部同类锚点（含低置信），近体素仍保留
    assert out2[8, 16, 16] == 1, "无高置信锚点时应退回全部同类锚点"


def test_pipeline_fill_holes_switch():
    """fill_holes=False 不再向外长出新前景。"""
    pred = np.zeros((GRID, GRID, GRID), dtype=np.int64)
    pred[10:20, 10:20, 10:20] = 3          # 实心块
    pred[12, 12, 12] = 0                    # 内部小孔
    voxel = np.ones_like(pred)
    out = postprocess_pipeline(pred.copy(), voxel, close_iterations=0,
                               keep_largest=True, fill_holes=False)
    assert out[12, 12, 12] == 0, "fill_holes=False 时内部小孔不应被填"
    out2 = postprocess_pipeline(pred.copy(), voxel, close_iterations=0,
                                keep_largest=True, fill_holes=True)
    assert out2[12, 12, 12] == 3, "fill_holes=True 时内部小孔应被填"


def test_shrink_foreground_thin_protect():
    """端区薄保护：轴向端区的薄结构（牙根）保留，厚块外壳照常回缩。"""
    pred = np.zeros((GRID, GRID, GRID), dtype=np.int64)
    # 厚块: 10x10x10（半厚 5 >> r）
    pred[2:12, 2:12, 2:12] = 1
    # 薄杆: 截面 2x2（最大深度 1 <= thin_free），位于类主轴端区
    pred[2:12, 22:24, 22:24] = 1

    out = shrink_foreground(pred, erode_pitches=1.5, protect_thin=False)
    assert out[2:12, 22:24, 22:24].sum() == 0, "均匀回缩应把薄杆整体吃掉（bug 现象）"
    assert out[5:9, 5:9, 5:9].all(), "厚块核心应保留"

    out2 = shrink_foreground(pred, erode_pitches=1.5, protect_thin=True)
    assert out2[2:12, 22:24, 22:24].sum() > 0, "端区薄保护下薄杆应保留"
    assert out2[7, 7, 7] == 1, "厚块核心应保留"
    # 厚块外层仍被回缩（侧面误涂压制不打折）
    assert out2[2, 7, 7] == 0 and out2[11, 7, 7] == 0, "厚块外壳应被削掉"


def test_trilinear_subvoxel_boundary():
    """三线性传播的边界应落在概率分界处 ±0.5 体素内；背景区域标 0。"""
    probs = np.zeros((3, GRID, GRID, GRID), dtype=np.float32)
    probs[1, :16] = 1.0
    probs[2, 16:] = 1.0
    mid_x = 0.5 * (_voxel_center(15) + _voxel_center(16))

    xs = mid_x + np.array([-0.4, -0.2, 0.2, 0.4]) * PITCH
    verts = np.stack([xs, np.zeros_like(xs), np.zeros_like(xs)], axis=1)
    labels = propagate_probs_trilinear(verts, probs, blur_sigma=0.7)
    assert (labels[:2] == 1).all(), f"边界左侧应 class1, got {labels[:2]}"
    assert (labels[2:] == 2).all(), f"边界右侧应 class2, got {labels[2:]}"

    # 全零概率场（无牙）→ 背景类 0 胜出标 0
    far = np.array([[_voxel_center(30), _voxel_center(30), _voxel_center(30)]],
                   dtype=np.float64)
    empty = np.zeros((3, GRID, GRID, GRID), dtype=np.float32)
    assert propagate_probs_trilinear(far, empty)[0] == 0, "无概率区域应为 0"


def test_trilinear_blur_suppresses_thin():
    """薄结构抑制机制：blur 把 1 体素薄的条带峰值压到背景之下（误涂边消失），
    厚块不受影响——这是 trilinear+blur 压误涂的原理。"""
    probs = np.zeros((2, GRID, GRID, GRID), dtype=np.float32)
    probs[0] = 0.4                          # 背景恒定 0.4
    probs[1, 4:10, 4:10, 4:10] = 0.6        # 厚块（6³，截面 6）
    probs[1, 20, 16:30, 16:30] = 0.6        # 1 体素薄板（远离厚块）

    thick = np.array([[_voxel_center(7), _voxel_center(7), _voxel_center(7)]],
                     dtype=np.float64)
    thin = np.array([[_voxel_center(20), _voxel_center(23), _voxel_center(23)]],
                    dtype=np.float64)

    # 不平滑: 两者都归 class1
    l0 = propagate_probs_trilinear(
        np.concatenate([thick, thin]), probs, blur_sigma=0.0)
    assert (l0 == 1).all(), f"blur=0 时应都保留, got {l0}"

    # blur=1.2: 厚块幸存、薄板被背景盖过
    l1 = propagate_probs_trilinear(
        np.concatenate([thick, thin]), probs, blur_sigma=1.2)
    assert l1[0] == 1, f"厚块应幸存, got {l1[0]}"
    assert l1[1] == 0, f"薄板应被背景盖过（薄结构抑制）, got {l1[1]}"


def test_trilinear_gate_and_background_channel():
    """gate==0 的体素禁止牙齿类通道；背景通道不受 gate 限制。"""
    probs = np.zeros((2, GRID, GRID, GRID), dtype=np.float32)
    probs[1, 8:20, 8:20, 8:20] = 0.9
    probs[0] = 0.05

    verts = np.array([[_voxel_center(14), _voxel_center(14), _voxel_center(14)]],
                     dtype=np.float64)
    gate = np.ones((GRID, GRID, GRID), dtype=np.int64)
    gate[8:20, 8:20, 8:20] = 0  # 牙齿类全被门控挡掉

    out = propagate_probs_trilinear(verts, probs, gate=gate, blur_sigma=0.0)
    assert out[0] == 0, f"gate 屏蔽后应归背景, got {out[0]}"
    out2 = propagate_probs_trilinear(verts, probs, blur_sigma=0.0)
    assert out2[0] == 1, f"无 gate 时应归 class1, got {out2[0]}"


def _bump_valley_mesh(flat=False):
    """双峰+山谷高度场网格（山谷在 x=0，谷底凹度 ≈ +0.006 与真实牙缝同量级；
    flat=True 时全平无凹槽）。"""
    nx, ny = 61, 21
    xs = np.linspace(-1, 1, nx)
    ys = np.linspace(-0.4, 0.4, ny)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    if flat:
        Z = np.zeros_like(X)
    else:
        Z = -np.cos(np.pi * X / 0.8)   # 谷在 x=0，峰在 ±0.4
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    idx = np.arange(nx * ny).reshape(nx, ny)
    f1 = np.stack([idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(),
                   idx[:-1, 1:].ravel()], axis=1)
    f2 = np.stack([idx[1:, :-1].ravel(), idx[1:, 1:].ravel(),
                   idx[:-1, 1:].ravel()], axis=1)
    faces = np.concatenate([f1, f2]).astype(np.int64)
    return verts, faces


def test_crease_seam_snap():
    """缝被模型标偏(0.15)时，凹槽分水岭应把缝拉回山谷(x≈0)。"""
    verts, faces = _bump_valley_mesh()
    x = verts[:, 0]
    labels = np.where(x < 0.15, 1, 2).astype(np.int64)   # 模拟缝猜偏
    out = refine_seams_by_crease(labels.copy(), verts, faces)

    band = (np.abs(verts[:, 1]) < 0.1) & (np.abs(x) < 0.3)
    if not (out[band] == 1).any() or not (out[band] == 2).any():
        raise AssertionError("缝区两侧应都有类")
    seam_x = x[band & (out == 1)].max()
    assert abs(seam_x) < 0.08, \
        f"缝应被拉回山谷(|x|<0.08)，实际 seam_x={seam_x:.3f}（原始错位 0.15）"
    # 远场不动
    far = np.abs(x) > 0.5
    assert np.array_equal(out[far], labels[far]), "远离缝区不应被改动"


def test_crease_seam_flat_noop():
    """无凹槽（平地）时保持原样，不产生副作用。"""
    verts, faces = _bump_valley_mesh(flat=True)
    x = verts[:, 0]
    labels = np.where(x < 0.15, 1, 2).astype(np.int64)
    out = refine_seams_by_crease(labels.copy(), verts, faces)
    assert np.array_equal(out, labels), "平地无凹槽时不应改动标签"


def main():
    tests = [
        test_soft_propagation_subvoxel_boundary,
        test_soft_propagation_gate,
        test_trilinear_subvoxel_boundary,
        test_trilinear_blur_suppresses_thin,
        test_trilinear_gate_and_background_channel,
        test_crease_seam_snap,
        test_crease_seam_flat_noop,
        test_filter_vertex_components,
        test_filter_vertex_components_unwelded,
        test_restrict_by_class_anchors,
        test_pipeline_fill_holes_switch,
        test_shrink_foreground_thin_protect,
    ]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL  {t.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
