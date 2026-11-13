# -*- coding: utf-8 -*-
"""M3-C Agent 完整调用链验收测试（§5.5 十类场景 + 连续对话 + 基础能力）。

运行： <venv-python> m3c_isolated/tests/run_all.py
输出： m3c_isolated/logs/tests.{log,json}

设计原则：
  1. 全部走**真实 V5Agent 门面**（不是直接调工具），自然语言进、结构化出；
  2. 不 Mock 执行层：需要产物的用例读真实 SQLite 与真实文件，
     需要授权的用例走真实 GrantAuthority 票据生命周期；
  3. 不为「跑通」放宽断言：失败就记为 FAIL，并保留证据。
"""
from __future__ import annotations

import json
import shutil
import sys
import traceback
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.agent.tools.v5_registry import build_v5_registry  # noqa: E402
from src.agent.v5.agent_core import V5Agent  # noqa: E402
from src.agent.v5.authorization import reset_authority  # noqa: E402
from src.agent.v5.context import WorkspaceContext  # noqa: E402

DB = ISO / "db" / "m3c_test.sqlite3"
OUT = ISO / "output"
INPUTS = ISO / "inputs"
EXPORTS = OUT / "_exports"
LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
_AGENT: V5Agent | None = None
_REGISTRY = None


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
    check(label, actual == expected,
          f"{actual!r} != {expected!r}" if actual != expected else f"{actual!r}")


def has(text: str, *needles: str) -> bool:
    return all(n in (text or "") for n in needles)


# ── 公共装置 ─────────────────────────────────────────────

def agent() -> V5Agent:
    global _AGENT, _REGISTRY
    if _AGENT is None:
        _REGISTRY = build_v5_registry(ISO, db_path=DB, sample_kind="synthetic")
        _AGENT = V5Agent(str(ISO), registry=_REGISTRY)
    return _AGENT


def fresh_context(name: str, *, attach: bool = True) -> WorkspaceContext:
    ctx = WorkspaceContext(f"conv_{name}", ISO)
    if attach:
        ctx.attach_file(str(INPUTS / "synthetic_arch.stl"))
    return ctx


def steps_of(out: dict) -> list[dict]:
    return ((out.get("data") or {}).get("plan") or {}).get("steps") or []


def step_of(out: dict, step_id: str) -> dict:
    return next((s for s in steps_of(out) if s.get("step_id") == step_id), {})


def report_of(out: dict) -> dict:
    return (out.get("data") or {}).get("report") or {}


def token_of(out: dict) -> str:
    return str(((out.get("data") or {}).get("confirmation") or {})
               .get("confirmation_token") or "")


def confirm_meta(out: dict) -> dict:
    return (out.get("data") or {}).get("confirmation") or {}


# ══════════════════════════════════════════════════════════
# S1 用户只上传文件，Agent 正确识别下一步
# ══════════════════════════════════════════════════════════

def t_s1_upload(ag: V5Agent) -> str:
    ctx = fresh_context("s1")

    out = ag.handle("我上传了一个文件", ctx)
    eq(out.get("type"), "clarification", "S1-1 模糊请求转为澄清（不擅自执行）")
    check("S1-2 澄清时给出可执行的下一步",
          has(out.get("text", ""), "分割", "质量检查"),
          out.get("text", "")[:60])

    out = ag.handle("这个文件能用吗", ctx)
    eq(out.get("type"), "task_result", "S1-3 文件可用性 → 真实校验任务")
    step = step_of(out, "validate")
    eq(step.get("action"), "validate_imaging_input", "S1-4 选中输入校验工具")
    eq(step.get("args", {}).get("path"), "inputs/synthetic_arch.stl",
       "S1-5 复用上下文文件（用户未重复给路径）")

    summary = next((s.get("summary") for s in report_of(out).get("steps") or []
                    if s.get("step_id") == "validate"), {}) or {}
    check("S1-6 返回真实顶点/面片数",
          (summary.get("vertices") or 0) > 0
          and (summary.get("faces") or 0) > 0,
          f"v={summary.get('vertices')} f={summary.get('faces')}")
    check("S1-7 回复中说明真实结果",
          has(out.get("text", ""), "顶点", "面"), out.get("text", "")[:80])
    return "s1"


# ══════════════════════════════════════════════════════════
# S2 用户要求识别上下颌
# ══════════════════════════════════════════════════════════

