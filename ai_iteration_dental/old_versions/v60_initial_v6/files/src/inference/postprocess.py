"""
推理后处理函数集。

解决两个预测质量问题：
  A. 模型把牙龈/骨骼分割成牙齿（幻觉）
  B. 分割结果有空洞和碎片

三个函数（按推荐调用顺序）：
  1. restrict_to_voxel   -- 用输入体素掩码消除幻觉
     ⚠ 2026-09 诊断结论: 训练标签是牙齿顶点周围 2.5*PITCH 的距离场壳，
       大部分落在 voxel=0 区域（诊断: 90.79% 的 pred 前景在 voxel 外，
       但与 label 的 IoU 仍有 0.82）。此步骤会误删正确预测（漏涂率
       0% -> 31%），因此 postprocess_pipeline 默认不再调用它。
  2. clean_prediction     -- 形态学闭运算 + 连通域清理
  3. restrict_by_mesh_distance -- 用原始网格顶点距离过滤（防幻觉的主防线）

用法:
    from inference.postprocess import postprocess_pipeline
    pred_clean = postprocess_pipeline(pred, voxel, verts_norm)

文件路径: src/inference/postprocess.py
作用: 推理后处理，不修改模型和训练代码
新增文件
"""

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree as KDTree
from skimage.measure import label as sk_label


# ===========================================================
#  1. restrict_to_voxel -- 消除体素外部幻觉
# ===========================================================

def restrict_to_voxel(pred: np.ndarray, voxel: np.ndarray) -> np.ndarray:
    """将预测限制在输入体素占据区域内。

    原理：voxel=0 的区域在物理上不存在牙齿，模型在这些区域的预测
    属于"幻觉"（由凸包标签训练导致），直接清零。

    参数:
        pred:  (128,128,128) int  模型预测 (0=bg, 1..14=tooth)
        voxel: (128,128,128) uint8 输入体素 (0=empty, 1=filled)

    返回:
        pred_masked: (128,128,128) int  清除幻觉后的预测
    """
    pred_masked = pred.copy()
    pred_masked[voxel == 0] = 0
    return pred_masked


# ===========================================================
#  2. clean_prediction -- 形态学清理 + 连通域过滤
# ===========================================================

def clean_prediction(
    pred: np.ndarray,
    close_iterations: int = 2,
    keep_largest: bool = True,
    min_component_size: int = 50,
    fill_holes: bool = True,
) -> np.ndarray:
    """对每个类别独立做形态学清理。

    步骤（每类）：
      1. 提取二值掩码
      2. binary_closing 填补小缝隙
      3. 连通域分析，保留最大区域（可选）
      4. binary_fill_holes 填补内部空洞（可选）

    参数:
        pred:               (128,128,128) int 预测标签
        close_iterations:   闭运算迭代次数（越大填补越多，推荐 1~3）
        keep_largest:       是否只保留最大连通域
        min_component_size: 最小连通域体素数（小于此值的直接删除）
        fill_holes:         是否填充内部空洞

    返回:
        pred_clean: (128,128,128) int 清理后的预测
    """
    pred_clean = np.zeros_like(pred)
    structure = np.ones((3, 3, 3), dtype=bool)

    for cls_id in range(1, 15):  # 1..14
        cls_mask = (pred == cls_id)
        if not cls_mask.any():
            continue

        # r07 性能优化（语义等价）：只在该类前景的包围盒 +边距内做
        # 形态学/连通域/填洞，而不是整幅 128³。
        # 等价性论证：包围盒外该类别恒为 0，闭运算与填洞都是局部算子；
        # 边距必须 ≥ 闭运算的结构元半径（close_iterations）+1，否则
        # scipy 的边界反射会造出原体积里不存在的掩码。填洞只需 1 体素
        # 零边界即可保证「与原体积外部背景等价」。
        margin = max(1, int(close_iterations)) + 1
        idx = np.argwhere(cls_mask)
        lo = np.maximum(idx.min(axis=0) - margin, 0)
        hi = np.minimum(idx.max(axis=0) + margin + 1, np.asarray(pred.shape))
        sl = (slice(int(lo[0]), int(hi[0])),
              slice(int(lo[1]), int(hi[1])),
              slice(int(lo[2]), int(hi[2])))
        mask = cls_mask[sl].astype(np.uint8)
        del cls_mask, idx

        # 闭运算：填补小缝隙
        if close_iterations > 0:
            mask = ndimage.binary_closing(
                mask, structure=structure, iterations=close_iterations
            ).astype(np.uint8)

        # 连通域过滤
        # 2026-10-17 性能修复：原先逐连通域扫描整幅 128³ 求面积
        # （O(连通域数 × 体素总数)），幻觉碎块多时会成为分钟级热点；
        # 改为一次 bincount（O(体素数)）。语义不变。
        if keep_largest or min_component_size > 0:
            labeled_arr, num_comp = sk_label(mask, return_num=True)
            if num_comp > 0:
                sizes = np.bincount(labeled_arr.ravel())
                if keep_largest:
                    # 只保留最大连通域（并列时取编号最小，与原循环一致）
                    sizes[0] = 0
                    best_id = int(sizes.argmax())
                    mask = (labeled_arr == best_id).astype(np.uint8)
                else:
                    # 保留所有大于阈值的连通域（0=背景，不参与）
                    keep_ids = np.flatnonzero(sizes >= min_component_size)
                    keep_ids = keep_ids[keep_ids != 0]
                    mask = np.isin(labeled_arr, keep_ids).astype(np.uint8)

        # 填充内部空洞
        if fill_holes:
            mask = ndimage.binary_fill_holes(mask).astype(np.uint8)

        view = pred_clean[sl]
        view[mask == 1] = cls_id

    return pred_clean


