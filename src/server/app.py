# -*- coding: utf-8 -*-
"""RE.0 Flask 应用工厂与组合根（架构瘦身目标：≤400 行）。

职责边界（重构后）
------------------
1. 进程级单例装配：模型缓存、TaskService、Character/Avatar 运行时；
2. 蓝图注册：页面 / 分割 / Agent / 任务 / Character / 下载 + 既有专业蓝图；
3. 后端兼容出口：历史测试与脚本直接 import 的符号
   （``app`` / ``create_app`` / ``_get_task_service`` / ``_attach_character_runtime``
   / ``_character_runtime`` / ``get_model`` / ``_anchor_cut_keep`` / ``PITCH`` 等）
   全部保留在本模块命名空间。

路由实现已下沉到 ``src/server/blueprints/``；运行配置集中在 ``src/config.py``。
"""
from __future__ import annotations

import os
import sys
import threading
import time
import uuid

import numpy as np

# ── 路径设置（保持历史导入顺序：先项目根、再 src）─────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from flask import Flask  # noqa: E402

from config import NO_CUT_WARNING, settings  # noqa: E402
from inference.predictor import (  # noqa: E402,F401  (保持历史可 import 契约)
    CrownInputError,
    MissingCrownAnchorError,
    load_model,
    predict_single,
    predict_single_enhanced,
    preprocess_mesh,
    run_inference,
    weld_mesh_vertices,
)
from preprocess.voxelizer import GRID_SIZE, MIN_BOUND, PITCH  # noqa: E402,F401
from utils.paths import (  # noqa: E402,F401
    ANNOTATIONS_LOWER_DIR,
    ANNOTATIONS_UPPER_DIR,
    OUTPUT_DIR,
    SRC_DIR,
    effective_data_root,
    find_annotation,
)

# 包内相对导入：无论本模块以 ``src.server.app`` 还是 ``server.app`` 加载，
# 蓝图/运行时都绑定到同一层级，避免出现两套互不相通的模块实例。
from . import runtime as _runtime  # noqa: E402
from .blueprints._bindings import bind_app_module  # noqa: E402
from .ui_switch import default_ui, ui_info  # noqa: E402

# ══════════════════════════════════════════════════════════
#  Flask 应用初始化
# ══════════════════════════════════════════════════════════

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = settings.max_content_length

# 全局模型缓存：按颌各一份（2026-10-17 上颌权重就位，上下颌都要能分割）
_models: dict = {}
_models_lock = threading.Lock()

# 兼容出口：历史调用方通过 app 模块函数名使用
get_chat_session_lock = _runtime.get_chat_session_lock
get_chat_agent = _runtime.get_chat_agent
get_v3_pipeline = _runtime.get_v3_pipeline
get_file_store = _runtime.get_file_store

# 牙冠域切面余量（原样保留阈值；真源在 config）
CUT_MARGIN_PITCH = settings.cut_margin_pitch


def get_model(jaw_type: str = "lower"):
    """获取全局模型单例，上下颌分别缓存。

    参数:
        jaw_type: 'lower' 或 'upper'

    返回:
        (model, device)。同一 jaw 只加载一次。
    """
    if jaw_type not in ("lower", "upper"):
        raise ValueError(f"jaw_type 必须是 lower 或 upper，收到 {jaw_type!r}")
    model = _models.get(jaw_type)
    if model is None:
        with _models_lock:
            model = _models.get(jaw_type)
            if model is None:
                model = load_model(jaw_type)
                _models[jaw_type] = model
    return model


def _anchor_cut_keep(vn_z, pred, jaw_type: str):
    """模型预测锚定的牙冠域切面（归一化空间 z 轴，两端点共用）。

    normalize_and_align 的朝向约定（见 normalization.py:105-109）：
      - lower: 牙齿朝 +z，切掉最低牙齿体素下方的牙龈，保留 z >= z_cut；
      - upper: y/z 镜像后牙齿朝 -z，切掉最高牙齿体素上方的牙龈/腭侧，
               保留 z <= z_cut。

    返回 (keep_mask, z_cut)；模型未检出牙齿时 (None, None)。
    """
    fgi = np.argwhere(pred > 0)
    if len(fgi) == 0:
        return None, None
    if jaw_type == "lower":
        z_cut = (float(MIN_BOUND[2])
                 + (float(fgi[:, 2].min()) + 0.5) * float(PITCH)
                 - CUT_MARGIN_PITCH)
        return np.asarray(vn_z) >= z_cut, z_cut
    z_cut = (float(MIN_BOUND[2])
             + (float(fgi[:, 2].max()) + 0.5) * float(PITCH)
             + CUT_MARGIN_PITCH)
    return np.asarray(vn_z) <= z_cut, z_cut


# ══════════════════════════════════════════════════════════
#  TaskService / Character 运行时装配（进程级单例）
# ══════════════════════════════════════════════════════════

_context_lock = threading.Lock()
_task_service = None

# Character System 接线（CHAR-AUTO-002 融合；可选组件，失败静默降级）
_character_runtime = None
_avatar_runtime_status: dict = {"enabled": False}
_character_test_manager = None
_CharacterEvent = None
_CharacterState = None


