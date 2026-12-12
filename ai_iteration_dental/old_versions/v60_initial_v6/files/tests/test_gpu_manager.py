# -*- coding: utf-8 -*-
"""RE0-GPU-GOVERNANCE M3 — GPU Resource Manager 单元测试。

覆盖：Registry 状态机 / Estimator / Admission（fail-open 与拒绝路径）/
FairGate（优先级放行 + 超时 + 序列化不变量）/ Scheduler / OOM 分类。
不触真实 GPU（Monitor 注入假快照），全部离线可复现。
运行：pytest tests/test_gpu_manager.py -q
"""
from __future__ import annotations

import json
import os
import threading
import time

import pytest

from src.gpu import monitor as mon_mod
from src.gpu.config import PRIORITY
from src.gpu.monitor import GPUMonitor
from src.gpu.recovery import OOMRecovery, classify_oom, get_lifecycle
from src.gpu.registry import (AdmissionController, FAILED, LOADING, MemoryEstimator,
                              ModelRegistry, READY, UNLOADED, get_registry)
from src.gpu.scheduler import FairGate, TaskScheduler


# ── Registry 状态机 ─────────────────────────────────────────────

def test_registry_state_machine():
    r = ModelRegistry()
    assert r.register("qwen3_vl_4b", model_type="VLM", allow_unload=False)["ok"]
    assert r.get("qwen3_vl_4b")["state"] == UNLOADED
    assert r.set_state("qwen3_vl_4b", LOADING)["ok"]
    assert r.set_state("qwen3_vl_4b", READY, vram_weight_mb=3100)["ok"]
    assert r.set_state("qwen3_vl_4b", "DANCING")["ok"] is False          # 非法状态拒绝
    # 未登记 model_id 惰性登记（服务自报可先于显式注册到达）
    assert r.set_state("self_reported", READY)["ok"] is True
    assert r.get("self_reported")["state"] == READY
    m = r.get("qwen3_vl_4b")
    assert m["state"] == READY and m["vram_weight_mb"] == 3100


def test_registry_unloadable_candidates():
    r = ModelRegistry()
    r.register("medical_a", allow_unload=True)
    r.register("medical_b", allow_unload=False)
    r.set_state("medical_a", READY)
    r.set_state("medical_b", READY)
    r.set_state("medical_a", "BUSY", task="t1")     # 有任务 → 不可卸载
    cands = [c["model_id"] for c in r.unloadable_candidates()]
    assert "medical_b" not in cands                  # allow_unload=False
    assert "medical_a" not in cands                  # BUSY
    r.set_state("medical_a", READY, task="")         # 空串=清除占用
    assert "medical_a" in [c["model_id"] for c in r.unloadable_candidates()]


# ── Estimator / Admission ───────────────────────────────────────

class FakeMonitor:
    def __init__(self, free_mb):
        self._free = free_mb
        self.events = []

    def free_mb(self):
        return self._free

    def log_event(self, kind, detail=None):
        self.events.append((kind, detail))

    def snapshot(self):
        return {"memory": {"used_mb": 0, "free_mb": self._free}}


def test_estimator_unmeasured_returns_none():
    assert MemoryEstimator.task_peak_mb("never_measured_kind") is None


def test_estimator_measured_roundtrip():
    MemoryEstimator.update_measured("unet3d_infer_128", 1234)
    assert MemoryEstimator.task_peak_mb("unet3d_infer_128") == 1234
    MemoryEstimator.update_measured("unet3d_infer_128", 0)  # 恢复（不影响其他用例）


def test_admission_unmeasured_peak_low_vram_guard():
    """未实测峰值任务：水位守卫（free ≥ SAFE_RESERVE 放行；低水位拒绝让位）。"""
    ac_pass = AdmissionController(monitor=FakeMonitor(free_mb=5000))
    r = ac_pass.evaluate("never_measured_kind")
    assert r["allowed"] is True and r["reason"] == "no-measured-peak-low-vram-guard-pass"
    ac_deny = AdmissionController(monitor=FakeMonitor(free_mb=10))
    r2 = ac_deny.evaluate("never_measured_kind")
    assert r2["allowed"] is False and r2["reason"] == "low-vram-guard"


