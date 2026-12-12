# -*- coding: utf-8 -*-
"""输入文件的路径与类型守卫（M4-A5，对应审计项 R-M3B-09）。

背景
----
V4 的 `_validate_input_path()` 只做 `Path(...).resolve()` + 扩展名校验，
**不限制路径在项目根内**。于是 `run_segmentation` / `check_mesh` /
`detect_jaw` 可以去读磁盘上任意 `.obj/.stl/.ply`；其中 `check_mesh`
当时连扩展名校验都没有，直接把客户端字符串交给了 `run_input_qc`。

为什么改在读边界
----------------
只在 Agent 参数解析层拦截是纸糊的：换一个调用入口（HTTP / CLI / 另一个
工具）约束就消失。真正不可绕过的地方是「文件被打开的那一刻」，所以本模块
的校验挂在三个真实读取点：

  - ``src/agent/qc.py::run_input_qc``（check_mesh 的实际读取者）
  - ``src/agent/tools/jaw_classifier.py::predict_file``（detect_jaw）
  - ``src/agent/backends/segmentation.py::SegmentationBackend.run``（分割）

十条要求的落点
--------------
1. 根白名单        ``InputPolicy.roots``；默认 = 项目根 + RE0_INPUT_ROOTS
2. 规范化          ``os.path.realpath`` 后再比较，符号链接与 ``..`` 一并折叠
3. 防 ``..``       解析后仍在根内才放行；Agent 策略额外直接拒绝含 ``..`` 的输入
4. 防 symlink 逃逸  realpath 展开后做包含性判定，越界单独报 ``input_symlink_escape``
5. 真实类型校验    读文件头判断 STL(ascii/binary)/PLY/OBJ，扩展名与内容不符即拒
6. TOCTOU          ``open_input()`` 只打开一次：先 open 拿 fd，再 fstat 比对
                   身份（st_dev/st_ino），所有内容都从这枚已校验的 fd 读
7. 三工具统一      qc / jaw / segmentation 共用本模块，错误码与语义一致
8. 不破坏合法输入  CLI 显式 ``unrestricted``（操作者自己敲的路径），并留审计
9. 结构化错误      ``PathGuardError.code/message/detail``，可直接映射到 ToolError
10. 用例            ``m4a_isolated/tests/test_a5_path_safety.py``
"""
from __future__ import annotations

import os
import stat
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO, Iterable

# 允许的网格扩展名。加新格式必须同时补 detect_mesh_format 的分支，
# 否则「扩展名对、内容不对」会被放行。
ALLOWED_SUFFIXES = frozenset({".obj", ".stl", ".ply"})

# 每个扩展名允许被识别成的内容形态
_SUFFIX_FORMATS = {
    ".stl": frozenset({"stl-ascii", "stl-binary"}),
    ".ply": frozenset({"ply"}),
    ".obj": frozenset({"obj"}),
}

_SNIFF_BYTES = 64 * 1024
_MAX_TRIANGLES = 50_000_000

# OBJ 的顶点行在前、面行在后，判格式必须看到文件尾部。读尾巴是常数代价，
# 与文件大小无关；只有「v/f 交错」这种非常规写法才退回顺序扫描。
_OBJ_TAIL_BYTES = 256 * 1024
_OBJ_SCAN_BUDGET = 32 * 1024 * 1024
_OBJ_LINE_OVERLAP = 256

# 环境变量：额外的允许读根（多个用 os.pathsep 分隔）；以及 CLI 显式放行开关
ENV_INPUT_ROOTS = "RE0_INPUT_ROOTS"
ENV_ALLOW_OUTSIDE = "RE0_ALLOW_OUTSIDE_INPUT"


class PathGuardError(ValueError):
    """路径或类型不满足策略。带机器可读的错误码，供工具层直接转 ToolError。"""

    def __init__(self, code: str, message: str,
                 detail: dict[str, Any] | None = None) -> None:
        self.code = str(code)
        self.message = str(message)
        self.detail = dict(detail or {})
        super().__init__(f"{self.code}: {self.message}")

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message,
                "detail": dict(self.detail)}