# ===========================================================
#  3. restrict_by_mesh_distance -- 网格距离过滤
# ===========================================================

def restrict_by_mesh_distance(
    pred: np.ndarray,
    verts_norm: np.ndarray,
    grid_size: int = 128,
    max_distance: float = 0.08,
    min_bound: float = -1.0,
    max_bound: float = 1.0,
    tree=None,
) -> np.ndarray:
    """用归一化空间中的原始网格顶点做距离过滤。

    原理：真正的牙齿表面一定靠近网格顶点。如果一个预测体素
    离所有网格顶点都很远，那它很可能是幻觉。

    使用 KDTree 加速最近邻查询。

    2026-10-17 性能修复（12.stl 实测）：查询原先无距离上界，每个幻觉体素
    都要求精确最近邻——92.6 万前景体素时单次 190s+，占整条推理链 94%。
    加 distance_upper_bound 后超出阈值的点直接返回 inf，同例 0.12s；
    workers=-1 并行。语义不变（inf > max_distance，同样清零）。
    tree 可由调用方传入复用（postprocess_pipeline 建一次、滤两遍）。

    参数:
        pred:        (128,128,128) int 预测标签
        verts_norm:  (N,3) float 归一化空间中的网格顶点坐标
        grid_size:   体素网格尺寸
        max_distance: 最大允许距离（归一化空间，推荐 0.05~0.12）
        min_bound:   体素空间最小边界
        max_bound:   体素空间最大边界
        tree:        可选，已构建的 KDTree（顶点与 verts_norm 一致）

    返回:
        pred_filtered: (128,128,128) int 距离过滤后的预测
    """
    # 找到所有前景体素的坐标
    fg_mask = pred > 0
    fg_indices = np.argwhere(fg_mask)  # (M, 3) 体素索引
    if len(fg_indices) == 0:
        return pred.copy()

    # 体素索引 -> 归一化世界坐标
    pitch = (max_bound - min_bound) / grid_size
    fg_world = min_bound + (fg_indices.astype(np.float64) + 0.5) * pitch

    if tree is None:
        tree = KDTree(verts_norm.astype(np.float64))

    # 查询每个前景体素到最近顶点的距离。上界内找不到 → inf（= 超阈值清零）。
    query_kw = {"k": 1, "workers": -1}
    if max_distance is not None and max_distance > 0:
        query_kw["distance_upper_bound"] = float(max_distance)
    dists, _ = tree.query(fg_world, **query_kw)

    # 距离超过阈值的体素清零
    pred_filtered = pred.copy()
    too_far = dists > max_distance
    far_indices = fg_indices[too_far]
    pred_filtered[far_indices[:, 0], far_indices[:, 1], far_indices[:, 2]] = 0

    return pred_filtered


# ===========================================================
#  4. restrict_by_class_anchors -- 按类锚点距离过滤
# ===========================================================