def _attach_character_runtime(service) -> None:
    global _character_runtime, _character_test_manager
    global _CharacterEvent, _CharacterState
    try:
        from src.character.adapters.pet_channel import CompanionPetAdapter
        from src.character.integration import attach_character_runtime
        from src.character.manager import CharacterManager as _CM
        from src.character.models import (
            CharacterEvent as _CEv,
            CharacterProfile as _CPf,
            CharacterState as _CSt,
        )
        adapters = []
        if os.environ.get("RE0_COMPANION_DISABLE") != "1":
            adapters.append(CompanionPetAdapter())
        # ── Avatar 形象适配器（RE0-AI-AVATAR-SYSTEM-001 M5；纯新增组件）──
        # RE0_AVATAR_DISABLE=1 停用；失败静默降级（同 Character 纪律）
        global _avatar_runtime_status
        if os.environ.get("RE0_AVATAR_DISABLE") != "1":
            try:
                from src.character.avatar.integration import attach_avatar_runtime
                _avatar_runtime_status = attach_avatar_runtime(service, adapters)
            except Exception:
                _avatar_runtime_status = {"enabled": False}
        _character_runtime = attach_character_runtime(service.tasks,
                                                      adapters=adapters)
        _character_test_manager = _CM(profile=_CPf(
            character_id="test_character_agent", display_name="测试角色"))
        _CharacterEvent, _CharacterState = _CEv, _CSt
    except Exception:
        _character_runtime = None
        _character_test_manager = None


def _get_task_service():
    """任务编排单例（M3-B2：V5 唯一装配入口——V4 工具 + 医学影像工具）。"""
    global _task_service
    if _task_service is None:
        with _context_lock:
            if _task_service is None:
                from src.agent.runtime.service import TaskService
                from src.agent.tools.v5_registry import build_v5_registry
                _task_service = TaskService(
                    _PROJECT_ROOT, build_v5_registry(_PROJECT_ROOT))
                _attach_character_runtime(_task_service)
    return _task_service


# ══════════════════════════════════════════════════════════
#  蓝图注册
# ══════════════════════════════════════════════════════════

# 绑定当前模块：路由通过 app_attr 读取本模块符号，保留 monkeypatch 契约
bind_app_module(sys.modules[__name__])

from .blueprints import (  # noqa: E402
    agent_chat as _bp_agent_chat,
    character as _bp_character,
    downloads as _bp_downloads,
    pages as _bp_pages,
    segmentation as _bp_segmentation,
    tasks as _bp_tasks,
)

for _blueprint in (_bp_pages.bp, _bp_segmentation.bp, _bp_agent_chat.bp,
                   _bp_tasks.bp, _bp_character.bp, _bp_downloads.bp):
    app.register_blueprint(_blueprint)

# ── 既有专业蓝图（保持原有注册顺序与依赖注入契约）─────────────
from src.server.v5_agent_api import register_v5_blueprint  # noqa: E402
register_v5_blueprint(app, _get_task_service)

# 缺牙分析写入型 API：/api/missing/analyze + 标注版本链
from src.server.missing_api import register_missing_blueprint  # noqa: E402
register_missing_blueprint(app, _get_task_service)

# 修复管理 API：/api/restoration/samples/<id>[/state|/needs|...]
from src.server.restoration_api import register_restoration_blueprint  # noqa: E402
register_restoration_blueprint(app)

# 修复几何规划 API：/api/restoration/geometric-plan（r04 新增；纯新增端点）
from src.server.restoration_plan_api import (  # noqa: E402
    register_restoration_plan_blueprint,
)
register_restoration_plan_blueprint(app)

# 全链路 API：/api/dental/full-chain（r05 新增；串联分割→缺牙→修复→碰撞）
from src.server.dental_chain_api import (  # noqa: E402
    register_dental_chain_blueprint,
)
register_dental_chain_blueprint(app)

# 缺牙/补牙图形化数据绑定 API（P6 可视化专项）：只读实时快照
from src.server.dental_visualization_api import (  # noqa: E402
    register_dental_visualization_blueprint,
)
register_dental_visualization_blueprint(app)

# P7 三维可视化：受控读取原始口扫网格与单牙分割模型（只读）
from src.server.dental_3d_api import register_dental_3d_blueprint  # noqa: E402
register_dental_3d_blueprint(app)

# 本地 ASR 代理路由（语音→文字，sherpa-onnx 独立进程；未启动时 503）
from src.server.asr_api import register_asr_api  # noqa: E402
register_asr_api(app)

# AI 云端 API 配置管理（供应商中立；密钥加密存储，前端只见 key_set）
from src.server.ai_admin_api import register_ai_admin_blueprint  # noqa: E402
register_ai_admin_blueprint(app)

# GPU 资源治理只读 API（治理层任何故障静默降级，不影响主站）
from src.gpu.api import register_gpu_api  # noqa: E402
register_gpu_api(app)


# ══════════════════════════════════════════════════════════
#  应用工厂 / 启动
# ══════════════════════════════════════════════════════════

def create_app():
    """工厂函数：创建并返回 Flask 应用（单例，历史契约）。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return app


def _preload_models() -> None:
    for _jaw in ("lower", "upper"):
        try:
            get_model(_jaw)
        except FileNotFoundError as exc:
            print(f"[WARN] {_jaw} 模型未找到（该颌请求会失败）: {exc}")


if __name__ == "__main__":
    print("=" * 50)
    print("[*] 牙齿分割服务器")
    print("=" * 50)
    print(f"项目根目录: {_PROJECT_ROOT}")
    print(f"输出目录  : {OUTPUT_DIR}")
    print(f"查看器地址: http://localhost:{settings.port}/viewer")
    print("=" * 50)

    print("正在加载模型...")
    _preload_models()
    print("模型加载完成！\n")

    app.run(host=settings.host, port=settings.port, debug=settings.debug)
