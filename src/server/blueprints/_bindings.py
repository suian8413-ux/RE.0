# -*- coding: utf-8 -*-
"""蓝图公共绑定：把「当前 Flask 应用模块」显式传给拆分后的路由模块。

为什么需要这一层
----------------
历史测试（``tests/test_jaw_interface.py``）通过 monkeypatch
``server.app.get_model`` / ``server.app.predict_single`` 来验证路由行为。
如果把 ``get_model`` 直接 import 到蓝图模块里，patch 就不再生效，
业务契约会被重构悄悄改掉。

因此路由在**调用时**通过 :func:`app_attr` 从注册它的 app 模块取符号：
``app_attr("get_model")(jaw_type)``。这样无论 app 以 ``src.server.app``
还是 ``server.app`` 导入，绑定到的都是同一个被 patch 的模块对象。
"""
from __future__ import annotations

from typing import Any

_APP_MODULE: Any = None


def bind_app_module(module: Any) -> None:
    """由 ``src/server/app.py`` 在模块加载时调用一次。"""
    global _APP_MODULE
    _APP_MODULE = module


def app_attr(name: str) -> Any:
    """取当前 app 模块上的属性（保留 monkeypatch 语义）。"""
    if _APP_MODULE is None:
        raise RuntimeError(
            "蓝图未绑定 app 模块：请通过 src.server.app 注册蓝图，"
            "或先调用 bind_app_module()")
    return getattr(_APP_MODULE, name)
