"""Day 8 VLM Router 测试（FakeVLM，不加载真实模型）。

运行：
    python tests/test_vlm_router.py
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

from src.agent.vlm.client import VLMError  # noqa: E402
from src.agent.vlm.router import VLMRouter  # noqa: E402

TOOL_SPECS = [
    {"name": "list_samples", "description": "列病例",
     "arguments_schema": {"properties": {"limit": {"type": "integer"}}}},
    {"name": "get_sample_info", "description": "病例信息",
     "arguments_schema": {"properties": {"sample_id": {"type": "string"}},
                          "required": ["sample_id"]}},
    {"name": "get_metrics", "description": "指标",
     "arguments_schema": {"properties": {"sample_id": {"type": "string"}},
                          "required": ["sample_id"]}},
    {"name": "get_render_summary", "description": "渲染摘要",
     "arguments_schema": {"properties": {"sample_id": {"type": "string"}},
                          "required": ["sample_id"]}},
    {"name": "explain_fdi", "description": "解释牙位",
     "arguments_schema": {"properties": {"tooth_id": {"type": "integer"}}}},
    {"name": "search_docs", "description": "项目文档",
     "arguments_schema": {"properties": {"query": {"type": "string"}}}},
    {"name": "run_segmentation", "description": "跑分割",
     "arguments_schema": {"properties": {"input_path": {"type": "string"}}}},
    {"name": "render_sample", "description": "渲染",
     "arguments_schema": {"properties": {"sample_id": {"type": "string"}}}},
    {"name": "export_report", "description": "导出",
     "arguments_schema": {"properties": {"sample_id": {"type": "string"}}}},
    {"name": "prepare_report", "description": "生成三视图与指标报告",
     "arguments_schema": {"properties": {"sample_id": {"type": "string"}},
                          "required": ["sample_id"]}},
    {"name": "detect_jaw", "description": "判颌",
     "arguments_schema": {"properties": {"input_path": {"type": "string"}}}},
]


class FakeVLMClient:
    def __init__(self, payload):
        self.payload = payload

    def generate(self, messages, max_new_tokens=512, max_pixels=None):
        return "{}"

    def generate_json(self, messages, max_new_tokens=512, max_pixels=None):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


def _route(payload):
    return VLMRouter(FakeVLMClient(payload), TOOL_SPECS).route("测试")


def test_tool_call_mappings():
    route = _route({
        "action": "call_tool", "tool": "get_sample_info",
        "arguments": {"sample_id": "01343APK_upper"},
        "confidence": 0.92,
    })
    assert route.intent == "sample_report"
    assert route.arguments["sample_id"] == "01343APK_upper"
    assert route.arguments["include_metrics"] is False

    route = _route({
        "action": "call_tool", "tool": "get_metrics",
        "arguments": {"sample_id": "01343APK_upper"},
        "confidence": 0.92,
    })
    assert route.intent == "sample_report"
    assert route.arguments["include_metrics"] is True

    route = _route({
        "action": "call_tool", "tool": "explain_fdi",
        "arguments": {"tooth_id": 16}, "confidence": 0.9,
    })
    assert route.intent == "explain_fdi"
    assert route.arguments["tooth_id"] == 16

    route = _route({
        "action": "call_tool", "tool": "search_docs",
        "arguments": {"query": "为什么没有18号牙", "top_k": 5},
        "confidence": 0.9,
    })
    assert route.intent == "search_docs"
    assert route.arguments["query"] == "为什么没有18号牙"

    route = _route({
        "action": "call_tool", "tool": "run_segmentation",
        "arguments": {"input_path": "D:\\scan\\foo.obj", "jaw": "auto"},
        "confidence": 0.9,
    })
    assert route.intent == "run_segmentation"
    assert route.arguments["input_path"].endswith("foo.obj")


class RescueFakeClient(FakeVLMClient):
    def __init__(self, payload, answer="我是 RE.0 的齿科 3D 助手。"):
        super().__init__(payload)
        self.answer = answer

    def generate(self, messages, max_new_tokens=512):
        return self.answer


def test_format_error_unsupported_recovers():
    # 模型把“上次不是合法 JSON”包装成 unsupported，不能原样透传。
    router = VLMRouter(RescueFakeClient({
        "action": "unsupported", "reason": "未找到有效的 JSON 对象",
        "confidence": 0.0,
    }), TOOL_SPECS)
    route = router.route("你好，你是谁啊")
    assert route.intent == "vlm_answer"
    assert "RE.0" in route.arguments["text"]


def test_json_failure_recovers_to_answer():
    router = VLMRouter(RescueFakeClient(VLMError("VLM JSON 解析失败")),
                       TOOL_SPECS)
    route = router.route("你是谁")
    assert route.intent == "vlm_answer"


def test_mesh_path_pre_routes_without_model():
    # 2B 认不出 Windows 路径，带路径的分割请求按字面提取。
    router = VLMRouter(FakeVLMClient(VLMError("不应调用模型")), TOOL_SPECS)
    route = router.route(r"帮我分割 D:\scan\foo.obj")
    assert route.intent == "run_segmentation"
    assert route.arguments["input_path"] == r"D:\scan\foo.obj"


def test_placeholder_answer_recovers():
    router = VLMRouter(RescueFakeClient({
        "action": "answer", "text": "...", "confidence": 0.9,
    }), TOOL_SPECS)
    route = router.route("给我讲个笑话")
    assert route.intent == "vlm_answer"
    assert route.arguments["text"] != "..."


def test_real_unsupported_stays_unsupported():
    router = VLMRouter(RescueFakeClient({
        "action": "unsupported", "reason": "删除病例操作不可行",
        "confidence": 1.0,
    }), TOOL_SPECS)
    assert router.route("删除这个病例").intent == "unsupported"


def test_answer_clarify_unsupported():
    assert _route({
        "action": "answer", "text": "你好", "confidence": 0.9,
    }).intent == "vlm_answer"
    assert _route({
        "action": "clarify", "question": "哪个病例？", "confidence": 0.7,
    }).intent == "clarify"
    assert _route({
        "action": "unsupported", "reason": "危险操作", "confidence": 0.9,
    }).intent == "unsupported"


def test_answer_without_confidence_passes():
    # 2B 经常在 answer 里漏写 confidence；默认 0.5 也应按文本回答，
    # 而不是整体回退规则版。
    route = _route({
        "action": "answer", "text": "我可以查病例、解释牙位和检索项目知识。",
    })
    assert route.intent == "vlm_answer"
    assert "查病例" in route.arguments["text"]


def test_low_confidence_still_uses_model():
    # 模型版不在消息级别按置信度改走规则路由。
    route = _route({
        "action": "call_tool", "tool": "list_samples",
        "arguments": {}, "confidence": 0.3,
    })
    assert route.intent == "list_samples"


def test_prepare_report_maps_to_analyze_sample():
    # 注册表里有 prepare_report，VLM 选中它时不能落到「未映射的工具」。
    route = _route({
        "action": "call_tool", "tool": "prepare_report",
        "arguments": {"sample_id": "01343APK_upper_tooltest"},
        "confidence": 0.9,
    })
    assert route.intent == "analyze_sample"
    assert route.arguments["sample_id"] == "01343APK_upper_tooltest"

    try:
        _route({
            "action": "call_tool", "tool": "prepare_report",
            "arguments": {}, "confidence": 0.9,
        })
    except VLMError:
        pass
    else:
        raise AssertionError("缺 sample_id 应抛 VLMError")


def test_invalid_tool_raises():
    try:
        _route({
            "action": "call_tool", "tool": "delete_sample",
            "arguments": {}, "confidence": 0.9,
        })
    except VLMError:
        pass
    else:
        raise AssertionError("未注册工具应抛 VLMError")


def main():
    tests = [
        test_tool_call_mappings,
        test_format_error_unsupported_recovers,
        test_json_failure_recovers_to_answer,
        test_mesh_path_pre_routes_without_model,
        test_placeholder_answer_recovers,
        test_real_unsupported_stays_unsupported,
        test_answer_clarify_unsupported,
        test_answer_without_confidence_passes,
        test_low_confidence_still_uses_model,
        test_prepare_report_maps_to_analyze_sample,
        test_invalid_tool_raises,
    ]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"  PASS  {test.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL  {test.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {test.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