# ══════════════════════════════════════════════════════════════
# 策略
# ══════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class InputPolicy:
    """读取策略：允许哪些根、是否放行根外路径、是否拒绝 ``..``。

    ``roots`` 必须已经是规范化后的绝对路径（见 ``normalize_root``）。
    ``unrestricted=True`` 只在 CLI/运维显式放行时使用——它是「操作者自己
    在命令行敲的路径」，与「模型从对话里提取的路径」不是同一种信任来源。
    """

    roots: tuple[Path, ...] = ()
    unrestricted: bool = False
    reject_dotdot: bool = True
    suffixes: frozenset[str] = ALLOWED_SUFFIXES
    label: str = "agent"

    # ---- 构造 ----
    @classmethod
    def for_project(cls, root: str | Path, *,
                    extra_roots: Iterable[str | Path] | None = None,
                    label: str = "agent") -> "InputPolicy":
        roots = [normalize_root(root)]
        roots.extend(normalize_root(r) for r in (extra_roots or ()))
        return cls(roots=tuple(dict.fromkeys(roots)), label=label)

    @classmethod
    def unrestricted_policy(cls, *, label: str = "cli") -> "InputPolicy":
        return cls(roots=(), unrestricted=True, reject_dotdot=False,
                   label=label)

    # ---- 查询 ----
    def allows(self, path: Path) -> bool:
        if self.unrestricted:
            return True
        return any(_is_within(path, root) for root in self.roots)

    def describe(self) -> dict[str, Any]:
        return {"roots": [str(r) for r in self.roots],
                "unrestricted": self.unrestricted,
                "reject_dotdot": self.reject_dotdot,
                "suffixes": sorted(self.suffixes),
                "label": self.label}


def normalize_root(root: str | Path) -> Path:
    """根路径规范化：展开 ~、转绝对、折叠 ``..`` 与符号链接。"""
    return Path(os.path.realpath(os.path.abspath(
        os.path.expanduser(str(root)))))


def _env_roots(environ: dict[str, str] | None = None) -> list[Path]:
    raw = (environ if environ is not None else os.environ).get(
        ENV_INPUT_ROOTS, "")
    return [normalize_root(part) for part in str(raw).split(os.pathsep)
            if part.strip()]


def policy_from_env(root: str | Path, *,
                    environ: dict[str, str] | None = None,
                    label: str = "agent") -> InputPolicy:
    """默认策略：项目根 + ``RE0_INPUT_ROOTS``；``RE0_ALLOW_OUTSIDE_INPUT=1`` 放行。

    放行开关是给单机 CLI / 运维用的，它不让 Agent 受益：Agent 侧调用点
    直接构造 ``InputPolicy.for_project()``，不读这个开关。
    """
    env = environ if environ is not None else os.environ
    if str(env.get(ENV_ALLOW_OUTSIDE, "")).strip() in ("1", "true", "yes"):
        return InputPolicy.unrestricted_policy(label=f"{label}:env-allowed")
    return InputPolicy.for_project(root, extra_roots=_env_roots(env),
                                   label=label)


def _is_within(child: Path, root: Path) -> bool:
    """规范化后的包含性判定（Windows 大小写不敏感）。"""
    c = os.path.normcase(str(child))
    r = os.path.normcase(str(root))
    if c == r:
        return True
    return c.startswith(r.rstrip("\\/") + os.sep)


def _first_link_like(path: Path) -> Path | None:
    """从 path 往上找第一个「类链接」组件（符号链接或 Windows 目录联接）。

    只看最终组件是不够的：``root/dirlink/secret.stl`` 的链接在中间那一段，
    最终组件只是个普通文件。
    """
    current = Path(os.path.abspath(str(path)))
    for _ in range(64):          # 防御性上限，避免异常路径导致死循环
        if _is_link_like(current):
            return current
        parent = current.parent
        if parent == current:
            return None
        current = parent
    return None


# Windows 的目录联接（junction）不是符号链接：``os.path.islink`` 对它
# 返回 False，但 ``os.path.realpath`` 会解析出真实目标。为了让报错说得准
# （是「链接逃逸」还是「普通越界」），这里补一个「类链接」判定。
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def _is_link_like(path: Path) -> bool:
    try:
        if os.path.islink(path):
            return True
    except OSError:
        return False
    if os.name != "nt":
        return False
    try:
        info = os.lstat(path)
    except OSError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & _FILE_ATTRIBUTE_REPARSE_POINT)


