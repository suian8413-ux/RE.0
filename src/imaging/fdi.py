"""FDI 牙位映射（V4 `src/inference/predictor.py:45/50` 的只读镜像）。

只做合法性校验，不修改 predictor，不扩大支持范围。
18/28/38/48 智齿不在 14 类训练范围内，出现即视为异常。
"""
from __future__ import annotations

# 与 predictor.FDI_MAP_LOWER / FDI_MAP_UPPER 逐项一致
FDI_MAP_LOWER: dict[int, int] = {
    31: 1, 32: 2, 33: 3, 34: 4, 35: 5, 36: 6, 37: 7,
    41: 8, 42: 9, 43: 10, 44: 11, 45: 12, 46: 13, 47: 14,
}
FDI_MAP_UPPER: dict[int, int] = {
    11: 1, 12: 2, 13: 3, 14: 4, 15: 5, 16: 6, 17: 7,
    21: 8, 22: 9, 23: 10, 24: 11, 25: 12, 26: 13, 27: 14,
}

WISDOM_FDI = frozenset({18, 28, 38, 48})
SUPPORTED_FDI = frozenset(FDI_MAP_LOWER) | frozenset(FDI_MAP_UPPER)


class FDIError(ValueError):
    pass


def fdi_map(jaw: str) -> dict[int, int]:
    if jaw == "lower":
        return FDI_MAP_LOWER
    if jaw == "upper":
        return FDI_MAP_UPPER
    raise FDIError(f"未知颌位：{jaw}")


def is_supported(fdi_id: int, jaw: str | None = None) -> bool:
    if fdi_id in WISDOM_FDI:
        return False
    if jaw is None:
        return fdi_id in SUPPORTED_FDI
    return fdi_id in fdi_map(jaw)


def validate_fdi(fdi_id: int, jaw: str | None = None) -> int:
    if not isinstance(fdi_id, int) or isinstance(fdi_id, bool):
        raise FDIError(f"FDI 必须为整数：{fdi_id!r}")
    if fdi_id in WISDOM_FDI:
        raise FDIError(f"智齿 {fdi_id} 不在 14 类支持范围，不得伪造为分割成功")
    if not is_supported(fdi_id, jaw):
        raise FDIError(f"非法 FDI 牙位：{fdi_id}（jaw={jaw}）")
    return fdi_id


def class_to_fdi(cls_id: int, jaw: str) -> int | None:
    """推理类别 id（1..14）→ FDI；未知类别返回 None，不猜测。"""
    inverse = {v: k for k, v in fdi_map(jaw).items()}
    return inverse.get(cls_id)


def expected_fdi(jaw: str) -> list[int]:
    return sorted(fdi_map(jaw))
