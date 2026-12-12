"""跨平台路径配置：动态推算项目根目录，定义常用路径常量。

使用方式（在任何 src 子模块中）：
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from utils.paths import ROOT_DIR, TRAIN_DIR, ...
"""

import os
import sys

# ------------------------------------------------------------------
# 动态推算项目根目录：从本文件向上查找包含 src/ 的目录
# ------------------------------------------------------------------
_this_dir = os.path.dirname(os.path.abspath(__file__))          # src/utils
SRC_DIR = os.path.normpath(os.path.join(_this_dir, ".."))        # src
ROOT_DIR = os.path.normpath(os.path.join(SRC_DIR, ".."))         # 项目根

# ------------------------------------------------------------------
# 原始数据路径
# ------------------------------------------------------------------
DATA_DIR       = os.path.join(ROOT_DIR, "data")
RAW_DIR        = os.path.join(DATA_DIR, "raw")
TRAIN_RAW_DIR  = os.path.join(RAW_DIR, "train")
TRAIN_RAW_LOWER_DIR = os.path.join(TRAIN_RAW_DIR, "lower")
TRAIN_RAW_UPPER_DIR = os.path.join(TRAIN_RAW_DIR, "upper")
INFERENCE_RAW_DIR   = os.path.join(RAW_DIR, "inference")

# ------------------------------------------------------------------
# 标注路径
# ------------------------------------------------------------------
ANNOTATIONS_DIR        = os.path.join(DATA_DIR, "annotations")
ANNOTATIONS_LOWER_DIR  = os.path.join(ANNOTATIONS_DIR, "lower")
ANNOTATIONS_UPPER_DIR  = os.path.join(ANNOTATIONS_DIR, "upper")

# ------------------------------------------------------------------
# 处理后数据路径
# ------------------------------------------------------------------
PROCESSED_DIR          = os.path.join(DATA_DIR, "processed")
TRAIN_PROCESSED_DIR    = os.path.join(PROCESSED_DIR, "train")
INFERENCE_PROCESSED_DIR = os.path.join(PROCESSED_DIR, "inference")

# 为保持向后兼容，保留旧别名
TRAIN_DIR     = TRAIN_PROCESSED_DIR
INFERENCE_DIR = INFERENCE_PROCESSED_DIR

# ------------------------------------------------------------------
# 数据划分名单路径
# ------------------------------------------------------------------
SPLITS_DIR = os.path.join(DATA_DIR, "splits")

# ------------------------------------------------------------------
# 模型路径
# ------------------------------------------------------------------
MODELS_DIR      = os.path.join(ROOT_DIR, "models")
PRETRAINED_DIR  = os.path.join(MODELS_DIR, "pretrained")
FINETUNED_DIR = os.path.join(ROOT_DIR, 'models', 'finetuned')

# ------------------------------------------------------------------
# 推理输出路径
# ------------------------------------------------------------------
# RE0_DATA_ROOT：测试/隔离环境的数据根覆盖（只影响写入产物、任务库与
# 上传目录；模型、源码、标注仍使用项目根，避免隔离环境缺权重/文档）。
def effective_data_root(root_dir: str | os.PathLike | None = None) -> str:
    """返回当前进程使用的数据根（默认 = 项目根）。

    生产行为：未设置 RE0_DATA_ROOT 时原样返回 root_dir（或项目根），
    路径与历史版本完全一致；测试环境通过环境变量指向独立目录。
    """
    env = os.environ.get("RE0_DATA_ROOT")
    base = env or root_dir or ROOT_DIR
    return os.path.normpath(os.path.abspath(str(base)))


DATA_ROOT = effective_data_root()
OUTPUT_DIR = os.path.join(DATA_ROOT, "output")

# ------------------------------------------------------------------
# 确保 src/ 在 sys.path 中，方便子模块互相导入
# ------------------------------------------------------------------
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


# ------------------------------------------------------------------
# 标注查找（训练样例 QC：按文件名找同名标注 JSON）
# ------------------------------------------------------------------
def strip_jaw_suffix(name: str) -> str:
    """去掉扩展名与 _lower/_upper 后缀，得到样本基名。"""
    base = os.path.splitext(os.path.basename(str(name)))[0]
    for suf in ("_lower", "_upper"):
        if base.endswith(suf):
            base = base[: -len(suf)]
    return base


def annotation_candidates(name: str, jaw: str = "lower"):
    """候选标注文件名（按序去重，不含 .json 后缀）。

    顺序：原 stem（训练集命名 `<id>_lower`）→ 补颌后缀（上传时不带后缀）
    → 去后缀基名。jaw 目录本身是权威，不跨颌查找。
    """
    stem = os.path.splitext(os.path.basename(str(name)))[0]
    stripped = strip_jaw_suffix(stem)
    out = []
    for cand in (stem, f"{stripped}_{jaw}", stripped):
        if cand and cand not in out:
            out.append(cand)
    return out


def find_annotation(name: str, jaw: str = "lower"):
    """按样本名到标注目录找同名 JSON，找不到返回 None。"""
    d = ANNOTATIONS_LOWER_DIR if jaw == "lower" else ANNOTATIONS_UPPER_DIR
    for cand in annotation_candidates(name, jaw):
        p = os.path.join(d, cand + ".json")
        if os.path.isfile(p):
            return p
    return None
