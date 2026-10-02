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
OUTPUT_DIR = os.path.join(ROOT_DIR, "output")

# ------------------------------------------------------------------
# 确保 src/ 在 sys.path 中，方便子模块互相导入
# ------------------------------------------------------------------
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