def restrict_by_class_anchors(
    pred: np.ndarray,
    verts_norm: np.ndarray,
    anchor_labels: np.ndarray,
    max_distance: float = 0.03,
    grid_size: int = None,
    min_bound: float = -1.0,
    max_bound: float = 1.0,
    anchor_conf: np.ndarray = None,
    min_conf: float = 0.5,
) -> np.ndarray:
    """每类 c 的预测体素必须落在该类顶点锚点的 max_distance 邻域内，否则清零。

    原理: restrict_by_mesh_distance 用全部网格顶点（含牙龈）建树，对贴着
    牙龈的误涂零免疫。本函数改用"传播到顶点后的类别标签"作锚点：碎片/晕染
    区域在顶点侧没有（高置信）同类锚点支撑，对应的体素预测被删除。

    参数:
    pred:           (G,G,G) int 预测标签 (0=bg, 1..14=tooth)
    verts_norm:     (N,3) float 归一化空间网格顶点
    anchor_labels:  (N,) int 顶点锚点类别（如软传播得到的顶点标签）
    max_distance:   归一化空间距离阈值（0.03 ≈ 1.9 PITCH）
    anchor_conf:    (N,) float 锚点置信度（可选；有高置信锚点时优先用它们）
    min_conf:       锚点置信度阈值

    返回:
    pred_filtered:  (G,G,G) int 过滤后的预测
    """
    pred_out = pred.copy()
    if grid_size is None:
        grid_size = int(pred.shape[0])
    pitch = (max_bound - min_bound) / grid_size

    fg_indices = np.argwhere(pred > 0)
    if len(fg_indices) == 0:
        return pred_out

    fg_world = min_bound + (fg_indices.astype(np.float64) + 0.5) * pitch
    fg_cls = pred[fg_indices[:, 0], fg_indices[:, 1], fg_indices[:, 2]]
    verts = np.asarray(verts_norm, dtype=np.float64)
    anchor_labels = np.asarray(anchor_labels)

    for cls_id in range(1, 15):
        sel = fg_cls == cls_id
        if not sel.any():
            continue

        # 锚点集合: 优先高置信锚点，没有高置信锚点时退回全部同类锚点
        anchor_mask = anchor_labels == cls_id
        if anchor_conf is not None and anchor_mask.any():
            strong = anchor_mask & (np.asarray(anchor_conf) >= min_conf)
            if strong.any():
                anchor_mask = strong

        kill_idx = fg_indices[sel]
        if not anchor_mask.any():
            # 顶点侧完全没有同类锚点 -> 该类预测视为碎片/幻觉，整类清零
            pred_out[kill_idx[:, 0], kill_idx[:, 1], kill_idx[:, 2]] = 0
            continue

        tree = KDTree(verts[anchor_mask])
        query_kw = {"k": 1, "workers": -1}
        if max_distance > 0:
            query_kw["distance_upper_bound"] = float(max_distance)
        dists, _ = tree.query(fg_world[sel], **query_kw)
        far = dists > max_distance
        if far.any():
            k = kill_idx[far]
            pred_out[k[:, 0], k[:, 1], k[:, 2]] = 0

    return pred_out


# ===========================================================
#  5. shrink_foreground -- 边界回缩（治标签壳膨胀导致的牙龈误涂）
# ===========================================================

