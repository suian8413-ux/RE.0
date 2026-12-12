"""VLM 输出的 JSON 提取与校验。"""

from __future__ import annotations

import json
import re
from typing import Any

from .client import VLMError


QC_DEFECT_TYPES = {
    "hole", "non_manifold", "flipped_normal", "roughness",
    "self_intersection", "crack", "island", "seam_step",
}
SAMPLE_FINDING_TYPES = {
    "missing_tooth", "extra_loop", "non_manifold", "island",
    "gum_remnant", "misalignment", "incomplete_segmentation", "other",
}
QC_SEVERITIES = {"info", "warn", "fail"}
ROUTER_ACTIONS = {"call_tool", "answer", "clarify", "unsupported"}


def _first_json_object(text: str) -> str | None:
    """按花括号配对截取第一个完整 JSON 对象，忽略后面的解释/第二个对象。"""
    start = text.find("{")
    while start >= 0:
        depth = 0
        in_string = False
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start:index + 1]
        start = text.find("{", start + 1)
    return None


def extract_json(text: str) -> dict[str, Any]:
    """从模型输出中提取第一个 JSON 对象。"""
    if not text:
        raise VLMError("VLM 输出为空")
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    candidate = _first_json_object(cleaned)
    if candidate is None:
        raise VLMError(f"VLM 输出中没有 JSON：{text[:200]}")
    try:
        return json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise VLMError(f"VLM JSON 解析失败：{exc}：{text[:200]}") from exc


def _strip_json_noise(text: str) -> str:
    """字符串感知地去掉 JSON 里的注释与尾随逗号。

    小模型常在 JSON 里写 `// 说明` 或留尾随逗号，这两类都是**无歧义的
    语法噪声**，修掉不会改变语义（不像补字段那样是猜）。必须字符串感知：
    路径里的 "D://x"、正文里的 "//" 都不能动。
    """
    out: list[str] = []
    i = 0
    n = len(text)
    in_string = False
    escaped = False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1          # 尾随逗号：丢掉
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def extract_json_objects(text: str) -> list[dict[str, Any]]:
    """提取输出中**所有**完整 JSON 对象（按出现顺序）。

    小模型经常把一个决策拆成两个对象输出（先 {"type":"decision",...} 头，
    再 {"type":"plan",...} 体）。extract_json 只取第一个，会丢掉真正的
    action。这个函数让调用方能按语义挑选，而不是赌模型把哪个写在前面。

    解析失败时先做一次**纯语法**修复（去注释/尾随逗号）再试；仍失败就
    放弃该片段——绝不补字段、绝不猜值。
    """
    if not text:
        return []
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    out: list[dict[str, Any]] = []
    cursor = 0
    while cursor < len(cleaned):
        start = cleaned.find("{", cursor)
        if start < 0:
            break
        candidate = _first_json_object(cleaned[start:])
        if candidate is None:
            break
        parsed = None
        for attempt in (candidate, _strip_json_noise(candidate)):
            try:
                parsed = json.loads(attempt)
                break
            except json.JSONDecodeError:
                continue
        if not isinstance(parsed, dict):
            cursor = start + 1
            continue
        out.append(parsed)
        cursor = start + len(candidate)
    return out


def validate_router_payload(payload: dict[str, Any],
                            allowed_tools: set[str]) -> dict[str, Any]:
    action = payload.get("action")
    if action not in ROUTER_ACTIONS:
        raise VLMError(f"非法 action：{action!r}")
    confidence = float(payload.get("confidence", 0.5))
    confidence = min(max(confidence, 0.0), 1.0)
    result: dict[str, Any] = {
        "action": action,
        "confidence": confidence,
        "reason": str(payload.get("reason", ""))[:300],
    }
    if action == "call_tool":
        tool = payload.get("tool")
        if tool not in allowed_tools:
            raise VLMError(f"工具不在允许列表：{tool!r}")
        arguments = payload.get("arguments", {})
        if not isinstance(arguments, dict):
            raise VLMError("call_tool.arguments 必须是对象")
        result.update(tool=tool, arguments=arguments)
    elif action == "answer":
        text = str(payload.get("text", "")).strip()
        # 2B 在修复轮里会用“...”之类的占位符交差，不能当回答。
        if not text or not text.strip(" .。…-—_~"):
            raise VLMError("answer.text 为空或占位符")
        result["text"] = text
    elif action == "clarify":
        question = str(payload.get("question", "")).strip()
        if not question:
            raise VLMError("clarify.question 为空")
        result["question"] = question
    else:
        result["reason"] = str(payload.get("reason", "当前不支持该操作"))
    return result


