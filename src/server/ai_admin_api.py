# -*- coding: utf-8 -*-
"""AI 配置管理 API（前端唯一入口，供应商中立）。

安全纪律：
- 任何响应都不包含 API Key 明文（只回 key_set 布尔）；
- 密钥写入经 ConfigStore → SecureKeyStore 加密落盘，不入 Git/日志；
- 测试连通性/真实调用是显式动作（不会在保存配置时偷偷扣费）；
- 配置修改后 revision 变化，CloudModelClient 下次调用自动热生效。
"""
from __future__ import annotations

import time
from typing import Any

from flask import Blueprint, jsonify, request

from src.aiapi.client import CloudModelClient
from src.aiapi.errors import AIAPIError, AIConfigError
from src.aiapi.store import ConfigStore

bp = Blueprint("ai_admin", __name__)


def _store() -> ConfigStore:
    return ConfigStore()


def _ok(payload: dict[str, Any] | None = None, **kwargs):
    return jsonify({"ok": True, **(payload or {}), **kwargs})


def _err(code: str, message: str, status: int = 400):
    return jsonify({"ok": False, "error_code": code,
                    "error_message": message, "detail": None}), status


def _json_body() -> dict[str, Any]:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


# ── 配置视图 / CRUD ──────────────────────────────────────────
@bp.get("/api/v5/ai/config")
def ai_config_get():
    """读取脱敏配置（UI 渲染用，密钥不返回）。"""
    try:
        return _ok({"config": _store().masked_view()})
    except AIConfigError as exc:
        return _err("AI_CONFIG_ERROR", str(exc), 500)


@bp.put("/api/v5/ai/providers/<name>")
def ai_provider_upsert(name: str):
    body = _json_body()
    try:
        _store().upsert_provider(
            name,
            kind=str(body.get("kind") or "openai_compatible"),
            base_url=str(body.get("base_url") or ""),
            api_key_env=str(body.get("api_key_env") or ""),
            api_key=body.get("api_key") or None,
            enabled=bool(body.get("enabled", True)),
            timeout_s=float(body.get("timeout_s", 60.0)),
            max_retries=int(body.get("max_retries", 2)),
        )
    except (AIConfigError, ValueError, TypeError) as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    return _ok({"revision": _store().revision(), "key_set": bool(body.get("api_key"))})


@bp.post("/api/v5/ai/providers/<name>/key")
def ai_provider_key(name: str):
    body = _json_body()
    key = str(body.get("api_key") or "")
    if not key:
        return _err("MISSING_KEY", "api_key 不能为空")
    try:
        _store().set_provider_key(name, key)
    except AIConfigError as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    return _ok({"key_set": True, "revision": _store().revision()})


@bp.delete("/api/v5/ai/providers/<name>")
def ai_provider_delete(name: str):
    try:
        _store().delete_provider(name)
    except AIConfigError as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    return _ok({"deleted": name, "revision": _store().revision()})


@bp.post("/api/v5/ai/providers/<name>/toggle")
def ai_provider_toggle(name: str):
    body = _json_body()
    try:
        _store().toggle_provider(name, bool(body.get("enabled", True)))
    except AIConfigError as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    return _ok({"name": name, "enabled": bool(body.get("enabled", True)),
                "revision": _store().revision()})


@bp.put("/api/v5/ai/models/<name>")
def ai_model_upsert(name: str):
    body = _json_body()
    try:
        _store().upsert_model(
            name, provider=str(body.get("provider") or ""),
            model_id=str(body.get("model_id") or ""),
            enabled=bool(body.get("enabled", True)),
            max_new_tokens=int(body.get("max_new_tokens", 1024)),
            price_in=body.get("price_in_per_mtok"),
            price_out=body.get("price_out_per_mtok"),
        )
    except (AIConfigError, ValueError, TypeError) as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    return _ok({"revision": _store().revision()})


