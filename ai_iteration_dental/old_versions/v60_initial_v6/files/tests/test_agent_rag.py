"""Day 6 项目知识库 RAG 测试。

覆盖：
  - Markdown 按标题切块；
  - 代码 docstring 切块；
  - BM25 中文检索与引用字段；
  - 文档更新后重建索引；
  - ProjectToolbox.search_docs 接入 RAG。

运行：
    python tests/test_agent_rag.py
"""
import os
import sys
import tempfile
from pathlib import Path

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

from src.agent.rag.index import (  # noqa: E402
    build_index, index_is_stale, load_index)
from src.agent.rag.ingest import collect_chunks  # noqa: E402
from src.agent.rag.retriever import RagRetriever  # noqa: E402
from src.agent.tools.project_tools import ProjectToolbox  # noqa: E402


def _make_docs(root: Path) -> None:
    docs = root / "docs" / "project_kb"
    docs.mkdir(parents=True)
    (docs / "04_fdi.md").write_text(
        "# FDI 牙位\n\n"
        "## 不支持的范围\n\n"
        "18/28/38/48 智齿当前不在模型类别内，不会生成 tooth_18.stl。\n",
        encoding="utf-8")
    (docs / "05_limitations.md").write_text(
        "# 限制\n\n"
        "## 单牙 STL\n\n"
        "单牙 STL 是开放壳，watertight=false 是正常现象，牙颈缘不是破面。\n",
        encoding="utf-8")
    src = root / "src"
    src.mkdir()
    (src / "demo.py").write_text(
        '"""演示模块：说明 watertight 与开放壳的区别。"""\n\n'
        "def check():\n"
        '    """检查网格是否为封闭实体；开放壳返回 False。"""\n'
        "    return False\n",
        encoding="utf-8")


def test_ingest_and_search():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        _make_docs(root)
        chunks = collect_chunks(root)
        kinds = {chunk["kind"] for chunk in chunks}
        assert "doc" in kinds
        assert "code" in kinds
        assert any(chunk["path"].endswith("04_fdi.md") for chunk in chunks)

        index_path = root / "data" / "processed" / "agent_rag" / "index.json"
        build_index(root, index_path)
        index = load_index(index_path)
        assert index["document_count"] >= 3

        retriever = RagRetriever(index)
        results = retriever.search("为什么没有18号牙", top_k=3)
        assert results, "应检索到 04_fdi"
        assert any(item["path"].endswith("04_fdi.md") for item in results)
        first = results[0]
        for key in ("path", "heading", "lines", "text", "score"):
            assert key in first

        results = retriever.search("watertight", top_k=3)
        assert results
        assert any(item["path"].endswith("05_limitations.md")
                   or item["kind"] == "code" for item in results)

        assert retriever.search("量子纠缠", top_k=3) == []


def test_rebuild_after_doc_change():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        _make_docs(root)
        index_path = root / "data" / "processed" / "agent_rag" / "index.json"
        build_index(root, index_path)
        (root / "docs" / "project_kb" / "08_new.md").write_text(
            "# 新文档\n\n超导材料在低温下表现出零电阻。\n",
            encoding="utf-8")
        build_index(root, index_path)
        retriever = RagRetriever(load_index(index_path))
        results = retriever.search("超导材料", top_k=3)
        assert results
        assert any(item["path"].endswith("08_new.md") for item in results)


def test_project_toolbox_search_docs_uses_rag():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        output = root / "output"
        output.mkdir()
        _make_docs(root)
        toolbox = ProjectToolbox(root_dir=root, output_root=output)
        result = toolbox.registry.call(
            "search_docs", {"query": "为什么没有18号牙", "top_k": 3})
        assert result.ok, result.error
        assert result.data["results"], result.data
        assert any(item["path"].endswith("04_fdi.md")
                   for item in result.data["results"])


def test_index_stale_detection_and_auto_rebuild():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        output = root / "output"
        output.mkdir()
        _make_docs(root)
        index_path = root / "data" / "processed" / "agent_rag" / "index.json"
        assert index_is_stale(index_path, root) is True, "缺索引应判过期"
        build_index(root, index_path)
        assert index_is_stale(index_path, root) is False, "新索引不应判过期"

        # 把索引 mtime 调回过去，模拟「源文档更新后索引未重建」。
        old = index_path.stat().st_mtime - 10
        os.utime(index_path, (old, old))
        assert index_is_stale(index_path, root) is True

        toolbox = ProjectToolbox(root_dir=root, output_root=output)
        result = toolbox.registry.call(
            "search_docs", {"query": "FDI 牙位", "top_k": 3})
        assert result.ok, result.error
        assert index_is_stale(index_path, root) is False, "调用后应自动重建"


def main():
    tests = [
        test_ingest_and_search,
        test_rebuild_after_doc_change,
        test_index_stale_detection_and_auto_rebuild,
        test_project_toolbox_search_docs_uses_rag,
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
