"""阶段二：项目检索系统测试（只读，不加载模型、不修改业务文件）。

覆盖：路径安全、文件搜索、代码搜索、结构提取、按需读取、证据引用、
索引失效与刷新、真实项目行号复核。

运行：
    python tests/test_project_retrieval.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))

from src.agent.retrieval import guard  # noqa: E402
from src.agent.retrieval.evidence import (  # noqa: E402
    Evidence, format_citations, from_hit)
from src.agent.retrieval.index import ProjectIndex  # noqa: E402
from src.agent.retrieval.outline import extract_outline  # noqa: E402
from src.agent.retrieval.reader import read_lines  # noqa: E402
from src.agent.retrieval.search import (  # noqa: E402
    list_files, search_code, search_symbols)

DEMO_PY = (
    '"""演示模块。"""\n'
    "\n"
    "class Widget:\n"
    '    """一个小部件。"""\n'
    "\n"
    "    def render(self, size: int = 1):\n"
    "        return size * 2\n"
    "\n"
    "def build_widget(size=3):\n"
    "    return Widget().render(size)\n"
)


def _make_project(root: Path) -> None:
    (root / "src").mkdir()
    (root / "src" / "demo.py").write_text(DEMO_PY, encoding="utf-8")
    (root / "docs").mkdir()
    (root / "docs" / "guide.md").write_text(
        "# 指南\n\nbuild_widget 用于创建部件。\n", encoding="utf-8")
    (root / "data" / "raw").mkdir(parents=True)
    (root / "data" / "raw" / "secret.obj").write_text(
        "binary-ish", encoding="utf-8")
    (root / "models").mkdir()
    (root / "models" / "weights.pth").write_bytes(b"\0" * 16)
    (root / "README.md").write_text("# Demo\n", encoding="utf-8")


def test_path_guard():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(temp_dir)
        _make_project(Path(temp_dir))
        assert guard.is_allowed("src/demo.py")
        assert guard.is_allowed("README.md")
        assert guard.is_allowed("docs/guide.md")

        denied = [
            "../outside.py",
            "src/../../etc/passwd",
            "src/../data/raw/secret.obj",
            "data/raw/secret.obj",
            "output/case/manifest.json",
            "models/weights.pth",
            ".workbuddy/memory/x.md",
            ".venv/Lib/site-packages/x.py",
            "src/demo.pth",
            "/etc/passwd",
            "C:/Windows/win.ini",
            "//server/share/x.py",
            "",
        ]
        for item in denied:
            assert not guard.is_allowed(item), f"应拒绝：{item}"
            try:
                guard.resolve(item, root=root)
                raise AssertionError(f"resolve 应抛错：{item}")
            except guard.PathDenied:
                pass

        resolved = guard.resolve("src/demo.py", root=root, must_exist=True)
        assert resolved.is_file()
        assert guard.relative_to(resolved, root) == "src/demo.py"

        try:
            guard.resolve("src/missing.py", root=root, must_exist=True)
            raise AssertionError("不存在的文件应抛错")
        except guard.PathDenied:
            pass


def test_file_search():
    with tempfile.TemporaryDirectory() as temp_dir:
        _make_project(Path(temp_dir))
        files = list_files("*.py", root=temp_dir)
        paths = [item["path"] for item in files]
        assert "src/demo.py" in paths
        assert all("secret.obj" not in p and "weights.pth" not in p
                   for p in paths), "二进制/敏感文件不得出现在检索结果"
        scoped = list_files("*.py", scope="docs", root=temp_dir)
        assert scoped == []
        assert list_files("guide.md", root=temp_dir)[0]["path"] == "docs/guide.md"


def test_code_search_and_line_numbers():
    with tempfile.TemporaryDirectory() as temp_dir:
        _make_project(Path(temp_dir))
        result = search_code("def render", scope="src", root=temp_dir)
        assert result["scanned_files"] == 1
        hit = result["hits"][0]
        assert hit["path"] == "src/demo.py"
        assert hit["line"] == 6, f"行号应为 6，实际 {hit['line']}"
        assert hit["column"] == 5
        assert hit["before"][-1]["no"] == 5
        assert hit["after"][0]["no"] == 7
        assert hit["evidence"] == "src/demo.py:6"

        both = search_code("build_widget", root=temp_dir, limit=20)
        paths = {hit["path"] for hit in both["hits"]}
        assert {"src/demo.py", "docs/guide.md"} <= paths

        regex = search_code(r"def\s+\w+", scope="src", regex=True,
                            root=temp_dir, limit=20)
        assert len(regex["hits"]) >= 2
        assert all(h["line"] > 0 for h in regex["hits"])

        try:
            search_code("[", regex=True, root=temp_dir)
            raise AssertionError("非法正则应抛错")
        except ValueError:
            pass


def test_outline_and_read_lines():
    with tempfile.TemporaryDirectory() as temp_dir:
        _make_project(Path(temp_dir))
        outline = extract_outline("src/demo.py", root=temp_dir)
        assert outline["error"] is None
        assert outline["module_doc"] == "演示模块。"
        by_name = {item["name"]: item for item in outline["symbols"]}
        assert by_name["Widget"]["kind"] == "class"
        assert by_name["Widget"]["lineno"] == 3
        assert by_name["render"]["kind"] == "method"
        assert by_name["render"]["parent"] == "Widget"
        assert by_name["render"]["lineno"] == 6
        assert by_name["build_widget"]["kind"] == "function"
        assert by_name["build_widget"]["lineno"] == 9
        assert "size: int = 1" in by_name["render"]["signature"]

        chunk = read_lines("src/demo.py", start=6, end=7, root=temp_dir)
        assert chunk["total_lines"] == 10
        assert [line["no"] for line in chunk["lines"]] == [6, 7]
        assert chunk["lines"][0]["text"].strip() == (
            "def render(self, size: int = 1):")
        assert chunk["end_line"] == 7

        clipped = read_lines("src/demo.py", start=1, max_lines=2,
                             root=temp_dir)
        assert clipped["truncated"] is True
        assert len(clipped["lines"]) == 2

        bad = extract_outline("docs/guide.md", root=temp_dir)
        assert bad["error"] and bad["symbols"] == []


def test_evidence_citations():
    with tempfile.TemporaryDirectory() as temp_dir:
        _make_project(Path(temp_dir))
        evidence = Evidence("src/demo.py", 6, 7, "code", "def render")
        assert evidence.cite() == "src/demo.py:6-7"
        assert evidence.as_dict()["cite"] == "src/demo.py:6-7"
        hit = search_code("def render", scope="src", root=temp_dir)["hits"][0]
        converted = from_hit(hit)
        assert converted.cite() == "src/demo.py:6"
        assert "`src/demo.py:6`" in format_citations([converted])
        # 证据必须能回查：用 cite 里的行号重新读取原文件
        chunk = read_lines(hit["path"], start=hit["line"],
                           end=hit["line"], root=temp_dir)
        assert "def render" in chunk["lines"][0]["text"]
        try:
            Evidence("x.py", 0)
            raise AssertionError("行号 0 应被拒")
        except ValueError:
            pass


def test_index_stale_refresh_and_symbol_search():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        _make_project(root)
        index_path = root / "cache" / "project_index.json"
        idx = ProjectIndex(root=root, index_path=index_path)
        assert idx.is_stale() is True, "缺索引应判过期"
        payload = idx.build()
        assert payload["file_count"] >= 3
        assert idx.is_stale() is False

        outline = idx.get_outline("src/demo.py")
        assert outline and any(s["name"] == "Widget"
                               for s in outline["symbols"])

        found = search_symbols("render", index=idx, root=str(root))
        assert found and found[0]["line"] == 6
        assert found[0]["evidence"] == "src/demo.py:6-7"
        assert found[0]["symbol_kind"] == "method"
        assert search_symbols("Widget", kind="class", index=idx,
                              root=str(root))[0]["line"] == 3

        # 模拟源文件更新：把索引 mtime 调回过去
        old = index_path.stat().st_mtime - 10
        os.utime(index_path, (old, old))
        assert idx.is_stale() is True
        idx.refresh()
        assert idx.is_stale() is False
        assert index_path.is_file()
        assert json.loads(index_path.read_text(
            encoding="utf-8"))["version"] == 1

        # 索引不得包含被拒绝的文件
        indexed = {entry["path"] for entry in idx.files()}
        assert not any("raw" in p or p.endswith(".pth") for p in indexed)


def test_real_project_evidence():
    """用真实项目文件复核：检索行号必须能被 read_lines 还原。"""
    found = search_code("class UNet3D", scope="src/train", limit=5)
    assert found["hits"], "应命中 src/train/model.py"
    hit = next(h for h in found["hits"] if h["path"] == "src/train/model.py")
    assert hit["line"] == 72, f"实际行号 {hit['line']}"
    chunk = read_lines("src/train/model.py", start=72, end=72)
    assert "class UNet3D" in chunk["lines"][0]["text"]

    symbols = search_symbols("UNet3D", kind="class", scope="src/train",
                             limit=5)
    assert symbols and symbols[0]["evidence"].startswith(
        "src/train/model.py:72")


def main():
    tests = [
        test_path_guard,
        test_file_search,
        test_code_search_and_line_numbers,
        test_outline_and_read_lines,
        test_evidence_citations,
        test_index_stale_refresh_and_symbol_search,
        test_real_project_evidence,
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
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
