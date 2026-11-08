"""Day 5 工具层回归测试（不跑真实分割/渲染）。

覆盖：
  - 工具注册表与危险工具拒绝；
  - list_samples / get_sample_info / get_metrics / get_render_summary；
  - explain_fdi；
  - search_docs 关键词检索；
  - sample_id 路径穿越拒绝；
  - SAFE_ACTION 确认门禁；
  - export_report zip；
  - 审计日志写入。

运行：
    python tests/test_agent_tools.py
"""
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

from src.agent.tools.project_tools import ProjectToolbox  # noqa: E402
from src.agent.tools.registry import (  # noqa: E402
    PermissionLevel,
    ToolRegistry,
    ToolSpec,
)


def _make_project(root: Path, output: Path) -> None:
    sample = output / "01343APK_upper"
    sample.mkdir(parents=True)
    (sample / "tooth_11.stl").write_bytes(b"stl")
    (sample / "tooth_11.glb").write_bytes(b"glb")
    (sample / "manifest.json").write_text(json.dumps({
        "schema_version": "1.0",
        "sample_id": "01343APK_upper",
        "jaw": "upper",
        "mode": "cut",
        "status": "success",
        "detected": {"jaw": "upper", "jaw_confidence": 0.99},
        "teeth": [{"fdi_id": 11, "stl_path": "tooth_11.stl",
                   "glb_path": "tooth_11.glb"}],
        "fdi_ids": [11],
        "warnings": [],
    }, ensure_ascii=False), encoding="utf-8")
    agent = sample / "agent"
    agent.mkdir()
    (agent / "metrics.json").write_text(json.dumps({
        "schema_version": "1.0",
        "sample_id": "01343APK_upper",
        "jaw": "upper",
        "teeth": [{"fdi_id": 11, "extra_boundary_loops": 0,
                   "non_manifold_edges": 0}],
        "summary": {"tooth_count": 1},
    }, ensure_ascii=False), encoding="utf-8")
    (agent / "render_summary.json").write_text(json.dumps({
        "sample_id": "01343APK_upper",
        "teeth": [{"fdi_id": 11, "collage_diag": "renders/tooth_11/collage_diag.png"}],
    }, ensure_ascii=False), encoding="utf-8")
    docs = root / "docs"
    docs.mkdir()
    (docs / "faq.md").write_text(
        "# FAQ\n上颌输出目录带 _upper 后缀。\n下颌是 lower。\n",
        encoding="utf-8")


def test_registry_and_dangerous_rejection():
    registry = ToolRegistry()
    spec = ToolSpec(
        "delete_sample", "危险工具", PermissionLevel.DANGEROUS,
        type("Args", (object,), {}), lambda args: None)
    try:
        registry.register(spec)
    except ValueError:
        pass
    else:
        raise AssertionError("危险工具应被拒绝注册")


def test_toolbox_read_tools_and_export():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        output = root / "output"
        _make_project(root, output)
        toolbox = ProjectToolbox(
            root_dir=root, output_root=output,
            agent_python=root / "missing_python.exe")
        registry = toolbox.registry

        names = set(registry.names())
        for expected in {
            "list_samples", "get_sample_info", "get_metrics",
            "get_render_summary", "detect_jaw", "explain_fdi",
            "search_docs", "run_segmentation", "render_sample",
            "export_report",
        }:
            assert expected in names, f"缺少工具 {expected}"
        assert "delete_sample" not in names

        result = registry.call("list_samples", {"limit": 10})
        assert result.ok, result.error
        assert result.data["total"] == 1
        assert result.data["samples"][0]["sample_id"] == "01343APK_upper"

        result = registry.call("get_sample_info",
                               {"sample_id": "01343APK_upper"})
        assert result.ok, result.error
        assert result.data["manifest"]["jaw"] == "upper"
        assert result.data["tooth_count"] == 1

        result = registry.call("get_metrics",
                               {"sample_id": "01343APK_upper", "tooth_id": 11})
        assert result.ok, result.error
        assert result.data["tooth"]["fdi_id"] == 11

        result = registry.call("get_metrics",
                               {"sample_id": "01343APK_upper", "tooth_id": 16})
        assert not result.ok
        assert result.error.code == "tooth_not_found"

        result = registry.call("get_render_summary",
                               {"sample_id": "01343APK_upper"})
        assert result.ok, result.error
        assert result.data["available"] is True

        result = registry.call("explain_fdi", {"tooth_id": 16})
        assert result.ok, result.error
        assert result.data["arch"] == "upper"
        assert result.data["name"] == "第一磨牙"
        assert result.data["supported_by_current_model"] is True

        result = registry.call("explain_fdi", {"tooth_id": 18})
        assert result.ok, result.error
        assert result.data["supported_by_current_model"] is False

        result = registry.call("search_docs",
                               {"query": "上颌", "top_k": 3})
        assert result.ok, result.error
        assert result.data["results"], result.data

        # 路径穿越
        result = registry.call("get_sample_info", {"sample_id": "../evil"})
        assert not result.ok
        assert result.error.code == "invalid_sample_id"

        # SAFE_ACTION 未确认
        result = registry.call(
            "run_segmentation", {"input_path": "does_not_matter.obj"})
        assert not result.ok
        assert result.error.code == "confirmation_required"

        # export_report 自 M5-C 起需要确认（渲染/打包有副作用，
        # 与 run_segmentation 同门槛；无票据裸调用必须被拦下）
        result = registry.call(
            "export_report", {"sample_id": "01343APK_upper"})
        assert not result.ok
        assert result.error.code == "confirmation_required"

        # 走服务端票据流程后可执行（打包内容校验保留）
        from src.agent.v5.authorization import get_authority
        grant = get_authority().issue(
            principal="test", conversation_id="test_conv",
            plan_id="p_test", plan_version=1, step_id="s_export",
            tool_id="export_report",
            arguments={"sample_id": "01343APK_upper"},
            task_id="")
        result = registry.call(
            "export_report", {"sample_id": "01343APK_upper"},
            confirmation_token=grant.token,
            grant_context={"principal": "test",
                           "conversation_id": "test_conv",
                           "plan_id": "p_test", "plan_version": 1,
                           "step_id": "s_export"})
        assert result.ok, result.error
        zip_path = Path(result.data["zip_path"])
        assert zip_path.is_file()
        with zipfile.ZipFile(zip_path) as archive:
            names_in_zip = archive.namelist()
        assert "manifest.json" in names_in_zip
        assert "agent/metrics.json" in names_in_zip

        audit = output / "_agent" / "audit.jsonl"
        assert audit.is_file()
        lines = audit.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) >= 8
        json.loads(lines[-1])  # 每行都应是 JSON


def main():
    tests = [
        test_registry_and_dangerous_rejection,
        test_toolbox_read_tools_and_export,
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