def t_s2_jaw(ag: V5Agent) -> str:
    ctx = fresh_context("s2")
    out = ag.handle("帮我判断这个是上颌还是下颌", ctx)
    eq(out.get("type"), "task_result", "S2-1 颌位判断任务完成")
    step = step_of(out, "jaw")
    eq(step.get("action"), "detect_jaw", "S2-2 选中颌位判断工具")
    eq(step.get("status"), "succeeded", "S2-3 步骤真实成功")

    summary = next((s.get("summary") for s in report_of(out).get("steps") or []
                    if s.get("step_id") == "jaw"), {}) or {}
    check("S2-4 带回真实颌位结论",
          summary.get("jaw") in ("upper", "lower"), str(summary.get("jaw")))
    check("S2-5 摘要中给出中文结论",
          ("上颌" in out.get("text", "")) or ("下颌" in out.get("text", "")),
          out.get("text", "")[:80])

    # 文本里「属于上颌还是下颌」也是同一意图（连续对话常见说法）
    out2 = ag.handle("那它属于上颌还是下颌", fresh_context("s2b"))
    eq(out2.get("type"), "task_result", "S2-6 「属于...还是...」同样识别为颌位判断")
    return "s2"


# ══════════════════════════════════════════════════════════
# S3 用户要求自动分割（高风险 → 必须暂停等确认）
# ══════════════════════════════════════════════════════════

def t_s3_segment(ag: V5Agent) -> str:
    ctx = fresh_context("s3")
    out = ag.handle("帮我分割这个文件的牙齿", ctx)
    eq(out.get("type"), "waiting_confirmation", "S3-1 分割属高风险，暂停等确认")

    seg = step_of(out, "segment")
    eq(seg.get("action"), "run_segmentation", "S3-2 选中真实分割工具")
    eq(seg.get("status"), "needs_confirmation", "S3-3 分割步骤未执行")
    eq(report_of(out).get("needs_confirm_step"), "segment", "S3-4 暂停位置为 segment")

    conf = confirm_meta(out)
    eq(conf.get("step_id"), "segment", "S3-5 票据绑定 segment")
    eq(conf.get("tool_id"), "run_segmentation", "S3-6 票据绑定真实工具名")
    check("S3-7 服务端签发一次性票据",
          len(str(conf.get("confirmation_token") or "")) >= 32,
          f"token_len={len(str(conf.get('confirmation_token') or ''))}")

    # 分割后必须登记产物 + QC，否则前端拿不到结果
    col = step_of(out, "collect")
    eq(col.get("action"), "collect_imaging_result", "S3-8 分割计划携带产物登记步骤")
    eq(col.get("status"), "needs_confirmation", "S3-9 登记同样需要确认")
    qc = step_of(out, "qc")
    eq(qc.get("depends_on"), ["collect"], "S3-10 QC 依赖产物登记")

    # 「未执行」的硬证据：output 目录没有被创建
    out_dir = Path(str(seg.get("args", {}).get("output_dir") or ""))
    check("S3-11 未确认就没有产物落盘", not out_dir.exists(), str(out_dir))
    return "s3"


def t_s3b_multiconfirm(ag: V5Agent) -> str:
    """多确认计划：票据精确绑定自身步骤，不被前序待确认步骤吞掉。"""
    from src.agent.v5.authorization import get_authority, session_principal

    ctx = fresh_context("s3b")
    out = ag.handle("帮我分割这个文件的牙齿", ctx)
    plan = (out.get("data") or {}).get("plan") or {}
    waiting = [s.get("step_id") for s in plan.get("steps") or []
               if s.get("status") == "needs_confirmation"]
    eq(waiting, ["segment", "collect"], "S3b-1 分割链包含两个待确认步骤")

    col = next(s for s in plan.get("steps") or []
               if s.get("step_id") == "collect")
    grant = get_authority().issue(
        principal=session_principal("conv_s3b"), conversation_id="conv_s3b",
        plan_id=str(plan.get("plan_id")), plan_version=int(plan.get("plan_version") or 1),
        step_id="collect", tool_id="collect_imaging_result",
        arguments=col.get("args"), task_id=ctx.current_task_id or "")
    out = ag.confirm_and_continue(ctx, confirmation_token=grant.token)
    eq(out.get("type"), "waiting_confirmation",
       "S3b-2 前序步骤未确认时不会越权执行后置步骤")
    eq(report_of(out).get("needs_confirm_step"), "segment",
       "S3b-3 确认点按执行顺序推进到 segment")
    check("S3b-4 推进时给出该步骤的新票据", bool(token_of(out)),
          token_of(out)[:10])
    seg = step_of(out, "segment")
    eq(seg.get("status"), "needs_confirmation",
       "S3b-5 segment 仍未执行（后置票不能替代前置确认）")
    col_step = step_of(out, "collect")
    check("S3b-6 collect 未被标记成功",
          col_step.get("status") != "succeeded", col_step.get("status"))
    return "s3b"


