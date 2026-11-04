"""校验 RE.0 SFT JSONL 数据（不训练、不调用模型）。

用法：
    .venv\\Scripts\\python.exe scripts\\validate_sft_data.py data\\llm_sft\\seeds\\seed_v1.jsonl
    .venv\\Scripts\\python.exe scripts\\validate_sft_data.py data\\llm_sft\\seeds\\seed_v1.jsonl --strict
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

CATEGORIES = {
    "dental_qa", "project_knowledge", "diagnosis",
    "tool_call", "error_handling",
}
PROMPT_BY_CATEGORY = {
    "dental_qa": {"project_qa_v1"},
    "project_knowledge": {"project_qa_v1"},
    "diagnosis": {"project_qa_v1"},
    "tool_call": {"router_v1"},
    "error_handling": {"router_v1", "tool_result_v1"},
}
ACTIONS = {"call_tool", "answer", "clarify", "unsupported"}
VERIFICATIONS = {"draft", "code_review", "doc_review", "manual_review"}
DIFFICULTIES = {"easy", "medium", "hard"}
ID_RE = re.compile(r"^[a-z]+_[0-9]{4}$")

STATIC_SPECS = {
    "detect_jaw": ["input_path"],
    "explain_fdi": ["tooth_id"],
    "export_report": ["sample_id"],
    "get_metrics": ["sample_id"],
    "get_render_summary": ["sample_id"],
    "get_sample_info": ["sample_id"],
    "list_samples": [],
    "prepare_report": ["sample_id"],
    "render_sample": ["sample_id"],
    "run_segmentation": ["input_path"],
    "search_docs": ["query"],
}


def load_specs():
    try:
        from src.agent.tools.project_tools import build_registry
        registry = build_registry()
        specs = {item["name"]: item for item in registry.specs()}
        models = {
            name: registry.get(name).arguments_model
            for name in registry.names()
        }
        return specs, models
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] 无法加载工具注册表，使用静态 schema：{exc}")
        return ({
            name: {"arguments_schema": {"required": required}}
            for name, required in STATIC_SPECS.items()
        }, {})


def check_router_json(text: str, specs: dict, models: dict,
                      errors: list[str]) -> None:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        errors.append(f"assistant 不是合法 JSON：{exc}")
        return
    if not isinstance(payload, dict):
        errors.append("assistant JSON 必须是对象")
        return
    action = payload.get("action")
    if action not in ACTIONS:
        errors.append(f"非法 action：{action!r}")
        return
    confidence = payload.get("confidence")
    if (not isinstance(confidence, (int, float))
            or not 0.0 <= float(confidence) <= 1.0):
        errors.append(f"confidence 缺失或越界：{confidence!r}")
    if action == "call_tool":
        tool = payload.get("tool")
        if tool not in specs:
            errors.append(f"未注册工具：{tool!r}")
            return
        args = payload.get("arguments", {})
        if not isinstance(args, dict):
            errors.append("call_tool.arguments 必须是对象")
            return
        required = specs[tool].get("arguments_schema", {}).get("required", [])
        missing = [name for name in required if name not in args]
        if missing:
            errors.append(f"{tool} 缺少必填参数：{missing}")
        model = models.get(tool)
        if model is not None:
            try:
                model.model_validate(args)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{tool} 参数校验失败：{exc}")
    elif action == "answer":
        if not str(payload.get("text", "")).strip():
            errors.append("answer.text 为空")
    elif action == "clarify":
        if not str(payload.get("question", "")).strip():
            errors.append("clarify.question 为空")
    elif action == "unsupported":
        if not str(payload.get("reason", "")).strip():
            errors.append("unsupported.reason 为空")


def validate_sample(sample: dict, index: int, specs: dict, models: dict,
                    errors: list[str], warnings: list[str]) -> None:
    prefix = sample.get("id") or f"#{index}"
    def err(message: str) -> None:
        errors.append(f"{prefix}: {message}")
    def warn(message: str) -> None:
        warnings.append(f"{prefix}: {message}")

    if not isinstance(sample, dict):
        err("样本不是对象")
        return
    sid = sample.get("id")
    if not isinstance(sid, str) or not ID_RE.match(sid):
        err(f"id 非法：{sid!r}")
    category = sample.get("category")
    if category not in CATEGORIES:
        err(f"category 非法：{category!r}")
        return
    prompt_id = sample.get("prompt_id")
    if prompt_id not in PROMPT_BY_CATEGORY[category]:
        err(f"category={category} 不允许 prompt_id={prompt_id!r}")

    messages = sample.get("messages")
    if not isinstance(messages, list) or len(messages) < 2:
        err("messages 至少需要 user + assistant 两条")
        return
    for message in messages:
        if not isinstance(message, dict):
            err("message 不是对象")
            continue
        if message.get("role") not in {"user", "assistant"}:
            err(f"非法 role：{message.get('role')!r}")
        if not str(message.get("content", "")).strip():
            err("message.content 为空")
    if messages[-1].get("role") != "assistant":
        err("最后一条消息必须是 assistant")

    meta = sample.get("meta")
    if not isinstance(meta, dict):
        err("meta 缺失")
        return
    refs = meta.get("source_refs")
    if not isinstance(refs, list) or not refs:
        err("meta.source_refs 必须是非空数组")
    else:
        for ref in refs:
            if not isinstance(ref, str) or not ref.strip():
                err("source_refs 含空项")
                continue
            base = ref.split(":", 1)[0]
            if "{" in base or "<" in base:
                continue
            if not (ROOT / base).exists():
                warn(f"source_ref 文件不存在：{base}")
    if meta.get("verification") not in VERIFICATIONS:
        err(f"verification 非法：{meta.get('verification')!r}")
    if not isinstance(meta.get("human_reviewed"), bool):
        err("human_reviewed 必须是布尔值")
    elif not meta["human_reviewed"]:
        warn("human_reviewed=false，不得进入正式训练集")
    if not str(meta.get("split_group", "")).strip():
        err("split_group 为空")
    if meta.get("difficulty") not in DIFFICULTIES:
        err(f"difficulty 非法：{meta.get('difficulty')!r}")
    if prompt_id == "router_v1" and not meta.get("tools_version"):
        warn("router_v1 样本缺少 tools_version")

    assistant = messages[-1].get("content", "")
    if prompt_id == "router_v1":
        local_errors: list[str] = []
        check_router_json(assistant, specs, models, local_errors)
        errors.extend(f"{prefix}: {item}" for item in local_errors)
    if prompt_id == "tool_result_v1":
        user_text = "\n".join(
            str(item.get("content", "")) for item in messages
            if item.get("role") == "user")
        if "工具结果" not in user_text:
            err("tool_result_v1 的 user 内容缺少“工具结果”标记")
        compact = user_text.replace(" ", "")
        if '"ok":false' in compact and any(
                word in assistant for word in
                ("成功", "已完成", "分割完成", "渲染完成", "导出完成")):
            err("工具结果 ok=false，但 assistant 声称成功")

    # 期望工具/错误码与内容一致
    expected_tool = meta.get("expected_tool")
    if expected_tool and expected_tool not in specs:
        err(f"expected_tool 未注册：{expected_tool!r}")
    if prompt_id == "router_v1" and expected_tool:
        try:
            payload = json.loads(assistant)
            if payload.get("action") == "call_tool" \
                    and payload.get("tool") != expected_tool:
                err(f"expected_tool={expected_tool} 与 assistant 不一致")
        except json.JSONDecodeError:
            pass


def normalize(sample: dict) -> str:
    text = "\n".join(
        f"{m.get('role')}:{m.get('content')}" for m in sample["messages"])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 RE.0 SFT JSONL")
    parser.add_argument(
        "path", nargs="?",
        default="data/llm_sft/seeds/seed_v1.jsonl")
    parser.add_argument("--strict", action="store_true",
                        help="有 warning 也返回非零")
    args = parser.parse_args()

    path = Path(args.path)
    if not path.is_file():
        print(f"[ERROR] 文件不存在：{path}")
        return 2
    specs, models = load_specs()
    errors: list[str] = []
    warnings: list[str] = []
    samples = []
    seen_ids: set[str] = set()
    seen_hashes: dict[str, str] = {}

    for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            sample = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {number}: JSON 解析失败：{exc}")
            continue
        samples.append(sample)
        sid = sample.get("id")
        if sid in seen_ids:
            errors.append(f"line {number}: 重复 id：{sid}")
        seen_ids.add(sid)
        digest = normalize(sample) if sample.get("messages") else ""
        if digest and digest in seen_hashes:
            warnings.append(
                f"{sid}: 与 {seen_hashes[digest]} 消息完全相同")
        elif digest:
            seen_hashes[digest] = str(sid)
        validate_sample(sample, number, specs, models, errors, warnings)

    counts = Counter(sample.get("category") for sample in samples)
    print(f"file      : {path}")
    print(f"samples   : {len(samples)}")
    print(f"categories: {dict(counts)}")
    print(f"errors    : {len(errors)}")
    print(f"warnings  : {len(warnings)}")
    for item in errors:
        print(f"  [ERROR] {item}")
    for item in warnings:
        print(f"  [WARN ] {item}")
    if errors:
        return 1
    if args.strict and warnings:
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
