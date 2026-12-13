# -*- coding: utf-8 -*-
"""RE.0 集中运行配置（红线段：外部解释器路径、服务地址、端口、算法阈值集中管理）。

设计原则
--------
1. **单一事实源**：所有硬编码的服务地址 / 端口 / 解释器路径 / 算法阈值都从
   本模块读取，业务模块不得再散落字面量。
2. **环境变量可覆盖**：每个字段都有 ``RE0_*`` 环境变量入口，优先级
   环境变量 > 默认值。默认值与重构前完全一致（行为不变）。
3. **不改变算法语义**：本模块只做「取值集中」，不修改任何公式或阈值大小。

用法::

    from config import settings          # src/ 在 sys.path 时
    from src.config import settings      # 以包方式导入时
    settings.port, settings.cut_margin_pitch
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:            # 兼容 `python src/server/app.py` 启动
    sys.path.insert(0, _SRC_DIR)

# 路径真源仍是 utils.paths（历史契约：RE0_DATA_ROOT 只影响写入产物/任务库）
from utils.paths import (  # noqa: E402  (路径真源)
    ANNOTATIONS_LOWER_DIR,
    ANNOTATIONS_UPPER_DIR,
    DATA_DIR,
    MODELS_DIR,
    OUTPUT_DIR,
    ROOT_DIR,
    SRC_DIR,
)

__all__ = [
    "Settings", "settings", "get_settings",
    "ROOT_DIR", "SRC_DIR", "DATA_DIR", "OUTPUT_DIR", "MODELS_DIR",
    "ANNOTATIONS_LOWER_DIR", "ANNOTATIONS_UPPER_DIR",
]


def _env_str(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value == "" else value


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ[name])
    except (KeyError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# 未做牙冠域切割时的显眼警告（原样保留：前端与测试依赖这段文案）
NO_CUT_WARNING = (
    "未做牙冠域切割（找不到同名标注，无法锚定切面）。"
    "若这是带牙龈的临床扫描，准确率会明显下降"
    "（实测逐类 Dice 0.43~0.54，有标注时 0.87）。"
    "若该文件本身无牙龈（牙模/牙冠域对象），可勾选「此文件无牙龈」跳过本提示。"
)


@dataclass(frozen=True)
class Settings:
    """一次进程生命周期的运行配置快照（不可变，避免运行期被就地篡改）。"""

    # ── 服务 / 进程 ─────────────────────────────────────────
    # 安全默认：仅绑定回环。RE.0 无用户身份认证（授权仅会话级），
    # 0.0.0.0 会把无认证的工具执行面暴露到局域网。需要局域网/容器部署时
    # 显式设置 RE0_HOST=0.0.0.0 并置于鉴权反代之后（见部署门槛登记）。
    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False
    python_executable: str = ""          # 空 = 由 run.py 推导项目 .venv
    max_content_length: int = 200 * 1024 * 1024   # 200 MB

    # ── 外部分离服务（默认不重型调用）───────────────────────
    vlm_url: str | None = None           # RE0_VLM_URL，空 = 进程内加载
    vlm_port: int = 8010
    asr_port: int = 8021
    vlm_enabled: bool = True

    # ── 看板娘渲染器（外部 RuiC-2D，独立 Node 进程）────────────
    # 前端 iframe 固定指向 127.0.0.1:<renderer_port>；run.py 在存在外部
    # 渲染器目录时按需拉起，缺失时静默降级（与 VLM 一致的外部组件纪律）。
    renderer_port: int = 8797
    renderer_root: str = r"D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\control-poc\ruic2d-lab"
    renderer_autostart: bool = True

    # ── 牙齿分割（不改变原阈值，仅集中）─────────────────────
    cut_margin_pitch: float = 0.015      # 牙冠域切面外扩余量（归一化单位）
    no_cut_warning: str = NO_CUT_WARNING
    default_jaw: str = "lower"

    # ── 单牙导出后处理（网格质量）──────────────────────────
    export_polish: bool = True           # 是否启用退化面/碎片/颈缘平滑
    export_smooth_max_disp_mm: float = 0.25   # 颈缘单顶点最大位移
    export_min_fragment_frac: float = 0.02    # 碎片相对主体比例下限
    export_min_fragment_faces: int = 20       # 碎片绝对面数下限

    # ── 缺牙识别 ────────────────────────────────────────────
    no_gap_ratio: float = 0.55           # 邻间隙/标准间距 < 此值视为无间隙
    impact_offset_mm: float = 4.0        # 阻生偏移绝对下限（mm）
    impact_strong_mm: float = 8.0        # 强阻生线索阈值（mm）
    gap_cover_mm: float = 12.0           # 缺位距原始网格 > 此值判视野外
    ridge_half_width_mm: float = 5.0     # 牙槽嵴走廊半宽（mm）
    max_kdtree_points: int = 30000       # 覆盖测量顶点子采样上限

    # ── 修复规划（新增几何规划层的阈值）────────────────────
    restoration_clearance_mm: float = 0.05       # 邻牙最小安全间隙
    restoration_occlusal_clearance_mm: float = 0.30  # 对颌最小咬合间隙
    restoration_min_crown_width_mm: float = 5.0  # 最小可修复近远中跨度
    restoration_max_crown_width_mm: float = 14.0 # 最大单冠跨度
    restoration_bridge_max_span_mm: float = 42.0 # 固定桥最大跨度

    # ── 价值/检索缓存 ───────────────────────────────────────
    chat_vlm_enabled: bool = False       # RE0_CHAT_VLM=1 时开启

    @property
    def vlm_service_url(self) -> str | None:
        return self.vlm_url or None


def _build_settings() -> Settings:
    return Settings(
        host=_env_str("RE0_HOST", "127.0.0.1"),
        port=_env_int("RE0_PORT", 8000),
        debug=_env_bool("RE0_DEBUG", False),
        python_executable=_env_str("RE0_PYTHON", ""),
        max_content_length=_env_int("RE0_MAX_CONTENT_LENGTH", 200 * 1024 * 1024),
        vlm_url=(os.environ.get("RE0_VLM_URL") or None),
        vlm_port=_env_int("RE0_VLM_PORT", 8010),
        asr_port=_env_int("RE0_ASR_PORT", 8021),
        vlm_enabled=_env_bool("RE0_VLM_ENABLED", True),
        renderer_port=_env_int("RE0_RENDERER_PORT", 8797),
        renderer_root=_env_str(
            "RE0_RENDERER_ROOT",
            r"D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\control-poc\ruic2d-lab"),
        renderer_autostart=_env_bool("RE0_RENDERER_AUTOSTART", True),
        cut_margin_pitch=_env_float("RE0_CUT_MARGIN_PITCH", 0.015),
        default_jaw=_env_str("RE0_DEFAULT_JAW", "lower"),
        export_polish=_env_bool("RE0_EXPORT_POLISH", True),
        export_smooth_max_disp_mm=_env_float(
            "RE0_EXPORT_SMOOTH_MAX_DISP_MM", 0.25),
        export_min_fragment_frac=_env_float(
            "RE0_EXPORT_MIN_FRAGMENT_FRAC", 0.02),
        export_min_fragment_faces=_env_int("RE0_EXPORT_MIN_FRAGMENT_FACES", 20),
        no_gap_ratio=_env_float("RE0_NO_GAP_RATIO", 0.55),
        impact_offset_mm=_env_float("RE0_IMPACT_OFFSET_MM", 4.0),
        impact_strong_mm=_env_float("RE0_IMPACT_STRONG_MM", 8.0),
        gap_cover_mm=_env_float("RE0_GAP_COVER_MM", 12.0),
        ridge_half_width_mm=_env_float("RE0_RIDGE_HALF_WIDTH_MM", 5.0),
        max_kdtree_points=_env_int("RE0_MAX_KDTREE_POINTS", 30000),
        restoration_clearance_mm=_env_float("RE0_RESTORATION_CLEARANCE_MM", 0.05),
        restoration_occlusal_clearance_mm=_env_float(
            "RE0_RESTORATION_OCCLUSAL_CLEARANCE_MM", 0.30),
        restoration_min_crown_width_mm=_env_float(
            "RE0_RESTORATION_MIN_CROWN_WIDTH_MM", 5.0),
        restoration_max_crown_width_mm=_env_float(
            "RE0_RESTORATION_MAX_CROWN_WIDTH_MM", 14.0),
        restoration_bridge_max_span_mm=_env_float(
            "RE0_RESTORATION_BRIDGE_MAX_SPAN_MM", 42.0),
        chat_vlm_enabled=_env_bool("RE0_CHAT_VLM", False),
    )


settings = _build_settings()


def get_settings() -> Settings:
    """返回当前配置快照（测试可 monkeypatch 后显式重建）。"""
    return settings