# ══════════════════════════════════════════════════════════════
# 真实文件类型
# ══════════════════════════════════════════════════════════════

def _looks_binary_stl(head: bytes, size: int) -> bool:
    """二进制 STL：80 字节头 + uint32 三角形数，且文件长度精确吻合。

    只信长度自洽的二进制 STL——这样把一个 PE 文件改名成 .stl 不会被
    「头 80 字节随便读」蒙混过关。
    """
    if size < 84 or len(head) < 84:
        return False
    (count,) = struct.unpack("<I", head[80:84])
    if count == 0 or count > _MAX_TRIANGLES:
        return False
    return 84 + 50 * count == size


def _obj_lines(blob: bytes) -> tuple[bool, bool]:
    """在文本块里找 OBJ 的顶点行 / 面行，返回 ``(has_v, has_f)``。

    只看行首标记：``v x y z`` 与 ``f a b c``。二进制内容优先当「不是 OBJ」
    处理——前 1KB 出现 NUL 直接判否，别让随机二进制凑巧撞上 "f "。
    """
    try:
        text = blob.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        try:
            text = blob.decode("latin-1")
        except Exception:  # noqa: BLE001
            return False, False
    if "\x00" in text[:1024]:
        return False, False
    has_v = has_f = False
    for line in text.splitlines():
        stripped = line.lstrip()
        if not has_v and stripped.startswith("v "):
            has_v = True
        elif not has_f and stripped.startswith("f "):
            has_f = True
        if has_v and has_f:
            break
    return has_v, has_f


def _looks_obj(head: bytes, handle: BinaryIO | None = None,
               size: int = 0, budget: int = _OBJ_SCAN_BUDGET) -> bool:
    """OBJ 是文本：需要同时出现顶点行与面行。

    只看开头一小段是不够的：``v`` 行在前、``f`` 行在后，一行 ``v x y z``
    约 30 字节，两千个顶点就吃满 64KB，而真实牙颌网格动辄数万顶点——按
    「前 64KB 里必须同时有 v 和 f」判定，合法的大 OBJ 会被判成「内容不是
    网格」，与「不破坏合法输入」冲突。

    所以分三级判定：
    1. 头部已同时有 v/f → 是 OBJ；
    2. 头部有 v、文件比头部大 → 读**尾部**找 f（常数代价，与大小无关）；
    3. 以上都不中（v/f 交错的非常规写法）→ 在 ``budget`` 内顺序续扫。

    第 3 级的 ``budget`` 是硬上限：不能为了认格式把一个 GB 的文件读完。
    """
    has_v, has_f = _obj_lines(head)
    if has_v and has_f:
        return True
    if handle is None:
        return False

    if has_v and size > len(head):
        try:
            handle.seek(max(len(head), size - _OBJ_TAIL_BYTES))
            tail = handle.read(_OBJ_TAIL_BYTES)
            handle.seek(len(head))
        except OSError:
            return False
        if _obj_lines(tail)[1]:
            return True

    # 兜底：顺序续扫。块之间留一点重叠，避免行被切在块边界上漏判。
    overlap = head[-_OBJ_LINE_OVERLAP:]
    scanned = len(head)
    while scanned < budget:
        chunk = handle.read(1024 * 1024)
        if not chunk:
            return False
        scanned += len(chunk)
        got_v, got_f = _obj_lines(overlap + chunk)
        if got_f:
            return True
        overlap = chunk[-_OBJ_LINE_OVERLAP:]
    return False


def detect_mesh_format(head: bytes, size: int,
                       handle: BinaryIO | None = None) -> str | None:
    """按内容判断网格格式；判断不出返回 None（视为内容不可信）。

    ``handle`` 可选：给了就能对大 OBJ 继续往后扫（见 ``_looks_obj``）。
    """
    if not head:
        return None
    if head[:3] == b"ply" or head[:3] == b"PLY":
        return "ply"
    lowered = head[:1024].lower()
    if lowered.startswith(b"solid"):
        window = head[:_SNIFF_BYTES].lower()
        if b"facet" in window or b"endsolid" in window:
            return "stl-ascii"
        # 历史遗留：二进制 STL 的头也可能以 "solid" 开头
        return "stl-binary" if _looks_binary_stl(head, size) else None
    if _looks_binary_stl(head, size):
        return "stl-binary"
    if _looks_obj(head, handle, size):
        return "obj"
    return None


