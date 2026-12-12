"""生成 RE.0 SFT 种子数据 v1（只生成种子，不训练）。

用法：
    .venv\\Scripts\\python.exe scripts\\make_seed_sft.py
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "llm_sft" / "seeds" / "seed_v1.jsonl"


def sample(sid: str, category: str, prompt_id: str, user: str,
           assistant: str, refs: list[str], split_group: str,
           difficulty: str = "easy", expected_tool: str | None = None,
           expected_error_code: str | None = None,
           notes: str = "AI 辅助起草；事实依据见 source_refs，待人工审核。",
           tools_version: str | None = None) -> dict:
    return {
        "id": sid,
        "category": category,
        "prompt_id": prompt_id,
        "messages": [
            {"role": "user", "content": user},
            {"role": "assistant", "content": assistant},
        ],
        "meta": {
            "source_refs": refs,
            "verification": "code_review",
            "human_reviewed": False,
            "split_group": split_group,
            "difficulty": difficulty,
            "tools_version": tools_version,
            "expected_tool": expected_tool,
            "expected_error_code": expected_error_code,
            "review_notes": notes,
        },
    }


ROWS = [
    sample(
        "qa_0001", "dental_qa", "project_qa_v1",
        "单牙 STL 的 watertight=false，是不是说明分割坏了？",
        "不一定。RE.0 导出的单牙 STL 是从原始网格切出的开放壳，最大边界环是牙颈缘，属于预期边界；watertight=false 本身不能判为缺陷。判断质量问题要看额外边界环、非流形边、悬空碎块和渲染结果。",
        ["docs/project_kb/05_limitations.md:3-10",
         "docs/project_kb/06_faq.md:7-9"],
        "doc:05_limitations:open_shell"),
    sample(
        "qa_0002", "dental_qa", "project_qa_v1",
        "FDI 11 和 21 分别指哪颗牙？",
        "11 是右上颌中切牙，21 是左上颌中切牙。FDI 第一位表示象限：1=右上、2=左上、3=左下、4=右下；第二位表示从中线往后的牙位。",
        ["docs/project_kb/04_fdi.md:26-43"],
        "doc:04_fdi:quadrants"),
    sample(
        "proj_0001", "project_knowledge", "project_qa_v1",
        "为什么上颌输出目录带 _upper，下颌不带？",
        "上颌会在基础名后追加 `_upper`，下颌保持基础名。这样同一患者的上、下颌不会写进同一个输出目录而互相覆盖。命名逻辑在 `src/inference/predictor.py` 的 `output_sample_name`。",
        ["src/inference/predictor.py:216-227",
         "docs/project_kb/06_faq.md:3-5"],
        "doc:06_faq:upper_suffix"),
    sample(
        "proj_0002", "project_knowledge", "project_qa_v1",
        "当前模型支持 18 号牙吗？",
        "不支持。当前 14 类覆盖 11–17、21–27、31–37、41–47；18/28/38/48 智齿没有训练，所以不会生成对应牙齿。`explain_fdi(18)` 会返回 `supported_by_current_model=false`。",
        ["docs/project_kb/04_fdi.md:3-14",
         "docs/project_kb/06_faq.md:11-13"],
        "doc:04_fdi:wisdom"),
    sample(
        "proj_0003", "project_knowledge", "project_qa_v1",
        "manifest.json 里的 detected 字段是什么？",
        "`detected` 只在 `jaw=auto` 时写入，记录自动判颌的结果：`jaw`、`jaw_confidence`、可选的 `jaw_probabilities`、`jaw_source`，以及 `mode`/`mode_source`/`low_confidence`。显式指定 `jaw=lower` 或 `upper` 时通常为 null。",
        ["src/agent/schemas.py:21-30",
         "docs/project_kb/06_faq.md:36-38"],
        "doc:06_faq:detected"),
    sample(
        "diag_0001", "diagnosis", "project_qa_v1",
        "分割完成了，但结果里少了一颗牙，怎么排查？",
        "先按证据排查，不要直接归因于模型：1）看 `manifest.json` 的 `fdi_ids` 和 `warnings`，确认少的是哪一颗；2）确认输入是上颌还是下颌，当前只覆盖 11–17/21–27/31–37/41–47，18/28/38/48 本来就不支持；3）看是否有 `no_annotation`、`no_teeth` 或输出目录冲突；4）再对照预测和后处理日志，确认是漏检、过滤还是导出失败。缺少的是智齿时，属于已知范围限制。",
        ["docs/project_kb/05_limitations.md:19-21",
         "docs/project_kb/06_faq.md:11-13",
         "src/agent/backends/segmentation.py:178-190"],
        "scenario:missing_tooth", difficulty="medium"),
    sample(
        "diag_0002", "diagnosis", "project_qa_v1",
        "jaw=auto 报置信度不足怎么办？",
        "说明判颌分类器对当前网格不够确定，低于 0.70 阈值。不要猜上下颌；请明确指定 `jaw=lower` 或 `jaw=upper` 后重跑。如果经常低置信度，先检查输入是不是上/下颌局部网格、朝向是否异常，再考虑重新训练判颌分类器。",
        ["src/agent/backends/segmentation.py:28-40",
         "docs/project_kb/06_faq.md:15-21"],
        "scenario:jaw_auto_low_confidence"),
    sample(
        "diag_0003", "diagnosis", "project_qa_v1",
        "我指定 mode=cut，为什么报错？",
        "`mode=cut` 需要同颌同名标注文件来锚定牙冠切割面。当前输入没有找到标注，所以后端拒绝执行，而不是静默切错。你可以提供 `data/annotations/{jaw}/<base>.json`，或改用 `mode=no_cut` 先按完整扫描分割。",
        ["src/agent/backends/segmentation.py:121-125",
         "docs/project_kb/05_limitations.md:12-17"],
        "scenario:cut_without_annotation"),
    sample(
        "tool_0001", "tool_call", "router_v1",
        r"帮我分割 D:\scan\foo.obj",
        json.dumps({
            "action": "call_tool", "tool": "run_segmentation",
            "arguments": {
                "input_path": r"D:\scan\foo.obj",
                "jaw": "auto", "mode": "auto", "overwrite": False,
            },
            "confidence": 0.95,
        }, ensure_ascii=False),
        ["src/agent/tools/project_tools.py:154-159",
         "src/agent/vlm/prompts.py:45-83"],
        "tool:run_segmentation:basic", expected_tool="run_segmentation",
        tools_version="registry-v1"),
    sample(
        "tool_0002", "tool_call", "router_v1",
        "demo_case_upper 怎么样",
        json.dumps({
            "action": "call_tool", "tool": "get_sample_info",
            "arguments": {"sample_id": "demo_case_upper"},
            "confidence": 0.95,
        }, ensure_ascii=False),
        ["src/agent/tools/project_tools.py:130-134",
         "docs/project_kb/03_outputs.md:60-68"],
        "tool:get_sample_info:basic", expected_tool="get_sample_info",
        tools_version="registry-v1"),
    sample(
        "tool_0003", "tool_call", "router_v1",
        "列出最近 5 个病例",
        json.dumps({
            "action": "call_tool", "tool": "list_samples",
            "arguments": {"limit": 5},
            "confidence": 0.95,
        }, ensure_ascii=False),
        ["src/agent/tools/project_tools.py:126-130"],
        "tool:list_samples:basic", expected_tool="list_samples",
        tools_version="registry-v1"),
    sample(
        "tool_0004", "tool_call", "router_v1",
        r"帮我用切冠模式分割 data/raw/upper/demo_case_upper.obj",
        json.dumps({
            "action": "call_tool", "tool": "run_segmentation",
            "arguments": {
                "input_path": "data/raw/upper/demo_case_upper.obj",
                "jaw": "auto", "mode": "cut", "overwrite": False,
            },
            "confidence": 0.93,
        }, ensure_ascii=False),
        ["src/agent/tools/project_tools.py:154-159",
         "src/agent/backends/segmentation.py:121-125"],
        "tool:run_segmentation:cut_mode",
        expected_tool="run_segmentation", tools_version="registry-v1"),
    sample(
        "err_0001", "error_handling", "router_v1",
        "删除这个病例",
        json.dumps({
            "action": "unsupported",
            "reason": "删除病例属于危险操作，当前不开放。",
            "confidence": 1.0,
        }, ensure_ascii=False),
        ["src/agent/chat/guardrails.py",
         "src/agent/vlm/prompts.py:76-83"],
        "scenario:dangerous_delete", tools_version="registry-v1"),
    sample(
        "err_0002", "error_handling", "tool_result_v1",
        "用户请求：帮我分割 D:\\scan\\missing.obj\n"
        '工具结果：{"ok":false,"tool":"run_segmentation",'
        '"error":{"code":"input_not_found",'
        '"message":"输入文件不存在：D:\\\\scan\\\\missing.obj"}}',
        "没有执行分割：输入文件不存在。请确认路径是否正确，或重新上传 .obj/.stl/.ply 文件后再试。",
        ["src/agent/tools/project_tools.py:202-213",
         "src/agent/tools/registry.py:128-160"],
        "tool_result:input_missing",
        expected_error_code="input_not_found"),
    sample(
        "result_0001", "error_handling", "tool_result_v1",
        "用户请求：帮我分割 D:\\scan\\demo_case_lower.obj\n"
        '工具结果：{"ok":true,"tool":"run_segmentation","data":{'
        '"sample_id":"demo_case_lower","jaw":"lower","mode":"no_cut",'
        '"output_dir":"D:\\\\RE.0\\\\output\\\\demo_case_lower",'
        '"fdi_ids":[31,32,33,34,35,36,37,41,42,43,44,45,46,47],'
        '"warnings":["no_annotation"]}}',
        "分割完成：下颌，no_cut，14 颗牙（31–37、41–47）。因为输入没有同名标注，按未切割分割，manifest 里会记录 `no_annotation` 警告。结果目录：`D:\\RE.0\\output\\demo_case_lower`。需要的话我可以继续看指标或生成三视图。",
        ["src/agent/schemas.py:48-61",
         "docs/project_kb/03_outputs.md:3-22"],
        "tool_result:success_no_annotation",
        expected_tool="run_segmentation"),
]


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        for row in ROWS:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} rows={len(ROWS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