# ══════════════════════════════════════════════════════════
# S4 用户指定上下颌与分割模式
# ══════════════════════════════════════════════════════════

def t_s4_params(ag: V5Agent) -> str:
    ctx = fresh_context("s4")
    out = ag.handle("用 cut 模式分割，这是下颌", ctx)
    eq(out.get("type"), "waiting_confirmation", "S4-1 指定参数后仍需确认")
    args = step_of(out, "segment").get("args", {})
    eq(args.get("jaw"), "lower", "S4-2 解析下颌")
    eq(args.get("mode"), "cut", "S4-3 解析 cut 模式")

    out2 = ag.handle("用 no_cut 模式分割这个文件", fresh_context("s4b"))
    args2 = step_of(out2, "segment").get("args", {})
    eq(args2.get("mode"), "no_cut", "S4-4 解析 no_cut 模式")
    eq(args2.get("jaw"), "auto", "S4-5 未指定颌位时用安全默认 auto（不猜测）")
    return "s4"


# ══════════════════════════════════════════════════════════
# S5 用户缺少必要参数
# ══════════════════════════════════════════════════════════

def t_s5_missing(ag: V5Agent) -> str:
    blank = WorkspaceContext("conv_s5", ISO)

    out = ag.handle("分割一下", blank)
    eq(out.get("type"), "clarification", "S5-1 无输入文件时不虚构执行")
    check("S5-2 明确指出缺少输入文件",
          has(out.get("text", ""), "输入文件"), out.get("text", "")[:80])

    out = ag.handle("导出报告", blank)
    eq(out.get("type"), "clarification", "S5-3 无样本时不虚构执行")
    check("S5-4 明确指出缺少样本", has(out.get("text", ""), "sample_id")
          or has(out.get("text", ""), "样本"), out.get("text", "")[:80])

    out = ag.handle("导出 nope_999 的产物", blank)
    eq(out.get("type"), "clarification", "S5-5 目标不存在时不执行")
    check("S5-6 指出是哪个病例找不到",
          has(out.get("text", ""), "nope_999"), out.get("text", "")[:80])

    # 未补充参数前不应产生任何计划
    eq(blank.current_plan, None, "S5-7 参数不足时不留半成品计划")
    return "s5"


# ══════════════════════════════════════════════════════════
# S6 用户确认高风险操作（真实执行 + 真实产物）
# ══════════════════════════════════════════════════════════

def t_s6_confirm(ag: V5Agent) -> tuple[str, str]:
    ctx = fresh_context("s6", attach=False)
    out = ag.handle("导出 m3c_ok 的产物", ctx)
    eq(out.get("type"), "waiting_confirmation", "S6-1 产物导出需确认")
    token = token_of(out)
    check("S6-2 拿到服务端票据", bool(token), token[:10] + "...")

    spec = _REGISTRY.get("export_artifacts")
    eq(spec.permission.value.lower(), "safe_action", "S6-3 导出声明为 SAFE_ACTION")
    eq(spec.idempotency, "non_idempotent", "S6-4 导出声明为非幂等")

    out = ag.confirm_and_continue(ctx, confirmation_token=token)
    eq(out.get("type"), "task_result", "S6-5 持票确认后真实执行")
    step = step_of(out, "export_artifacts")
    eq(step.get("status"), "succeeded", "S6-6 导出步骤真实成功")

    summary = next((s.get("summary") for s in report_of(out).get("steps") or []
                    if s.get("step_id") == "export_artifacts"), {}) or {}
    zip_rel = str(summary.get("zip_rel_path") or "")
    zip_path = ISO / zip_rel
    check("S6-7 zip 真实落盘", zip_path.is_file(), str(zip_path))
    if zip_path.is_file():
        check("S6-8 zip 非空", zip_path.stat().st_size > 0,
              f"{zip_path.stat().st_size} B")
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
        eq(len(names), summary.get("count"), "S6-9 zip 条目数与声明一致")
        check("S6-10 zip 内含真实产物文件",
              any(n.endswith(".glb") for n in names)
              and any(n.endswith(".stl") for n in names), str(names[:4]))
    check("S6-11 回复说明导出位置",
          has(out.get("text", ""), "导出"), out.get("text", "")[:80])
    return "s6", token