@bp.delete("/api/v5/ai/models/<name>")
def ai_model_delete(name: str):
    try:
        _store().delete_model(name)
    except AIConfigError as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    return _ok({"deleted": name, "revision": _store().revision()})


@bp.post("/api/v5/ai/models/<name>/toggle")
def ai_model_toggle(name: str):
    body = _json_body()
    try:
        _store().toggle_model(name, bool(body.get("enabled", True)))
    except AIConfigError as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    return _ok({"name": name, "revision": _store().revision()})


@bp.put("/api/v5/ai/routes")
def ai_routes_put():
    body = _json_body()
    try:
        _store().set_routes(body.get("routes") or {})
    except (AIConfigError, ValueError, TypeError) as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    return _ok({"revision": _store().revision()})


@bp.post("/api/v5/ai/privacy")
def ai_privacy_post():
    body = _json_body()
    _store().set_privacy(bool(body.get("allow_external_patient_images", False)))
    return _ok({"revision": _store().revision(),
                "allow_external_patient_images":
                    bool(body.get("allow_external_patient_images", False))})


@bp.post("/api/v5/ai/reload")
def ai_reload():
    """显式触发配置重载（一般无需调用：客户端按 revision 自动热生效）。"""
    client = CloudModelClient()
    changed = client.reload_if_changed()
    return _ok({"reloaded": changed, "revision": _store().revision()})


# ── 测试 / 发现 / 闭环 ────────────────────────────────────────
def _provider_for(name: str):
    from src.aiapi.providers import make_provider
    config = _store().load()
    spec = config.providers.get(str(name))
    if spec is None:
        raise AIConfigError(f"provider 不存在: {name}")
    key = config.api_key(str(name))
    if not key:
        raise AIConfigError(f"provider {name} 未配置密钥")
    return make_provider(spec, key)


@bp.post("/api/v5/ai/providers/<name>/test")
def ai_provider_test(name: str):
    """连通性测试：GET /models（不消耗 token）。可调 real=true 做一次真实生成。"""
    body = _json_body()
    try:
        provider = _provider_for(name)
        health = provider.health()
        result: dict[str, Any] = {"provider": name, "health": health}
        if bool(body.get("real")):
            model_id = str(body.get("model_id") or "")
            if not model_id:
                return _err("MISSING_MODEL", "真实调用测试需提供 model_id")
            started = time.perf_counter()
            resp = provider.chat(
                [{"role": "user", "content": "回复 OK 两个字即可。"}],
                model_id, max_new_tokens=8)
            result["real_call"] = {
                "ok": True, "text": resp.text[:120],
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "input_tokens": resp.input_tokens,
                "output_tokens": resp.output_tokens,
            }
    except AIConfigError as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    except AIAPIError as exc:
        return _err("AI_TEST_FAILED", f"{type(exc).__name__}: {exc}", 502)
    return _ok({"result": result})


@bp.post("/api/v5/ai/providers/<name>/models/discover")
def ai_models_discover(name: str):
    """拉取供应商模型列表（只读）；可选择自动登记为候选模型。"""
    body = _json_body()
    try:
        provider = _provider_for(name)
        ids = provider.discover_models()
    except AIConfigError as exc:
        return _err("AI_CONFIG_ERROR", str(exc))
    except AIAPIError as exc:
        return _err("AI_DISCOVER_FAILED", f"{type(exc).__name__}: {exc}", 502)
    registered: list[str] = []
    if bool(body.get("register")):
        store = _store()
        for i, model_id in enumerate(ids[:50]):
            logical = f"{name}-{model_id[:32]}"
            store.upsert_model(logical, provider=name, model_id=model_id)
            registered.append(logical)
    return _ok({"provider": name, "models": ids[:200], "registered": registered,
                "total": len(ids)})


_TASK_CAPABILITY = {
    "vlm.qc": "vision", "vlm.describe": "vision",
    "brain.decide": "text", "chat.reply": "text", "chat.route": "text",
    "avatar.decide": "text", "default": "text",
}


