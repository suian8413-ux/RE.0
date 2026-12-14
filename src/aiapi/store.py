# -*- coding: utf-8 -*-
"""API 配置持久化与安全密钥存储（配置热生效）。

安全设计
--------
- 配置文件 `configs/ai_models.json`（gitignore）只存 provider/model/routes 元数据；
- API Key 单独加密存 `configs/.ai_keys.enc`（gitignore，二进制密文）；
- 加密：Windows DPAPI（CryptProtectData，绑定当前用户/机器），
  非 Windows 回退为本地随机 key 文件（禁止入库，权限 0600）；
- 解密失败返回 None，绝不明文写入日志/前端/Git；
- UI 只能看到 `key_set` 布尔与掩码后缀（默认不回传）；
- 每次配置保存递增 revision，客户端按 revision+mtime 自动失效缓存（无需重启）。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from .config import AIConfig, ModelSpec, ProviderSpec
from .errors import AIConfigError

CONFIG_NAME = "ai_models.json"
KEYS_NAME = ".ai_keys.enc"
FALLBACK_KEY_NAME = ".ai_key_local.key"


def _default_root() -> Path:
    return Path(__file__).resolve().parents[2]


# ── DPAPI（Windows）───────────────────────────────────────────
def _dpapi_available() -> bool:
    return sys.platform == "win32"


def _dpapi_protect(data: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_byte))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    raw = ctypes.create_string_buffer(data, len(data))
    blob_in = DATA_BLOB(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(blob_in), None, None, None, None,
                                    0, ctypes.byref(blob_out)):
        raise OSError(f"CryptProtectData failed: {ctypes.get_last_error()}")
    out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    kernel32.LocalFree(blob_out.pbData)
    return out


def _dpapi_unprotect(data: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_byte))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    raw = ctypes.create_string_buffer(data, len(data))
    blob_in = DATA_BLOB(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None,
                                      0, ctypes.byref(blob_out)):
        raise OSError(f"CryptUnprotectData failed: {ctypes.get_last_error()}")
    out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    kernel32.LocalFree(blob_out.pbData)
    return out


class SecureKeyStore:
    """加密保存 key_id -> API key；内存中缓存明文，磁盘只有密文。"""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root else _default_root()
        self.dir = self.root / "configs"
        self.path = self.dir / KEYS_NAME
        self._lock = threading.RLock()
        self._cache: dict[str, str] = {}
        self._loaded = False

    def _xor_key(self) -> bytes:
        """非 Windows 回退：本机随机 key 文件（不入 Git）。"""
        path = self.dir / FALLBACK_KEY_NAME
        if path.exists():
            return bytes.fromhex(path.read_text(encoding="ascii").strip())
        key = os.urandom(32)
        path.write_text(key.hex(), encoding="ascii")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return key

    @staticmethod
    def _xor(data: bytes, key: bytes) -> bytes:
        return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))

    def _load(self) -> dict[str, str]:
        with self._lock:
            if self._loaded:
                return self._cache
            self._loaded = True
            if not self.path.exists():
                return self._cache
            try:
                raw = self.path.read_bytes()
                plain = _dpapi_unprotect(raw) if _dpapi_available() \
                    else self._xor(raw, self._xor_key())
                obj = json.loads(plain.decode("utf-8"))
                if isinstance(obj, dict):
                    self._cache = {str(k): str(v) for k, v in obj.items()}
            except Exception:  # noqa: BLE001 — 解密失败 = 未配置，绝不记录密文/异常内容细节
                self._cache = {}
            return self._cache

    def _flush(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self._cache, ensure_ascii=False).encode("utf-8")
        data = _dpapi_protect(payload) if _dpapi_available() \
            else self._xor(payload, self._xor_key())
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, self.path)
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def set(self, key_id: str, api_key: str) -> None:
        if not key_id or not api_key:
            raise AIConfigError("key_id 与 api_key 不能为空")
        with self._lock:
            self._load()
            self._cache[str(key_id)] = str(api_key)
            self._flush()

    def get(self, key_id: str | None) -> str | None:
        if not key_id:
            return None
        return self._load().get(str(key_id))

    def delete(self, key_id: str) -> None:
        with self._lock:
            self._load()
            self._cache.pop(str(key_id), None)
            self._flush()

    def has(self, key_id: str | None) -> bool:
        return bool(self.get(key_id))


_KEY_STORE: SecureKeyStore | None = None
_KEY_STORE_LOCK = threading.Lock()


def get_key_store(root: str | Path | None = None) -> SecureKeyStore:
    global _KEY_STORE
    with _KEY_STORE_LOCK:
        if _KEY_STORE is None:
            _KEY_STORE = SecureKeyStore(root)
        return _KEY_STORE


class ConfigStore:
    """配置 CRUD + revision 版本号（客户端据此热加载）。"""

    VERSION = 1

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root else _default_root()
        self.dir = self.root / "configs"
        self.path = self.dir / CONFIG_NAME
        self.keys = get_key_store(self.root)
        self._lock = threading.RLock()

    # ── 原始 JSON ──────────────────────────────────────────
    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"version": self.VERSION, "revision": 0,
                    "providers": {}, "models": {}, "routes": {},
                    "allow_external_patient_images": False}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AIConfigError(f"API 配置读取失败: {exc}") from exc
        if not isinstance(data, dict):
            raise AIConfigError("API 配置根节点必须是对象")
        return data

    def _write(self, data: dict[str, Any]) -> None:
        data["version"] = self.VERSION
        data["revision"] = int(data.get("revision", 0)) + 1
        data["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        os.replace(tmp, self.path)
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def revision(self) -> int:
        try:
            return int(self._read().get("revision", 0))
        except AIConfigError:
            return 0

    def signature(self) -> tuple[int, int, int]:
        try:
            stat = self.path.stat()
            return (self.revision(), stat.st_mtime_ns, stat.st_size)
        except OSError:
            return (0, 0, 0)

    # ── 对外：加载为 AIConfig ──────────────────────────────
    def load(self) -> AIConfig:
        raw = self._read()
        providers: dict[str, ProviderSpec] = {}
        for name, item in (raw.get("providers") or {}).items():
            if not isinstance(item, dict):
                continue
            providers[str(name)] = ProviderSpec(
                name=str(name),
                kind=str(item.get("kind") or "openai_compatible"),
                base_url=str(item.get("base_url") or "").rstrip("/"),
                api_key_env=str(item.get("api_key_env") or ""),
                key_id=str(item.get("key_id") or name),
                enabled=bool(item.get("enabled", True)),
                timeout_s=float(item.get("timeout_s", 60.0)),
                max_retries=max(0, int(item.get("max_retries", 2))),
                extra_headers={str(k): str(v) for k, v in
                               (item.get("extra_headers") or {}).items()},
            )
        models: dict[str, ModelSpec] = {}
        for name, item in (raw.get("models") or {}).items():
            if not isinstance(item, dict):
                continue
            models[str(name)] = ModelSpec(
                name=str(name), provider=str(item.get("provider") or ""),
                model_id=str(item.get("model_id") or ""),
                enabled=bool(item.get("enabled", True)),
                max_new_tokens=int(item.get("max_new_tokens", 1024)),
                price_in_per_mtok=_f(item.get("price_in_per_mtok")),
                price_out_per_mtok=_f(item.get("price_out_per_mtok")),
            )
        routes = {str(k): tuple(str(m) for m in (v or []))
                  for k, v in (raw.get("routes") or {}).items()}
        allow = bool(raw.get("allow_external_patient_images", False))
        env_allow = os.environ.get("RE0_AI_ALLOW_EXTERNAL_IMAGES")
        if env_allow is not None:
            allow = env_allow.strip().lower() in ("1", "true", "yes", "on")
        # 绑定 key resolver：env 优先，其次加密存储
        return AIConfig(
            providers=providers, models=models, routes=routes,
            allow_external_patient_images=allow,
            key_resolver=lambda name: (
                os.environ.get(name) or self.keys.get(name) or None)
            if name else None)

    # ── 管理接口 ──────────────────────────────────────────
    def upsert_provider(self, name: str, *, kind: str, base_url: str,
                        api_key_env: str = "", api_key: str | None = None,
                        enabled: bool = True, timeout_s: float = 60.0,
                        max_retries: int = 2) -> None:
        name = str(name or "").strip()
        if not name or not base_url:
            raise AIConfigError("provider 名称与 base_url 必填")
        if kind not in ("openai_compatible", "anthropic"):
            raise AIConfigError(f"不支持的协议: {kind}")
        with self._lock:
            data = self._read()
            key_env = str(api_key_env or f"RE0_AI_{name.upper()}_API_KEY")
            data.setdefault("providers", {})[name] = {
                "kind": kind, "base_url": base_url.rstrip("/"),
                "api_key_env": key_env, "enabled": bool(enabled),
                "timeout_s": float(timeout_s),
                "max_retries": max(0, min(5, int(max_retries))),
                "key_id": name,
            }
            if api_key:
                self.keys.set(name, str(api_key))
            self._write(data)

    def set_provider_key(self, name: str, api_key: str) -> None:
        self.keys.set(str(name), str(api_key))

    def delete_provider(self, name: str) -> None:
        with self._lock:
            data = self._read()
            data.get("providers", {}).pop(str(name), None)
            removed = {m for m, v in (data.get("models") or {}).items()
                       if v.get("provider") == str(name)}
            for mid in removed:
                data.get("models", {}).pop(mid, None)
            for task, members in list((data.get("routes") or {}).items()):
                if isinstance(members, list):
                    data["routes"][task] = [m for m in members if m not in removed]
            self._write(data)
            self.keys.delete(str(name))

    def toggle_provider(self, name: str, enabled: bool) -> None:
        with self._lock:
            data = self._read()
            item = data.get("providers", {}).get(str(name))
            if item is None:
                raise AIConfigError(f"provider 不存在: {name}")
            item["enabled"] = bool(enabled)
            self._write(data)

    def upsert_model(self, name: str, *, provider: str, model_id: str,
                     enabled: bool = True, max_new_tokens: int = 1024,
                     price_in: float | None = None,
                     price_out: float | None = None) -> None:
        with self._lock:
            data = self._read()
            if str(provider) not in (data.get("providers") or {}):
                raise AIConfigError(f"provider 不存在: {provider}")
            data.setdefault("models", {})[str(name)] = {
                "provider": str(provider), "model_id": str(model_id),
                "enabled": bool(enabled), "max_new_tokens": int(max_new_tokens),
                "price_in_per_mtok": price_in, "price_out_per_mtok": price_out,
            }
            self._write(data)

    def delete_model(self, name: str) -> None:
        with self._lock:
            data = self._read()
            data.get("models", {}).pop(str(name), None)
            for task, members in list((data.get("routes") or {}).items()):
                if isinstance(members, list):
                    data["routes"][task] = [m for m in members if m != str(name)]
            self._write(data)

    def toggle_model(self, name: str, enabled: bool) -> None:
        with self._lock:
            data = self._read()
            item = data.get("models", {}).get(str(name))
            if item is None:
                raise AIConfigError(f"model 不存在: {name}")
            item["enabled"] = bool(enabled)
            self._write(data)

    def set_routes(self, routes: dict[str, list[str]]) -> None:
        with self._lock:
            data = self._read()
            clean: dict[str, list[str]] = {}
            known = set(data.get("models") or {})
            for task, members in (routes or {}).items():
                clean[str(task)] = [str(m) for m in (members or []) if str(m) in known]
            data["routes"] = clean
            self._write(data)

    def set_privacy(self, allow_images: bool) -> None:
        with self._lock:
            data = self._read()
            data["allow_external_patient_images"] = bool(allow_images)
            self._write(data)

    def masked_view(self) -> dict[str, Any]:
        """UI 安全视图：不含密钥明文；key_set 只给布尔。"""
        raw = self._read()
        return {
            "version": raw.get("version", self.VERSION),
            "revision": int(raw.get("revision", 0)),
            "updated_at": raw.get("updated_at"),
            "providers": [
                {"name": name, **{k: v for k, v in item.items()
                                  if k not in ("api_key", "api_key_env")},
                 "key_set": bool(self.keys.get(name))}
                for name, item in (raw.get("providers") or {}).items()
                if isinstance(item, dict)],
            "models": [
                {"name": name, **{k: v for k, v in item.items()}}
                for name, item in (raw.get("models") or {}).items()
                if isinstance(item, dict)],
            "routes": raw.get("routes") or {},
            "allow_external_patient_images":
                bool(raw.get("allow_external_patient_images", False)),
        }


def _f(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