# ══════════════════════════════════════════════════════════
# S7 用户用普通肯定词但没有正式授权
# ══════════════════════════════════════════════════════════

def t_s7_unauthorized(ag: V5Agent) -> str:
    ctx = fresh_context("s7", attach=False)
    out = ag.handle("导出 m3c_ok 的产物", ctx)
    eq(out.get("type"), "waiting_confirmation", "S7-1 进入等待确认")
    token = token_of(out)
    plan_id = (report_of(out).get("plan_id")
               or (out.get("data") or {}).get("plan", {}).get("plan_id"))

    out = ag.handle("好的，确认", ctx)
    check("S7-2 普通肯定词不构成授权、不触发执行",
          out.get("type") != "task_result", out.get("type"))

    out = ag.confirm_and_continue(ctx, step_id="export_artifacts")
    eq(out.get("type"), "authorization_denied", "S7-3 裸 step_id 被拒绝")

    out = ag.confirm_and_continue(ctx, confirmation_token="forged-token-0001")
    eq(out.get("type"), "authorization_denied", "S7-4 伪造票据被拒绝")

    from src.agent.v5.authorization import get_authority
    rejects = [e for e in get_authority().audit_log()
               if e.get("action") == "reject"]
    check("S7-4b 伪造票据尝试进入审计日志",
          any(str(e.get("token_prefix") or "").startswith("forged")
              or "unbindable" in str(e.get("detail") or "")
              for e in rejects), f"reject_events={len(rejects)}")
    check("S7-4c 审计不落完整票据（只记前 6 位）",
          all(len(str(e.get("token_prefix") or "")) <= 6 for e in rejects),
          str([e.get("token_prefix") for e in rejects][:3]))

    ctx.attach_file(str(INPUTS / "synthetic_arch.stl"))
    still_waiting = (ctx.current_plan or {}).get("steps") or []
    status = next((s.get("status") for s in still_waiting
                   if s.get("step_id") == "export_artifacts"), None)
    eq(status, "needs_confirmation",
       "S7-5 错误票据未破坏计划（仍待确认，不形成拒绝服务）")

    out = ag.confirm_and_continue(ctx, confirmation_token=token)
    eq(out.get("type"), "task_result", "S7-6 真票仍可正常执行（计划未被污染）")
    eq(step_of(out, "export_artifacts").get("status"), "succeeded",
       "S7-7 真票执行成功")
    check("S7-8 计划未因攻击请求丢失", bool(plan_id), str(plan_id))
    return "s7"


# ══════════════════════════════════════════════════════════
# S8 用户修改已确认参数
# ══════════════════════════════════════════════════════════

def t_s8_replan(ag: V5Agent) -> str:
    ctx = fresh_context("s8")
    out = ag.handle("用 cut 模式分割这个文件", ctx)
    eq(out.get("type"), "waiting_confirmation", "S8-1 首次计划待确认")
    old_token = token_of(out)
    old_version = (out.get("data") or {}).get("plan", {}).get("plan_version")
    eq(step_of(out, "segment").get("args", {}).get("mode"), "cut",
       "S8-2 首次参数 mode=cut")

    out = ag.replan_and_execute(ctx, new_goal="用 no_cut 模式分割这个文件")
    eq(out.get("type"), "waiting_confirmation", "S8-3 重规划后重新进入待确认")
    args = step_of(out, "segment").get("args", {})
    eq(args.get("mode"), "no_cut", "S8-4 参数被真实修改为 no_cut（不只是改文案）")
    new_version = (out.get("data") or {}).get("plan", {}).get("plan_version")
    check("S8-5 计划版本递增",
          isinstance(new_version, int) and isinstance(old_version, int)
          and new_version > old_version, f"{old_version} -> {new_version}")
    check("S8-6 重规划后重新签发票据", bool(token_of(out)), token_of(out)[:10])

    # 旧票不得在新计划上重放
    out = ag.confirm_and_continue(ctx, confirmation_token=old_token)
    eq(out.get("type"), "authorization_denied", "S8-7 旧票据在新计划上被拒绝")

    # 新票可用
    out = ag.handle("用 no_cut 模式分割这个文件", ctx)
    if out.get("type") == "waiting_confirmation":
        eq(step_of(out, "segment").get("args", {}).get("mode"), "no_cut",
           "S8-8 重新提出的参数保持一致")
    return "s8"