# ══════════════════════════════════════════════════════════════
# 校验结果
# ══════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class VerifiedInput:
    """已通过校验的输入。

    ``identity`` 是**打开文件后** fstat 得到的 (st_dev, st_ino)。之后
    ``open()`` 会重新比对它：文件在校验与读取之间被换掉时报
    ``input_changed_during_check``，而不是把攻击者换进来的内容读进内存。
    """

    path: Path
    size: int
    fmt: str
    identity: tuple[int, int]
    policy_label: str = "agent"
    notes: tuple[str, ...] = field(default_factory=tuple)

    def open(self) -> BinaryIO:
        """以已验证的身份重新打开；身份不符即拒绝。"""
        try:
            handle = open(self.path, "rb")
        except OSError as exc:
            raise PathGuardError(
                "input_unreadable", f"无法打开输入文件：{exc}",
                {"path": str(self.path)}) from exc
        try:
            st = os.fstat(handle.fileno())
        except OSError as exc:  # noqa: BLE001
            handle.close()
            raise PathGuardError(
                "input_unreadable", f"无法读取文件元信息：{exc}",
                {"path": str(self.path)}) from exc
        if (st.st_dev, st.st_ino) != self.identity:
            handle.close()
            raise PathGuardError(
                "input_changed_during_check",
                "输入文件在校验与读取之间被替换，已拒绝读取",
                {"path": str(self.path),
                 "expected": list(self.identity),
                 "actual": [st.st_dev, st.st_ino]})
        return handle

    def to_dict(self) -> dict[str, Any]:
        return {"path": str(self.path), "size": self.size, "format": self.fmt,
                "policy": self.policy_label, "notes": list(self.notes)}