def shrink_foreground(pred: np.ndarray, erode_pitches: float,
                      protect_thin: bool = True,
                      thin_free: float = 2.5,
                      end_zone: float = 0.65) -> np.ndarray:
    """对牙齿区域并集向内回缩 r，把牙-龈边界从膨胀位置拉回真实边界附近。

    原理: 训练标签是牙齿顶点周围 2.5*PITCH 的壳，模型预测的牙区比真实
    牙-龈边界外扩约 2.5*PITCH（诊断: 近牙侧背景顶点误涂率 ~50%）。
    对类别 *并集*（不是单类）回缩 r 后，外沿退回真实边界附近；
    牙齿之间的接触墙位于并集内部，不受影响（不会产生牙间漏涂）。

    实现: 距离变换求前景内部深度，keep = depth > r_eff（支持小数半径）。

    轴向端区薄保护（2026-10，12.stl 根部漏涂 + 0EJBIPTC 真值联合标定）:
    均匀 r 会把薄的牙根/前牙整体吃掉（r=1.5 时根部漏涂 35%+）；但按
    "厚度"全局保护分不开牙根和牙龈侧晕染边（两者都薄），保根部会把
    误涂也保回来（fp 33%->51%）。几何上的区别是方向: 牙根在每颗牙的
    *轴向端区*，牙龈晕染在*侧向*。故薄保护只在每类沿主轴的两端生效:

        端区 (|t| > end_zone):  r_eff = min(r, max(0, dmax - thin_free))
        其余 (侧面/邻牙方向):   r_eff = r                (全额回缩)

    t = 体素在该类主轴(PCA)上的归一化坐标 ∈ [-1,1]；dmax = 邻域最大
    深度 ≈ 局部半厚。thin_free=2.5 意为半厚 <=2.5 PITCH 的端区结构不缩。

    保护: 单类回缩后剩余 <30% 视为过度腐蚀，回退该类；
          全局剩余 <15% 说明半径过大/区域是薄壳，整体放弃回缩。

    参数:
        pred:          (G,G,G) int 预测标签 (0=bg, 1..14=tooth)
        erode_pitches: 回缩半径（单位 = 体素边长 PITCH），<=0 表示关闭
        protect_thin:  是否启用端区薄保护（默认开）
        thin_free:     端区薄保护: 局部半厚阈值（PITCH），<= 此值不回缩
        end_zone:      端区范围: |t| > end_zone 才启用薄保护

    返回:
        pred_shrunk: (G,G,G) int 回缩后的预测
    """
    if erode_pitches <= 0:
        return pred.copy()

    fg = pred > 0
    n_fg = int(fg.sum())
    if n_fg == 0:
        return pred.copy()

    depth = ndimage.distance_transform_edt(fg)
    if protect_thin:
        win = 2 * int(np.ceil(erode_pitches + 1)) + 1
        dmax = ndimage.maximum_filter(depth, size=win)
        r_eff = np.full(pred.shape, float(erode_pitches), dtype=np.float64)
        # 每类独立定轴向端区（类并集的接触墙在内部，端区只影响牙根/牙尖端）
        end_mask = np.zeros(pred.shape, dtype=bool)
        for cls_id in range(1, 15):
            m = pred == cls_id
            n_c = int(m.sum())
            if n_c < 50:
                continue
            coords = np.argwhere(m)
            cen = coords.mean(0)
            _, _, vt = np.linalg.svd(coords - cen, full_matrices=False)
            t = (coords - cen) @ vt[0]
            span = t.max() - t.min()
            if span < 4:
                continue
            tn = (t - 0.5 * (t.max() + t.min())) / (0.5 * span)
            sel = np.abs(tn) > float(end_zone)
            c = coords[sel]
            end_mask[c[:, 0], c[:, 1], c[:, 2]] = True
        r_eff[end_mask] = np.minimum(
            r_eff[end_mask],
            np.maximum(0.0, dmax[end_mask] - float(thin_free)))
        keep = depth > r_eff
    else:
        keep = depth > float(erode_pitches)
    n_keep = int(keep.sum())

    # 全局保护
    if n_keep < 0.15 * n_fg:
        print(f"  [shrink] 回缩后前景仅剩 {n_keep}/{n_fg} (<15%)，半径过大，跳过回缩")
        return pred.copy()

    pred_out = np.where(keep, pred, 0)

    # 单类保护: 某类剩余 <30% 时回退该类（小牙/薄区域防误删）
    for cls_id in range(1, 15):
        n_old = int((pred == cls_id).sum())
        if n_old == 0:
            continue
        if int((pred_out == cls_id).sum()) < 0.3 * n_old:
            pred_out[pred == cls_id] = cls_id

    return pred_out


# ===========================================================
#  组合管道
# ===========================================================