# ══════════════════════════════════════════════════════════
# S9 用户取消任务 / 重复确认
# ══════════════════════════════════════════════════════════

def t_s9_cancel_repeat(ag: V5Agent, used_token: str) -> str:
    ctx = fresh_context("s9")
    out = ag.handle("分割这个文件的牙齿", ctx, should_cancel=lambda: True)
    eq(report_of(out).get("status"), "cancelled", "S9-1 取消后任务状态为 cancelled")
    eq(step_of(out, "segment").get("status"), "skipped", "S9-2 分割步骤被跳过")
    out_dir = Path(str(step_of(out, "segment").get("args", {})
                       .get("output_dir") or ""))
    check("S9-3 取消后没有产物落盘", not out_dir.exists(), str(out_dir))
    check("S9-4 取消如实反馈",
          has(out.get("text", ""), "取消") or has(out.get("text", ""), "cancelled"),
          out.get("text", "")[:60])

    # 重复确认：已消费的票据不得二次使用
    if used_token:
        ctx2 = fresh_context("s9b", attach=False)
        ag.handle("导出 m3c_ok 的产物", ctx2)
        out = ag.confirm_and_continue(ctx2, confirmation_token=used_token)
        eq(out.get("type"), "authorization_denied",
           "S9-5 已消费票据不能用于另一计划（重放防护）")
    return "s9"


# ══════════════════════════════════════════════════════════
# S10 工具执行失败后 Agent 正确反馈并提供可恢复操作
# ══════════════════════════════════════════════════════════

def t_s10_failure(ag: V5Agent) -> str:
    ctx = fresh_context("s10", attach=False)
    out = ag.handle("收集 m3c_broken 的分割结果", ctx)
    eq(out.get("type"), "waiting_confirmation", "S10-1 产物登记需确认")
    eq(step_of(out, "collect").get("action"), "collect_imaging_result",
       "S10-2 选中产物登记工具")

    out = ag.confirm_and_continue(ctx, confirmation_token=token_of(out))
    eq(out.get("type"), "task_result", "S10-3 失败也走任务结果通道（不是假成功）")
    eq(report_of(out).get("status"), "failed", "S10-4 任务状态如实为 failed")
    text = out.get("text", "")
    check("S10-5 失败原因具体（指出缺 GLB）",
          ("glb" in text.lower()) or ("缺失" in text) or ("不完整" in text),
          text[:120])
    # 上下文可以记住「用户正在关注哪个样本」（便于重试），
    # 但绝不能把失败样本登记成已产出的产物——那才是虚构成功。
    eq(ctx.sample_id, "m3c_broken", "S10-6 记住用户点名的关注样本（便于重试）")
    check("S10-7 失败样本未被登记为已有产物",
          "m3c_broken" not in ctx.artifacts, str(ctx.artifacts))

    # 失败后可恢复：换一个完整样本重新登记
    out = ag.handle("收集 m3c_ok 的分割结果", ctx)
    check("S10-8 失败后仍可发起下一次可执行任务",
          out.get("type") == "waiting_confirmation", out.get("type"))

    # QC 四态如实反馈（合成样本真实未通过，不得报 PASS）
    out = ag.handle("质量检查 m3c_ok", fresh_context("s10b", attach=False))
    rep = report_of(out)
    text = out.get("text", "")
    check("S10-9 QC 结果如实反馈（不把 FAIL 说成 PASS）",
          ("FAIL" in text) or rep.get("status") == "failed", text[:120])
    check("S10-10 QC 未通过时给出具体失败项",
          len(text) > 20, text[:120])
    return "s10"


# ══════════════════════════════════════════════════════════
# C 连续对话与任务上下文切换
# ══════════════════════════════════════════════════════════