def _capability_of(model_id: str) -> str:
    m = model_id.lower()
    if any(k in m for k in ("vl", "vision", "4o", "gpt-4.1", "claude-3", "claude-4",
                            "gemini", "qvq", "omni")):
        return "vision+text"
    return "text"


@bp.post("/api/v5/ai/setup")
def ai_setup():
    """完整配置闭环：校验 → 凭证 → 连通 → 模型 → 能力 → 保存 → 激活 → 真实调用。

    只在 real=true 时执行最后一步真实业务调用（会产生费用）；
    无真实凭证/网络时如实返回 NOT_VERIFIED，绝不伪造成功。
    """
    body = _json_body()
    provider_name = str(body.get("provider") or "").strip()
    model_id = str(body.get("model_id") or "").strip()
    kind = str(body.get("kind") or "openai_compatible")
    base_url = str(body.get("base_url") or "").strip()
    api_key = str(body.get("api_key") or "").strip()
    steps: list[dict[str, Any]] = []

    def step(name: str, status: str, detail: str = "") -> None:
        steps.append({"step": name, "status": status, "detail": detail[:200]})

    if not (provider_name and model_id and base_url and api_key):
        step("validate", "FAIL", "provider/model_id/base_url/api_key 必填")
        return _ok({"steps": steps, "verified": False})
    step("validate", "PASS")

    try:
        store = _store()
        store.upsert_provider(provider_name, kind=kind, base_url=base_url,
                              api_key=api_key, enabled=True)
        step("credentials", "PASS", "密钥已加密保存（不回传明文）")
        provider = _provider_for(provider_name)
        health = provider.health()
        if not health.get("ok"):
            step("connectivity", "FAIL", str(health.get("error") or "unknown"))
            return _ok({"steps": steps, "verified": False})
        step("connectivity", "PASS")

        discovered = provider.discover_models()
        model_ok = (not discovered) or (model_id in discovered)
        step("model", "PASS" if model_ok else "NOT_VERIFIED",
             f"供应商模型数={len(discovered)}；目标模型{'在' if model_ok else '未确认在'}列表中")

        logical = str(body.get("model_name") or f"{provider_name}-{model_id[:24]}")
        store.upsert_model(logical, provider=provider_name, model_id=model_id)
        capability = _capability_of(model_id)
        cap_ok = capability == "vision+text" or all(
            _TASK_CAPABILITY.get(t, "text") == "text"
            for t in (body.get("tasks") or ["default"]))
        step("capability", "PASS" if cap_ok else "NOT_VERIFIED",
             f"模型={capability}；任务需求={body.get('tasks') or ['default']}")

        routes = {str(t): [logical] for t in (body.get("tasks") or ["default"])}
        store.set_routes(routes)
        step("save_activate", "PASS", f"revision={store.revision()}；routes={list(routes)}")

        if bool(body.get("real")):
            started = time.perf_counter()
            resp = provider.chat(
                [{"role": "user", "content": "只回复：OK"}],
                model_id, max_new_tokens=8)
            step("real_call", "PASS",
                 f"text={resp.text[:60]!r}; tokens={resp.input_tokens}/{resp.output_tokens}; "
                 f"{round((time.perf_counter()-started)*1000)}ms")
        else:
            step("real_call", "NOT_VERIFIED", "未请求 real=true，未执行真实调用")
    except AIConfigError as exc:
        step("error", "FAIL", str(exc))
        return _err("AI_CONFIG_ERROR", str(exc))
    except AIAPIError as exc:
        step("error", "FAIL", f"{type(exc).__name__}: {exc}")
        return _ok({"steps": steps, "verified": False})

    verified = all(s["status"] == "PASS" for s in steps)
    return _ok({"steps": steps, "verified": verified,
                "revision": _store().revision()})


def register_ai_admin_blueprint(app) -> None:
    app.register_blueprint(bp)