def postprocess_pipeline(
    pred: np.ndarray,
    voxel: np.ndarray,
    verts_norm: np.ndarray = None,
    close_iterations: int = 2,
    keep_largest: bool = True,
    max_mesh_distance: float = 0.05,
    use_voxel_mask: bool = False,
    erode_pitches: float = 0.0,
    fill_holes: bool = True,
    protect_thin: bool = True,
    thin_free: float = 2.5,
    end_zone: float = 0.65,
) -> np.ndarray:
    """后处理组合管道。

    v2 调整（2026-09 诊断结论）:
      - 默认 *不* 调用 restrict_to_voxel。训练标签（2.5*PITCH 距离场壳）
        大部分落在 voxel=0 区域，清零会误删正确预测（顶点漏涂率 0% -> 31%，
        体素 mIoU 0.82 -> 0.45）。防幻觉改由网格距离过滤负责。
      - max_mesh_distance 默认 0.08 -> 0.05（约 3 PITCH），补偿关闭掩码后的防护。
      - 新增 erode_pitches 边界回缩（默认 0 = 关闭，待标定后启用）。
      - 需要旧行为做 A/B 对比时传 use_voxel_mask=True。

    推荐调用方式:
        pred_clean = postprocess_pipeline(pred, voxel, verts_norm)

    参数:
        pred:              (128,128,128) int 原始预测
        voxel:             (128,128,128) uint8 输入体素（仅 use_voxel_mask=True 时使用）
        verts_norm:        (N,3) float 归一化网格顶点（可选，None 则跳过距离过滤）
        close_iterations:  闭运算迭代次数
        keep_largest:      是否只保留最大连通域
        max_mesh_distance: 网格距离阈值（仅 verts_norm 不为 None 时生效）
        use_voxel_mask:    是否启用体素掩码清零（默认关闭，见上方说明）
        erode_pitches:     边界回缩半径（PITCH 单位，0=关闭，见 shrink_foreground）
        fill_holes:        是否填充内部空洞（顶点上色路径不需要，传 False
                           可避免 fill_holes/closing 向牙龈方向"长"出误涂）
        protect_thin:      端区薄保护（牙根/牙尖方向少缩，防薄结构被整体吃掉）
        thin_free:         端区保护: 局部半厚阈值（PITCH），<= 此值的结构不回缩
        end_zone:          端区范围: |t| > end_zone 才启用薄保护（t=类主轴坐标）

    返回:
        pred_clean: (128,128,128) int 完整清理后的预测
    """
    # Step 1 (默认关闭): 体素掩码清零——与距离场标签矛盾，见 docstring
    if use_voxel_mask:
        pred = restrict_to_voxel(pred, voxel)

    # 距离过滤的 KDTree 两遍共用（顶点集不变）。2026-10-17：原先每遍各建
    # 一次，大网格（百万级 STL 顶点汤）重复建树是纯浪费。
    dist_tree = (KDTree(np.asarray(verts_norm, dtype=np.float64))
                 if verts_norm is not None else None)

    # Step 2a: 网格距离过滤（防幻觉主防线）——**必须先于 keep_largest 跑一次**。
    # 2026-10-06 实测 bug：幻觉块（如 class 4 在空域里的 103 万体素）常常是该类
    # 的最大连通域，先 keep_largest 会把该类真正贴在牙面上的小连通域（FDI 34
    # 的 911 体素）当作"非最大"删掉，随后 Step 4 再把幻觉块清空 → 整颗牙消失
    # （模型其实把 34 判对了 96%，UI 上表现为"完美地漏了一颗牙"）。
    # 距离过滤只对前景体素做 KDTree 查询，先跑一次后 Step 4 的查询量只剩几千点，
    # 总开销基本不变；闭运算/回缩也因此不再被百万级幻觉块干扰。
    if verts_norm is not None and keep_largest:
        pred = restrict_by_mesh_distance(
            pred, verts_norm, max_distance=max_mesh_distance, tree=dist_tree
        )

    # Step 2b: 形态学清理 + 连通域过滤
    pred = clean_prediction(
        pred,
        close_iterations=close_iterations,
        keep_largest=keep_largest,
        fill_holes=fill_holes,
    )

    # Step 3 (可选): 边界回缩——压制标签壳膨胀导致的牙龈误涂
    if erode_pitches > 0:
        pred = shrink_foreground(pred, erode_pitches,
                                 protect_thin=protect_thin,
                                 thin_free=thin_free,
                                 end_zone=end_zone)

    # Step 4: 网格距离过滤（防幻觉主防线）
    if verts_norm is not None:
        pred = restrict_by_mesh_distance(
            pred, verts_norm, max_distance=max_mesh_distance, tree=dist_tree
        )

    return pred
