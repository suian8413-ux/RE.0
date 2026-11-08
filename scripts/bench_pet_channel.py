# -*- coding: utf-8 -*-
"""P3 通道性能基线（CHAR-AUTO-002 Phase 6）。诚实口径：

① 单跳延迟：一次状态转换 → 该行在文件可见（30 样本，六态轮换保证每跳都是变化）；
② 突发语义：1000 连续 update_state（队列 64）→ 记录写入/丢弃（队列满丢弃为设计行为）；
③ 文件增长：行数×平均字节 → 1MB 阈值换算；
④ Writer 线程 CPU：psutil 线程 CPU 时间增量。
"""
from __future__ import annotations
import json, os, statistics, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.character.adapters.pet_channel import CompanionPetAdapter, PET_AGENT_KEY
from src.character.models import CharacterState, CharacterStatus

def status(state, tool=""):
    return CharacterStatus(state=state, task_id="t", task_status="RUNNING",
                           updated_at="t", last_event_id="", is_degraded=False,
                           tool=tool)

def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="re0_bench_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    adapter = CompanionPetAdapter(keepalive_s=3600)
    adapter.initialize(None)
    f = tmp / f"{PET_AGENT_KEY}.jsonl"

    def line_count():
        try:
            return sum(1 for _ in f.open(encoding="utf-8"))
        except OSError:
            return 0

    states = [CharacterState.THINKING, CharacterState.EXECUTING,
              CharacterState.WAITING_CONFIRMATION, CharacterState.COMPLETED,
              CharacterState.ERROR, CharacterState.IDLE]
    # ① 单跳延迟（每跳都是不同状态 → 必产一行）
    lat = []
    for i in range(30):
        n0 = line_count()
        t0 = time.perf_counter()
        adapter.update_state(status(states[i % len(states)],
                                    tool="run_segmentation" if i % 3 == 1 else ""))
        while time.perf_counter() - t0 < 2.0:
            if line_count() > n0:
                lat.append((time.perf_counter() - t0) * 1000)
                break
            time.sleep(0.0005)
    # ④ Writer 线程 CPU（psutil）
    cpu_before = 0.0
    try:
        import psutil
        proc = psutil.Process()
        thread_id = adapter._writer._thread.ident if adapter._writer._thread else None
        for t in proc.threads():
            if t.id == thread_id:
                cpu_before = t.cpu_times().user + t.cpu_times().system
    except Exception:
        cpu_before = None
    # ② 突发 1000（队列 64：预期大量丢弃——记录真实写入/丢弃）
    t0 = time.perf_counter()
    for i in range(1000):
        adapter.update_state(status(states[i % len(states)],
                                    tool="run_segmentation" if i % 2 else ""))
    burst_wall = time.perf_counter() - t0
    time.sleep(1.0)  # 等排空
    # ③ 文件增长口径
    lines = f.read_text(encoding="utf-8").splitlines()
    bytes_total = sum(len(x.encode()) + 1 for x in lines)
    cpu_after = 0.0
    try:
        for t in psutil.Process().threads():
            if t.id == thread_id:
                cpu_after = t.cpu_times().user + t.cpu_times().system
    except Exception:
        cpu_after = None
    result = {
        "latency_ms_p50": round(statistics.median(lat), 3) if lat else None,
        "latency_ms_p95": round(sorted(lat)[int(len(lat) * 0.95) - 1], 3) if len(lat) >= 20 else None,
        "latency_samples": len(lat),
        "burst_1000_wall_s": round(burst_wall, 3),
        "burst_written_lines": len(lines),
        "burst_avg_line_bytes": round(bytes_total / max(1, len(lines)), 1),
        "rotate_threshold_lines_at_1mb": int(1_000_000 / max(1, bytes_total / max(1, len(lines)))),
        "writer_thread_cpu_s_1000ops": round(cpu_after - cpu_before, 4) if cpu_before is not None and cpu_after else None,
        "adapter_errors": adapter.errors,
    }
    adapter.shutdown()
    os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0

if __name__ == "__main__":
    sys.exit(main())
