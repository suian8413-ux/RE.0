# -*- coding: utf-8 -*-
"""跨进程 GPU 资源原子预留（RE0-GPU-GOVERNANCE-002 M3）。

解决的真实问题：上一阶段的 AdmissionController 是**进程内**快照评估——两个独立进程
（Flask 主服务 / 医学推理 / Agent 工具）同时读到同一份"显存充足"，然后同时启动 GPU 任务
（TOCTOU 竞态）。本模块用 SQLite（标准库，零新依赖）+ BEGIN IMMEDIATE 事务实现
跨进程原子"检查-预留"：

  BEGIN IMMEDIATE                     ← 跨进程写锁（其他进程的预留事务排队）
  budget = TOTAL - VLM_RESIDENT - Σ(ACTIVE.estimated_mb)
  if budget - estimated_mb >= SAFE_RESERVE: INSERT ACTIVE → COMMIT → {granted}
  else: ROLLBACK → {denied}

语义（任务书 M3）：
  - 预留是调度器的承诺，不代表真实 CUDA 显存已分配（两套口径不混用）；
  - 租约 TTL：进程崩溃后遗留的 ACTIVE 行到期自动 EXPIRED（惰性收割）；
  - release 幂等（重复释放返回 ok:false, already-released）；
  - 重复申请不互斥（不同 request_id 即不同预留；调用方用 task_id 去重）；
  - 永不强制释放正在执行的预留（只有 TTL 到期才 EXPIRED）；
  - fail-open：SQLite 任何故障 → 放行 + log（治理不阻断业务）。
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
from typing import Any

from .config import SAFE_RESERVE_MB, TOTAL_VRAM_MB

__all__ = ["ReservationManager", "get_reservations", "REASON_DONE", "REASON_FAIL"]

REASON_DONE = "done"
REASON_FAIL = "fail"
REASON_CANCEL = "cancel"
REASON_EXPIRE = "expired"
DEFAULT_TTL_S = 180.0        # 租约时长：覆盖 brain 300s 预算的预留窗口可按需传 ttl

# VLM 常驻占用（外部进程的已知量；P1 迁移后默认 2B-NF4 实测 1420MB self-report，
# 2026-11-16 /health vram_allocated_gb=1.42；bf16 不量化则 4110MB——共存不达标，生产须 NF4）；
# 由环境变量覆盖——VLM 服务重启后若变化，用 /metrics 实测值更新。
VLM_RESIDENT_MB = int(os.environ.get("RE0_GPU_VLM_RESIDENT_MB", "1420"))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS reservations (
    request_id   TEXT PRIMARY KEY,
    pid          INTEGER NOT NULL,
    task_id      TEXT,
    model_id     TEXT,
    priority     INTEGER DEFAULT 20,
    estimated_mb INTEGER NOT NULL,
    state        TEXT NOT NULL DEFAULT 'ACTIVE',   -- ACTIVE/RELEASED/EXPIRED
    created_at   REAL NOT NULL,
    expires_at   REAL NOT NULL,
    released_at  REAL,
    release_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_res_state ON reservations(state);
"""