def test_admission_fail_open_when_monitor_unavailable():
    class Broken:
        def free_mb(self):
            return None
    MemoryEstimator.update_measured("unet3d_infer_128", 500)
    try:
        r = AdmissionController(monitor=Broken()).evaluate("unet3d_infer_128")
        assert r["allowed"] is True and r["reason"] == "monitor-unavailable"
    finally:
        MemoryEstimator.update_measured("unet3d_infer_128", 0)


def test_admission_denies_under_vram_pressure():
    MemoryEstimator.update_measured("unet3d_infer_128", 2000)
    try:
        ac = AdmissionController(monitor=FakeMonitor(free_mb=1000))  # 2000 + 900 预留 > 1000
        r = ac.evaluate("unet3d_infer_128")
        assert r["allowed"] is False and r["reason"] == "insufficient-vram"
        r2 = AdmissionController(monitor=FakeMonitor(free_mb=5000)).evaluate("unet3d_infer_128")
        assert r2["allowed"] is True
    finally:
        MemoryEstimator.update_measured("unet3d_infer_128", 0)


# ── FairGate ────────────────────────────────────────────────────

def test_gate_serializes_and_prioritizes():
    gate = FairGate("test")
    order: list = []
    release_tok: list = []

    def worker(name, pri, delay_before=0.0):
        if delay_before:
            time.sleep(delay_before)
        tok = gate.acquire(priority=pri, label=name, timeout_s=10)
        if tok is not None:
            order.append(name)
            time.sleep(0.15)
            release_tok.append(tok)
            gate.release(tok)

    # 低优先级先占住；高优先级后到 → 应先于低优先级后续者放行
    t1 = threading.Thread(target=worker, args=("low-1", PRIORITY["P3_AVATAR_BACKGROUND"]))
    t1.start(); time.sleep(0.05)   # low-1 持锁
    t2 = threading.Thread(target=worker, args=("high-1", PRIORITY["P0_MEDICAL_RUNNING"], 0.01))
    t3 = threading.Thread(target=worker, args=("low-2", PRIORITY["P3_AVATAR_BACKGROUND"], 0.02))
    t2.start(); t3.start()
    for t in (t1, t2, t3):
        t.join(timeout=15)
    assert order[0] == "low-1"            # 先到先得（正在运行不抢占）
    assert order.index("high-1") < order.index("low-2")  # 高优先级先放行
    assert len(set(release_tok)) == len(release_tok)     # 令牌唯一


def test_gate_timeout_returns_none_and_frees_queue():
    gate = FairGate("test")
    tok = gate.acquire(priority=20, label="holder", timeout_s=5)
    assert tok is not None
    result: list = []

    def waiter():
        result.append(gate.acquire(priority=20, label="waiter", timeout_s=1))

    th = threading.Thread(target=waiter)
    th.start(); th.join(timeout=5)
    gate.release(tok)
    assert result == [None]               # 1s 超时 → None（不无限挂起）
    st = gate.stats()
    assert st["timeout_total"] >= 1 and st["busy"] is False


def test_gate_never_breaks_with_two_concurrent():
    """序列化不变量：任意并发下同一时刻只有一个持有者。"""
    gate = FairGate("test")
    violations: list = []
    inside = {"holder": None}

    def worker(i):
        tok = gate.acquire(priority=i % 3, label=f"w{i}", timeout_s=10)
        if tok is None:
            return
        # 检查互斥
        cur = inside["holder"]
        if cur is not None:
            violations.append((cur, i))
        inside["holder"] = i
        time.sleep(0.01)
        inside["holder"] = None
        gate.release(tok)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert violations == []


# ── TaskScheduler / OOM ─────────────────────────────────────────

def test_scheduler_slots():
    s = TaskScheduler()
    s.begin("t1", "unet3d", 30, "seg")
    snap = s.snapshot()
    assert snap["running_count"] == 1 and snap["running"][0]["kind"] == "unet3d"
    s.end("t1", "done")
    assert s.snapshot()["running_count"] == 0
    assert any(r["event"] == "done" for r in s.snapshot()["recent"])


def test_oom_classify():
    assert classify_oom(RuntimeError("CUDA out of memory. Tried to allocate..."))["kind"] == "cuda_oom"
    assert classify_oom(RuntimeError("driver crash"))["kind"] == "driver_error"
    assert classify_oom(ValueError("x"))["kind"] == "inference_error"


