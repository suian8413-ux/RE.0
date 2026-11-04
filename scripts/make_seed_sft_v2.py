"""把 RE.0 SFT 种子从 15 条扩充到 50 条（v2）。

只写 data/llm_sft/seeds/seed_v1.jsonl；不修改核心代码、prompt、schema、validator。
运行前会保留原有 15 条；新增样本全部 human_reviewed=false。
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "data" / "llm_sft" / "seeds" / "seed_v1.jsonl"
TARGETS = {
    "dental_qa": 15,
    "project_knowledge": 10,
    "diagnosis": 10,
    "tool_call": 10,
    "error_handling": 5,
}


def make_row(sid: str, category: str, prompt_id: str, user: str,
             assistant: str, refs: list[str], split_group: str,
             verification: str, difficulty: str = "easy",
             expected_tool: str | None = None,
             expected_error_code: str | None = None,
             notes: str = "AI 辅助生成，待人工审核。",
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
            "verification": verification,
            "human_reviewed": False,
            "split_group": split_group,
            "difficulty": difficulty,
            "tools_version": tools_version,
            "expected_tool": expected_tool,
            "expected_error_code": expected_error_code,
            "review_notes": notes,
        },
    }


def router_json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


def tool_result_user(request: str, result: dict) -> str:
    return f"用户请求：{request}\n工具结果：{json.dumps(result, ensure_ascii=False)}"


NEW_ROWS: list[dict] = []

# ---------------------------------------------------------------------------
# dental_qa：+13
# ---------------------------------------------------------------------------
NEW_ROWS += [
    make_row(
        "qa_0003", "dental_qa", "project_qa_v1",
        "FDI 16 是哪颗牙？",
        "16 是上颌右侧第一磨牙。FDI 第一位 1 表示上颌右侧，第二位 6 表示第一磨牙。",
        ["docs/project_kb/04_fdi.md:26-43",
         "docs/project_kb/04_fdi.md:47-48"],
        "doc:04_fdi:tooth16", "doc_review",
        notes="AI 辅助生成；已对照 04_fdi.md 的 FDI 结构与示例；待人工审核。"),
    make_row(
        "qa_0004", "dental_qa", "project_qa_v1",
        "FDI 36 是哪颗牙？",
        "36 是下颌左侧第一磨牙。FDI 第一位 3 表示下颌左侧，第二位 6 表示第一磨牙。",
        ["docs/project_kb/04_fdi.md:26-43",
         "docs/project_kb/04_fdi.md:49-49"],
        "doc:04_fdi:tooth36", "doc_review",
        notes="AI 辅助生成；已对照 04_fdi.md 的 FDI 结构与示例；待人工审核。"),
    make_row(
        "qa_0005", "dental_qa", "project_qa_v1",
        "FDI 47 是哪颗牙？",
        "47 是下颌右侧第二磨牙。FDI 第一位 4 表示下颌右侧，第二位 7 表示第二磨牙。",
        ["docs/project_kb/04_fdi.md:26-43",
         "docs/project_kb/04_fdi.md:50-50"],
        "doc:04_fdi:tooth47", "doc_review",
        notes="AI 辅助生成；已对照 04_fdi.md 的 FDI 结构与示例；待人工审核。"),
    make_row(
        "qa_0006", "dental_qa", "project_qa_v1",
        "FDI 编号的第一位数字代表什么？",
        "第一位表示象限：1=上颌右侧，2=上颌左侧，3=下颌左侧，4=下颌右侧。它不是牙位序号，牙位序号看第二位。",
        ["docs/project_kb/04_fdi.md:28-35"],
        "doc:04_fdi:quadrant", "doc_review",
        notes="AI 辅助生成；已对照 04_fdi.md 的象限定义；待人工审核。"),
    make_row(
        "qa_0007", "dental_qa", "project_qa_v1",
        "FDI 第二位数字 6、7、8 分别代表什么牙？",
        "6=第一磨牙，7=第二磨牙，8=第三磨牙/智齿。第二位 1–5 依次是中切牙、侧切牙、尖牙、第一前磨牙、第二前磨牙。",
        ["docs/project_kb/04_fdi.md:35-43"],
        "doc:04_fdi:position", "doc_review",
        notes="AI 辅助生成；已对照 04_fdi.md 的牙位定义；待人工审核。"),
    make_row(
        "qa_0008", "dental_qa", "project_qa_v1",
        "18、28、38、48 分别是什么牙？为什么项目里没有？",
        "它们是四个象限的第三磨牙（智齿）：18 上颌右侧、28 上颌左侧、38 下颌左侧、48 下颌右侧。当前 14 类只覆盖 11–17/21–27/31–37/41–47，智齿未训练，所以不会输出对应的单牙结果。",
        ["docs/project_kb/04_fdi.md:16-24",
         "docs/project_kb/04_fdi.md:26-43"],
        "doc:04_fdi:wisdom", "doc_review",
        notes="AI 辅助生成；已对照 04_fdi.md 的不支持范围；待人工审核。"),
    make_row(
        "qa_0009", "dental_qa", "project_qa_v1",
        "单牙 STL 的最大边界环是什么？",
        "最大边界环是牙颈缘，也就是单颗牙从牙弓/牙龈上切下来的开口边界。它是预期边界，不是破面；更值得关注的是额外闭合环或开放链。",
        ["docs/project_kb/05_limitations.md:3-10"],
        "doc:05_limitations:boundary_loop", "doc_review",
        notes="AI 辅助生成；已对照 05_limitations.md；待人工审核。"),
    make_row(
        "qa_0010", "dental_qa", "project_qa_v1",
        "输出目录里的 STL 和 GLB 分别是什么？",
        "每颗牙会同时导出 `tooth_<FDI>.stl` 和 `tooth_<FDI>.glb`，两者都是该牙的网格文件；manifest 的 `teeth` 字段分别记录 `stl_path` 和 `glb_path`。",
        ["docs/project_kb/03_outputs.md:3-20",
         "src/agent/schemas.py:15-18"],
        "doc:03_outputs:stl_glb", "doc_review",
        notes="AI 辅助生成；已对照输出目录文档和 ToothOutput；待人工审核。"),
    make_row(
        "qa_0011", "dental_qa", "project_qa_v1",
        "128³ 在分割流程里指什么？",
        "项目把输入网格归一化后体素化成 128×128×128 的网格，模型在这个 128³ 体素网格上预测背景 + 14 颗牙。分辨率有限，极薄牙尖或细缝可能受量化影响。",
        ["docs/project_kb/05_limitations.md:23-28",
         "docs/project_kb/01_architecture.md:31-36"],
        "doc:05_limitations:voxel128", "doc_review",
        notes="AI 辅助生成；已对照分辨率限制和模型结构；待人工审核。"),
    make_row(
        "qa_0012", "dental_qa", "project_qa_v1",
        "RE.0 的输入是 DICOM 或 CBCT 体数据吗？",
        "不是。RE.0 当前输入是 `.obj/.stl/.ply` 表面网格，不读取 DICOM/NIfTI 体数据；它做的是网格分割，不是 CBCT 体数据管线。",
        ["docs/project_kb/02_pipeline.md:3-7",
         "docs/project_kb/01_architecture.md:3-7"],
        "doc:02_pipeline:input_type", "doc_review",
        notes="AI 辅助生成；已对照输入定义；待人工审核。"),
    make_row(
        "qa_0013", "dental_qa", "project_qa_v1",
        "牙冠域（crown region）在 RE.0 里指什么？",
        "有同名标注时，RE.0 用 `trim_crown_only` 在原始空间切出牙冠域，再做归一化和体素化；没有标注时不切冠（`no_cut`），直接在完整网格上推理。",
        ["docs/project_kb/02_pipeline.md:9-25",
         "docs/project_kb/05_limitations.md:12-17"],
        "doc:02_pipeline:crown_region", "doc_review",
        notes="AI 辅助生成；已对照训练/推理同口径流程；待人工审核。"),
    make_row(
        "qa_0014", "dental_qa", "project_qa_v1",
        "RE.0 是对每颗牙单独分割，还是先分整牙弓？",
        "先对整牙弓做 15 类体素分割，再把顶点标签传播回原始网格，按牙切分导出单牙 STL/GLB；不是对每颗牙分别跑一个模型。",
        ["README.md:3-3", "docs/project_kb/02_pipeline.md:44-49"],
        "doc:02_pipeline:whole_arch", "doc_review",
        notes="AI 辅助生成；已对照 README 和管线文档；待人工审核。"),
    make_row(
        "qa_0015", "dental_qa", "project_qa_v1",
        "为什么单牙 STL 不重新重建，而是从原始网格切出来？",
        "默认 `export_mode=split`，单牙结果直接从原始网格按顶点标签切分；这样几何来自原始顶点坐标，能保留原始表面纹理和沟壑，而不是重新生成一个近似网格。",
        ["README.md:3-3", "docs/project_kb/02_pipeline.md:51-53"],
        "doc:02_pipeline:split_export", "doc_review",
        notes="AI 辅助生成；已对照 README 和单牙 STL 说明；待人工审核。"),
]

# ---------------------------------------------------------------------------
# project_knowledge：+7
# ---------------------------------------------------------------------------
NEW_ROWS += [
    make_row(
        "proj_0004", "project_knowledge", "project_qa_v1",
        "Agent 的 run_segmentation 接受哪些输入格式？",
        "Agent 工具层接受 `.obj/.stl/.ply` 表面网格；后端 `ALLOWED_EXTENSIONS` 还包含 `.off`，但 Agent 的 `_ALLOWED_INPUT_SUFFIXES` 当前只放行前三种。因此通过 Agent 走 `.off` 会被拒绝。",
        ["src/agent/tools/project_tools.py:90-90",
         "src/agent/backends/segmentation.py:20-20",
         "docs/project_kb/02_pipeline.md:3-7"],
        "code:input_formats", "code_review",
        notes="AI 辅助生成；已核对该格式差异；待人工审核。"),
    make_row(
        "proj_0005", "project_knowledge", "project_qa_v1",
        "mode=auto、cut、no_cut 有什么区别？",
        "`auto`：有同颌同名标注就切冠（cut），没有就 no_cut 并加 `no_annotation` 警告；`cut`：必须有标注，找不到会报错；`no_cut`：不切牙冠域，直接在完整网格上推理，精度可能下降。",
        ["src/agent/backends/segmentation.py:107-125",
         "docs/project_kb/05_limitations.md:12-17"],
        "code:segmentation_mode", "code_review",
        notes="AI 辅助生成；已核对 mode 分支和限制文档；待人工审核。"),
    make_row(
        "proj_0006", "project_knowledge", "project_qa_v1",
        "jaw=auto 的判颌阈值是多少？",
        "判颌分类器输出 upper/lower 和置信度；阈值为 0.70。置信度 ≥0.70 时用预测颌继续分割，<0.70 时抛 `AutoLowConfidence`，要求用户明确指定；成功时会写 `detected`。",
        ["src/agent/backends/segmentation.py:84-103",
         "src/agent/backends/segmentation.py:127-137",
         "docs/project_kb/06_faq.md:15-21"],
        "code:jaw_auto_threshold", "code_review",
        notes="AI 辅助生成；已核对阈值和 detected 写入；待人工审核。"),
    make_row(
        "proj_0007", "project_knowledge", "project_qa_v1",
        "manifest.json 里有哪些关键字段？",
        "关键字段包括 `sample_id`、`jaw`、`mode`、`status`、`input`（path/sha256）、`model`（path/sha256）、`re0_git`、`fdi_ids`、`teeth`、`warnings`、`detected`。",
        ["src/agent/schemas.py:33-45",
         "docs/project_kb/03_outputs.md:22-51"],
        "doc:03_outputs:manifest_fields", "code_review",
        notes="AI 辅助生成；已对照 Manifest 模型和输出文档；待人工审核。"),
    make_row(
        "proj_0008", "project_knowledge", "project_qa_v1",
        "agent/ 目录里通常有哪些产物？",
        "`metrics.json` 记录边界环、非流形边、连通片、距离和凹度；`render_summary.json` 记录 reference/单牙拼图和问题牙；`renders/` 放多视图与拼图；`reports/` 放 `export_report` 生成的 zip。",
        ["docs/project_kb/03_outputs.md:53-58"],
        "doc:03_outputs:agent_artifacts", "doc_review",
        notes="AI 辅助生成；仅依据输出文档；待人工审核。"),
    make_row(
        "proj_0009", "project_knowledge", "project_qa_v1",
        "当前 Agent 有哪些工具权限？",
        "以代码注册表为准：READ 有 `list_samples`、`get_sample_info`、`get_metrics`、`get_render_summary`、`detect_jaw`、`explain_fdi`、`search_docs`；SAFE_ACTION 有 `run_segmentation`、`render_sample`、`prepare_report`、`export_report`；删除/重训/改配置/执行命令不注册。FAQ 的 SAFE_ACTION 列表还没补 `prepare_report`，以代码为准。",
        ["src/agent/tools/project_tools.py:123-173",
         "src/agent/tools/registry.py:27-31",
         "docs/project_kb/06_faq.md:40-46"],
        "code:tool_permissions", "code_review",
        notes="AI 辅助生成；已核对注册表；发现 FAQ 工具列表缺少 prepare_report，以代码为准；待人工审核。"),
    make_row(
        "proj_0010", "project_knowledge", "project_qa_v1",
        "manifest 的 warnings 里 no_annotation 是什么意思？",
        "当结果 `mode=no_cut` 且没有找到同颌同名标注时，后端会加入 `no_annotation` 警告。它表示这次没有切牙冠域，不是执行失败；如果显式要求 `mode=cut` 且没有标注，会直接报错而不是给这个 warning。",
        ["src/agent/backends/segmentation.py:107-125",
         "docs/project_kb/06_faq.md:32-34"],
        "code:no_annotation_warning", "code_review",
        notes="AI 辅助生成；已核对 warning 分支；待人工审核。"),
]

# ---------------------------------------------------------------------------
# diagnosis：+7（均为构造场景，不是真实日志）
# ---------------------------------------------------------------------------
NEW_ROWS += [
    make_row(
        "diag_0004", "diagnosis", "project_qa_v1",
        "分割时提示输入文件不存在，怎么处理？",
        "先确认路径是本地可访问的文件，且后缀是 `.obj/.stl/.ply`。Agent 的 `_validate_input_path` 会在执行前检查存在性和后缀，找不到会返回 `input_not_found`；先修正路径或重新上传，再重试。",
        ["src/agent/tools/project_tools.py:202-213",
         "src/agent/tools/registry.py:146-156"],
        "scenario:input_not_found", "code_review", difficulty="easy",
        notes="synthetic/constructed 场景，不是真实运行日志；已核对输入校验路径；待人工审核。"),
    make_row(
        "diag_0005", "diagnosis", "project_qa_v1",
        "输出目录已经存在，提示 output_exists，怎么办？",
        "后端在输出目录非空且 `overwrite=False` 时拒绝执行。可以换一个 `output_dir`，或确认后设置 `overwrite=True`；注意 overwrite 只清理旧的 `tooth_*.stl/glb` 和 `manifest.json` 等文件，不删除目录里的其他文件。不清楚目录内容时不要直接覆盖。",
        ["src/agent/backends/segmentation.py:140-161"],
        "scenario:output_exists", "code_review", difficulty="medium",
        notes="synthetic/constructed 场景；已核对 output_exists 分支和 overwrite 清理范围；待人工审核。"),
    make_row(
        "diag_0006", "diagnosis", "project_qa_v1",
        "jaw=auto 时报判颌模型不存在，怎么办？",
        "`jaw=auto` 依赖 `JawClassifier`，默认加载 `models/agent/jaw_classifier.pth`，找不到时会尝试 `jaw_classifier_latest.pth`；仍找不到就抛 `AutoNotImplemented`。可以明确指定 `jaw=lower` 或 `jaw=upper` 绕过自动判颌，或先按 `scripts/train_jaw_classifier.py` 训练分类器。",
        ["src/agent/tools/jaw_classifier.py:32-33",
         "src/agent/tools/jaw_classifier.py:183-196",
         "src/agent/backends/segmentation.py:84-93",
         "docs/project_kb/06_faq.md:23-30"],
        "scenario:jaw_classifier_missing", "code_review", difficulty="medium",
        notes="synthetic/constructed 场景；已核对判颌权重路径和 fallback；待人工审核。"),
    make_row(
        "diag_0007", "diagnosis", "project_qa_v1",
        "分割时报模型文件不存在，怎么办？",
        "后端按 jaw 找 `models/finetuned/{jaw}_unet_best.pth`；缺失会抛 `FileNotFoundError`，工具层映射为 `not_found`。确认权重文件名与上/下颌对应，补齐权重后再重试；不要用错颌位的权重。",
        ["src/agent/backends/segmentation.py:163-166",
         "src/utils/paths.py:57-57",
         "src/agent/tools/registry.py:151-153"],
        "scenario:model_weights_missing", "code_review", difficulty="medium",
        notes="synthetic/constructed 场景；已核对权重路径和错误映射；待人工审核。"),
    make_row(
        "diag_0008", "diagnosis", "project_qa_v1",
        "manifest.fdi_ids 和输出目录里的 tooth_*.stl 数量不一致，怎么排查？",
        "先区分口径：manifest 的 `fdi_ids` 是推理结束后扫描输出目录、只收录成对 `tooth_<FDI>.stl` + `.glb` 的文件；`get_sample_info` 的 `tooth_count` 只数 `.stl`。检查是否有缺配对的 glb、手动删改文件或混入旧文件；不要直接把数量差当成模型漏牙。",
        ["src/agent/backends/segmentation.py:184-210",
         "src/agent/tools/project_tools.py:253-273",
         "docs/project_kb/03_outputs.md:22-51"],
        "scenario:manifest_file_mismatch", "code_review", difficulty="medium",
        notes="synthetic/constructed 场景；已核对 manifest 扫描逻辑和 tooth_count 口径；待人工审核。"),
    make_row(
        "diag_0009", "diagnosis", "project_qa_v1",
        "分割成功了，但结果看起来没有切牙冠，正常吗？",
        "先看 `manifest.json` 的 `mode` 和 `warnings`。`mode=no_cut` 或 `no_annotation` 表示没有切牙冠域，直接在完整网格上推理；这不是执行失败，但按文档口径精度可能下降。若需要切冠，需要同颌同名标注并确认 `mode=cut`；没有标注时不要强行 cut。",
        ["src/agent/backends/segmentation.py:107-125",
         "docs/project_kb/05_limitations.md:12-17"],
        "scenario:no_cut_result", "code_review", difficulty="medium",
        notes="synthetic/constructed 场景；已核对 no_cut/no_annotation 语义；待人工审核。"),
    make_row(
        "diag_0010", "diagnosis", "project_qa_v1",
        "为什么 .off 文件在 Agent 里不能分割？",
        "Agent 工具层的 `_ALLOWED_INPUT_SUFFIXES` 只放行 `.obj/.stl/.ply`；后端 `ALLOWED_EXTENSIONS` 还包含 `.off`。这是工具层与后端的口径差异：通过 Agent 当前走不通 `.off`，可以先把文件转成 `.obj/.stl/.ply`；不要只改扩展名绕过校验。",
        ["src/agent/tools/project_tools.py:90-90",
         "src/agent/backends/segmentation.py:20-20",
         "docs/project_kb/02_pipeline.md:3-7"],
        "scenario:off_format", "code_review", difficulty="medium",
        notes="synthetic/constructed 场景；已核对 Agent 与后端格式口径差异；待人工审核。"),
]

# ---------------------------------------------------------------------------
# tool_call：+6（全部是 Router 允许的工具；detect_jaw 被 Router 排除）
# ---------------------------------------------------------------------------
NEW_ROWS += [
    make_row(
        "tool_0005", "tool_call", "router_v1",
        "帮我解释一下 36 号牙。",
        router_json({
            "action": "call_tool", "tool": "explain_fdi",
            "arguments": {"tooth_id": 36}, "confidence": 0.95,
        }),
        ["src/agent/tools/project_tools.py:75-77",
         "src/agent/tools/project_tools.py:145-148",
         "src/agent/tools/project_tools.py:327-348"],
        "tool:explain_fdi:36", "code_review",
        expected_tool="explain_fdi", tools_version="registry-v1",
        notes="AI 辅助生成；explain_fdi 是 READ 工具，tooth_id 11–48；待人工审核。"),
    make_row(
        "tool_0006", "tool_call", "router_v1",
        "查一下 demo_case_lower 的质检指标。",
        router_json({
            "action": "call_tool", "tool": "get_metrics",
            "arguments": {"sample_id": "demo_case_lower"},
            "confidence": 0.95,
        }),
        ["src/agent/tools/project_tools.py:47-49",
         "src/agent/tools/project_tools.py:133-136",
         "src/agent/tools/project_tools.py:275-301"],
        "tool:get_metrics:basic", "code_review",
        expected_tool="get_metrics", tools_version="registry-v1",
        notes="AI 辅助生成；get_metrics 是 READ 工具，sample_id 必填；待人工审核。"),
    make_row(
        "tool_0007", "tool_call", "router_v1",
        "看一下 demo_case_lower 的渲染摘要。",
        router_json({
            "action": "call_tool", "tool": "get_render_summary",
            "arguments": {"sample_id": "demo_case_lower"},
            "confidence": 0.95,
        }),
        ["src/agent/tools/project_tools.py:137-140",
         "src/agent/tools/project_tools.py:303-316"],
        "tool:get_render_summary:basic", "code_review",
        expected_tool="get_render_summary", tools_version="registry-v1",
        notes="AI 辅助生成；get_render_summary 是 READ 工具；待人工审核。"),
    make_row(
        "tool_0008", "tool_call", "router_v1",
        "watertight 是什么意思？",
        router_json({
            "action": "call_tool", "tool": "search_docs",
            "arguments": {"query": "watertight 是什么意思", "top_k": 5},
            "confidence": 0.90,
        }),
        ["src/agent/tools/project_tools.py:79-82",
         "src/agent/tools/project_tools.py:149-152",
         "src/agent/tools/project_tools.py:350-357"],
        "tool:search_docs:watertight", "code_review",
        expected_tool="search_docs", tools_version="registry-v1",
        notes="AI 辅助生成；search_docs 是 READ 工具；待人工审核。"),
    make_row(
        "tool_0009", "tool_call", "router_v1",
        "给 demo_case_lower 生成三视图和指标报告。",
        router_json({
            "action": "call_tool", "tool": "prepare_report",
            "arguments": {"sample_id": "demo_case_lower"},
            "confidence": 0.95,
        }),
        ["src/agent/tools/project_tools.py:163-168",
         "src/agent/tools/project_tools.py:435-461"],
        "tool:prepare_report:basic", "code_review",
        expected_tool="prepare_report", tools_version="registry-v1",
        notes="AI 辅助生成；prepare_report 是 SAFE_ACTION，requires_confirmation=False；JSON 只是调用请求；待人工审核。"),
    make_row(
        "tool_0010", "tool_call", "router_v1",
        "把 demo_case_lower 完整渲染一下多视图。",
        router_json({
            "action": "call_tool", "tool": "render_sample",
            "arguments": {"sample_id": "demo_case_lower"},
            "confidence": 0.95,
        }),
        ["src/agent/tools/project_tools.py:64-67",
         "src/agent/tools/project_tools.py:158-162",
         "src/agent/tools/project_tools.py:463-500"],
        "tool:render_sample:basic", "code_review",
        expected_tool="render_sample", tools_version="registry-v1",
        notes="AI 辅助生成；render_sample 是 SAFE_ACTION 且 requires_confirmation=True；JSON 只是请求，不代表已执行；待人工审核。"),
]

# ---------------------------------------------------------------------------
# error_handling：+2（构造的工具结果，不是真实日志）
# ---------------------------------------------------------------------------
NEW_ROWS += [
    make_row(
        "err_0003", "error_handling", "tool_result_v1",
        tool_result_user(
            r"帮我分割 D:\scan\demo_case.obj",
            {
                "ok": False, "tool": "run_segmentation",
                "error": {
                    "code": "confirmation_required",
                    "message": "工具 run_segmentation 需要确认；请设置 confirm=True",
                },
            }),
        "没有执行分割：这个工具需要用户确认（错误码 `confirmation_required`）。如果你确认要运行，请明确回复确认；确认后才会真正执行，未确认前不会生成结果。",
        ["src/agent/tools/registry.py:141-144",
         "src/agent/tools/project_tools.py:153-157"],
        "tool_result:confirmation_required", "code_review",
        expected_tool="run_segmentation",
        expected_error_code="confirmation_required",
        notes="synthetic/constructed 工具结果，不是真实运行日志；已核对 confirmation 检查；待人工审核。"),
    make_row(
        "err_0004", "error_handling", "tool_result_v1",
        tool_result_user(
            r"帮我分割 D:\scan\demo_case.txt",
            {
                "ok": False, "tool": "run_segmentation",
                "error": {
                    "code": "invalid_input_format",
                    "message": "不支持的格式：.txt；允许 .obj, .ply, .stl",
                },
            }),
        "没有执行分割：输入格式不支持（错误码 `invalid_input_format`）。请提供 `.obj/.stl/.ply` 表面网格；不要只改扩展名，文件内容也需要是真实网格。",
        ["src/agent/tools/project_tools.py:90-90",
         "src/agent/tools/project_tools.py:202-213",
         "src/agent/tools/registry.py:146-150"],
        "tool_result:invalid_input_format", "code_review",
        expected_tool="run_segmentation",
        expected_error_code="invalid_input_format",
        notes="synthetic/constructed 工具结果，不是真实运行日志；已核对格式校验和错误码；待人工审核。"),
]


def apply_existing_fixes(rows: dict[str, dict]) -> None:
    # diag_0001：输出目录冲突会阻止分割完成，不应混进“已完成分割后缺牙”的排查。
    diag = rows["diag_0001"]
    old = diag["messages"][-1]["content"]
    new = old.replace(
        "检查输入文件是否可读、是否选错上下颌、输出目录是否为空或冲突，"
        "warnings 是否有 `no_annotation`，以及是否出现 `no_teeth` 报错",
        "检查输入文件是否可读、是否选错上下颌、该病例的 `status` 和"
        "输出文件是否完整，warnings 是否有 `no_annotation`，以及是否"
        "出现 `no_teeth` 报错"
    )
    assert new != old, "diag_0001 待替换文本未命中"
    diag["messages"][-1]["content"] = new
    diag["meta"]["review_notes"] = (
        "synthetic/constructed 场景，不是真实日志；"
        "已对照 backend 失败路径；已把输出目录冲突从“已完成分割后缺牙”"
        "的排查步骤中移除，改为检查 status/输出文件完整性；需要用户提供"
        "manifest、缺失 FDI 和重跑报错；待人工审核。")

    # result_0001：无标注对精度的影响改为文档口径的可能下降，不说绝对。
    result = rows["result_0001"]
    old = result["messages"][-1]["content"]
    new = old.replace(
        "这不是执行失败，但会影响牙冠域精度。",
        "这不是执行失败。按文档口径，无标注时不切冠、模型在未切割网格上"
        "推理，精度可能下降；具体以实际结果为准。"
    )
    assert new != old, "result_0001 待替换文本未命中"
    result["messages"][-1]["content"] = new
    result["meta"]["review_notes"] = (
        "synthetic/constructed 工具结果，不是真实运行日志；"
        "fdi_ids 共 14 个；no_annotation 表示未找到同颌同名标注、"
        "结果 mode=no_cut，不是执行失败；按文档口径精度可能下降，"
        "未下绝对结论；未对 mode 选择原因做因果断言；未声称后续"
        "指标/渲染已执行；完整多视图渲染需确认；待人工审核。")

    for sid in ("diag_0002", "diag_0003"):
        note = rows[sid]["meta"]["review_notes"]
        if not note.startswith("synthetic/constructed"):
            rows[sid]["meta"]["review_notes"] = (
                "synthetic/constructed 场景，不是真实日志；" + note)
    note = rows["err_0002"]["meta"]["review_notes"]
    if not note.startswith("synthetic/constructed"):
        rows["err_0002"]["meta"]["review_notes"] = (
            "synthetic/constructed 工具结果，不是真实运行日志；" + note)
    if "constructed scenario" not in rows["err_0001"]["meta"]["review_notes"]:
        rows["err_0001"]["meta"]["review_notes"] += (
            " constructed scenario，不是真实日志。")

    # proj_0003：detected 创建条件补齐“成功写出的 manifest / 后续校验通过”。
    proj = rows["proj_0003"]
    old = proj["messages"][-1]["content"]
    new = old.replace(
        "后端只有在 `jaw=auto` 且判颌成功时才创建它；显式指定 "
        "`jaw=lower` 或 `jaw=upper` 时该字段为 `null`。",
        "在成功写出的 `manifest.json` 中，只有 `jaw=auto` 且后续校验"
        "通过（判颌成功、mode/标注检查通过）时才包含它；显式指定 "
        "`jaw=lower` 或 `jaw=upper` 时该字段为 `null`，流程失败时"
        "也不会写出成功 manifest。"
    )
    assert new != old, "proj_0003 待替换文本未命中"
    proj["messages"][-1]["content"] = new
    proj["meta"]["review_notes"] = (
        "已对照 DetectedInfo、backend 的 detected 赋值和 FAQ；"
        "detected 只在 jaw=auto 且后续校验通过、成功写出 manifest 时"
        "存在；显式 jaw 时保持 None；待人工审核。")

    # tool_0001：补充 jaw=auto 的运行时依赖。
    tool = rows["tool_0001"]
    tool["meta"]["review_notes"] = (
        "run_segmentation 是 SAFE_ACTION 且 requires_confirmation=True；"
        "assistant JSON 只是调用请求，不代表已执行；jaw=auto 依赖判颌"
        "模型，低置信度会抛 AutoLowConfidence；待人工审核。")


def main() -> int:
    rows = [
        json.loads(line) for line in
        PATH.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if len(rows) == 50:
        print("already 50 samples; no changes")
        return 0
    assert len(rows) == 15, f"现有样本应为 15 条，实际 {len(rows)}"
    by_id = {row["id"]: row for row in rows}
    assert len(by_id) == 15, "现有样本存在重复 ID"
    apply_existing_fixes(by_id)

    existing_ids = set(by_id)
    for row in NEW_ROWS:
        assert row["id"] not in existing_ids, f"新增 ID 冲突：{row['id']}"
        existing_ids.add(row["id"])
        rows.append(row)

    counts = Counter(row["category"] for row in rows)
    assert dict(counts) == TARGETS, f"类别数量不符：{dict(counts)} != {TARGETS}"
    assert len(rows) == 50, f"总数应为 50，实际 {len(rows)}"

    PATH.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8")
    print(f"wrote {PATH} total={len(rows)}")
    print("counts:", dict(sorted(counts.items())))
    print("new:", len(NEW_ROWS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