def _is_placeholder(text: Any) -> bool:
    return not str(text or "").strip(" .。…-—_~")


def _consistent_score(status: str, score: float) -> float:
    """把 score 拉回 status 对应区间：pass>=0.8，warn 0.4-0.8，fail<0.4。"""
    if status == "pass":
        return max(score, 0.8)
    if status == "warn":
        return min(max(score, 0.4), 0.8)
    return min(score, 0.4)


def _int_list(value: Any) -> list[int]:
    result: list[int] = []
    for item in value or []:
        try:
            result.append(int(item))
        except (TypeError, ValueError):
            continue
    return result


def validate_sample_analysis_payload(
        payload: dict[str, Any],
        metrics: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """校验样本级分割分析：数字结论必须和 metrics 一致。"""
    notes: list[str] = []
    overall = payload.get("overall") or {}
    status = overall.get("status", "warn")
    if status not in {"pass", "warn", "fail"}:
        status = "warn"
        notes.append("overall.status 非法，按 warn 处理")
    try:
        score = float(overall.get("score", 0.5))
    except (TypeError, ValueError):
        score = 0.5
    score = min(max(score, 0.0), 1.0)

    summary = metrics.get("summary") or {}
    extra_loops = {int(x) for x in summary.get("teeth_with_extra_loops", [])}
    non_manifold = {int(x) for x in summary.get("teeth_with_non_manifold", [])}
    missing = {int(x) for x in metrics.get("missing_fdi_ids", [])}
    islands = {int(x) for x in summary.get("teeth_with_islands", [])}
    if not islands:
        islands = {
            int(item["fdi_id"]) for item in metrics.get("teeth", [])
            if item.get("fdi_id") is not None
            and int(item.get("island_count")
                    if item.get("island_count") is not None
                    else max(int(item.get("components") or 1) - 1, 0)) > 0
        }

    findings = []
    for index, item in enumerate(payload.get("findings", []) or []):
        if not isinstance(item, dict):
            notes.append(f"finding[{index}] 不是对象，已丢弃")
            continue
        finding_type = item.get("type")
        if finding_type not in SAMPLE_FINDING_TYPES:
            notes.append(f"finding[{index}] 类型非法：{finding_type!r}，已丢弃")
            continue
        evidence = item.get("evidence") or {}
        if not isinstance(evidence, dict) or not evidence.get("cue"):
            notes.append(f"finding[{index}] 缺 evidence，已丢弃")
            continue
        tooth_ids = _int_list(item.get("tooth_ids"))
        metric_support = item.get("metric_support") or {}

        if finding_type == "extra_loop":
            if not tooth_ids or not set(tooth_ids) <= extra_loops:
                notes.append(
                    f"finding[{index}] 报额外边界环但牙位不在指标列表，已丢弃")
                continue
            if not metric_support:
                notes.append(f"finding[{index}] 缺 metric_support，已丢弃")
                continue
        elif finding_type == "non_manifold":
            if not tooth_ids or not set(tooth_ids) <= non_manifold:
                notes.append(
                    f"finding[{index}] 报非流形边但牙位不在指标列表，已丢弃")
                continue
            if not metric_support:
                notes.append(f"finding[{index}] 缺 metric_support，已丢弃")
                continue
        elif finding_type == "island":
            if not tooth_ids or not set(tooth_ids) <= islands:
                notes.append(
                    f"finding[{index}] 报碎块但牙位不在 teeth_with_islands，已丢弃")
                continue
            if not metric_support:
                notes.append(f"finding[{index}] 缺 metric_support，已丢弃")
                continue
        elif finding_type == "missing_tooth":
            if not tooth_ids or not set(tooth_ids) <= missing:
                notes.append(
                    f"finding[{index}] 报缺牙但牙位不在 missing_fdi_ids，已丢弃")
                continue

        severity = item.get("severity", "warn")
        if severity not in QC_SEVERITIES:
            severity = "warn"
        findings.append({
            "type": finding_type,
            "severity": severity,
            "tooth_ids": tooth_ids,
            "evidence": {
                "views": [str(v) for v in evidence.get("views", []) or []],
                "cue": str(evidence.get("cue", ""))[:300],
            },
            "metric_support": metric_support,
            "recommendation": str(item.get("recommendation", ""))[:300],
        })

    # 指标里已经确认的额外边界环/非流形边，模型没提到也要补进报告，
    # 避免 2B 只挑一部分牙位说。
    reported_extra = {
        tooth for item in findings if item["type"] == "extra_loop"
        for tooth in item["tooth_ids"]
    }
    reported_non_manifold = {
        tooth for item in findings if item["type"] == "non_manifold"
        for tooth in item["tooth_ids"]
    }
    reported_islands = {
        tooth for item in findings if item["type"] == "island"
        for tooth in item["tooth_ids"]
    }
    extra_values = {
        int(item["fdi_id"]): int(item.get("extra_boundary_loops") or 0)
        for item in metrics.get("teeth", [])
        if item.get("fdi_id") is not None
    }
    non_manifold_values = {
        int(item["fdi_id"]): int(item.get("non_manifold_edges") or 0)
        for item in metrics.get("teeth", [])
        if item.get("fdi_id") is not None
    }
    for tooth in sorted(extra_loops - reported_extra):
        findings.append({
            "type": "extra_loop",
            "severity": "warn",
            "tooth_ids": [tooth],
            "evidence": {"views": ["metrics"],
                         "cue": "metrics.extra_boundary_loops > 0"},
            "metric_support": {
                "extra_boundary_loops": extra_values.get(tooth, 1)},
            "recommendation": "人工复核该牙位",
        })
        notes.append(f"补入指标确认的额外边界环：FDI {tooth}")
    for tooth in sorted(non_manifold - reported_non_manifold):
        findings.append({
            "type": "non_manifold",
            "severity": "warn",
            "tooth_ids": [tooth],
            "evidence": {"views": ["metrics"],
                         "cue": "metrics.non_manifold_edges > 0"},
            "metric_support": {
                "non_manifold_edges": non_manifold_values.get(tooth, 1)},
            "recommendation": "人工复核该牙位",
        })
        notes.append(f"补入指标确认的非流形边：FDI {tooth}")
    island_values = {}
    island_ratios = {}
    for item in metrics.get("teeth", []):
        fdi = item.get("fdi_id")
        if fdi is None:
            continue
        count = item.get("island_count")
        if count is None:
            count = max(int(item.get("components") or 1) - 1, 0)
        island_values[int(fdi)] = int(count)
        island_ratios[int(fdi)] = float(item.get("island_face_ratio") or 0.0)
    for tooth in sorted(islands - reported_islands):
        findings.append({
            "type": "island",
            "severity": "warn",
            "tooth_ids": [tooth],
            "evidence": {"views": ["metrics"],
                         "cue": "metrics.components > 1"},
            "metric_support": {
                "island_count": island_values.get(tooth, 0),
                "island_face_ratio": island_ratios.get(tooth, 0.0),
            },
            "recommendation": "检查并清理与主牙体分离的碎块",
        })
        notes.append(f"补入指标确认的悬空碎块：FDI {tooth}")

    if findings and status == "pass":
        status = "warn"
        score = min(score, 0.8)
        notes.append("存在 finding 但 status=pass，已降为 warn")
    if status == "fail" and not findings:
        status = "warn"
        score = min(score, 0.7)
        notes.append("status=fail 但没有有效 finding，降级为 warn")

    score = _consistent_score(status, score)
    limitations = [
        str(item)[:300] for item in (payload.get("limitations") or [])
        if not _is_placeholder(item)
    ][:5]
    summary_text = "" if _is_placeholder(payload.get("summary")) else \
        str(payload.get("summary", ""))[:500]
    patient_text = _sanitize_patient_text(
        str(payload.get("patient_text", "")))
    if _is_placeholder(patient_text):
        patient_text = ("以上仅为技术质检信息，不构成临床诊断；"
                        "具体请以医生检查为准。")

    report = {
        "schema_version": "1.0",
        "overall": {"status": status, "score": round(score, 4)},
        "summary": summary_text,
        "findings": findings,
        "limitations": limitations,
        "patient_text": patient_text,
    }
    return report, notes


def _sanitize_patient_text(text: str) -> str:
    forbidden = ("确诊", "必须治疗", "保证治好", "肯定没问题", "治愈")
    if any(word in text for word in forbidden):
        return "以上仅为技术质检信息，不构成临床诊断；具体请以医生检查为准。"
    return text.strip()


def validate_qc_payload(payload: dict[str, Any],
                        metrics: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """校验/清洗 QCReport；返回 (report, notes)。

    规则：
      - 缺陷必须有 evidence；非粗糙类还必须有 metric_support；
      - hole 不能与 extra_boundary_loops=0 矛盾；
      - non_manifold 不能与 non_manifold_edges=0 矛盾；
      - 牙颈缘（最大边界环）不得报成 hole；
      - 患者话术不得出现诊断/疗效承诺。
    """
    notes: list[str] = []
    overall = payload.get("overall") or {}
    status = overall.get("status", "warn")
    if status not in {"pass", "warn", "fail"}:
        status = "warn"
        notes.append("overall.status 非法，按 warn 处理")
    try:
        score = float(overall.get("score", 0.5))
    except (TypeError, ValueError):
        score = 0.5
    score = _consistent_score(status, min(max(score, 0.0), 1.0))

    extra_loops = int(metrics.get("extra_boundary_loops", 0) or 0)
    non_manifold = int(metrics.get("non_manifold_edges", 0) or 0)

    defects = []
    for index, defect in enumerate(payload.get("defects", []) or []):
        if not isinstance(defect, dict):
            notes.append(f"defect[{index}] 不是对象，已丢弃")
            continue
        defect_type = defect.get("type")
        if defect_type not in QC_DEFECT_TYPES:
            notes.append(f"defect[{index}] 类型非法：{defect_type!r}，已丢弃")
            continue
        severity = defect.get("severity", "warn")
        if severity not in QC_SEVERITIES:
            severity = "warn"
        evidence = defect.get("evidence") or {}
        metric_support = defect.get("metric_support") or {}
        if not evidence:
            notes.append(f"defect[{index}] 缺 evidence，已丢弃")
            continue
        if defect_type != "roughness" and not metric_support:
            notes.append(f"defect[{index}] 缺 metric_support，已丢弃")
            continue
        if defect_type == "hole" and extra_loops == 0:
            notes.append(f"defect[{index}] 报孔洞但 extra_boundary_loops=0，已丢弃")
            continue
        if defect_type == "non_manifold" and non_manifold == 0:
            notes.append("non_manifold 与 non_manifold_edges=0 冲突，已丢弃")
            continue
        try:
            confidence = float(defect.get("confidence", 0.5))
        except (TypeError, ValueError):
            confidence = 0.5
        confidence = min(max(confidence, 0.0), 1.0)
        defects.append({
            "type": defect_type,
            "severity": severity,
            "tooth_id": defect.get("tooth_id"),
            "location": defect.get("location") or {},
            "evidence": evidence,
            "metric_support": metric_support,
            "confidence": round(confidence, 4),
            "recommendation": str(defect.get("recommendation", "建议临床复核")),
        })

    limitations = []
    for item in (payload.get("limitations") or []):
        text = str(item).strip()
        if text and text not in {"...", "…"} and text not in limitations:
            limitations.append(text)
    standard = "单牙 STL 为开放壳，牙颈缘是预期边界，不计为缺陷。"
    if standard not in limitations:
        limitations.append(standard)

    # 状态/分数/缺陷数保持一致，避免模型输出 pass + score=0 之类的矛盾。
    if not defects:
        if status == "fail":
            status = "warn"
            notes.append("无缺陷但 status=fail，改为 warn")
        if status == "pass" and score < 0.8:
            score = 0.9
            notes.append("无缺陷且 pass，score 上调到 0.9")
        elif status == "warn" and score < 0.4:
            score = 0.6
            notes.append("无缺陷但 warn，score 上调到 0.6")
    elif status == "pass":
        status = "warn"
        notes.append("有缺陷但 status=pass，改为 warn")

    patient_text = str(payload.get("patient_text", "")).strip()
    if (not patient_text) or patient_text in {"...", "…"} or len(patient_text) < 6:
        patient_text = "以上仅为技术质检信息，不构成临床诊断；具体请以医生检查为准。"
        notes.append("patient_text 为空/占位，已替换为默认话术")
    patient_text = _sanitize_patient_text(patient_text)

    return {
        "schema_version": "1.0",
        "overall": {"status": status, "score": round(score, 4)},
        "defects": defects,
        "limitations": limitations,
        "patient_text": patient_text,
    }, notes