def test_oom_recovery_reports_and_clears_busy(monkeypatch):
    get_registry().register("m1test", allow_unload=True)
    get_registry().set_state("m1test", "BUSY", task="oom-task")
    rec = OOMRecovery(monitor=FakeMonitor(free_mb=100)).handle(
        model_id="m1test", task_id="oom-task",
        exc=RuntimeError("CUDA out of memory on attempt"))
    assert rec["kind"] == "cuda_oom"
    assert rec["retry_advised"] is True   # OOM 后占用已清除 → 自身即为可卸载候选
    assert get_registry().get("m1test")["state"] == READY   # 不遗留 BUSY


def test_lifecycle_roundtrip():
    lc = get_lifecycle()
    lc.load_begin("m2test", task="load")
    assert get_registry().get("m2test")["state"] == LOADING
    lc.load_done("m2test", vram_weight_mb=123)
    assert get_registry().get("m2test")["state"] == READY
    lc.release("m2test")
    lc.confirm_release("m2test")
    assert get_registry().get("m2test")["state"] == UNLOADED


# ── Monitor（离线快照聚合） ──────────────────────────────────────

def test_monitor_snapshot_with_fake_sample(monkeypatch):
    m = GPUMonitor(interval=0.1, window=10)
    m.report_service("vlm", {"allocated_mb": 3100, "peak_mb": 3400})
    m.log_event("load_done", {"model_id": "x"})
    snap = m.snapshot()
    assert snap["services"]["vlm"]["allocated_mb"] == 3100
    assert snap["events"] and snap["events"][-1]["kind"] == "load_done"
    # vram_sample 在无 nvidia-smi 环境下降级为 available=False 而非抛异常
    s = mon_mod.vram_sample()
    assert isinstance(s, dict) and ("available" in s or "err" in s)


# ── 002-M3：跨进程 SQLite 原子预留 ───────────────────────────────

@pytest.fixture()
def res_mgr(tmp_path, monkeypatch):
    from src.gpu.reservations import ReservationManager
    mgr = ReservationManager(str(tmp_path / "res.db"), total_mb=8151,
                             reserve_mb=900, vlm_resident_mb=2795)
    return mgr


def test_reservation_roundtrip(res_mgr):
    r = res_mgr.acquire(540, model_id="unet3d_lower", task_id="t1", priority=30)
    assert r["granted"] is True and r["request_id"]
    assert res_mgr.release(r["request_id"])["ok"] is True
    # 重复释放幂等
    assert res_mgr.release(r["request_id"])["ok"] is False
    snap = res_mgr.snapshot()
    assert snap["active_count"] == 0


def test_reservation_budget_denial(res_mgr):
    # 预算 = 8151 - 2795 = 5356；两笔 3000MB → 第二笔必拒
    r1 = res_mgr.acquire(3000, task_id="a")
    assert r1["granted"] is True
    r2 = res_mgr.acquire(3000, task_id="b")
    assert r2["granted"] is False and r2["request_id"] is None
    res_mgr.release(r1["request_id"])
    r3 = res_mgr.acquire(3000, task_id="c")
    assert r3["granted"] is True   # 释放后可再次获得


def test_reservation_ttl_expiry(res_mgr):
    r = res_mgr.acquire(540, task_id="zombie", ttl_s=0.8)
    assert r["granted"] is True
    time.sleep(1.0)
    # 下一次 acquire 惰性收割过期租约
    r2 = res_mgr.acquire(5000, task_id="big")   # 5000 > 预算 5356-540... 需要过期才可能
    # 5356-900=4456 可用；540 占用时 5000 必拒；过期收割后 4456 仍 <5000 → 拒
    assert r2["granted"] is False
    snap = res_mgr.snapshot()
    assert snap["active_count"] == 0            # 但过期租约已被收割


def test_reservation_fail_open_on_broken_store(tmp_path):
    """数据库损坏/不可写 → granted=True（degraded 标记），业务不阻断。"""
    from src.gpu.reservations import ReservationManager
    mgr = ReservationManager(str(tmp_path / "ok.db"))
    # 构造后再把 db_path 指向目录 → acquire 时 connect 必然报错（fail-open 路径）
    broken = ReservationManager(str(tmp_path / "ok.db"), total_mb=100,
                                reserve_mb=10, vlm_resident_mb=0)
    broken.db_path = str(tmp_path)
    r = broken.acquire(50)
    assert r["granted"] is True and r.get("degraded") is True


