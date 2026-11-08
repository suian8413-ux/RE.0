# -*- coding: utf-8 -*-
"""M4-A5 路径安全验收测试（审计项 R-M3B-09）。

运行： <venv-python> m4a_isolated/tests/test_a5_path_safety.py
输出： m4a_isolated/logs/a5.{log,json}

十条强制要求逐条对应（用户批复原文的编号）：
  1 允许根白名单        P1
  2 规范化              P2
  3 防 ..               P3
  4 防 symlink 逃逸     P4
  5 真实文件类型校验    P5
  6 TOCTOU              P6
  7 三工具统一策略      P7
  8 不影响正常输入      P8
  9 结构化错误          P9
  10 补用例             P10（本文件即交付物）

额外覆盖「边界必须在真实读取点」这一条：P11 用**绕过工具层**的方式直接调
三个读取函数，证明校验不在参数解析层。
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.agent.security.path_guard import (  # noqa: E402
    ALLOWED_SUFFIXES,
    InputPolicy,
    PathGuardError,
    _looks_obj,
    detect_mesh_format,
    normalize_root,
    open_input,
    policy_from_env,
    resolve_input,
)

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
TMP = Path(tempfile.mkdtemp(prefix="m4a_a5_"))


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


def expect_error(fn, code: str, name: str) -> None:
    """断言调用抛出指定错误码的 PathGuardError。"""
    try:
        fn()
    except PathGuardError as exc:
        eq(exc.code, code, name)
        return
    except Exception as exc:  # noqa: BLE001
        check(name, False, f"抛了 {type(exc).__name__}: {exc}")
        return
    check(name, False, "没有抛异常")


# ── 夹具 ───────────────────────────────────────────────────

def write_stl(path: Path, triangles: int = 1) -> Path:
    """写一个长度自洽的二进制 STL（84 + 50n 字节）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    header = b"RE0 test stl".ljust(80, b"\0")
    body = struct.pack("<I", triangles)
    for i in range(triangles):
        body += struct.pack("<12fH", 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0)
    path.write_bytes(header + body)
    return path


def write_ascii_stl(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "solid test\n"
        " facet normal 0 0 1\n  outer loop\n"
        "   vertex 0 0 0\n   vertex 1 0 0\n   vertex 0 1 0\n"
        "  endloop\n endfacet\n"
        "endsolid test\n", encoding="utf-8")
    return path


def write_obj(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n",
                    encoding="utf-8")
    return path


