# -*- coding: utf-8 -*-
"""V5 Phase 2-A：意图与目标理解（规则驱动）。

区分九类意图（总授权书 §2-A）：
  identity/chitchat（普通问答与身份）、knowledge_query、capability_query、
  model_inspect、jaw_classify、segmentation、qc、export、workflow，
以及信息不足时的 clarification。
M3-C 扩展：validate_input / imaging_result / artifact_query / qc_report /
  task_status / imaging_collect / restoration。
M3-E 扩展：dental_analysis（缺牙/全链路/跨距/修复几何建议，只读）；
  missing_analysis（七态证据链缺牙分析，写报告）；
  restoration_status / restoration_record / restoration_plan（修复记录与方案）；
  dental_workflow（牙科多工具组合：分析 + 记录/方案）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# 与 planner 保持一致的样本/文件识别
_SAMPLE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{4,}")
_FILE_RE = re.compile(r"([\w./\\-]+\.(?:obj|stl|ply))", re.IGNORECASE)

IDENTITY = "identity"
CHITCHAT = "chitchat"
KNOWLEDGE = "knowledge_query"
CAPABILITY = "capability_query"
MODEL_INSPECT = "model_inspect"
JAW_CLASSIFY = "jaw_classify"
SEGMENTATION = "segmentation"
QC = "qc"
EXPORT = "export"
WORKFLOW = "workflow"
CLARIFICATION = "clarification"
# ---- M3-C 新增（§5.2 十五类意图中此前无落点的部分） ----
VALIDATE_INPUT = "validate_input"      # 文件校验（格式/大小/几何/哈希）
IMAGING_RESULT = "imaging_result"      # 查询分割结果（viewport manifest）
ARTIFACT_QUERY = "artifact_query"      # 查询单牙产物列表
QC_REPORT = "qc_report"                # 查询持久化 QC 报告（≠ 即时 QC）
TASK_STATUS = "task_status"            # 任务状态 / 历史任务
COLLECT = "imaging_collect"            # 登记已存在的分割产物（≠ 执行分割）
RESTORATION = "restoration"            # 牙齿修复：CAD/检测器未接入，诚实直答
# ---- M3-E 新增：牙科只读分析（缺牙 / 跨距 / 修复几何建议） ----
# 与 RESTORATION 的区别：本意图只做**只读**几何分析（已有分割产物），
# 不写任何记录、不生成修复体设计，因此无需确认票据。
DENTAL_ANALYSIS = "dental_analysis"
# 七态证据链缺牙分析：会落盘报告（output/<sample>/missing/），需确认票据。
# 与 DENTAL_ANALYSIS 的区别：后者复用已分割产物做只读几何聚合（dental_case_pipeline）。
MISSING_ANALYSIS = "missing_analysis"
# 修复记录/方案（人工记录通道，不产生 CAD 结论）
RESTORATION_STATUS = "restoration_status"
RESTORATION_RECORD = "restoration_record"
RESTORATION_PLAN = "restoration_plan"
# 牙科多工具组合（例如：缺牙分析 + 修复现状/方案）
DENTAL_WORKFLOW = "dental_workflow"

_IDENTITY_PAT = re.compile(r"你是谁|你叫什么|介绍一下自己|你能做什么|自我介绍")
_GREETING_PAT = re.compile(r"^(你好|您好|hi|hello|嗨|早上好|晚上好)[\s！!。.~]*$", re.IGNORECASE)
_CAPABILITY_PAT = re.compile(
    r"(有哪些|有什么|哪些|什么)(工具|功能|能力)|工具列表|能力列表"
    r"|能(做|处理|执行|用)(什么|哪些)|可以帮我(做|处理)什么|你会(什么|做什么)")
_KNOWLEDGE_PAT = re.compile(r"文档|指南|说明|怎么用|使用方法|是什么意思|FDI|文献|手册")
# 文件校验：只匹配校验语义，避免吃掉「检查模型信息」（属 model_inspect）
_VALIDATE_PAT = re.compile(
    r"校验|验证|检查文件|文件检查|输入检查"
    r"|(文件|网格|模型|输入|这个文件).*(是否可用|能不能用|能用吗|可用吗"
    r"|可以用吗|能否使用|是否合法|格式|有没有问题|合不合格|能不能读)", re.IGNORECASE)
# 任务状态 / 历史任务
_TASK_STATUS_PAT = re.compile(
    r"任务(状态|进度|列表|历史|记录)|执行(状态|进度|到哪|记录)"
    r"|跑到哪|做到哪|进度如何|历史任务|之前的任务", re.IGNORECASE)
# QC 报告（持久化）——必须先于 _QC_PAT 判定，否则会被「质量检查」吞掉
_QC_REPORT_PAT = re.compile(
    r"(qc|质检|质量|检查)\s*(报告|详情|明细|结果详情)"
    r"|(报告|详情).*(qc|质检|质量)", re.IGNORECASE)
_QC_PAT = re.compile(r"(检查|核查|质检|qc|质量)\s*(一下|结果|质量)?", re.IGNORECASE)
# 强质量词：出现即判 QC，即使同时命中「检查…病例/模型」这类检视措辞
_QC_STRONG_PAT = re.compile(r"质检|质量|qc|核查", re.IGNORECASE)
_EXPORT_PAT = re.compile(r"(导出|打包|下载).*(zip|报告|结果)|export", re.IGNORECASE)
# 产物导出（artifact 粒度）
_EXPORT_ARTIFACT_PAT = re.compile(
    r"(导出|下载|打包).*(产物|artifact|单牙|牙齿文件|模型文件)"
    r"|(产物|artifact).*(导出|下载|打包)", re.IGNORECASE)
# 产物查询
_ARTIFACT_PAT = re.compile(
    r"(有哪些|查看|列出|查询|显示|看看).*(产物|artifact|单牙文件|牙齿文件)"
    r"|产物列表|artifact\s*list|单牙产物", re.IGNORECASE)
# 分割结果 / 三维结果
_RESULT_PAT = re.compile(
    r"(分割|三维|3d)\s*(结果|模型|产物)"
    r"|(查看|加载|打开|显示|看看).*(结果|视口|viewport|manifest)"
    r"|viewport|manifest|三维视口", re.IGNORECASE)
_SEGMENT_PAT = re.compile(r"分割|segment|切分牙齿|分牙", re.IGNORECASE)
# 分割"请求"动词（排除"分割质量/分割结果/分割产物"这类质检宾语）
_SEGMENT_REQUEST_PAT = re.compile(
    r"分割(?!质量|结果|产物)|segment(?! quality| result)|切分牙齿|分牙",
    re.IGNORECASE)
_JAW_PAT = re.compile(
    r"(上颌|下颌|上牙|下牙|jaw).*(判断|识别|分类)"
    r"|判断.*(上颌|下颌)"
    r"|(属于|哪个|哪种|还是).*(上颌|下颌)"
    r"|(上颌|下颌).*(还是|属于|哪个|吗)",
    re.IGNORECASE)
# 产物登记（collect）：把已存在的分割产物登记进产物库并生成视口 manifest
_COLLECT_PAT = re.compile(
    r"收集.*(结果|产物|分割)|登记.*(结果|产物|分割)|采集.*(结果|产物)"
    r"|归档.*(结果|产物)|collect\b", re.IGNORECASE)
_INSPECT_PAT = re.compile(r"(查看|检查|读取|看看).*(信息|manifest|病例|模型|牙数)|(病例|模型)信息", re.IGNORECASE)
# 牙齿修复（RESTORATION）：CAD/检测器未接入——确定性诚实答复（不进模型循环）
_RESTORATION_PAT = re.compile(
    r"补牙|牙冠|牙桥|固定桥|种植|义齿|修复体|嵌体|贴面"
    r"|修复方案|修复设计|做修复|牙齿修复")
# 牙科只读分析（M3-E）：缺牙判断 / 全链路 / 跨距 / 修复几何建议。
# 刻意只收**分析语义**的强词，避免吃掉既有的分割/质检/导出/检视措辞：
#   - 不含「检查」「查看」这类泛化动词（那属 model_inspect / QC）；
#   - 不含「修复方案」「补牙」这类 CAD 语义（那属 RESTORATION 的诚实直答）。
_DENTAL_ANALYSIS_PAT = re.compile(
    r"缺牙|缺失牙|牙齿缺失|无牙区|缺牙分析"
    r"|全链路|全流程检查|全流程分析"
    r"|可用跨度|跨度|邻牙倾斜"
    r"|修复几何|几何规划|修复建议",
    re.IGNORECASE)
# 七态证据链缺牙分析（写报告）：只有**明确的“分析/检测/报告”语义**才走这条，
# 避免把「有没有缺牙」这种只读问答也拖进需要确认票据的写动作。
_MISSING_ANALYSIS_PAT = re.compile(
    r"缺牙(分析|检测|评估)|(分析|检测|评估).*(缺牙|缺失牙|牙齿缺失)"
    r"|(生成|保存|输出|导出).*(缺牙|缺失牙).*(报告|分析)"
    r"|七态|证据链.*缺牙",
    re.IGNORECASE)
# 修复现状/记录查询（只读）
_RESTORATION_STATUS_PAT = re.compile(
    r"(修复|补牙|牙位).*(现状|记录|清单|历史|状态|情况|哪些牙)"
    r"|修复记录|补牙需求清单|查看.*修复(现状|记录|情况)",
    re.IGNORECASE)
# 修复方案记录单生成（写动作，需确认）
_RESTORATION_PLAN_PAT = re.compile(
    r"(生成|输出|整理|汇总|出).*(修复方案|方案记录单|修复记录单)"
    r"|修复方案记录单|生成.*修复方案",
    re.IGNORECASE)
# 修复记录写入（写动作，需确认）
_RESTORATION_RECORD_PAT = re.compile(
    r"(记录|登记|写入|录入|标记).*(修复|补牙|牙位)",
    re.IGNORECASE)
# 多工具组合的连接词（“缺牙 + 修复现状”“分析后生成方案”）
_DENTAL_SEQUENCE_PAT = re.compile(
    r"并|然后|再|同时|一起|以及|和|并且", re.IGNORECASE)

# ── 牙科参数抽取（只从显式标注中取，不从病例号里猜 FDI）────────────
_FDI_PAT = re.compile(
    r"(?:牙位|fdi)[^0-9]{0,8}([1-4][1-8])(?![0-9])"
    r"|(?<![0-9])([1-4][1-8])\s*(?:号牙|牙位)",
    re.IGNORECASE)
_RESTORATION_TYPE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"嵌体|高嵌体", re.IGNORECASE), "INLAY_ONLAY"),
    (re.compile(r"牙冠|全冠|冠修复", re.IGNORECASE), "CROWN"),
    (re.compile(r"固定桥|桥体|牙桥", re.IGNORECASE), "BRIDGE"),
    (re.compile(r"种植", re.IGNORECASE), "IMPLANT"),
    (re.compile(r"贴面", re.IGNORECASE), "OTHER"),
    (re.compile(r"充填|补牙|树脂", re.IGNORECASE), "FILLING"),
    (re.compile(r"原生牙|天然牙", re.IGNORECASE), "NATURAL"),
)
_NEED_STATUS_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"已治疗|已完成|已补|已修复", re.IGNORECASE), "TREATED"),
    (re.compile(r"已确认|确认需要|需要补牙|需要修复|确认需", re.IGNORECASE),
     "CONFIRMED_NEED"),
    (re.compile(r"疑似|待检查|待评估", re.IGNORECASE), "SUSPECTED_NEED"),
    (re.compile(r"无需|暂不需要|没有需求|暂无需求", re.IGNORECASE), "NONE"),
    (re.compile(r"无法判断|无法评估", re.IGNORECASE), "CANNOT_ASSESS"),
)


@dataclass
class Intent:
    kind: str
    confidence: float
    goal: str = ""
    sample_id: str | None = None
    input_path: str | None = None
    missing: list[str] = field(default_factory=list)
    raw: str = ""
    # M3-C：分割参数（None 表示未在文本中指定，由规划器用安全默认值）
    jaw: str | None = None
    mode: str | None = None
    # M3-C：导出粒度（"artifacts" 产物 zip / "report" 病例报告 zip）
    export_kind: str | None = None
    # M3-E：牙科多工具组合的执行序列（pipeline/missing_analysis/
    # restoration_status/restoration_record/restoration_plan）。
    dental_ops: list[str] = field(default_factory=list)
    # M3-E：修复记录写入的显式参数（只从用户原话抽取，缺一即澄清）。
    fdi: int | None = None
    restoration_type: str | None = None
    need_status: str | None = None

    @property
    def is_task(self) -> bool:
        return self.kind in (MODEL_INSPECT, JAW_CLASSIFY, SEGMENTATION,
                             QC, EXPORT, WORKFLOW, VALIDATE_INPUT,
                             IMAGING_RESULT, ARTIFACT_QUERY, QC_REPORT,
                             TASK_STATUS, COLLECT, DENTAL_ANALYSIS,
                             MISSING_ANALYSIS, RESTORATION_STATUS,
                             RESTORATION_RECORD, RESTORATION_PLAN,
                             DENTAL_WORKFLOW)


def _detect_jaw(text: str) -> str | None:
    """从文本解析上下颌；未明确指定返回 None（不猜）。

    2026-11-17 修复（多病例验证发现的真实缺陷）：合并指称「上下颌」
    含子串「下颌」，旧正则先匹配 `下颌|下牙|lower` 就误判为 lower，
    导致上颌病例按 lower 模型+lower 标注跑（CrownInputError: 标注数
    != 顶点数）。合并指称/两者并提时返回 None（不猜，走 jaw=auto）。
    """
    # 合并指称先排除：「上下颌 / 上、下颌 / 上/下颌 / 上下牙」等
    if re.search(r"上下颌|上下牙|上.{0,2}下颌|上.{0,2}下牙", text):
        return None
    if re.search(r"下颌|下牙|下半口|lower", text, re.IGNORECASE):
        return "lower"
    if re.search(r"上颌|上牙|上半口|upper", text, re.IGNORECASE):
        return "upper"
    if re.search(r"自动.*(判|识别|判断|检测)|auto", text, re.IGNORECASE):
        return "auto"
    return None


def _detect_mode(text: str) -> str | None:
    """从文本解析分割模式；未明确指定返回 None。"""
    if re.search(r"不切割|不切|无切割|no[_ -]?cut", text, re.IGNORECASE):
        return "no_cut"
    if re.search(r"切割|cut", text, re.IGNORECASE):
        return "cut"
    if re.search(r"自动模式|auto", text, re.IGNORECASE):
        return "auto"
    return None


def _detect_fdi(text: str) -> int | None:
    """从显式牙位标注中取 FDI；取不到返回 None（绝不从病例号猜）。"""
    match = _FDI_PAT.search(text or "")
    if not match:
        return None
    value = next((g for g in match.groups() if g), None)
    if value is None:
        return None
    fdi = int(value)
    if 11 <= fdi <= 48 and 1 <= fdi % 10 <= 8:
        return fdi
    return None


def _detect_restoration_type(text: str) -> str | None:
    """修复体类型（RestorationType 值）；无显式词返回 None。"""
    for pattern, value in _RESTORATION_TYPE_PATTERNS:
        if pattern.search(text or ""):
            return value
    return None


def _detect_need_status(text: str) -> str | None:
    """补牙需求状态（NeedStatus 值）；无显式词返回 None（不默认）。"""
    for pattern, value in _NEED_STATUS_PATTERNS:
        if pattern.search(text or ""):
            return value
    return None


def _restoration_record_missing(sample: str | None, fdi: int | None,
                                rtype: str | None,
                                need: str | None) -> list[str]:
    """修复记录写入缺什么就报什么（不替用户补医学事实）。"""
    missing: list[str] = []
    if not sample:
        missing.append("sample_id（病例目录）")
    if fdi is None:
        missing.append("牙位 FDI（例如“牙位 36”）")
    if rtype is None:
        missing.append("修复体类型（充填/牙冠/嵌体/桥/种植等）")
    if need is None:
        missing.append("补牙需求状态（如“已确认需要补牙/已治疗/疑似/无需”）")
    return missing


def _detect_sample(text: str, root: Path) -> str | None:
    out_root = root / "output"
    if not out_root.is_dir():
        return None
    for token in sorted(set(_SAMPLE_RE.findall(text)), key=len, reverse=True):
        token = token.strip(".,!?;:，。？")
        if len(token) < 5 or token.lower() in ("output", "agent"):
            continue
        if (out_root / token).is_dir():
            return token
    return None


def _suspected_sample_hint(text: str, root: Path) -> str | None:
    """文本里像病例名、但 output/ 下并不存在的目标。

    目的：用户说「导出 nope_999 的产物」时，不能只回一句「信息不足」——
    要明确指出是哪个病例找不到，否则用户会以为是自己没给名字。
    """
    out_root = root / "output"
    known = {p.name for p in out_root.iterdir()} if out_root.is_dir() else set()
    for token in sorted(set(_SAMPLE_RE.findall(text)), key=len, reverse=True):
        token = token.strip(".,!?;:，。？")
        if len(token) < 5 or token.lower() in ("output", "agent", "samples"):
            continue
        if token in known:
            continue
        if re.search(r"[A-Za-z]", token) and ("_" in token
                                              or re.search(r"\d", token)):
            return f"未找到病例 {token}（output/ 下没有该目录）"
    return None


def classify(text: str, root_dir: str | Path,
             context_files: list[str] | None = None) -> Intent:
    """规则意图分类。context_files 为当前会话已上传文件路径。"""
    raw = (text or "").strip()
    low = raw.lower()
    root = Path(root_dir)

    sample = _detect_sample(raw, root)
    file_match = _FILE_RE.search(raw)
    input_path = file_match.group(1) if file_match else None
    if not input_path and context_files:
        # 上下文中的最近文件（2-B Context Manager 语义）
        input_path = context_files[-1]

    if _IDENTITY_PAT.search(raw):
        return Intent(IDENTITY, 0.95, goal=raw, raw=raw)
    if _GREETING_PAT.match(low):
        return Intent(CHITCHAT, 0.9, goal=raw, raw=raw)
    if _CAPABILITY_PAT.search(raw):
        return Intent(CAPABILITY, 0.85, goal=raw, sample_id=sample, raw=raw)
    if _KNOWLEDGE_PAT.search(raw):
        return Intent(KNOWLEDGE, 0.8, goal=raw, sample_id=sample, raw=raw)

    # ── 牙科（M3-E）：只读分析 / 缺牙报告 / 修复记录与方案 ─────────
    # 顺序说明：必须早于 RESTORATION（"缺牙和修复方案"应做几何分析而不是
    # 被 CAD 未接入的直答吞掉），也必须早于 QC/INSPECT（"检查…缺牙"里
    # 「检查」属泛化动词，真正的意图是缺牙分析）。
    # 参数只从用户原话显式抽取；抽不到就进 missing → 上层澄清（不猜）。
    dental_pipeline = bool(_DENTAL_ANALYSIS_PAT.search(raw))
    missing_analysis = bool(_MISSING_ANALYSIS_PAT.search(raw))
    rest_status = bool(_RESTORATION_STATUS_PAT.search(raw))
    rest_plan = bool(_RESTORATION_PLAN_PAT.search(raw))
    rest_record = bool(_RESTORATION_RECORD_PAT.search(raw))

    if any((dental_pipeline, missing_analysis, rest_status,
            rest_plan, rest_record)):
        ops: list[str] = []
        if missing_analysis:
            ops.append("missing_analysis")
        elif dental_pipeline:
            ops.append("pipeline")
        if rest_status:
            ops.append("restoration_status")
        if rest_plan:
            ops.append("restoration_plan")
        if rest_record and not rest_plan and not rest_status:
            ops.append("restoration_record")

        fdi = _detect_fdi(raw)
        rtype = _detect_restoration_type(raw)
        need = _detect_need_status(raw)
        has_dental_op = any(op in ("pipeline", "missing_analysis") for op in ops)
        has_rest_op = any(op.startswith("restoration") for op in ops)
        # 多工具组合：牙科分析 + 修复域动作，且（有连接词 或 两个以上动作）。
        # 单纯「缺牙和修复方案」不满足：修复方案没有生成动作，不会进 ops，
        # 仍按只读 dental_analysis 处理（与既有测试契约一致）。
        if (has_dental_op and has_rest_op and len(ops) >= 2
                and (_DENTAL_SEQUENCE_PAT.search(raw) or len(ops) >= 2)):
            missing = [] if sample else ["sample_id（已完成分割的病例目录）"]
            if "restoration_record" in ops:
                missing.extend(_restoration_record_missing(sample, fdi, rtype, need))
            return Intent(DENTAL_WORKFLOW, 0.85, goal=raw, sample_id=sample,
                          input_path=input_path, missing=missing, raw=raw,
                          jaw=_detect_jaw(raw), dental_ops=ops, fdi=fdi,
                          restoration_type=rtype, need_status=need)

        # 修复记录写入：优先级高于状态查询（“记录修复现状”仍读状态）。
        if "restoration_record" in ops and not rest_status and not rest_plan:
            missing = _restoration_record_missing(sample, fdi, rtype, need)
            return Intent(RESTORATION_RECORD, 0.85, goal=raw, sample_id=sample,
                          input_path=input_path, missing=missing, raw=raw,
                          fdi=fdi, restoration_type=rtype, need_status=need)
        if rest_plan:
            missing = [] if sample else ["sample_id（病例目录）"]
            return Intent(RESTORATION_PLAN, 0.85, goal=raw, sample_id=sample,
                          input_path=input_path, missing=missing, raw=raw)
        if rest_status:
            missing = [] if sample else ["sample_id（病例目录）"]
            return Intent(RESTORATION_STATUS, 0.85, goal=raw, sample_id=sample,
                          input_path=input_path, missing=missing, raw=raw)
        if missing_analysis:
            missing = [] if sample else ["sample_id（已完成分割的病例目录）"]
            return Intent(MISSING_ANALYSIS, 0.85, goal=raw, sample_id=sample,
                          input_path=input_path, missing=missing, raw=raw,
                          jaw=_detect_jaw(raw))
        missing = ([] if sample
                   else ["sample_id（已完成分割的病例目录）"])
        return Intent(DENTAL_ANALYSIS, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw,
                      jaw=_detect_jaw(raw))

    # 牙齿修复：能力未接入（dental_restoration=NOT_IMPLEMENTED）——
    # 确定性诚实答复，优先于一切任务意图（避免修复请求被误派分割/QC）
    if _RESTORATION_PAT.search(raw):
        return Intent(RESTORATION, 0.9, goal=raw, sample_id=sample, raw=raw)

    # 任务类：按特异性排序
    # 1) 任务状态 / 历史（避免被"检查"等泛化词吃掉）
    if _TASK_STATUS_PAT.search(raw):
        return Intent(TASK_STATUS, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, raw=raw)
    # 2) 导出：产物粒度优先于报告粒度
    if _EXPORT_ARTIFACT_PAT.search(raw) or _EXPORT_PAT.search(raw):
        kind = EXPORT
        if sample or input_path:
            missing = []
        else:
            hint = _suspected_sample_hint(raw, root)
            missing = [hint] if hint else ["sample_id 或输入文件"]
        export_kind = ("artifacts" if _EXPORT_ARTIFACT_PAT.search(raw)
                       else "report")
        return Intent(kind, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw,
                      export_kind=export_kind)
    # 3) QC 报告（持久化）优先于即时 QC
    if _QC_REPORT_PAT.search(raw):
        return Intent(QC_REPORT, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, raw=raw)
    if (_QC_PAT.search(raw) and not _SEGMENT_REQUEST_PAT.search(raw)
            and not _VALIDATE_PAT.search(raw)
            # 「检查病例信息」属 model_inspect；但出现强质量词时仍是 QC
            and (_QC_STRONG_PAT.search(raw) or not _INSPECT_PAT.search(raw))):
        # 分割+质检是同一工作流（QC 步骤由分割计划自动携带），
        # QC 意图只负责独立的"仅质量检查"请求；
        # "分割质量/分割结果"是对产物的质检，仍属 QC（exclusion 不生效）
        missing = [] if (sample or input_path) else ["sample_id 或输入文件"]
        return Intent(QC, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    # 4) 输入文件校验（须先于 JAW / INSPECT，否则"验证这个文件"会被吞）
    if _VALIDATE_PAT.search(raw):
        missing = [] if input_path else ["输入文件路径（.obj/.stl/.ply）"]
        return Intent(VALIDATE_INPUT, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    if _JAW_PAT.search(raw) and not _SEGMENT_REQUEST_PAT.search(raw):
        # 「分割…这是下颌」是在给分割参数，不是要单独判断颌位；
        # 只有纯粹询问颌位时才走 jaw_classify。
        missing = [] if (input_path or sample) else ["输入文件路径"]
        return Intent(JAW_CLASSIFY, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    if _INSPECT_PAT.search(raw):
        missing = [] if (sample or input_path) else ["sample_id 或输入文件"]
        return Intent(MODEL_INSPECT, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    # 5) 产物登记（collect）：用户已有分割产物，要求登记 / 生成视口结果
    if _COLLECT_PAT.search(raw):
        missing = [] if (sample or input_path) else ["sample_id 或输入文件"]
        return Intent(COLLECT, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    # 6) 产物查询 / 分割结果查询
    if _ARTIFACT_PAT.search(raw):
        return Intent(ARTIFACT_QUERY, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, raw=raw)
    if _RESULT_PAT.search(raw) and not _SEGMENT_REQUEST_PAT.search(raw):
        return Intent(IMAGING_RESULT, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, raw=raw)
    if _SEGMENT_PAT.search(raw):
        missing = [] if input_path else (
            [] if sample else ["输入文件路径（.obj/.stl/.ply）"])
        return Intent(SEGMENTATION, 0.9, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw,
                      jaw=_detect_jaw(raw), mode=_detect_mode(raw))

    # 多步工作流兜底：出现多个任务动词
    verb_hits = sum(bool(p.search(raw)) for p in
                    (_QC_PAT, _EXPORT_PAT, _SEGMENT_PAT, _INSPECT_PAT,
                     _VALIDATE_PAT, _ARTIFACT_PAT, _RESULT_PAT))
    if verb_hits >= 2:
        return Intent(WORKFLOW, 0.7, goal=raw, sample_id=sample,
                      input_path=input_path, raw=raw,
                      jaw=_detect_jaw(raw), mode=_detect_mode(raw))

    # 无法安全归类 → 需要澄清（不编造）
    return Intent(CLARIFICATION, 0.4, goal=raw, sample_id=sample,
                  input_path=input_path, raw=raw)