class ReservationManager:
    """SQLite 租约式跨进程预留。线程安全（进程内串行）+ 事务级跨进程原子。"""

    def __init__(self, db_path: str, total_mb: int = TOTAL_VRAM_MB,
                 reserve_mb: int = SAFE_RESERVE_MB,
                 vlm_resident_mb: int = VLM_RESIDENT_MB):
        self.db_path = db_path
        self.total_mb = int(total_mb)
        self.reserve_mb = int(reserve_mb)
        self.vlm_resident_mb = int(vlm_resident_mb)
        self._lock = threading.Lock()
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=4000")
        return conn

    def _init_db(self) -> None:
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with self._lock, self._conn() as conn:
            conn.executescript(_SCHEMA)

    # ── 核心：原子 检查+预留 ─────────────────────────────────────
    def acquire(self, estimated_mb: int, *, model_id: str = "", task_id: str = "",
                priority: int = 20, ttl_s: float = DEFAULT_TTL_S) -> dict:
        """原子预留。返回 {granted, request_id?, budget_mb, active_sum, reason?}。
        fail-open：数据库故障 → granted=True（附 degraded 标记），业务不阻断。"""
        est = max(0, int(estimated_mb))
        now = time.time()
        rid = "res-" + uuid.uuid4().hex[:12]
        try:
            with self._lock, self._conn() as conn:
                conn.execute("BEGIN IMMEDIATE")
                self._reap_expired(conn, now)
                active = conn.execute(
                    "SELECT COALESCE(SUM(estimated_mb),0) FROM reservations WHERE state='ACTIVE'"
                ).fetchone()[0]
                budget = self.total_mb - self.vlm_resident_mb - active
                if budget - est >= self.reserve_mb:
                    conn.execute(
                        "INSERT INTO reservations(request_id,pid,task_id,model_id,priority,"
                        "estimated_mb,state,created_at,expires_at) VALUES (?,?,?,?,?,?,"
                        "'ACTIVE',?,?)",
                        (rid, os.getpid(), str(task_id)[:64], str(model_id)[:64],
                         int(priority), est, now, now + max(0.5, float(ttl_s))))
                    return {"granted": True, "request_id": rid,
                            "budget_mb": budget, "active_sum": active, "estimated_mb": est}
                return {"granted": False,
                        "reason": "inserved-budget" if budget - est < 0 else "below-safe-reserve",
                        "budget_mb": budget, "active_sum": active,
                        "estimated_mb": est, "request_id": None}
        except sqlite3.Error as exc:  # noqa: BLE001 —— fail-open
            try:
                from .monitor import get_monitor
                get_monitor().log_event("reservation_degraded", {"error": str(exc)[:120]})
            except Exception:  # noqa: BLE001
                pass
            return {"granted": True, "request_id": None, "degraded": True,
                    "reason": f"store-error:{type(exc).__name__}"}

    def release(self, request_id: str | None, reason: str = REASON_DONE) -> dict:
        """幂等释放。request_id=None（降级预留）直接 ok。"""
        if not request_id:
            return {"ok": True, "note": "no-reservation"}
        try:
            with self._lock, self._conn() as conn:
                cur = conn.execute(
                    "UPDATE reservations SET state='RELEASED', released_at=?, release_reason=? "
                    "WHERE request_id=? AND state='ACTIVE'",
                    (time.time(), str(reason)[:32], str(request_id)))
                if cur.rowcount == 0:
                    return {"ok": False, "already-released": True}
                return {"ok": True}
        except sqlite3.Error as exc:  # noqa: BLE001
            return {"ok": False, "error": f"{type(exc).__name__}"}

    def _reap_expired(self, conn: sqlite3.Connection, now: float) -> None:
        conn.execute(
            "UPDATE reservations SET state='EXPIRED', released_at=?, release_reason=? "
            "WHERE state='ACTIVE' AND expires_at < ?",
            (now, REASON_EXPIRE, now))

    # ── 观测 ─────────────────────────────────────────────────────
    def active(self) -> list[dict]:
        try:
            with self._lock, self._conn() as conn:
                self._reap_expired(conn, time.time())
                rows = conn.execute(
                    "SELECT request_id,pid,task_id,model_id,priority,estimated_mb,"
                    "created_at,expires_at FROM reservations WHERE state='ACTIVE'"
                    " ORDER BY priority DESC, created_at").fetchall()
            return [{"request_id": r[0], "pid": r[1], "task_id": r[2], "model_id": r[3],
                     "priority": r[4], "estimated_mb": r[5],
                     "age_s": round(time.time() - r[6], 1),
                     "ttl_left_s": round(r[7] - time.time(), 1)} for r in rows]
        except sqlite3.Error:
            return []

    def snapshot(self) -> dict:
        act = self.active()
        return {"total_mb": self.total_mb, "vlm_resident_mb": self.vlm_resident_mb,
                "safe_reserve_mb": self.reserve_mb,
                "active_count": len(act), "active_sum_mb": sum(a["estimated_mb"] for a in act),
                "active": act}


_manager: ReservationManager | None = None
_manager_lock = threading.Lock()


def get_reservations() -> ReservationManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            db = os.environ.get(
                "RE0_GPU_RESERVATION_DB",
                os.path.join("data", "processed", "gpu_governance", "reservations.db"))
            _manager = ReservationManager(db)
        return _manager
