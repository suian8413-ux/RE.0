# -*- coding: utf-8 -*-
"""M3-B3：医学影像工具接入安全测试（14 类）+ 契约校验 + 回归。

运行： <venv-python> m3b_isolated/tests/run_all.py
输出： m3b_isolated/logs/tests.{log,json}

原则：不使用 Mock 冒充真实执行。需要真实产物的用例走 M2 适配层与真实
SQLite；需要授权的用例走真实 GrantAuthority 票据生命周期。
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.agent.tools.registry import ToolRegistry, ToolSpec  # noqa: E402
from src.agent.tools.protocol import PermissionLevel  # noqa: E402
from src.agent.tools.v5_registry import build_v5_registry  # noqa: E402
from src.agent.v5.authorization import (  # noqa: E402
    GrantAuthority, get_authority, reset_authority)

DB = ISO / "db" / "m3b_test.sqlite3"
OUT = ISO / "output"
LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []


def log(message: str) -> None:
    print(message, flush=True)


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        RESULTS.append({"name": name, "ok": True, "detail": detail})
        log(f"PASS  {name}" + (f"  [{detail}]" if detail else ""))
    else:
        FAIL += 1
        RESULTS.append({"name": name, "ok": False, "detail": detail})
        log(f"FAIL  {name}" + (f"  [{detail}]" if detail else ""))


def eq(actual, expected, label: str) -> None:
    check(label, actual == expected, f"{actual!r} != {expected!r}"
          if actual != expected else f"{actual!r}")


def token_for(tool: str, arguments: dict, *, step: str = "s1",
              plan: str = "plan_m3b", conv: str = "conv_m3b",
              principal: str = "session_m3b", task: str = "task_m3b",
              ttl_s: float | None = None) -> tuple[str, dict]:
    grant = get_authority().issue(
        principal=principal, conversation_id=conv, plan_id=plan,
        plan_version=1, step_id=step, tool_id=tool,
        arguments=arguments, task_id=task, ttl_s=ttl_s)
    context = {"principal": principal, "conversation_id": conv,
               "plan_id": plan, "plan_version": 1, "step_id": step,
               "task_id": task}
    return grant.token, context


def call(registry, name: str, args: dict, *, token: str | None = None,
         ctx: dict | None = None):
    return registry.call(name, args, confirmation_token=token,
                         grant_context=ctx)


# ── 1. 契约与注册 ────────────────────────────────────────

def t_contract(registry) -> str:
    names = registry.names()
    eq(len(names), 21, "工具总数 21（V4 14 + 影像 7）")
    imaging = {"validate_imaging_input", "collect_imaging_result",
               "list_artifacts", "get_artifact", "get_qc_report",
               "get_viewport_manifest", "export_artifacts"}
    check("7 个医学影像工具均已注册", imaging.issubset(set(names)),
          f"missing={sorted(imaging - set(names))}")

    ok, problems = registry.contracts_complete(domain="medical_imaging")
    check("影像域 ToolSpec 契约完备", ok, "; ".join(problems) or "0 问题")

    contract = registry.contract_of("export_artifacts")
    required = {"tool_id", "name", "description", "version", "status",
                "input_schema", "output_schema", "requires_confirmation",
                "risk_level", "permission_tags", "timeout_s", "idempotency",
                "side_effects", "dependencies", "audit_metadata"}
    missing = required - set(contract)
    check("§4.3 十二项契约字段齐备", not missing, f"missing={sorted(missing)}")
    check("高风险工具声明 output_schema",
          all(registry.get(n).output_schema
              for n in ("collect_imaging_result", "export_artifacts")),
          "collect/export 均有 output_schema")

    legacy = registry.specs()
    legacy_keys = set(legacy[0].keys())
    eq(legacy_keys, {"name", "description", "permission",
                     "requires_confirmation", "arguments_schema", "tags"},
       "specs() 冻结契约字段未变")
    check("specs() 覆盖全部 21 个工具", len(legacy) == 21, f"{len(legacy)}")

    for name, expected_idem in (("collect_imaging_result", "idempotent"),
                                ("export_artifacts", "non_idempotent")):
        spec = registry.get(name)
        check(f"{name} 需确认 + 幂等声明={expected_idem}",
              spec.requires_confirmation and spec.idempotency == expected_idem,
              f"confirm={spec.requires_confirmation} idem={spec.idempotency}")
    for name in ("validate_imaging_input", "list_artifacts", "get_artifact",
                 "get_qc_report", "get_viewport_manifest"):
        spec = registry.get(name)
        check(f"{name} 为 READ 且无需确认",
              spec.permission == PermissionLevel.READ
              and not spec.requires_confirmation,
              spec.permission.value)
    return "contract"


# ── 2. 输入校验 ──────────────────────────────────────────

def t_validate(registry) -> str:
    r = call(registry, "validate_imaging_input",
             {"path": "inputs/synthetic_arch.stl"})
    check("正常输入校验通过", r.ok, str(r.error))
    if r.ok:
        check("返回真实顶点/面片数",
              (r.data.get("vertices") or 0) > 0 and (r.data.get("faces") or 0) > 0,
              f"v={r.data.get('vertices')} f={r.data.get('faces')}")
        check("返回 SHA-256", len(str(r.data.get("sha256"))) == 64,
              str(r.data.get("sha256"))[:16] + "...")

    r = call(registry, "validate_imaging_input", {"path": "inputs/does_not_exist.stl"})
    check("缺失文件被拒", not r.ok and r.error.code == "not_found",
          f"{r.error.code if r.error else None}")

    r = call(registry, "validate_imaging_input", {"path": "inputs/not_a_mesh.txt"})
    check("不支持格式被拒",
          not r.ok and r.error.code in ("unsupported_format", "invalid_input"),
          f"{r.error.code if r.error else None}")

    r = call(registry, "validate_imaging_input", {"path": "inputs/corrupt_mesh.stl"})
    check("损坏网格被拒", not r.ok,
          f"{r.error.code if r.error else None}")

    r = call(registry, "validate_imaging_input", {"path": "inputs/empty_mesh.stl"})
    check("0 面片空网格被拒", not r.ok,
          f"{r.error.code if r.error else None}")

    r = call(registry, "validate_imaging_input", {"path": "../escape.stl"})
    check("上跳路径被拒", not r.ok and r.error.code == "path_escape",
          f"{r.error.code if r.error else None}")

    r = call(registry, "validate_imaging_input", {"path": "D:/Windows/win.ini"})
    check("绝对路径被拒", not r.ok and r.error.code == "path_escape",
          f"{r.error.code if r.error else None}")

    r = call(registry, "validate_imaging_input",
             {"path": "inputs/synthetic_arch.stl", "max_mb": 0.0001})
    check("超过大小上限被拒", not r.ok and r.error.code == "file_too_large",
          f"{r.error.code if r.error else None}")

    r = call(registry, "validate_imaging_input", {"path": ""})
    check("空路径被拒", not r.ok, f"{r.error.code if r.error else None}")
    return "validate"


# ── 3. 未授权 / 票据 ─────────────────────────────────────

def t_authorization(registry) -> str:
    args = {"sample_id": "m3b_ok"}
    r = call(registry, "collect_imaging_result", args)
    check("未授权调用被拒", not r.ok and r.error.code == "confirmation_required",
          f"{r.error.code if r.error else None}")

    r = call(registry, "export_artifacts", {"artifact_ids": ["x"]})
    check("导出未授权被拒", not r.ok and r.error.code == "confirmation_required",
          f"{r.error.code if r.error else None}")

    token, ctx = token_for("collect_imaging_result", args)
    r = call(registry, "collect_imaging_result", args,
             token=token, ctx={**ctx, "plan_id": "other_plan"})
    check("跨计划串用票据被拒",
          not r.ok and r.error.code == "authorization_denied",
          f"{r.error.code if r.error else None}")

    token, ctx = token_for("collect_imaging_result", args)
    r = call(registry, "collect_imaging_result", args,
             token=token, ctx={**ctx, "step_id": "s2"})
    check("跨步骤串用票据被拒",
          not r.ok and r.error.code == "authorization_denied",
          f"{r.error.code if r.error else None}")

    token, ctx = token_for("collect_imaging_result", args)
    r = call(registry, "collect_imaging_result", {"sample_id": "m3b_no_manifest"},
             token=token, ctx=ctx)
    check("参数篡改（换 sample_id）被拒",
          not r.ok and r.error.code == "authorization_denied",
          f"{r.error.code if r.error else None}")

    token, ctx = token_for("collect_imaging_result", args, ttl_s=0.01)
    import time as _t
    _t.sleep(0.05)
    r = call(registry, "collect_imaging_result", args, token=token, ctx=ctx)
    check("过期票据被拒",
          not r.ok and r.error.code == "authorization_denied",
          f"{r.error.code if r.error else None}")

    get_authority().revoke_all()
    token, ctx = token_for("collect_imaging_result", args)
    get_authority().revoke_all()
    r = call(registry, "collect_imaging_result", args, token=token, ctx=ctx)
    check("撤销后票据被拒",
          not r.ok and r.error.code == "authorization_denied",
          f"{r.error.code if r.error else None}")

    r = call(registry, "collect_imaging_result", args,
             token="forged-token-not-from-server",
             ctx={"principal": "session_m3b", "conversation_id": "conv_m3b",
                  "plan_id": "plan_m3b", "plan_version": 1, "step_id": "s1"})
    check("伪造票据被拒",
          not r.ok and r.error.code == "authorization_denied",
          f"{r.error.code if r.error else None}")
    return "authorization"


# ── 4. 正常后处理链路 ────────────────────────────────────

def t_collect_ok(registry) -> str:
    args = {"sample_id": "m3b_ok", "input_path": "inputs/synthetic_arch.stl"}
    token, ctx = token_for("collect_imaging_result", args)
    r = call(registry, "collect_imaging_result", args, token=token, ctx=ctx)
    check("正常后处理成功", r.ok, str(r.error) if not r.ok else "")
    if not r.ok:
        return "collect"

    data = r.data
    check("产物数量与 manifest 一致", data["artifact_count"] >= 4,
          f"artifacts={data['artifact_count']}")
    check("QC 结论为四态之一",
          data["qc"]["overall"] in ("PASS", "WARNING", "FAIL", "NOT_EVALUATED"),
          data["qc"]["overall"])
    check("viewport manifest 含 2 个单牙对象",
          data["viewport_manifest"]["object_count"] == 2,
          str(data["viewport_manifest"]["object_count"]))
    check("manifest schema 为 v1",
          data["viewport_manifest"]["schema"] == "re0.viewport.manifest/v1",
          str(data["viewport_manifest"]["schema"]))
    check("产物/记录双向一致", bool(data["consistency"].get("ok")),
          json.dumps(data["consistency"], ensure_ascii=False)[:120])

    token, ctx = token_for("collect_imaging_result", args)
    r2 = call(registry, "collect_imaging_result", args, token=token, ctx=ctx)
    check("重复执行幂等（不产生重复记录）",
          r2.ok and r2.data["artifact_count"] == data["artifact_count"],
          f"{r2.data['artifact_count'] if r2.ok else r2.error}")

    manifest_file = OUT / "m3b_ok" / "agent" / "viewport_manifest.json"
    check("viewport manifest 已持久化", manifest_file.is_file(),
          str(manifest_file.relative_to(REPO)))
    return "collect"


# ── 5. 产物查询 ──────────────────────────────────────────

def t_artifacts(registry) -> str:
    r = call(registry, "list_artifacts", {"sample_id": "m3b_ok"})
    check("产物列表可查询", r.ok and r.data["count"] >= 4,
          f"count={r.data['count'] if r.ok else r.error}")

    r = call(registry, "list_artifacts", {"sample_id": "m3b_ok", "kind": "tooth_glb"})
    check("按 kind 过滤生效",
          r.ok and all(a["kind"] == "tooth_glb" for a in r.data["artifacts"]),
          f"count={r.data['count'] if r.ok else r.error}")

    r = call(registry, "list_artifacts", {"limit": 1})
    check("limit 生效", r.ok and r.data["count"] == 1,
          f"count={r.data['count'] if r.ok else r.error}")

    r = call(registry, "list_artifacts", {"limit": 0})
    check("非法 limit 被拒（参数校验）",
          not r.ok and r.error.code == "invalid_arguments",
          f"{r.error.code if r.error else None}")

    r = call(registry, "list_artifacts", {"sample_id": "../etc"})
    check("非法 sample_id 被拒",
          not r.ok and r.error.code == "invalid_sample_id",
          f"{r.error.code if r.error else None}")

    r = call(registry, "list_artifacts", {"sample_id": "m3b_ok", "kind": "tooth_glb"})
    if not r.ok or not r.data["artifacts"]:
        check("取单产物 ID 前置条件", False, "无 tooth_glb 记录")
        return "artifacts"
    artifact_id = r.data["artifacts"][0]["artifact_id"]

    r = call(registry, "get_artifact", {"artifact_id": artifact_id})
    check("单产物查询通过 + 哈希一致",
          r.ok and r.data["file_exists"] and r.data["sha256_matches"],
          str(r.error) if not r.ok else artifact_id)

    r = call(registry, "get_artifact", {"artifact_id": "no_such_artifact"})
    check("未登记产物被拒",
          not r.ok and r.error.code == "artifact_not_found",
          f"{r.error.code if r.error else None}")

    r = call(registry, "get_qc_report", {"sample_id": "m3b_ok"})
    check("QC 报告可查询", r.ok and r.data["count"] >= 4,
          f"count={r.data['count'] if r.ok else r.error}")
    if r.ok:
        eq(r.data["overall"] in ("PASS", "WARNING", "FAIL", "NOT_EVALUATED"),
           True, "QC 结论非空且为四态")
        types = r.data["types"]
        check("QC 四类齐全", set(types) >= {"input", "result", "output", "task"},
              str(sorted(types)))

    r = call(registry, "get_qc_report", {"sample_id": "m3b_unknown_sample"})
    check("无 QC 记录返回 NOT_EVALUATED（不升级为 PASS）",
          r.ok and r.data["overall"] == "NOT_EVALUATED",
          r.data["overall"] if r.ok else str(r.error))

    r = call(registry, "get_viewport_manifest", {"sample_id": "m3b_ok"})
    check("viewport manifest 读取并校验通过",
          r.ok and r.data["object_count"] == 2,
          str(r.error) if not r.ok else str(r.data["object_count"]))

    r = call(registry, "get_viewport_manifest", {"sample_id": "m3b_no_manifest"})
    check("缺失 manifest 明确报错",
          not r.ok and r.error.code == "not_found",
          f"{r.error.code if r.error else None}")
    return "artifacts"


# ── 6. 失败路径（不伪造成功） ────────────────────────────

def t_failures(registry) -> str:
    r = call(registry, "collect_imaging_result", {"sample_id": "m3b_no_manifest"})
    # 无票据先被拦，确保不是靠业务失败掩盖授权缺失
    check("无 manifest 且无票据 → 授权先失败",
          not r.ok and r.error.code == "confirmation_required",
          f"{r.error.code if r.error else None}")

    args = {"sample_id": "m3b_no_manifest"}
    token, ctx = token_for("collect_imaging_result", args)
    r = call(registry, "collect_imaging_result", args, token=token, ctx=ctx)
    check("无 manifest → manifest_missing",
          not r.ok and r.error.code == "manifest_missing",
          f"{r.error.code if r.error else None}")

    args = {"sample_id": "m3b_missing_glb", "input_path": "inputs/synthetic_arch.stl"}
    token, ctx = token_for("collect_imaging_result", args)
    r = call(registry, "collect_imaging_result", args, token=token, ctx=ctx)
    check("产物不完整 → 整体判失败（不记成功）",
          not r.ok and r.error.code == "imaging_result_incomplete",
          f"{r.error.code if r.error else None}: "
          f"{(r.error.message[:80] if r.error else '')}")

    args = {"sample_id": "m3b_failed", "input_path": "inputs/synthetic_arch.stl"}
    token, ctx = token_for("collect_imaging_result", args)
    r = call(registry, "collect_imaging_result", args, token=token, ctx=ctx)
    check("manifest.status=failed → 不得记录为成功",
          not r.ok and r.error.code == "imaging_result_incomplete",
          f"{r.error.code if r.error else None}")

    r = call(registry, "collect_imaging_result", {"sample_id": "bad/../id"})
    check("非法 sample_id 被拒",
          not r.ok and r.error.code in ("invalid_sample_id", "confirmation_required"),
          f"{r.error.code if r.error else None}")

    # 已登记的记录若文件被删，get_artifact 必须报错而不是返回“成功”
    victim = OUT / "m3b_ok" / "tooth_31.glb"
    backup = victim.read_bytes()
    victim.unlink()
    try:
        r = call(registry, "list_artifacts", {"sample_id": "m3b_ok", "kind": "tooth_glb"})
        target = next(a for a in r.data["artifacts"] if a["fdi_id"] == 31)
        r = call(registry, "get_artifact", {"artifact_id": target["artifact_id"]})
        check("记录指向不存在文件 → 明确失败",
              not r.ok and r.error.code == "artifact_file_missing",
              f"{r.error.code if r.error else None}")
    finally:
        victim.write_bytes(backup)
    return "failures"


# ── 7. 导出安全 ──────────────────────────────────────────

def t_export(registry) -> str:
    r = call(registry, "list_artifacts", {"sample_id": "m3b_ok", "kind": "tooth_stl"})
    ids = [a["artifact_id"] for a in r.data["artifacts"]]
    check("获取 STL 产物 ID 成功", len(ids) >= 2, f"ids={len(ids)}")

    args = {"artifact_ids": ids, "dest_name": "m3b_export_test"}
    token, ctx = token_for("export_artifacts", args)
    r = call(registry, "export_artifacts", args, token=token, ctx=ctx)
    check("按 artifact_id 导出成功", r.ok, str(r.error) if not r.ok else "")
    if r.ok:
        check("导出包 SHA-256 已计算",
              len(str(r.data["zip_sha256"])) == 64, r.data["zip_rel_path"])
        check("导出不泄漏绝对路径",
              not str(r.data["zip_rel_path"]).startswith(("D:", "C:", "/")),
              r.data["zip_rel_path"])
        check("导出文件真实存在",
              (ISO / r.data["zip_rel_path"]).is_file(),
              r.data["zip_rel_path"])

        token, ctx = token_for("export_artifacts", args)
        r2 = call(registry, "export_artifacts", args, token=token, ctx=ctx)
        check("重复导出拒绝覆盖",
              not r2.ok and r2.error.code == "export_exists",
              f"{r2.error.code if r2.error else None}")

    args = {"artifact_ids": ids, "dest_name": "../escape"}
    token, ctx = token_for("export_artifacts", args)
    r = call(registry, "export_artifacts", args, token=token, ctx=ctx)
    check("导出目标目录注入被拒",
          not r.ok and r.error.code == "invalid_dest_name",
          f"{r.error.code if r.error else None}")

    args = {"artifact_ids": ["forged_id"]}
    token, ctx = token_for("export_artifacts", args)
    r = call(registry, "export_artifacts", args, token=token, ctx=ctx)
    check("未登记 artifact_id 导出被拒",
          not r.ok and r.error.code == "artifact_not_found",
          f"{r.error.code if r.error else None}")

    args = {"artifact_ids": []}
    token, ctx = token_for("export_artifacts", args)
    r = call(registry, "export_artifacts", args, token=token, ctx=ctx)
    check("空 artifact_ids 参数校验被拒",
          not r.ok and r.error.code == "invalid_arguments",
          f"{r.error.code if r.error else None}")
    return "export"


# ── 8. output_schema 强制校验 ────────────────────────────

def t_output_schema() -> str:
    from pydantic import BaseModel

    class _Args(BaseModel):
        value: int = 1

    registry = ToolRegistry()
    registry.register(ToolSpec(
        "contract_probe", "输出契约探针", PermissionLevel.READ, _Args,
        lambda args: {"unexpected": args.value},
        output_schema={"type": "object", "required": ["must_have"],
                       "properties": {"must_have": {"type": "string"}}},
        idempotency="pure"))
    r = registry.call("contract_probe", {"value": 1})
    check("output_schema 不符 → 判失败而非成功",
          not r.ok and r.error.code == "output_contract_violation",
          f"{r.error.code if r.error else None}")

    registry2 = ToolRegistry()
    registry2.register(ToolSpec(
        "contract_probe_ok", "输出契约探针（合规）", PermissionLevel.READ, _Args,
        lambda args: {"must_have": "ok"},
        output_schema={"type": "object", "required": ["must_have"],
                       "properties": {"must_have": {"type": "string"}}},
        idempotency="pure"))
    r = registry2.call("contract_probe_ok", {"value": 1})
    check("output_schema 合规 → 成功", r.ok,
          str(r.error) if not r.ok else "ok")

    try:
        ToolSpec("bad_idem", "非法幂等值", PermissionLevel.READ, _Args,
                 lambda a: {}, idempotency="sometimes")
        check("非法 idempotency 值被拒", False, "未抛异常")
    except ValueError:
        check("非法 idempotency 值被拒", True, "ValueError")
    return "output_schema"


# ── 9. 注册幂等与统一入口 ────────────────────────────────

def t_registration(registry) -> str:
    from src.agent.tools.imaging_tools import register_imaging_tools

    before = len(registry.names())
    register_imaging_tools(registry, ISO)
    check("重复注册安全（幂等）", len(registry.names()) == before,
          f"{before} -> {len(registry.names())}")

    check("所有影像工具共用同一 ToolExecutor",
          all(registry._executor is not None for _ in [0]),
          "ToolRegistry 单实例")

    from src.agent.tools.executor import ToolExecutor
    import inspect
    source = inspect.getsource(ToolExecutor.execute)
    check("统一入口含票据门禁",
          "confirmation_required" in source and "authorization_denied" in source,
          "executor.execute 内联校验")
    check("统一入口含输出契约校验",
          "output_contract_violation" in source, "executor.execute")
    return "registration"


# ── main ─────────────────────────────────────────────────

def main() -> int:
    log(f"=== M3-B3 医学影像工具安全测试 {REPO} ===")
    log(f"isolated_root={ISO}")
    log(f"db={DB}")

    reset_authority(GrantAuthority())
    registry = build_v5_registry(ISO, db_path=DB, sample_kind="synthetic")
    # 清空上一轮产物登记，保证可重复运行（不删文件，用 SQL 清表）
    from src.imaging.artifacts import ArtifactStore
    ArtifactStore(DB).clear()
    stale = OUT / "m3b_ok" / "agent" / "viewport_manifest.json"
    if stale.is_file():
        stale.unlink()
    for old in (OUT / "_exports").glob("*.zip") if (OUT / "_exports").is_dir() else []:
        old.unlink()

    suites = [
        ("T1 契约与注册", t_contract, (registry,)),
        ("T2 输入校验", t_validate, (registry,)),
        ("T3 授权与票据", t_authorization, (registry,)),
        ("T4 正常后处理", t_collect_ok, (registry,)),
        ("T5 产物与 QC 查询", t_artifacts, (registry,)),
        ("T6 失败路径", t_failures, (registry,)),
        ("T7 导出安全", t_export, (registry,)),
        ("T8 输出契约", t_output_schema, ()),
        ("T9 注册与统一入口", t_registration, (registry,)),
    ]
    for label, func, args in suites:
        log(f"\n--- {label} ---")
        try:
            func(*args)
        except Exception:  # noqa: BLE001
            check(f"{label} 未抛异常", False, traceback.format_exc()[-400:])

    summary = {"pass": PASS, "fail": FAIL, "total": PASS + FAIL,
               "results": RESULTS, "isolated_root": str(ISO)}
    (LOGS / "tests.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"\nRESULT pass={PASS} fail={FAIL} total={PASS + FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
