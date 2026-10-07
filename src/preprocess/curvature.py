"""逐顶点凹度 → 体素凹度通道（2026-10-07）。

动机：模型输入是 128³ **二值**占据栅格，体素 0.44mm。而牙缝本质是一条几十
微米深的表面凹槽，二值化后完全消失——模型在接触壁上"看不见缝"，只能靠牙位
先验猜，缝在 ±1 体素内抖动；传播到网格顶点就是 UI 上那种"梳齿状"锯齿。
实测归因（scripts/diag_seam_jaggedness.py）：模型体素级交界就已比标注毛 2.14×，
后处理/pgate/blur/smooth/凹槽吸附参数最多只能削 8%，锯齿长在模型输出里。

凹度实测（01343APK / 013H3Y8H，公式与 predictor.refine_seams_by_crease 同款）：
    顶点级   缝 +0.00041/+0.00048（最凹）  牙龈缘 +0.00025/+0.00028
             牙体 -0.00007/-0.00008        牙龈体 -0.00003/-0.00004
    体素级（0.44mm，取体内 max）缝 P50 +0.00068；阈值取非缝 P85 时
             缝体素命中 91.2%/92.0%、非缝误报 15.0%（误报主要是牙龈缘，
             那也是真边界——同一个通道顺带把"牙↔牙龈"的交界也标了出来）
即：信息在网格上**存在**，只是被二值化扔掉了。把体素装不下的信息用第二个
输入通道搬回去——注意这不是标签泄漏：凹度完全由输入网格几何算出，推理时
对任何新扫描都能算出同一口径的通道。

**本模块是通道的唯一定义处**：训练侧（batch_preprocess）与推理侧
（predictor 在 prepare_crown_input 之后）都必须从这里取。
predictor.refine_seams_by_crease 里有一份同式实现（为已标定的缝吸附服务，
未做归一化），改动其一时必须同步另一处。
"""
import numpy as np
import trimesh

GRID_SIZE = 128
MIN_BOUND = -1.0
MAX_BOUND = 1.0
PITCH = (MAX_BOUND - MIN_BOUND) / GRID_SIZE

# 凹度 → 通道值的缩放常数。实测缝体素凹度 P50≈7e-4、P90≈1e-3，
# 取 1e-3 使缝带落在 0.5~1.0、牙体落在 0~0.3。
# ⚠ 改这个常数等于改输入口径，训练与推理必须同时生效（两处都读这里，天然一致）。
CONC_SCALE = 1e-3


def vertex_concavity(verts, faces):
    """逐顶点凹度：dot(顶点法线, 一环质心 - 顶点)，符号自校准为 正=凹谷。

    与 predictor.refine_seams_by_crease 内的实现同式，包括"凸面占多数则整体
    翻转"的符号自校准（normalize_and_align 的 y/z 镜像不翻面片绕向，不同网格
    的 trimesh 法线可能朝里朝外不一，实测两例相反）。

    量纲 ∝ 边长²，故只在归一化空间（box 2.0）内使用。不同网格的三角形边长
    不同会带来数值尺度差异——本模块用固定 CONC_SCALE 归一，暂不做边长归一化；
    若将来喂进边长差异很大的扫描，需先复核 CONC_SCALE。

    参数:
        verts: (N,3) 归一化空间顶点
        faces: (M,3) 面片
    返回:
        conc: (N,) float64，正=凹（沟槽），负=凸
    """
    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int64)
    n = len(verts)

    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    eu = np.unique(np.sort(e, axis=1), axis=0)

    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    nrm = np.asarray(mesh.vertex_normals, dtype=np.float64)

    s = np.zeros((n, 3))
    c = np.zeros(n)
    np.add.at(s, eu[:, 0], verts[eu[:, 1]])
    np.add.at(c, eu[:, 0], 1)
    np.add.at(s, eu[:, 1], verts[eu[:, 0]])
    np.add.at(c, eu[:, 1], 1)
    conc = ((s / np.maximum(c, 1)[:, None] - verts) * nrm).sum(axis=1)
    if conc.mean() > 0:          # 符号自校准：凸面应占多数 → 翻转使正=凹
        conc = -conc
    return conc


def concavity_volume(verts_norm, faces, grid_size=GRID_SIZE):
    """逐顶点凹度按体素取 max 聚合 → (G,G,G) float32，值域 [0,1]。

    取 max 而非均值：一个 0.44mm 体素里只有少数顶点落在缝上，均值会被周围
    平缓顶点稀释（实测只有 max 聚合的缝/体可分性够用）。

    索引映射与 voxelizer / 传播一致：i = floor((w - MIN_BOUND)/PITCH)，
    即体素中心约定 min+(i+0.5)*pitch。
    """
    if grid_size != GRID_SIZE:
        raise ValueError(f"当前项目固定使用 {GRID_SIZE}^3。")

    conc = vertex_concavity(verts_norm, faces)
    v = np.asarray(verts_norm, dtype=np.float64)
    idx = np.floor((v - MIN_BOUND) / PITCH).astype(np.int64)
    idx = np.clip(idx, 0, grid_size - 1)
    flat = (idx[:, 0] * grid_size + idx[:, 1]) * grid_size + idx[:, 2]

    vol = np.full(grid_size ** 3, -np.inf, dtype=np.float64)
    np.maximum.at(vol, flat, conc)
    vol = vol.reshape(grid_size, grid_size, grid_size)
    vol[~np.isfinite(vol)] = 0.0
    return np.clip(vol / CONC_SCALE, 0.0, 1.0).astype(np.float32)


def build_model_input(voxel, verts_norm=None, faces=None, curv=None):
    """拼装模型输入 (C,G,G,G) float32：通道0 = 占据，通道1 = 凹度。

    curv 为 None 时按 verts_norm/faces 现算（推理路径用；训练路径直接传
    预生成的 curv 数组）。

    ⚠ voxel 与 curv 必须来自**同一网格、同一归一化**：训练侧由
    batch_preprocess 一并产出；推理侧在 prepare_crown_input 返回后立刻计算，
    此时网格尚未焊接（焊接会改顶点数，之后算就对不上了）。
    """
    vox = np.asarray(voxel, dtype=np.float32)
    if curv is None:
        if verts_norm is None or faces is None:
            raise ValueError("build_model_input: 需要 curv，或 (verts_norm, faces)")
        curv = concavity_volume(verts_norm, faces)
    curv = np.asarray(curv, dtype=np.float32)
    if curv.shape != vox.shape:
        raise ValueError(f"凹度通道形状 {curv.shape} 与体素 {vox.shape} 不一致")
    return np.stack([vox, curv], axis=0)