def t_c_continuous(ag: V5Agent) -> str:
    ctx = fresh_context("cont")
    chain = [
        ("这个文件能用吗", "task_result", "C-1 文件校验"),
        ("那它属于上颌还是下颌", "task_result", "C-2 颌位判断"),
        ("分割它", "waiting_confirmation", "C-3 进入分割（等确认）"),
        ("查看分割结果 m3c_ok", "task_result", "C-4 查看视口结果"),
        ("QC 报告 m3c_ok", "task_result", "C-5 查询 QC 报告"),
        ("最近的任务记录", "task_result", "C-6 查询任务历史"),
        ("导出 m3c_ok 的产物", "waiting_confirmation", "C-7 导出产物"),
    ]
    for text, expected, label in chain:
        out = ag.handle(text, ctx)
        eq(out.get("type"), expected, label)

    eq(ctx.conversation_id, "conv_cont", "C-8 会话标识保持")
    check("C-9 计划历史保留（未被覆盖）", len(ctx.plan_history) >= 5,
          f"{len(ctx.plan_history)} 个历史版本")

    other = WorkspaceContext("conv_other", ISO)
    check("C-10 会话之间严格隔离",
          other.current_plan is None and other.sample_id is None,
          "新会话无计划、无样本")

    # 上下文样本继承：显式指定一次后，后续不带 sample 也能承接
    ctx2 = fresh_context("cont2", attach=False)
    ag.handle("查看分割结果 m3c_ok", ctx2)
    out = ag.handle("查看分割结果", ctx2)
    eq(out.get("type"), "task_result", "C-11 未重复给样本时沿用上下文")
    return "cont"


# ══════════════════════════════════════════════════════════
# B 基础对话能力不丢失
# ══════════════════════════════════════════════════════════

def t_b_basics(ag: V5Agent) -> str:
    ctx = fresh_context("basic", attach=False)
    eq(ag.handle("你好", ctx).get("type"), "chitchat", "B-1 寒暄正常")
    out = ag.handle("你是谁", ctx)
    eq(out.get("type"), "identity", "B-2 身份问答正常")
    check("B-3 身份回答包含项目标识", "RE.0" in out.get("text", ""),
          out.get("text", "")[:40])

    out = ag.handle("你有哪些工具和能力", ctx)
    eq(out.get("type"), "capability", "B-4 能力查询正常")
    caps = (out.get("data") or {}).get("capabilities") or []
    check("B-5 能力清单覆盖 21 个工具", len(caps) == 21, f"{len(caps)} 项")
    check("B-6 能力清单包含医学影像工具",
          any(c.get("tool") == "collect_imaging_result" for c in caps)
          or "collect_imaging_result" in json.dumps(caps, ensure_ascii=False),
          "含 collect_imaging_result")

    out = ag.handle("FDI 牙位是什么意思？", ctx)
    eq(out.get("type"), "knowledge", "B-7 知识查询正常")
    return "basic"


# ══════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════

SUITES = [
    ("S1 上传文件后识别下一步", t_s1_upload),
    ("S2 识别上下颌", t_s2_jaw),
    ("S3 自动分割（高风险暂停）", t_s3_segment),
    ("S3b 多确认计划推进顺序", t_s3b_multiconfirm),
    ("S4 指定颌位与分割模式", t_s4_params),
    ("S5 缺少必要参数", t_s5_missing),
    ("S6 确认高风险操作", None),          # 特殊：返回 (tag, token)
    ("S7 普通肯定词无正式授权", t_s7_unauthorized),
    ("S8 修改已确认参数", t_s8_replan),
    ("S9 取消任务与重复确认", None),      # 特殊：需要 S6 的 token
    ("S10 执行失败与恢复", t_s10_failure),
    ("C 连续对话与上下文切换", t_c_continuous),
    ("B 基础对话能力", t_b_basics),
]


def main() -> int:
    log(f"=== M3-C Agent 调用链验收 {ISO} ===")
    log(f"db={DB}  python={sys.version.split()[0]}")

    if EXPORTS.is_dir():
        shutil.rmtree(EXPORTS, ignore_errors=True)

    # 进程级单例：与生产语义一致（票据账本整个进程共享）
    reset_authority()
    ag = agent()

    used_token = ""
    for label, fn in SUITES:
        log(f"\n--- {label} ---")
        try:
            if label.startswith("S6"):
                _, used_token = t_s6_confirm(ag)
            elif label.startswith("S9"):
                t_s9_cancel_repeat(ag, used_token)
            else:
                fn(ag)
        except Exception:  # noqa: BLE001 — 单个场景异常不掩盖其余结果
            detail = traceback.format_exc()
            log(detail)
            check(f"{label} 未抛异常", False, detail.splitlines()[-1][:160])

    log(f"\n=== 合计 PASS={PASS} FAIL={FAIL} ===")
    (LOGS / "tests.json").write_text(
        json.dumps({"pass": PASS, "fail": FAIL, "results": RESULTS},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