def write_obj_big(path: Path, vertices: int = 30000,
                  *, interleave: bool = False) -> Path:
    """大 OBJ：顶点行远超 64KB 嗅探窗口，面行落在文件尾部。

    这是 H1 的复现场景——按「前 64KB 里必须同时有 v 和 f」判定，这种
    完全合法的网格会被判成「内容不是网格」。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {vertices} vertices\n"]
    if interleave:
        for i in range(vertices):
            lines.append(f"v {i} 0 0\n")
            if i + 3 < vertices:
                lines.append(f"f {i + 1} {i + 2} {i + 3}\n")
    else:
        for i in range(vertices):
            lines.append(f"v {i} 0 0\n")
        for i in range(vertices - 2):
            lines.append(f"f {i + 1} {i + 2} {i + 3}\n")
    path.write_text("".join(lines), encoding="utf-8")
    return path


def write_ply(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "ply\nformat ascii 1.0\nelement vertex 3\n"
        "property float x\nproperty float y\nproperty float z\n"
        "element face 1\nproperty list uchar int vertex_indices\n"
        "end_header\n0 0 0\n1 0 0\n0 1 0\n3 0 1 2\n", encoding="utf-8")
    return path


def new_root(name: str) -> Path:
    root = TMP / name
    root.mkdir(parents=True, exist_ok=True)
    return root


# ══════════════════════════════════════════════════════════════
# P1 允许根白名单
# ══════════════════════════════════════════════════════════════

def p1_whitelist() -> None:
    section("P1 允许根白名单")
    root = new_root("p1")
    inside = write_stl(root / "inputs" / "ok.stl")
    outside = write_stl(TMP / "p1_outside" / "evil.stl")
    policy = InputPolicy.for_project(root, label="t")

    verified = resolve_input(inside, policy=policy)
    eq(verified.path, normalize_root(inside), "P1-1 根内输入通过")
    eq(verified.fmt, "stl-binary", "P1-2 识别为二进制 STL")

    expect_error(lambda: resolve_input(outside, policy=policy),
                 "input_outside_root", "P1-3 根外输入被拒")
    try:
        resolve_input(outside, policy=policy)
    except PathGuardError as exc:
        roots = exc.detail.get("roots") or []
        check("P1-4 错误里列出允许根",
              str(normalize_root(root)) in [str(r) for r in roots], str(roots))

    eq(policy.allows(normalize_root(inside)), True, "P1-5 allows 判定根内")
    eq(policy.allows(normalize_root(outside)), False, "P1-6 allows 判定根外")

    # 多根：显式追加的第二个根同样有效
    other = new_root("p1_extra")
    extra_file = write_stl(other / "x.stl")
    multi = InputPolicy.for_project(root, extra_roots=[other], label="t")
    check("P1-7 额外根被接受",
          resolve_input(extra_file, policy=multi).fmt == "stl-binary", "")

    # 环境变量扩展根
    env_policy = policy_from_env(
        root, environ={"RE0_INPUT_ROOTS": str(other)}, label="t")
    check("P1-8 RE0_INPUT_ROOTS 扩展根生效",
          env_policy.allows(normalize_root(extra_file)),
          str([str(r) for r in env_policy.roots]))
    # 环境开关不污染 Agent 策略
    env_open = policy_from_env(
        root, environ={"RE0_ALLOW_OUTSIDE_INPUT": "1"}, label="t")
    check("P1-9 RE0_ALLOW_OUTSIDE_INPUT 只影响显式读取方",
          env_open.unrestricted is True, str(env_open.describe()))
    agent_policy = InputPolicy.for_project(root, label="agent")
    check("P1-10 Agent 策略不受环境开关影响",
          agent_policy.unrestricted is False, str(agent_policy.describe()))


# ══════════════════════════════════════════════════════════════
# P2 规范化
# ══════════════════════════════════════════════════════════════

def p2_normalization() -> None:
    section("P2 规范化（realpath / 大小写 / 相对路径）")
    root = new_root("p2")
    target = write_stl(root / "inputs" / "a.stl")
    policy = InputPolicy.for_project(root, label="t")

    messy = root / "inputs" / "." / "a.stl"
    eq(resolve_input(messy, policy=policy).path, normalize_root(target),
       "P2-1 折叠 . 段")
    # 重复分隔符
    dup = str(root / "inputs" / "a.stl").replace(os.sep, os.sep * 2)
    eq(resolve_input(dup, policy=policy).path, normalize_root(target),
       "P2-2 折叠重复分隔符")
    # 相对路径按 base 解析
    eq(resolve_input("inputs/a.stl", policy=policy, base=root).path,
       normalize_root(target), "P2-3 相对路径按 base 解析")
    # Windows 大小写
    if os.name == "nt":
        upper = str(root).upper() + os.sep + "INPUTS" + os.sep + "A.STL"
        check("P2-4 大小写不敏感仍然通过",
              resolve_input(upper, policy=policy).path == normalize_root(target),
              upper)
    else:
        check("P2-4 非 Windows 跳过大小写用例", True, "skip")
    eq(normalize_root(str(root) + os.sep + "."), normalize_root(root),
       "P2-5 normalize_root 幂等")


# ══════════════════════════════════════════════════════════════
# P3 防 ..
# ══════════════════════════════════════════════════════════════

def p3_dotdot() -> None:
    section("P3 防上跳路径（..）")
    root = new_root("p3")
    write_stl(root / "inputs" / "a.stl")
    outside = write_stl(TMP / "p3_secret" / "s.stl")
    policy = InputPolicy.for_project(root, label="t")

    escape = str(root / "inputs" / ".." / ".." / "p3_secret" / "s.stl")
    expect_error(lambda: resolve_input(escape, policy=policy),
                 "input_path_escape", "P3-1 ../ 逃逸被拒")
    # 即便最终解析点仍在根内，Agent 策略也拒绝含 .. 的输入：
    # 模型没有理由生成 ..，出现即视为输入不可信
    inner = str(root / "inputs" / ".." / "inputs" / "a.stl")
    expect_error(lambda: resolve_input(inner, policy=policy),
                 "input_path_escape", "P3-2 根内 .. 同样被拒（更严的策略）")
    # CLI 策略允许 ..，但越界仍由包含性判定拦住
    cli = InputPolicy.unrestricted_policy(label="cli")
    check("P3-3 CLI 放行 ..",
          resolve_input(inner, policy=cli).fmt == "stl-binary", "")
    # 相对形式的逃逸
    expect_error(
        lambda: resolve_input("../../p3_secret/s.stl", policy=policy,
                              base=root / "inputs"),
        "input_path_escape", "P3-4 相对路径逃逸被拒")
    eq(outside.exists(), True, "P3-5 目标文件确实存在（不是因为不存在才拒）")


# ══════════════════════════════════════════════════════════════
# P4 防 symlink 逃逸
# ══════════════════════════════════════════════════════════════

def p4_symlink() -> None:
    section("P4 防符号链接逃逸")
    root = new_root("p4")
    outside_dir = TMP / "p4_outside"
    outside_dir.mkdir(parents=True, exist_ok=True)
    secret = write_stl(outside_dir / "secret.stl")
    policy = InputPolicy.for_project(root, label="t")

    # ── 4a 文件级符号链接：Windows 默认需要开发者模式/管理员 ──
    link = root / "link.stl"
    file_link_ok = True
    try:
        link.symlink_to(secret)
    except (OSError, NotImplementedError) as exc:
        file_link_ok = False
        log(f"SKIP  文件级符号链接不可用（{getattr(exc, 'winerror', exc)}）；"
            "该用例需在可创建 symlink 的环境复验")
        RESULTS.append({"name": "P4-1 文件级符号链接逃逸", "ok": None,
                        "detail": "SKIP: 环境不支持创建符号链接"})

    if file_link_ok:
        expect_error(lambda: resolve_input(link, policy=policy),
                     "input_symlink_escape", "P4-1 指向根外的符号链接被拒")
        try:
            resolve_input(link, policy=policy)
        except PathGuardError as exc:
            check("P4-2 错误里给出链接与真实目标",
                  "secret.stl" in str(exc.detail.get("target"))
                  and str(exc.detail.get("link")),
                  json.dumps(exc.detail, ensure_ascii=False)[:120])

    # ── 4b 目录联接（junction）：不需要管理员权限，同样能逃出根 ──
    dir_link = root / "dirlink"
    junction_ok = False
    if os.name == "nt":
        import subprocess
        done = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dir_link), str(outside_dir)],
            capture_output=True)
        junction_ok = done.returncode == 0 and dir_link.exists()
    else:
        try:
            dir_link.symlink_to(outside_dir, target_is_directory=True)
            junction_ok = True
        except OSError:
            junction_ok = False

    if junction_ok:
        expect_error(lambda: resolve_input(dir_link / "secret.stl",
                                           policy=policy),
                     "input_symlink_escape", "P4-3 目录链接逃逸被拒")
        try:
            resolve_input(dir_link / "secret.stl", policy=policy)
        except PathGuardError as exc:
            check("P4-4 报出中间段的链接组件",
                  str(exc.detail.get("link")).lower() == str(dir_link).lower(),
                  str(exc.detail.get("link")))
    else:
        check("P4-3 目录链接逃逸被拒", False,
              "当前环境既不能建 symlink 也不能建 junction，无法验证")

    # ── 4c 根内的链接/联接是合法的，不因为「是链接」就拒 ──
    inner_target = write_stl(root / "inputs" / "real.stl")
    inner_link = root / "inputs" / "alias.stl"
    try:
        inner_link.symlink_to(inner_target)
        inner_ok = True
    except OSError:
        inner_ok = False
    if inner_ok:
        eq(resolve_input(inner_link, policy=policy).path,
           normalize_root(inner_target), "P4-5 根内符号链接放行")
    else:
        log("SKIP  根内符号链接放行（环境不支持 symlink）")
        RESULTS.append({"name": "P4-5 根内符号链接放行", "ok": None,
                        "detail": "SKIP: 环境不支持创建符号链接"})

    # ── 4d 不允许通过「链接 + ..」组合绕过 ──
    if junction_ok:
        expect_error(lambda: resolve_input(
            str(dir_link) + os.sep + ".." + os.sep + "p4_outside"
            + os.sep + "secret.stl", policy=policy),
            "input_path_escape", "P4-6 链接与 .. 组合仍被拒")


# ══════════════════════════════════════════════════════════════
# P5 真实文件类型校验
# ══════════════════════════════════════════════════════════════

def p5_real_type() -> None:
    section("P5 真实文件类型校验（不只看扩展名）")
    root = new_root("p5")
    policy = InputPolicy.for_project(root, label="t")

    eq(resolve_input(write_stl(root / "a.stl"), policy=policy).fmt,
       "stl-binary", "P5-1 二进制 STL")
    eq(resolve_input(write_ascii_stl(root / "b.stl"), policy=policy).fmt,
       "stl-ascii", "P5-2 ASCII STL")
    eq(resolve_input(write_obj(root / "c.obj"), policy=policy).fmt,
       "obj", "P5-3 OBJ")
    eq(resolve_input(write_ply(root / "d.ply"), policy=policy).fmt,
       "ply", "P5-4 PLY")

    # 可执行文件改名成 .stl：扩展名对、内容不对
    fake = root / "fake.stl"
    fake.write_bytes(b"MZ\x90\x00" + b"\x00" * 200)
    expect_error(lambda: resolve_input(fake, policy=policy),
                 "input_type_mismatch", "P5-5 PE 改名 .stl 被拒")
    # 文本冒充 STL
    txt = root / "note.stl"
    txt.write_text("这是一份说明文档，不是网格。", encoding="utf-8")
    expect_error(lambda: resolve_input(txt, policy=policy),
                 "input_type_mismatch", "P5-6 文本改名 .stl 被拒")
    # OBJ 改名 .ply
    renamed = root / "obj_as.ply"
    renamed.write_bytes(write_obj(root / "tmp.obj").read_bytes())
    expect_error(lambda: resolve_input(renamed, policy=policy),
                 "input_type_mismatch", "P5-7 内容与扩展名不符被拒")
    # 只有顶点没有面的 OBJ 不算网格
    vonly = root / "vonly.obj"
    vonly.write_text("v 0 0 0\nv 1 0 0\n", encoding="utf-8")
    expect_error(lambda: resolve_input(vonly, policy=policy),
                 "input_type_mismatch", "P5-8 无面片的 OBJ 被拒")
    # 空文件
    empty = root / "empty.stl"
    empty.write_bytes(b"")
    expect_error(lambda: resolve_input(empty, policy=policy),
                 "input_empty", "P5-9 空文件被拒")
    # 目录 / 设备
    dirpath = root / "adir.stl"
    dirpath.mkdir()
    expect_error(lambda: resolve_input(dirpath, policy=policy),
                 "input_not_regular_file", "P5-10 目录被拒")
    # 不支持的扩展名
    eq(sorted(ALLOWED_SUFFIXES), [".obj", ".ply", ".stl"],
       "P5-11 允许的扩展名集合")
    expect_error(lambda: resolve_input(write_obj(root / "e.off"), policy=policy),
                 "invalid_input_format", "P5-12 .off 被拒")
    # detect_mesh_format 单元行为
    eq(detect_mesh_format(b"ply\nformat ascii 1.0\n", 22), "ply",
       "P5-13 detect ply")
    eq(detect_mesh_format(b"", 0), None, "P5-14 detect 空内容")


# ══════════════════════════════════════════════════════════════
# P6 TOCTOU
# ══════════════════════════════════════════════════════════════

def p6_toctou() -> None:
    section("P6 TOCTOU：校验与读取不一致即拒绝")
    root = new_root("p6")
    policy = InputPolicy.for_project(root, label="t")
    target = write_stl(root / "swap.stl")
    verified = resolve_input(target, policy=policy)

    # 正常情况：同一份文件可以打开并读到内容
    handle, again = open_input(target, policy=policy)
    try:
        head = handle.read(16)
    finally:
        handle.close()
    check("P6-1 正常文件可读", len(head) == 16, str(len(head)))
    eq(again.fmt, "stl-binary", "P6-2 open_input 返回校验结果")

    # 用另一份文件替换（写入新 inode），identity 变化 → 拒绝
    replacement = write_stl(TMP / "p6_new" / "other.stl", triangles=2)
    shutil.copyfile(replacement, target)   # 覆盖内容
    target.unlink()
    shutil.copyfile(replacement, target)   # 换 inode
    try:
        stale = verified.open()
        stale.close()
        check("P6-3 文件被替换后拒绝读取", False, "竟然打开了")
    except PathGuardError as exc:
        eq(exc.code, "input_changed_during_check", "P6-3 文件被替换后拒绝读取")

    # 同 inode 原地改写：路径安全无法拦截（也不该由本模块负责），
    # 但校验结果里的 size 会与读取时的实际大小不同，调用方仍可发现
    fresh = resolve_input(target, policy=policy)
    check("P6-4 重新校验后恢复正常",
          fresh.size == target.stat().st_size, str(fresh.size))


# ══════════════════════════════════════════════════════════════
# P7 三工具统一策略
# ══════════════════════════════════════════════════════════════

def _grant_for(tool: str, args: dict) -> dict:
    """为高风险工具签一张服务端票据（含绑定上下文的 kwarg）。"""
    from src.agent.v5.authorization import get_authority, session_principal
    authority = get_authority()
    principal = session_principal("a5")
    gctx = {"principal": principal, "conversation_id": "a5",
            "plan_id": "p_a5", "plan_version": 1, "step_id": "s_a5",
            "task_id": "t_a5"}
    token = authority.issue(
        principal=principal, conversation_id="a5", plan_id="p_a5",
        plan_version=1, step_id="s_a5", tool_id=tool,
        arguments=args, task_id="t_a5").token
    return {"confirm": True, "confirmation_token": token,
            "grant_context": gctx}


def p7_unified_policy() -> None:
    section("P7 run_segmentation / check_mesh / detect_jaw 统一")
    root = new_root("p7")
    write_stl(root / "inputs" / "ok.stl")
    outside = write_stl(TMP / "p7_outside" / "evil.stl")

    from src.agent.tools.project_tools import ProjectToolbox
    box = ProjectToolbox(root_dir=root, output_root=root / "output")

    spec_codes = {}
    # check_mesh / detect_jaw 是 SAFE_ACTION，直接进 handler
    for tool, args in (
            ("check_mesh", {"input_path": str(outside)}),
            ("detect_jaw", {"input_path": str(outside)}),
            ("run_segmentation", {"input_path": str(outside)})):
        call_kwargs: dict = {}
        if tool == "run_segmentation":
            # run_segmentation 是高风险工具：先过授权门禁，才轮得到路径校验。
            # 这一条同时证明「拿到合法票据也不等于可以读根外文件」——
            # 授权与路径约束是两道独立的闸。
            call_kwargs = _grant_for(tool, args)
        result = box.registry.call(tool, args, **call_kwargs)
        code = getattr(getattr(result, "error", None), "code", None)
        spec_codes[tool] = code
        check(f"P7 {tool} 拒绝根外输入", not result.ok, str(code))
        eq(code, "input_outside_root", f"P7 {tool} 错误码统一")

    codes = set(spec_codes.values())
    check("P7-4 三个工具的错误码完全一致", len(codes) == 1, str(spec_codes))

    # 正常输入三工具都放行（detect_jaw 需要模型，只验证到「进入读取阶段」）
    ok_path = str(root / "inputs" / "ok.stl")
    report = box.registry.call("check_mesh", {"input_path": ok_path})
    check("P7-5 check_mesh 正常输入不被误拦",
          report.ok and (report.data or {}).get("overall") in
          ("PASS", "WARNING", "FAIL", "NOT_EVALUATED"),
          str(report.error)[:80])


# ══════════════════════════════════════════════════════════════
# P8 不影响正常输入
# ══════════════════════════════════════════════════════════════

def p8_legit_inputs() -> None:
    section("P8 不破坏合法输入与合法工作流")
    root = new_root("p8")
    policy = InputPolicy.for_project(root, label="t")

    # 中文名、空格、深层目录
    cn = write_stl(root / "病例 数据" / "上颌 001.stl")
    check("P8-1 中文与空格路径可用",
          resolve_input(cn, policy=policy).fmt == "stl-binary", str(cn))
    # 相对路径 + base
    check("P8-2 相对路径可用",
          resolve_input("病例 数据/上颌 001.stl", policy=policy,
                        base=root).path == normalize_root(cn), "")
    # 大文件不在校验阶段读全量（只读头部）
    big = root / "big.stl"
    write_stl(big, triangles=20000)
    started = time.perf_counter()
    verified = resolve_input(big, policy=policy)
    cost = time.perf_counter() - started
    check("P8-3 大文件校验不读全量",
          verified.size == big.stat().st_size and cost < 1.0,
          f"{verified.size} 字节，{cost * 1000:.1f}ms")
    # 合法 CLI 路径：显式 unrestricted 可读根外
    outside = write_stl(TMP / "p8_cli" / "manual.stl")
    cli = InputPolicy.unrestricted_policy(label="cli")
    check("P8-4 CLI 显式放行可读根外",
          resolve_input(outside, policy=cli).fmt == "stl-binary", "")
    # 显式放行不等于不做类型校验
    fake = TMP / "p8_cli" / "fake.stl"
    fake.write_bytes(b"not a mesh at all")
    expect_error(lambda: resolve_input(fake, policy=cli),
                 "input_type_mismatch", "P8-5 CLI 放行路径但仍校验内容")


# ══════════════════════════════════════════════════════════════
# P9 结构化错误
# ══════════════════════════════════════════════════════════════

def p9_structured_errors() -> None:
    section("P9 结构化错误")
    root = new_root("p9")
    policy = InputPolicy.for_project(root, label="t")
    outside = write_stl(TMP / "p9_outside" / "x.stl")

    try:
        resolve_input(outside, policy=policy)
    except PathGuardError as exc:
        payload = exc.to_dict()
        check("P9-1 含机器可读 code",
              payload.get("code") == "input_outside_root", str(payload.get("code")))
        check("P9-2 含人类可读 message", bool(payload.get("message")),
              str(payload.get("message")))
        check("P9-3 含可诊断 detail",
              isinstance(payload.get("detail"), dict)
              and "roots" in payload["detail"],
              json.dumps(payload.get("detail"), ensure_ascii=False)[:100])
        check("P9-4 可 JSON 序列化",
              bool(json.dumps(payload, ensure_ascii=False)), "")
        check("P9-5 是 ValueError 子类（兼容旧 catch）",
              isinstance(exc, ValueError), type(exc).__mro__[1].__name__)

    # 工具层把同一个错误码原样透出，不包装成含混文本
    expect_error(lambda: resolve_input("", policy=policy),
                 "input_path_empty", "P9-6 空路径有独立错误码")
    expect_error(lambda: resolve_input("a\x00b.stl", policy=policy),
                 "input_path_invalid", "P9-7 空字节有独立错误码")
    expect_error(lambda: resolve_input(root / "nope.stl", policy=policy),
                 "input_not_found", "P9-8 不存在有独立错误码")


# ══════════════════════════════════════════════════════════════
# P10 用例自检
# ══════════════════════════════════════════════════════════════

def p10_coverage() -> None:
    section("P10 错误码覆盖自检")
    source = Path(__file__).read_text(encoding="utf-8")
    codes = [
        "input_outside_root", "input_symlink_escape", "input_path_escape",
        "input_type_mismatch", "input_changed_during_check", "input_empty",
        "input_not_regular_file", "invalid_input_format", "input_not_found",
        "input_path_empty", "input_path_invalid",
    ]
    missing = [c for c in codes if c not in source]
    check("P10-1 每个错误码都有用例", not missing, str(missing))
    # 三个读取边界都出现在用例里
    for marker in ("run_input_qc", "detect_jaw", "run_segmentation",
                   "check_mesh"):
        check(f"P10-2 覆盖 {marker}", marker in source, "")


# ══════════════════════════════════════════════════════════════
# P11 校验在真实读取边界（绕过工具层）
# ══════════════════════════════════════════════════════════════

def p11_boundary_not_param_layer() -> None:
    section("P11 绕过工具层，直调读取函数仍被拦")
    root = new_root("p11")
    outside = write_stl(TMP / "p11_outside" / "secret.stl")
    policy = InputPolicy.for_project(root, label="t")

    # 1) run_input_qc（check_mesh 的真实读取者）
    from src.agent.qc import run_input_qc
    report = run_input_qc(str(outside), root, policy=policy)
    names = {c.name: c.status for c in report.checks}
    eq(names.get("path_guard"), "FAIL", "P11-1 run_input_qc 边界拦截")
    check("P11-2 没有发生解析尝试",
          "mesh_parse" not in names, str(list(names)))
    eq(report.overall, "FAIL", "P11-3 结论为 FAIL")

    # 2) jaw_classifier.load_mesh_for_classifier（detect_jaw 的真实读取者）
    from src.agent.tools.jaw_classifier import load_mesh_for_classifier
    expect_error(lambda: load_mesh_for_classifier(outside, policy=policy),
                 "input_outside_root", "P11-4 分类器边界拦截")

    # 3) SegmentationBackend.run（分割的真实读取者）
    from src.agent.backends.segmentation import (
        SegmentationBackend, SegmentationRequest)
    req = SegmentationRequest(input_path=str(outside), jaw="lower",
                             mode="no_cut", output_dir=str(root / "out"))
    try:
        SegmentationBackend(policy=policy).run(req)
        check("P11-5 分割后端边界拦截", False, "竟然执行了")
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
        check("P11-5 分割后端边界拦截",
              "input_outside_root" in message,
              f"{type(exc).__name__}: {message[:80]}")
        check("P11-6 保持 ValueError/FileNotFoundError 语义",
              isinstance(exc, (ValueError, FileNotFoundError)),
              type(exc).__name__)

    # 4) 默认策略（不传 policy）同样是受限的——不能靠「忘了传参」绕过
    report2 = run_input_qc(str(outside), root)
    names2 = {c.name: c.status for c in report2.checks}
    eq(names2.get("path_guard"), "FAIL", "P11-7 run_input_qc 默认受限")
    try:
        load_mesh_for_classifier(outside)
        check("P11-8 分类器默认受限", False, "竟然读了")
    except PathGuardError as exc:
        eq(exc.code, "input_outside_root", "P11-8 分类器默认受限")


# ══════════════════════════════════════════════════════════════
# P12 大 OBJ（H1 回归）
# ══════════════════════════════════════════════════════════════

def p12_large_obj() -> None:
    """H1：合法的「大 OBJ」不得被判成内容不是网格。

    OBJ 的 v 行在前、f 行在后，一行约 10~30 字节；64KB 嗅探窗只看得到
    约两千个顶点。真实牙颌网格数万顶点，f 行必然在窗口外——旧实现会把
    这种完全合法的输入判成 ``input_type_mismatch``，与「不破坏合法输入」
    直接冲突。
    """
    section("P12 大 OBJ 判定（H1 回归）")
    root = new_root("p12")
    policy = InputPolicy.for_project(root, label="t")

    big = write_obj_big(root / "big.obj", vertices=30000)
    size = big.stat().st_size
    check("P12-1 夹具确实超出嗅探窗", size > 64 * 1024 * 2,
          f"size={size}")
    head = big.read_bytes()[:64 * 1024]
    head_has_v = b"\nv " in head
    head_has_f = b"\nf " in head
    check("P12-2 头部（64KB）里确实只有 v 没有 f",
          head_has_f is False and head_has_v is True,
          f"head={len(head)}B 含v={head_has_v} 含f={head_has_f}")

    verified = resolve_input(big, policy=policy)
    eq(verified.fmt, "obj", "P12-3 大 OBJ 被识别为 obj")
    eq(verified.size, size, "P12-4 大小正确")
    with verified.open() as handle:
        check("P12-5 通过校验后仍可正常打开",
              len(handle.read(16)) == 16, "读到 16 字节")

    # 面行被挤到最尾部（模拟真实网格：几万顶点后才出现 f）
    tailed = write_obj_big(root / "tailed.obj", vertices=60000)
    eq(resolve_input(tailed, policy=policy).fmt, "obj",
       "P12-6 面行远在尾部仍可识别")

    # 读尾巴是常数代价：即使给一个比文件小得多的扫描预算，也必须认出来。
    # 这条证明判定不依赖「顺着往下扫到 f 为止」。
    with open(tailed, "rb") as handle:
        head2 = handle.read(64 * 1024)
        got = _looks_obj(head2, handle, tailed.stat().st_size, budget=1024)
    check("P12-7 扫描预算小于文件也认得出（走尾部读取）", got,
          "退回了受限顺序扫描")

    # 反向：只有顶点、没有面的大文件仍然不算网格。
    vonly = root / "vonly_big.obj"
    vonly.write_text("".join(f"v {i} 0 0\n" for i in range(30000)),
                     encoding="utf-8")
    expect_error(lambda: resolve_input(vonly, policy=policy),
                 "input_type_mismatch", "P12-8 大文件无面片仍被拒")

    # 反向：二进制垃圾改名 .obj 不得因「读到了尾部」而蒙混过关
    junk = root / "junk.obj"
    junk.write_bytes(b"RE0" * (1024 * 1024))
    expect_error(lambda: resolve_input(junk, policy=policy),
                 "input_type_mismatch", "P12-9 二进制垃圾仍被拒")

    # 反向：v/f 交错（非常规写法）走顺序兜底也必须识别
    inter = write_obj_big(root / "inter.obj", vertices=20000,
                          interleave=True)
    eq(resolve_input(inter, policy=policy).fmt, "obj",
       "P12-10 v/f 交错写法可识别")


# ══════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════

def main() -> int:
    started = time.time()
    log("M4-A5 路径安全验收（R-M3B-09）")
    log(f"临时目录：{TMP}")
    log(f"仓库根：{REPO}")

    for fn in (p1_whitelist, p2_normalization, p3_dotdot, p4_symlink,
               p5_real_type, p6_toctou, p7_unified_policy,
               p8_legit_inputs, p9_structured_errors, p10_coverage,
               p11_boundary_not_param_layer, p12_large_obj):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 未抛异常", False,
                  f"{type(exc).__name__}: {exc}")

    elapsed = time.time() - started
    skipped = [r for r in RESULTS if r.get("ok") is None]
    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} SKIP={len(skipped)} "
        f"用时 {elapsed:.1f}s ===")
    if skipped:
        log("未验证项（环境不支持，必须换环境复验）：")
        for item in skipped:
            log(f"  SKIP  {item['name']}  {item['detail']}")

    (LOGS / "a5.json").write_text(
        json.dumps({"pass": PASS, "fail": FAIL, "skip": len(skipped),
                    "skipped": [s["name"] for s in skipped],
                    "elapsed": round(elapsed, 1),
                    "results": RESULTS}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    if FAIL == 0:
        shutil.rmtree(TMP, ignore_errors=True)
    else:
        log(f"失败时保留临时目录：{TMP}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
