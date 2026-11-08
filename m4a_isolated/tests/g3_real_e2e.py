# -*- coding: utf-8 -*-
"""G3 第一条真实业务链路验收（真实样本 / 真实推理 / 真实产物）。

运行： <venv-python> m4a_isolated/tests/g3_real_e2e.py [--sample 00OMSZGW_lower]
输出： m4a_isolated/logs/g3.{log,json}

为什么单独一个脚本，不并进 A/B 系列：
  A/B 系列用合成夹具，跑得快、可反复；本脚本要真实调用 U-Net 推理，
  单次 20~60s，且会**真实写入 output/**。混在一起会让日常回归变慢，
  也容易把「工程链路通」误当成「每次提交都验过真实推理」。

它验证的是计划书 §6.2 的九步，一步不缺：
  Step 1 输入       真实牙颌网格（.obj/.stl），走 path_guard 校验
  Step 2 自动判颌   真实 3D U-Net，输出 confidence；低置信度如实失败
  Step 3 分割模式   auto/cut/no_cut；有同名标注时 auto→cut
  Step 4 Agent 调用 受控工具链：票据 + 确认 + 白名单 + 输入路径安全
  Step 5 真实分割   真实 U-Net 推理，禁止 Mock / 预生成
  Step 6 产物生成   真实 tooth_<FDI>.stl + .glb，校验编号/颌位/大小/可读性
  Step 7 QC         真实四类 QC，不通过如实报告
  Step 8 展示       用 M4-B 的 manifest 端点取出可加载对象（前端据此渲染）
  Step 9 历史登记   task_id → sample_id → artifact_id 三级可查

纪律：
  - 不修改冻结文件（predictor.py / teeth_viewer_web.html）；
  - 医学结论恒 NOT_VERIFIED：本脚本只证明「工程链路通」，不证明「分割对」；
  - 任何一步失败都如实记录，不重试掩盖、不写假结果。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.agent.tools.v5_registry import build_v5_registry  # noqa: E402
from src.agent.v5.agent_core import V5Agent  # noqa: E402
from src.agent.v5.context import WorkspaceContext  # noqa: E402
from src.agent.context.store import TaskStore  # noqa: E402
from src.agent.runtime.service import TaskService  # noqa: E402
from src.imaging.artifacts import ArtifactStore  # noqa: E402

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
EVIDENCE: dict = {}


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


def eq(actual, expected, name: str) -> None:
    check(name, actual == expected, f"实际={actual!r} 期望={expected!r}")


def section(title: str) -> None:
    log("")
    log(f"--- {title} " + "-" * max(0, 58 - len(title)))


def steps_of(out: dict) -> list[dict]:
    return ((out.get("data") or {}).get("plan") or {}).get("steps") or []


def step_of(out: dict, step_id: str) -> dict:
    return next((s for s in steps_of(out) if s.get("step_id") == step_id), {})


def report_of(out: dict) -> dict:
    return (out.get("data") or {}).get("report") or {}


def token_of(out: dict) -> str:
    return str(((out.get("data") or {}).get("confirmation") or {})
               .get("confirmation_token") or "")


# ══════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════

def run(sample: str) -> None:
    # ── 前置：输入必须真实存在 ────────────────────────────────
    section("Step 0 前置检查")
    candidates = [
        REPO / "data" / "raw" / "train" / "lower" / f"{sample}.obj",
        REPO / "data" / "raw" / "train" / "upper" / f"{sample}.obj",
        REPO / "data" / "raw" / "inference" / f"{sample}.stl",
    ]
    input_path = next((p for p in candidates if p.is_file()), None)
    if input_path is None:
        check("G3-0 真实输入存在", False,
              f"未找到 {sample}（试过：{[str(p) for p in candidates]}）")
        return
    size_mb = input_path.stat().st_size / 1024 / 1024
    check("G3-0 真实输入存在", True, f"{input_path.name} {size_mb:.1f}MB")
    EVIDENCE["input"] = {"path": str(input_path.relative_to(REPO)),
                         "size_mb": round(size_mb, 2)}

    # ── 装配真实 Agent（真实任务库 + 真实产物库）─────────────
    registry = build_v5_registry(REPO, sample_kind="real")
    service = TaskService(REPO, registry)
    agent = V5Agent(str(REPO), registry=registry, task_service=service)
    ctx = WorkspaceContext("conv_g3", REPO)
    ctx.attach_file(str(input_path))

    # ── Step 1-4：自然语言进 → 计划 → 确认门禁 ────────────────
    section("Step 1-4 输入 / 判颌 / 模式 / 受控调用")
    started = time.time()
    out = agent.handle("分割这个病例的牙齿", ctx)
    EVIDENCE["handle_type"] = out.get("type")
    eq(out.get("type"), "waiting_confirmation",
       "G3-1 分割属高风险，暂停等确认（不绕过授权）")

    seg = step_of(out, "segment")
    eq(seg.get("action"), "run_segmentation", "G3-2 选中真实分割工具")
    eq(seg.get("status"), "needs_confirmation", "G3-3 未确认前未执行")
    seg_args = seg.get("args") or {}
    EVIDENCE["segment_args"] = seg_args
    check("G3-4 计划里带真实输入路径",
          str(seg_args.get("input_path") or "").endswith(input_path.name),
          str(seg_args.get("input_path")))
    check("G3-5 判颌默认为 auto（交由真实分类器）",
          seg_args.get("jaw") == "auto",
          str(seg_args.get("jaw")))

    out_dir = Path(str(seg_args.get("output_dir") or ""))
    check("G3-6 未确认时没有任何产物落盘",
          not out_dir.exists(), str(out_dir))

    col = step_of(out, "collect")
    eq(col.get("action"), "collect_imaging_result",
       "G3-7 计划携带产物登记步骤")
    eq(col.get("status"), "needs_confirmation", "G3-8 登记同样需要确认")

    token1 = token_of(out)
    check("G3-9 拿到服务端签发的一次性票据",
          len(token1) >= 32, f"len={len(token1)}")

    task_id = ctx.current_task_id or ""
    check("G3-10 任务已真实落库", bool(task_id), task_id)

    # ── Step 5：确认后真实推理 ────────────────────────────────
    section("Step 5 真实分割（U-Net 推理）")
    t_seg = time.time()
    out2 = agent.confirm_and_continue(ctx, confirmation_token=token1)
    seg_time = time.time() - t_seg
    EVIDENCE["segment_seconds"] = round(seg_time, 1)
    log(f"      推理耗时 {seg_time:.1f}s")

    plan2 = (out2.get("data") or {}).get("plan") or {}
    seg_step = next((s for s in plan2.get("steps") or []
                     if s.get("step_id") == "segment"), {})
    EVIDENCE["segment_status"] = seg_step.get("status")
    EVIDENCE["segment_error"] = seg_step.get("error")
    if seg_step.get("status") != "succeeded":
        # 失败时把真实原因完整留下，不猜
        log("      segment 失败原因：" + str(seg_step.get("error"))[:400])
        log("      回复文本：" + str(out2.get("text"))[:300])
        EVIDENCE["segment_report"] = report_of(out2)
    eq(seg_step.get("status"), "succeeded", "G3-11 分割步骤真实成功")

    seg_summary = next((s.get("summary") for s in
                        report_of(out2).get("steps") or []
                        if s.get("step_id") == "segment"), {}) or {}
    output_dir = Path(str(seg_summary.get("output_dir") or out_dir))

    # 判颌结论以**磁盘 manifest** 为准：执行器的 summary 只带 tooth_count，
    # 把 detected 丢了（M4-C 要给前端展示 confidence，届时一并修）。
    manifest_on_disk = {}
    manifest_file = output_dir / "manifest.json"
    if manifest_file.is_file():
        try:
            manifest_on_disk = json.loads(
                manifest_file.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            log(f"      manifest 解析失败：{exc}")
    jaw = str(manifest_on_disk.get("jaw") or "")
    confidence = None
    detected = seg_summary.get("detected") or manifest_on_disk.get("detected") or {}
    if isinstance(detected, dict):
        jaw = str(detected.get("jaw") or jaw)
        confidence = detected.get("jaw_confidence", detected.get("confidence"))
    EVIDENCE["jaw"] = jaw
    EVIDENCE["jaw_confidence"] = confidence
    check("G3-12 自动判颌给出真实结论", jaw in ("lower", "upper"), str(jaw))
    if confidence is not None:
        check("G3-13 判颌带置信度（低置信度不得伪装成确定）",
              0.0 <= float(confidence) <= 1.0, f"{confidence}")
    else:
        check("G3-13 判颌带置信度（低置信度不得伪装成确定）", False,
              "jaw_confidence 未落盘")

    # 产物真实落盘
    stls = sorted(output_dir.glob("tooth_*.stl")) if output_dir.is_dir() else []
    glbs = sorted(output_dir.glob("tooth_*.glb")) if output_dir.is_dir() else []
    EVIDENCE["output_dir"] = str(output_dir)
    EVIDENCE["stl_count"] = len(stls)
    EVIDENCE["glb_count"] = len(glbs)
    check("G3-14 真实产出 tooth_*.stl", len(stls) > 0,
          f"{len(stls)} 个：{[p.name for p in stls][:6]}")
    check("G3-15 真实产出 tooth_*.glb", len(glbs) == len(stls),
          f"{len(glbs)} 个")
    if stls:
        sizes = [(p.stat().st_size, p.name) for p in stls]
        min_size, min_name = min(sizes)
        check("G3-16 产物非空（每颗牙都有真实几何）",
              min_size > 100, f"最小 {min_name}={min_size}B")
        EVIDENCE["tooth_sizes"] = {n: s for s, n in sizes}

        # 牙齿编号与颌位一致性
        from src.imaging.fdi import FDIError, validate_fdi
        fdis = []
        for p in stls:
            try:
                fdis.append(int(p.stem.split("_")[1]))
            except (IndexError, ValueError):
                pass
        bad = []
        for f in fdis:
            try:
                validate_fdi(f, jaw or None)
            except (FDIError, ValueError):
                bad.append(f)
        EVIDENCE["fdi_ids"] = sorted(fdis)
        check("G3-17 牙位编号全部合法且与颌位一致",
              bool(fdis) and not bad, f"fdi={sorted(fdis)} 非法={bad}")

        # 文件可读性：真实网格解析
        import trimesh
        try:
            mesh = trimesh.load(str(stls[0]), process=False, force="mesh")
            check("G3-18 产物可被网格库真实解析",
                  len(mesh.vertices) > 0 and len(mesh.faces) > 0,
                  f"v={len(mesh.vertices)} f={len(mesh.faces)}")
        except Exception as exc:  # noqa: BLE001
            check("G3-18 产物可被网格库真实解析", False,
                  f"{type(exc).__name__}: {exc}")

    # ── Step 6-7：确认后登记产物 + QC ─────────────────────────
    section("Step 6-7 产物登记与 QC")
    token2 = token_of(out2)
    check("G3-19 推进到下一个确认点时给出新票据", bool(token2),
          f"len={len(token2)}")

    out3 = agent.confirm_and_continue(ctx, confirmation_token=token2)
    eq(out3.get("type"), "task_result", "G3-20 第二次确认后任务返回结果")

    final_steps = (out3.get("data") or {}).get("report") or {}
    col_summary = next((s.get("summary") for s in final_steps.get("steps") or []
                        if s.get("step_id") == "collect"), {}) or {}
    EVIDENCE["collect_space"] = col_summary
    artifact_count = col_summary.get("artifact_count")
    expected_count = 2 * len(EVIDENCE.get("fdi_ids") or []) + 1
    eq(artifact_count, expected_count,
       "G3-21 登记件数 = 2×牙数+1（STL+GLB+manifest）")

    qc = col_summary.get("qc") or {}
    EVIDENCE["qc"] = qc
    check("G3-22 QC overall 是四态之一",
          qc.get("overall") in ("PASS", "WARNING", "FAIL", "NOT_EVALUATED"),
          str(qc.get("overall")))
    check("G3-23 QC 四类齐全（真实执行，非伪造）",
          set((qc.get("types") or {})) >= {"input", "result", "output", "task"},
          str(qc.get("types")))

    vp = col_summary.get("viewport_manifest") or {}
    EVIDENCE["viewport_manifest"] = vp
    eq(vp.get("schema"), "re0.viewport.manifest/v1", "G3-24 manifest schema 正确")
    eq(vp.get("validation_issues"), [], "G3-25 manifest 契约校验无问题")
    eq(int(vp.get("object_count") or 0), len(EVIDENCE.get("fdi_ids") or []),
       "G3-26 manifest 对象数 = 牙数")

    # ── Step 8：用 M4-B 的端点取出可加载对象 ─────────────────
    section("Step 8 视口数据（M4-B 端点）")
    sample_id = str(col_summary.get("sample_id")
                    or seg_summary.get("sample_id")
                    or (manifest_on_disk.get("sample_id") if manifest_on_disk
                        else "")
                    or (output_dir.name if output_dir.name else ""))
    EVIDENCE["sample_id"] = sample_id
    check("G3-27 拿到真实 sample_id", bool(sample_id), sample_id)

    from flask import Flask
    from src.server.v5_artifacts_api import register_v5_artifacts_blueprint
    app = Flask("g3")
    register_v5_artifacts_blueprint(app, root_dir=str(REPO))
    client = app.test_client()

    body = (client.get(f"/api/v5/samples/{sample_id}/viewport-manifest")
            .get_json() or {})
    eq(body.get("ok"), True, "G3-28 manifest 端点可用")
    objects = (body.get("manifest") or {}).get("objects") or []
    EVIDENCE["manifest_objects"] = [
        {"id": o.get("id"), "url": o.get("url"), "fdi": o.get("fdi")}
        for o in objects]
    eq(len(objects), len(EVIDENCE.get("fdi_ids") or []),
       "G3-29 端点返回的对象数与牙数一致")
    check("G3-30 每个对象都有后端给定的 URL",
          all(str(o.get("url") or "").startswith("/") for o in objects),
          str([o.get("url") for o in objects][:2]))
    eq((body.get("manifest") or {}).get("dental_semantics"), "NOT_VERIFIED",
       "G3-31 医学语义如实标记 NOT_VERIFIED")

    listed = (client.get(f"/api/v5/samples/{sample_id}/artifacts")
              .get_json() or {})
    EVIDENCE["api_total"] = listed.get("total")
    eq(listed.get("total"), expected_count, "G3-32 产物端点总数一致")
    eq(listed.get("index_state"), "synced", "G3-33 索引状态为 synced")

    qc_body = (client.get(f"/api/v5/samples/{sample_id}/qc")
               .get_json() or {})
    eq(qc_body.get("count"), 4, "G3-34 QC 端点返回四类报告")

    # 逐个产物校验文件存在与 SHA
    verified = 0
    for row in listed.get("artifacts") or []:
        one = (client.get(f"/api/v5/artifacts/{row.get('artifact_id')}")
                   .get_json() or {})
        if one.get("file_exists") and one.get("sha256_matches"):
            verified += 1
    eq(verified, expected_count, "G3-35 全部产物文件存在且 SHA 一致")

    # ── Step 9：历史三级可追溯 ───────────────────────────────
    section("Step 9 历史登记（任务 → 样本 → 产物）")
    tasks = TaskStore(REPO)
    task = tasks.get(task_id) or {}
    EVIDENCE["task"] = {k: task.get(k) for k in
                        ("task_id", "status", "goal", "sample_id")}
    check("G3-36 任务可按 task_id 查回", bool(task), str(task.get("task_id")))
    eq(str(task.get("sample_id") or ""), sample_id,
       "G3-37 任务记录了真实 sample_id")

    edges = tasks.artifacts_of_task(task_id)
    EVIDENCE["task_artifact_edges"] = len(edges)
    eq(len(edges), expected_count, "G3-38 任务→产物关联边数正确")

    by_task = (client.get(f"/api/v5/tasks/{task_id}/artifacts")
               .get_json() or {})
    eq(by_task.get("total"), expected_count, "G3-39 按任务查产物端点一致")
    eq(by_task.get("unregistered_artifact_ids"), [],
       "G3-40 无「有边无行」的断裂记录")

    # ── 汇总 ──────────────────────────────────────────────────
    EVIDENCE["sample_dir"] = str(output_dir)
    log("")
    log("真实产物目录：" + str(output_dir))
    log("医学结论：NOT_VERIFIED（本脚本只证明工程链路通）")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", default="00OMSZGW_lower")
    parser.add_argument("--keep", action="store_true",
                        help="失败时保留产物目录（默认保留，便于排查）")
    args = parser.parse_args()

    started = time.time()
    log("G3 第一条真实业务链路验收")
    log(f"仓库：{REPO}")
    log(f"样本：{args.sample}")

    try:
        run(args.sample)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        check("G3 主流程未抛异常", False, f"{type(exc).__name__}: {exc}")

    elapsed = time.time() - started
    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} 用时 {elapsed:.1f}s ===")

    (LOGS / "g3.json").write_text(
        json.dumps({"pass": PASS, "fail": FAIL,
                    "elapsed": round(elapsed, 1),
                    "evidence": EVIDENCE, "results": RESULTS},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
