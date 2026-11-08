# -*- coding: utf-8 -*-
"""RE.0 V5 Character System（迁移版，RE0-CHARACTER-MIGRATION-001）。

纯标准库实现，零外部依赖、零数据库、零持久化。
本包不 import torch / numpy / flask / sqlite3。
反向依赖契约（C3 守卫，M3 演化）：src/agent 零引用；src/ 全树唯一引用点为
组合根 src/server/app.py（guarded import，character 不可用时服务静默降级）。
"""