def resolve_input(raw: str | Path, *, policy: InputPolicy,
                 base: str | Path | None = None,
                 suffixes: frozenset[str] | None = None) -> VerifiedInput:
    """把外部输入解析成 ``VerifiedInput``；任何一步不过都抛 ``PathGuardError``。

    校验顺序刻意从「最便宜的字符串检查」到「必须真正打开文件」：
    越界的路径在打开之前就被挡住，不会因为校验去碰不该碰的文件。
    """
    allowed_suffixes = ALLOWED_SUFFIXES if suffixes is None else suffixes
    text = str(raw or "").strip()
    if not text:
        raise PathGuardError("input_path_empty", "输入路径为空")

    if "\x00" in text:
        raise PathGuardError("input_path_invalid", "输入路径含空字节",
                             {"input": text[:200]})

    # 3. 防 ..：Agent 策略直接拒绝含上跳段的输入。
    #    理由不是「解析后会越界」——那由包含性判定兜底——而是
    #    「模型没有理由生成 ../，出现就说明输入不可信」。
    if policy.reject_dotdot and ".." in Path(text).parts:
        raise PathGuardError(
            "input_path_escape", "输入路径含上跳段（..），已拒绝",
            {"input": text[:200]})

    candidate = Path(os.path.expanduser(text))
    if not candidate.is_absolute():
        root = Path(base) if base is not None else Path.cwd()
        candidate = Path(root) / candidate

    # 2. 规范化：realpath 折叠 ..、符号链接/junction 与大小写差异。
    #    链接逃逸的识别放在包含性判定里做（那时才知道是否越界），
    #    免得为了一次「可能不是链接」的检查去 lstat 整条路径。
    try:
        real = Path(os.path.realpath(candidate))
    except OSError as exc:
        raise PathGuardError(
            "input_path_invalid", f"路径无法规范化：{exc}",
            {"input": text[:200]}) from exc

    # 1. 根白名单
    if not policy.allows(real):
        # 报错要能区分「路径写错了」与「有人在用链接把读取引到根外」：
        # 前者是用户输入问题，后者是攻击行为，处置方式不同。
        link = _first_link_like(candidate)
        if link is not None:
            raise PathGuardError(
                "input_symlink_escape",
                "链接（符号链接/目录联接）指向允许根之外，已拒绝",
                {"input": text[:200], "link": str(link),
                 "target": str(real),
                 "roots": [str(r) for r in policy.roots]})
        raise PathGuardError(
            "input_outside_root", "输入路径不在允许的根目录内",
            {"input": text[:200], "resolved": str(real),
             "roots": [str(r) for r in policy.roots]})

    # 存在性与「是不是普通文件」
    try:
        info = os.stat(real)
    except FileNotFoundError as exc:
        raise PathGuardError(
            "input_not_found", f"输入文件不存在：{real}",
            {"resolved": str(real)}) from exc
    except OSError as exc:
        raise PathGuardError(
            "input_unreadable", f"无法读取输入文件：{exc}",
            {"resolved": str(real)}) from exc

    if not stat.S_ISREG(info.st_mode):
        raise PathGuardError(
            "input_not_regular_file",
            "输入必须是普通文件（目录/设备/FIFO 一律拒绝）",
            {"resolved": str(real),
             "mode": oct(stat.S_IMODE(info.st_mode))})

    suffix = real.suffix.lower()
    if suffix not in allowed_suffixes:
        raise PathGuardError(
            "invalid_input_format",
            f"不支持的格式：{suffix or '（无扩展名）'}；允许 "
            f"{', '.join(sorted(allowed_suffixes))}",
            {"resolved": str(real), "suffix": suffix})

    # 6. TOCTOU：打开一次，之后所有判断都基于这枚 fd
    notes: list[str] = []
    try:
        with open(real, "rb") as handle:
            fd_stat = os.fstat(handle.fileno())
            if (fd_stat.st_dev, fd_stat.st_ino) != (info.st_dev, info.st_ino):
                raise PathGuardError(
                    "input_changed_during_check",
                    "输入文件在校验过程中被替换，已拒绝读取",
                    {"resolved": str(real)})

            if fd_stat.st_size == 0:
                # 空文件先单独报——报「内容不是 STL」虽然也对，但不如直说「文件为空」
                raise PathGuardError(
                    "input_empty", "输入文件为空", {"resolved": str(real)})

            head = handle.read(_SNIFF_BYTES)
            # 5. 真实类型校验：扩展名说了不算，文件头说了才算。
            # 这里必须仍持有句柄：OBJ 的面行在文件尾部，要读尾巴才能判
            # 定（见 _looks_obj）。判定全程在这枚 fd 上完成，不再按路径
            # 二次打开，否则等于把 TOCTOU 窗口又开回来。
            fmt = detect_mesh_format(head, fd_stat.st_size, handle)
    except PathGuardError:
        raise
    except OSError as exc:
        raise PathGuardError(
            "input_unreadable", f"无法读取文件内容：{exc}",
            {"resolved": str(real)}) from exc

    expected = _SUFFIX_FORMATS.get(suffix)
    if fmt is None:
        raise PathGuardError(
            "input_type_mismatch",
            f"文件内容不是可识别的网格（扩展名为 {suffix}）",
            {"resolved": str(real), "head_hex": head[:16].hex()})
    if expected is not None and fmt not in expected:
        raise PathGuardError(
            "input_type_mismatch",
            f"扩展名 {suffix} 与实际内容 {fmt} 不符",
            {"resolved": str(real), "detected": fmt,
             "expected": sorted(expected)})

    # 空文件 / 退化文件在这里就拦下，别让下游把「解析失败」当成 QC 结论
    if fmt.startswith("stl") and fd_stat.st_size < 84:
        notes.append("STL 小于 84 字节，可能已损坏")

    return VerifiedInput(
        path=real, size=int(fd_stat.st_size), fmt=fmt,
        identity=(int(fd_stat.st_dev), int(fd_stat.st_ino)),
        policy_label=policy.label, notes=tuple(notes))


def open_input(raw: str | Path, *, policy: InputPolicy,
               base: str | Path | None = None,
               suffixes: frozenset[str] | None = None
               ) -> tuple[BinaryIO, VerifiedInput]:
    """一步到位：校验并返回**已打开**的句柄 + 校验结果。

    需要从流里解析的调用方（trimesh 支持文件对象）应该用这个而不是
    ``resolve_input`` + 自己 open——后者多一次按路径打开，把 TOCTOU
    窗口又打开了。
    """
    verified = resolve_input(raw, policy=policy, base=base,
                             suffixes=suffixes)
    return verified.open(), verified
