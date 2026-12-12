# -*- coding: utf-8 -*-
"""CHAR-AUTO-001 Phase 6：全链路端到端验收（12 条链路一体贯通）。

运行：
    cd D:/RE.0 && "D:/RE.0/.venv/Scripts/python.exe" tests/test_char_full_chain.py

链路：Task 创建 → V5Agent 执行 → TaskEvent 落库 → TaskStore post-commit 监听器
→ CharacterRuntime → CharacterManager（D5 粘性/聚合）→ Workbench 快照（nav）
→ 用户确认（B005-R02 服务端凭据）→ 拒绝 → P3 JSONL 落盘（六态）→ 重启恢复
（resync）→ 异常隔离（毒 Adapter/坏行不破坏任务执行）。

全部使用临时目录 SQLite + mock 工具（无真实医学任务/无生产数据）。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os_env = None
from src.agent.tools.registry import (  # noqa: E402
    PermissionLevel, ToolRegistry, ToolSpec)
from src.agent.v5.agent_core import V5Agent  # noqa: E402
from src.agent.v5.context import WorkspaceContext  # noqa: E402
from src.character.adapters.pet_channel import (  # noqa: E402
    CompanionPetAdapter, PET_AGENT_KEY)
from src.character.adapters.workbench import WorkbenchCharacterAdapter  # noqa: E402
from src.character.integration import CharacterRuntime  # noqa: E402
from src.character.models import CharacterState  # noqa: E402
from src.server.app import _attach_character_runtime, _character_runtime  # noqa: E402
import src.server.app as app_module  # noqa: E402

_results: list[tuple[str, bool, str]] = []


def eq(name: str, actual, expected) -> None:
    ok = actual == expected
    _results.append((name, ok, "" if ok else f"actual={actual!r} expected={expected!r}"))


def read_pet_lines(directory: Path) -> list[dict]:
    f = directory / f"{PET_AGENT_KEY}.jsonl"
    if not f.exists():
        return []
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()
            if x.strip()]


class _FullEnv:
    """一条真实装配链：TaskService(SQLite) + V5Agent(mock 工具) + Runtime(双 Adapter) + P3 通道。"""

    def __init__(self, td: str) -> None:
        self.td = Path(td)
        self.pet_dir = self.td / "pet_events"
        os_env_p = os.environ
        self._old = os_env_p.get("RE0_COMPANION_EVENTS_DIR")
        os_env_p["RE0_COMPANION_EVENTS_DIR"] = str(self.pet_dir)

        from src.agent.context.store import TaskStore
        from src.agent.runtime.service import TaskService

        # —— 工具（mock，无 torch）——
        from pydantic import BaseModel

        class SegArgs(BaseModel):
            input_path: str
            jaw: str = "auto"
            mode: str = "auto"
            output_dir: str | None = None

        class SampleArgs(BaseModel):
            sample_id: str

        class CollectArgs(BaseModel):
            # M3-C 分割链第二步（CORE-CONTRACT-FUSION-001 P4/P6 移植适配）：
            # collect_imaging_result 也是需确认步骤，args 由规划期回填
            # （sample_id + 相对 input_path）
            sample_id: str
            input_path: str | None = None

        self.tool_calls: list[str] = []

        def seg(args):
            self.tool_calls.append("segment")
            return {"status": "success", "output_dir": str(self.td / "out"),
                    "teeth": [11, 21], "tooth_count": 2}

        def collect(args):
            self.tool_calls.append("collect")
            # 诚实评估契约：collect 登记 0 产物 = 失败（imaging D1 评估器），
            # mock 必须登记真实形态的产物清单才能让后续 qc 依赖通过
            return {"sample_id": args.sample_id, "status": "success",
                    "sample_kind": "synthetic", "jaw": "lower",
                    "mode": "auto", "artifact_count": 2,
                    "artifacts": [
                        {"artifact_id": f"art{i}", "kind": "tooth_stl",
                         "fdi_id": fdi, "format": "stl", "size_bytes": 128,
                         "sha256": "0" * 64,
                         "rel_path": f"output/{args.sample_id}/tooth_{fdi}.stl"}
                        for i, fdi in enumerate([11, 21])],
                    "qc": {"overall": "PASS"},
                    "viewport_manifest": {"sample_id": args.sample_id,
                                          "object_count": 2},
                    "warnings": []}

        def qc(args):
            self.tool_calls.append("qc")
            return {"overall": "PASS", "failures": []}

        reg = ToolRegistry()
        reg.register(ToolSpec("run_segmentation", "分割",
                              PermissionLevel.SAFE_ACTION, SegArgs, seg,
                              requires_confirmation=True))
        reg.register(ToolSpec("collect_imaging_result", "登记分割产物",
                              PermissionLevel.SAFE_ACTION, CollectArgs,
                              collect, requires_confirmation=True))
        reg.register(ToolSpec("run_quality_control", "QC",
                              PermissionLevel.READ, SampleArgs, qc))

        # —— 真实 TaskService（临时 SQLite）——
        self.service = TaskService(self.td, reg)

        # —— Character Runtime（真实 app.py 装配路径）——
        app_module._character_runtime = None
        _attach_character_runtime(self.service)
        self.runtime = app_module._character_runtime
        assert self.runtime is not None, "组合根装配失败"

        # —— Workbench Adapter（快照/nav 观测）——
        self.wb = WorkbenchCharacterAdapter()
        self.runtime._adapters.append(self.wb)
        self.wb.initialize(None)

        # —— V5Agent（共享同一 TaskService）——
        self.agent = V5Agent(str(self.td), registry=reg,
                             task_service=self.service)

    def close(self) -> None:
        self.runtime.shutdown()
        app_module._character_runtime = None
        if self._old is not None:
            os.environ["RE0_COMPANION_EVENTS_DIR"] = self._old
        else:
            os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


def test_full_chain() -> None:
    with tempfile.TemporaryDirectory() as td:
        env = _FullEnv(td)
        fake = Path(td) / "in.obj"
        fake.write_bytes(b"solid\nendsolid\n")

        # 链路 1-6：任务创建 → Agent 执行 → 事件落库 → 监听器 → Runtime → Manager
        ctx = WorkspaceContext("conv_e2e", td)
        out = env.agent.handle(f"分割 {fake}", ctx)
        eq("L1-6a 首跑暂停等待确认", out["type"], "waiting_confirmation")
        task_id = str(ctx.current_task_id or "")
        eq("L1-6b 任务已落 SQLite（事实源）", bool(task_id), True)
        events = env.service.tasks.events(task_id)
        eq("L1-6c task_events 已产生（含 needs_confirmation）",
           any(e["event_type"] == "step_needs_confirmation" for e in events),
           True)
        snap = env.runtime.snapshot()
        eq("L1-6d CharacterManager 进入等待确认", snap["state"],
           "WAITING_CONFIRMATION")
        eq("L1-6e runtime 消费计数>0", snap["runtime_counters"]["consumed"] > 0, True)

        # 链路 7：确认流程正确显示（凭据下发 + workbench nav）
        # 融合适配（CORE-CONTRACT-FUSION-001 P6）：imaging GrantAuthority
        # 的凭据 key 为 confirmation_token（main 旧 Ledger 为 token）
        conf = out["data"]["confirmation"]
        eq("L7a 服务端凭据已下发", bool(conf.get("confirmation_token")), True)
        wb_snap = env.wb.snapshot()
        eq("L7b workbench 快照等待态", wb_snap["state"], "WAITING_CONFIRMATION")
        eq("L7c nav 深链指向真实任务", wb_snap["nav"],
           f"/v5/pages/workbench.html?task={task_id}")

        # 链路 11（部分）：P3 JSONL 已落盘（V5 首跑在首步骤暂停——
        # 无 task_started/working 行；working 在凭据确认后出现）
        time.sleep(0.3)
        pet_states = [x["state"] for x in read_pet_lines(env.pet_dir)]
        eq("L11a P3 通道六态序列（thinking→attention）",
           pet_states, ["thinking", "attention"])

        # 确认放行（B005-R02 凭据流；M3-C 起分割链 = segment → collect
        # 两次独立确认，每张票只放行一个确认点）
        out = env.agent.confirm_and_continue(
            ctx, confirmation_token=conf["confirmation_token"])
        eq("L7d-1 segment 确认后推进到 collect 等待",
           out["type"], "waiting_confirmation")
        conf_seg = (out.get("data") or {}).get("confirmation") or {}
        eq("L7d-2 collect 步骤重新签发新票",
           bool(conf_seg.get("confirmation_token")), True)
        out = env.agent.confirm_and_continue(
            ctx, confirmation_token=conf_seg["confirmation_token"])
        eq("L7d 凭据确认后执行完成", out["type"], "task_result")
        eq("L7e 工具调用序列", env.tool_calls, ["segment", "collect", "qc"])

        # 链路 8：拒绝流程正确处理
        out = env.agent.handle(f"分割 {fake}", ctx)
        eq("L8a 新任务再次等待确认", out["type"], "waiting_confirmation")
        token2 = out["data"]["confirmation"]["confirmation_token"]
        plan_id2 = out["data"]["confirmation"]["plan_id"]
        env.service.tasks.get(task_id)  # 事实源查询正常
        # 模拟用户拒绝（API reject 分支语义：记录事件 + 作废凭据）
        env.service.record_event(task_id, "task_rejected", detail="用户拒绝计划")
        env.agent._authority.revoke_plan(plan_id2)
        eq("L8b 拒绝后角色回到 IDLE（task_rejected→IDLE）",
           env.runtime.manager.current().state, CharacterState.IDLE)
        out = env.agent.confirm_and_continue(ctx, confirmation_token=token2)
        eq("L8c 被拒计划凭据不可再用", out["type"], "authorization_denied")

        # 链路 9：多任务并发状态正确聚合
        ctx_b = WorkspaceContext("conv_e2e_b", td)
        fake_b = Path(td) / "in_b.obj"
        fake_b.write_bytes(b"solid\nendsolid\n")
        out_b = env.agent.handle(f"分割 {fake_b}", ctx_b)
        eq("L9a B 会话进入等待确认", out_b["type"], "waiting_confirmation")
        # 会话 A 的运行任务（executing 事件）不得覆盖 B 的等待
        env.service.record_event(task_id, "task_started", status="RUNNING")
        eq("L9b A 运行不覆盖 B 等待（聚合口径）",
           env.runtime.manager.current().state, CharacterState.WAITING_CONFIRMATION)

        # 链路 10：重启恢复后状态一致（模拟进程退出 → 新运行时经 resync 恢复；
        # 新运行时保持在线承接后续链路，避免角色系统脱离事件流）
        env.runtime.shutdown()
        app_module._character_runtime = None
        _attach_character_runtime(env.service)
        runtime2 = app_module._character_runtime
        eq("L10a 重启后等待状态经 resync 恢复",
           runtime2.manager.current().state, CharacterState.WAITING_CONFIRMATION)
        env.runtime = runtime2        # 后续链路与收尾统一走新运行时

        # 链路 12：异常事件不破坏核心任务执行
        poison_calls = []

        def poison(record):
            poison_calls.append(1)
            raise RuntimeError("poison listener")

        env.service.tasks.add_event_listener(poison)
        env.service.record_event(task_id, "task_started", status="RUNNING")
        eq("L12a 毒监听器不阻断写库", len(env.service.tasks.events(task_id)) > 0, True)
        eq("L12b 毒监听器被调用（通知链活着）", len(poison_calls) > 0, True)
        # 核心执行依旧可用：新任务仍能走完凭据确认流（segment→collect 两轮）
        ctx_c = WorkspaceContext("conv_e2e_c", td)
        out_c = env.agent.handle(f"分割 {fake}", ctx_c)
        conf_c = out_c["data"]["confirmation"]
        out_c = env.agent.confirm_and_continue(
            ctx_c, confirmation_token=conf_c["confirmation_token"])
        conf_c2 = (out_c.get("data") or {}).get("confirmation") or {}
        out_c = env.agent.confirm_and_continue(
            ctx_c, confirmation_token=conf_c2["confirmation_token"])
        eq("L12c 毒监听器在场时核心执行不受影响", out_c["type"], "task_result")
        env.service.tasks.remove_event_listener(poison)

        # 链路 11（收尾）：P3 通道覆盖全程（含 sleeping 优雅退出）
        env.close()
        final_states = [x["state"] for x in read_pet_lines(env.pet_dir)]
        eq("L11b P3 通道覆盖全程并以 sleeping 收尾",
           final_states[-1], "sleeping")
        # L11c（融合裁定）：P3 协议演进为「ts/agent/state + working 行可选
        # tool」（CHAR-AUTO-002 P3 tool 播报，pet_channel 白名单文档同步）。
        # 守卫强度不降：除白名单字段外禁止任何附加字段。
        def _row_in_whitelist(row: dict) -> bool:
            keys = set(row.keys())
            if not {"ts", "agent", "state"} <= keys:
                return False
            extra = keys - {"ts", "agent", "state", "tool"}
            if extra:
                return False
            if "tool" in keys and row["state"] != "working":
                return False
            return True
        eq("L11c P3 行字段白名单（三基础字段 + working 行可选 tool）",
           all(_row_in_whitelist(x)
               for x in read_pet_lines(env.pet_dir)), True)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
            except Exception as exc:
                _results.append((name, False, f"EXC {type(exc).__name__}: {exc}"))
    passed = sum(1 for _, ok, _ in _results if ok)
    failed = len(_results) - passed
    print("=" * 66)
    for name, ok, msg in _results:
        mark = "PASS" if ok else "FAIL"
        line = f"[{mark}] {name}"
        if msg:
            line += f"  <- {msg}"
        print(line)
    print("=" * 66)
    print(f"passed: {passed}   failed: {failed}   total: {len(_results)}")
    print("=" * 66)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
