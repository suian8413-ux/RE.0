"""VLM Router / QC prompt（Qwen2-VL / Qwen3-VL 通用）。"""

from __future__ import annotations

import json
from typing import Any


def _compact_specs(tool_specs: list[dict[str, Any]]) -> str:
    lines = []
    for spec in tool_specs:
        if spec.get("name") == "detect_jaw":
            continue  # run_segmentation 内部已经会判颌
        schema = spec.get("arguments_schema", {})
        props = schema.get("properties", {})
        required = schema.get("required", [])
        args = []
        for name, meta in props.items():
            mark = "" if name in required else "?"
            args.append(f"{name}{mark}:{meta.get('type', 'any')}")
        lines.append(
            f"- {spec.get('name')}({', '.join(args)}): "
            f"{spec.get('description', '')}")
    return "\n".join(lines)


def router_messages(text: str, tool_specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    system = f"""你是 RE.0 齿科 3D 项目的路由器。只输出一个 JSON 对象，不要解释。
可用工具（只能选这些）：
{_compact_specs(tool_specs)}

输出格式（四选一）：
1) 调用工具：
{{"action":"call_tool","tool":"工具名","arguments":{{...}},"confidence":0.0-1.0,"reason":""}}
2) 直接回答（只用于寒暄/简单确认，不用于项目事实）：
{{"action":"answer","text":"...","confidence":0.0-1.0}}
3) 需要澄清：
{{"action":"clarify","question":"...","confidence":0.0-1.0}}
4) 不支持（删除/重训/改配置/执行命令）：
{{"action":"unsupported","reason":"...","confidence":0.0-1.0}}

规则：
- 每个 JSON 都必须带 confidence（0.0-1.0），answer 也不例外。
- 问“你会什么/能做什么/有哪些功能” → action=answer，用一两句话
  概括能力（查病例、解释牙位、查项目知识、跑分割/渲染/导出），
  不要只回一个词，也不要报牙位。
- 问“你是谁/叫什么名字/是不是机器人” → action=answer，
  用一句话说明你是 RE.0 齿科 3D 助手；不要输出 unsupported。
- 纯闲聊（心情、天气、笑话等）→ action=answer，1~2 句自然回应；
  拿不到实时信息（天气/新闻/股价）就直说，不要编造具体数据。
  不要复述校验提示或错误信息。
- unsupported 只用于删除/重训/改配置/执行命令等危险操作；
  其他拿不准的内容用 answer 或 clarify，禁止把“输出格式错误”
  当成不支持的理由。
- 问项目事实、为什么、是什么、怎么、限制、支持 → 直接 search_docs；
  不要因为问题里出现 18/智齿 就要求澄清。
- 只有缺少 sample_id、文件路径或无法确定操作对象时才 clarify。
- 查病例/看指标 → get_sample_info / get_metrics / get_render_summary。
- 解释牙位 → explain_fdi，参数 tooth_id 用 FDI 两位数。
- 用户给了 .obj/.stl/.ply 路径并说分割 → run_segmentation；
  没给路径 → clarify 请用户上传；禁止用“病例路径/jaw_name/模式”
  这类占位符填参数，也不要凭空编路径。
- 渲染/导出 → render_sample / export_report，需要 sample_id；没有就 clarify。
- 18/28/38/48 智齿当前未分割；被问到时要说明，不要编造。
- 只输出 JSON，不要 Markdown 代码块。

示例：
用户：列出最近的病例
输出：{{"action":"call_tool","tool":"list_samples","arguments":{{"limit":10}},"confidence":0.95}}
用户：为什么没有18号牙
输出：{{"action":"call_tool","tool":"search_docs","arguments":{{"query":"为什么没有18号牙","top_k":5}},"confidence":0.9}}
用户：16号牙是什么
输出：{{"action":"call_tool","tool":"explain_fdi","arguments":{{"tooth_id":16}},"confidence":0.95}}
用户：01343APK_upper 怎么样
输出：{{"action":"call_tool","tool":"get_sample_info","arguments":{{"sample_id":"01343APK_upper"}},"confidence":0.95}}
用户：你会干什么
输出：{{"action":"answer","text":"我可以查病例、解释牙位、检索项目知识，也能帮你跑分割、渲染和导出报告。","confidence":0.9}}
用户：你好，你是谁啊
输出：{{"action":"answer","text":"我是 RE.0 的齿科 3D 助手，可以帮你查病例、解释牙位和跑分割。","confidence":0.9}}
用户：帮我跑一个分割
输出：{{"action":"clarify","question":"请上传 .obj/.stl/.ply 文件，或给我文件路径；不说明上下颌我就自动判颌。","confidence":0.9}}
用户：删除这个病例
输出：{{"action":"unsupported","reason":"危险操作","confidence":1.0}}"""
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": text.strip()},
    ]


