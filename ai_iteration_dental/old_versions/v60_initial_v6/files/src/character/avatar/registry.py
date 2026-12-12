# -*- coding: utf-8 -*-
"""角色注册表（M6 · 计划 §10.4/§10.5）—— 可替换角色资源的受信清单。

设计：
  - characters.json 是**唯一的受信路径白名单**：切换端点只接受清单内的
    character_id（计划 §12.8「角色资源只能从受信任路径加载」的实现）；
  - default_character_id 指定默认角色；切换即改运行时活动清单项（回滚=切回旧 id，
    原始角色工程永不修改，M1 起校验基线在档）；
  - 每项绑定独立 manifest（能力协商的数据源），上层决策系统不感知具体角色。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

import json
import os

from .manifest import ManifestError, load_manifest

__all__ = ["RegistryError", "load_registry", "resolve", "REGISTRY_FILENAME"]

REGISTRY_FILENAME = "characters.json"
_DEFAULT_CHARACTERS = ["ruic2d_p01_kujira_test", "ruic2d_char06_aoi_test"]
# character_id → manifest 文件名（受信清单内显式映射，不做字符串推导）
_MANIFEST_FILES = {
    "ruic2d_p01_kujira_test": "ruic2d_p01_kujira.json",
    "ruic2d_char06_aoi_test": "ruic2d_char06_aoi.json",
}


class RegistryError(Exception):
    """注册表加载/解析失败。"""


def _registry_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifests", REGISTRY_FILENAME)


def load_registry() -> dict:
    """加载注册表；缺失时从内置 manifest 文件名推导默认清单（首次自举）。"""
    path = _registry_path()
    if not os.path.exists(path):
        reg = {"registry_version": "1.0",
               "default_character_id": _DEFAULT_CHARACTERS[0],
               "characters": [{"character_id": cid,
                               "manifest": _MANIFEST_FILES.get(cid, cid + ".json"),
                               "role": "test"} for cid in _DEFAULT_CHARACTERS]}
        save_registry(reg)
        return reg
    try:
        with open(path, "r", encoding="utf-8") as f:
            reg = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise RegistryError("registry-unreadable:" + str(e)) from e
    if not isinstance(reg, dict) or not isinstance(reg.get("characters"), list):
        raise RegistryError("registry-schema-invalid")
    return reg


def save_registry(reg: dict) -> None:
    path = _registry_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)


def resolve(registry: dict, character_id: str) -> dict:
    """按 character_id 解析清单项并加载 manifest。

    返回 {"character_id", "manifest", "role"}；未在白名单内抛 RegistryError
    （受信路径外一律拒绝——计划 §12.8）。调用方负责降级。
    """
    for item in registry.get("characters", []):
        if item.get("character_id") == character_id:
            manifest_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         "manifests", os.path.basename(item.get("manifest", "")))
            try:
                manifest = load_manifest(manifest_path)
            except ManifestError as e:
                raise RegistryError("manifest-load-failed:" + str(e)) from e
            if manifest.get("character_id") != character_id:
                raise RegistryError("manifest-id-mismatch")
            return {"character_id": character_id, "manifest": manifest,
                    "manifest_path": manifest_path,
                    "role": item.get("role", "test"),
                    "asset_package": manifest.get("asset_package", "")}
    raise RegistryError("character-not-in-registry:" + str(character_id))


def default_character_id(registry: dict) -> str:
    cid = registry.get("default_character_id")
    if cid:
        return str(cid)
    chars = registry.get("characters") or []
    return str(chars[0].get("character_id")) if chars else ""