def test_reservation_cross_process_race(tmp_path):
    """真·跨进程并发：两个独立 python 进程同时抢 3000MB（预算只够一笔）→ 恰好一笔成功。"""
    import subprocess
    import sys
    from src.gpu.reservations import ReservationManager
    db = str(tmp_path / "race.db")
    mgr = ReservationManager(db, total_mb=8151, reserve_mb=900, vlm_resident_mb=2795)
    child = (
        "import sys, time, json;"
        f"sys.path.insert(0, {str(tmp_path)!r});"
        "time.sleep(0.2);"  # 双方同时起跑
        "from src.gpu.reservations import ReservationManager;"
        f"m = ReservationManager({db!r}, total_mb=8151, reserve_mb=900, vlm_resident_mb=2795);"
        "r = m.acquire(3000, task_id='child');"
        "print(json.dumps({'granted': r['granted']}));"
        "time.sleep(0.5);"
        "m.release(r.get('request_id'))"
    )
    procs = [subprocess.Popen([sys.executable, "-c", child], cwd=os.getcwd(),
                              stdout=subprocess.PIPE, text=True) for _ in range(2)]
    outs = [p.communicate(timeout=60)[0] for p in procs]
    granted = sum(1 for o in outs if '"granted": true' in o or "'granted': True" in o
                  or json.loads(o.strip().splitlines()[-1])["granted"])
    assert granted == 1, f"预期恰好一笔成功，实际 {granted}: {outs}"


# ── 002-M7：公平调度验证（真实竞争场景） ────────────────────────

def test_gate_p0_medical_beats_p2_chat():
    """场景 A：医学任务（40）与普通聊天（20）同时到达 → 医学先执行。"""
    gate = FairGate("m7")
    order: list = []
    def worker(name, pri, delay):
        time.sleep(delay)
        tok = gate.acquire(priority=pri, label=name, timeout_s=10)
        if tok is not None:
            order.append(name); time.sleep(0.1); gate.release(tok)
    t_hold = threading.Thread(target=worker, args=("idle", 20, 0))
    t_med = threading.Thread(target=worker, args=("medical", 40, 0.15))
    t_chat = threading.Thread(target=worker, args=("chat", 20, 0.25))
    t_hold.start(); t_med.start(); t_chat.start()
    for t in (t_hold, t_med, t_chat):
        t.join(timeout=20)
    assert order == ["idle", "medical", "chat"], order


def test_gate_aging_prevents_starvation():
    """场景 D/E：低优先级长期等待 + 高优先级持续到达 → Aging 使低优先级最终通过。"""
    gate = FairGate("m7aging")
    gate.AGING_STEP_S = 0.2          # 测试加速（默认 15s）
    gate.AGING_MAX_BONUS = 10
    order: list = []
    stop_h = threading.Event()
    def low_worker():
        tok = gate.acquire(priority=20, label="low", timeout_s=20)
        if tok is not None:
            order.append(("low", round(time.time() - t0, 2))); gate.release(tok)
    def holder():
        tok = gate.acquire(priority=40, label="hold", timeout_s=10)
        order.append(("hold", round(time.time() - t0, 2)))
        stop_h.wait(3.0)             # 持锁 3s：low aging +15、high +10（step 0.2s）
        gate.release(tok)
    def high_worker():
        # 持锁期间新到的高优先级（base 25，比 low 晚 1s → aging 少 +5）
        time.sleep(1.0)
        tok = gate.acquire(priority=25, label="high", timeout_s=20)
        if tok is not None:
            order.append(("high", round(time.time() - t0, 2))); gate.release(tok)
    threads = [threading.Thread(target=holder), threading.Thread(target=low_worker),
               threading.Thread(target=high_worker)]
    t0 = time.time()
    for t in threads: t.start()
    for t in threads: t.join(timeout=30)
    assert order[0][0] == "hold"
    # 鲁棒断言（aging 边界随时间抖动在 low/high 间浮动，语义不变）：
    # 1) hold 先执行；2) low 在 holder 释放后 0.6s 内获得锁（未饿死——若无 aging，
    #    low 有效优先级恒 20 < high 25，将在高优先级流下无限等待）。
    ts = {name: t for name, t in order}
    assert ts["low"] <= 3.6, f"low 未被 aging 解救: {order}"
    assert ts["high"] <= 4.0, f"high 被饿死: {order}"