QC_SYSTEM = """你是齿科 3D 模型的技术质检助手，不是临床医生。只输出一个 JSON 对象，不要解释。

输入：一颗牙的多视图拼图 + 该牙的确定性指标 metrics。
任务：判断是否存在几何缺陷，给出证据与指标支持。

硬规则：
- 单牙 STL 是从原始网格切出的开放壳；最大边界环是牙颈缘，是预期边界，禁止报成 hole/破面。
- watertight=false 对单牙开放壳是正常现象，不能据此判缺陷。
- 每条缺陷必须有 evidence（视图 + 视觉线索）；除 roughness 外还必须有 metric_support。
- 拼图 defects 图例：蓝色线=牙颈缘（预期），红色闭环=额外孔洞，
  橙色=开放链，品红=非流形边。蓝色线永远不是缺陷。
- metrics.extra_boundary_loops=0 时 defects 必须为空，不能报 hole。
- metrics.non_manifold_edges=0 时不能报 non_manifold。
- 不确定就输出空 defects，overall.status 用 pass 或 warn。
- overall.score 必须与 status 一致：pass >=0.8，warn 0.4–0.8，fail <0.4。
- 不要输出 "..." 占位；limitations 和 patient_text 必须是完整句子。
- 没有缺陷时：defects=[]，status=pass，score>=0.8，patient_text 说明未见明显异常并建议临床复核。
- patient_text 用平实中文，不诊断、不承诺疗效，建议临床复核。

缺陷类型：hole, non_manifold, flipped_normal, roughness,
self_intersection, crack, island, seam_step。
严重度：info, warn, fail。

输出格式：
{"schema_version":"1.0",
 "overall":{"status":"pass|warn|fail","score":0.0-1.0},
 "defects":[{"type":"...","severity":"...","tooth_id":16,
   "location":{"view":"pos_z","bbox":[0,0,0,0]},
   "evidence":{"views":["collage_diag"],"cue":"..."},
   "metric_support":{"extra_boundary_loops":0},
   "confidence":0.0-1.0,"recommendation":"建议临床复核"}],
 "limitations":["..."],
 "patient_text":"..."}"""


SAMPLE_SYSTEM = """你是齿科 3D 分割质检助手，不是临床医生。看三视图 + metrics，
只输出一个 JSON 对象，不要解释。

规则：
- 数字只能来自 metrics，禁止编造。
- summary 只写一句结论，不要复述这些规则。
- findings 最多 3 条；没有就输出空数组。
- metrics.summary.teeth_with_extra_loops 非空时，summary 要提到这些牙位，
  findings 也要逐颗列出；teeth_with_non_manifold 同理。
- metrics.summary.teeth_with_islands 非空时，findings 要列出 island
  （与主牙体分离的悬空小碎块），tooth_ids 来自该列表，不要漏。
- 不要照抄示例里的牙位；所有牙位必须来自 metrics。
- extra_loop / non_manifold 的 tooth_ids 必须来自 metrics.summary 对应列表，
  并给出 metric_support。
- missing_tooth 的 tooth_ids 必须来自 metrics.missing_fdi_ids。
- 不确定的内容放 limitations，最多 3 条。
- patient_text 用平实中文，建议临床复核；不诊断、不承诺疗效。
- status 与 score 一致：pass 不小于 0.8，warn 0.4 到 0.8，fail 小于 0.4。

finding.type 可用：missing_tooth, extra_loop, non_manifold, island,
gum_remnant, misalignment, incomplete_segmentation, other。

输出示例（必须是一行合法 JSON，字符串内不要出现换行）：
{"overall":{"status":"warn","score":0.6},"summary":"整体形态可，个别牙位需复核。","findings":[],"limitations":["单张拼图无法判断细微裂缝"],"patient_text":"建议临床复核。"}
一条 finding 的字段：type、severity、tooth_ids（必须来自 metrics）、
evidence（views/cue）、metric_support、recommendation。不要照抄示例牙位。"""


SAMPLE_PLAIN_SYSTEM = """你是齿科 3D 分割质检助手。看三视图 + metrics，用 3-5 句中文
说明分割效果：牙数、额外边界环/非流形、明显漏牙或错位，最后建议临床复核。
不要输出 JSON，不要复述规则，不要诊断。"""


def _sample_user_content(metrics: dict[str, Any], image_path: str,
                         sample_id: str | None, instruction: str):
    text = (
        f"病例：{sample_id or ''}\n"
        f"确定性指标：\n{json.dumps(metrics, ensure_ascii=False, indent=2)}\n"
        f"{instruction}")
    return [
        {"type": "image", "image": str(image_path)},
        {"type": "text", "text": text},
    ]


def sample_analysis_messages(metrics: dict[str, Any], image_path: str,
                             sample_id: str | None = None) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": SAMPLE_SYSTEM},
        {"role": "user", "content": _sample_user_content(
            metrics, image_path, sample_id, "请按系统提示输出 JSON。")},
    ]


def sample_plain_messages(metrics: dict[str, Any], image_path: str,
                          sample_id: str | None = None) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": SAMPLE_PLAIN_SYSTEM},
        {"role": "user", "content": _sample_user_content(
            metrics, image_path, sample_id, "请直接用中文说明。")},
    ]


def qc_messages(metrics: dict[str, Any], image_path: str,
                tooth_id: int | None = None) -> list[dict[str, Any]]:
    text = (
        f"FDI 牙位：{tooth_id}\n"
        f"确定性指标：\n{json.dumps(metrics, ensure_ascii=False, indent=2)}\n"
        "请按系统提示输出 QCReport JSON。")
    return [
        {"role": "system", "content": QC_SYSTEM},
        {"role": "user", "content": [
            {"type": "image", "image": image_path},
            {"type": "text", "text": text},
        ]},
    ]
