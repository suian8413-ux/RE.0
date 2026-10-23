# Day 6：项目知识库 + RAG

日期：2026-10-23

## 新增

- `docs/project_kb/`
  - `01_architecture.md`
  - `02_pipeline.md`
  - `03_outputs.md`
  - `04_fdi.md`
  - `05_limitations.md`
  - `06_faq.md`
  - `07_changelog.md`
- `src/agent/rag/`
  - `ingest.py`：Markdown 按标题切块；`src/**/*.py` 按 docstring 切块；
  - `index.py`：tokenize（英文单词 + 中文 bigram）+ BM25 统计 + JSON 索引；
  - `retriever.py`：BM25 检索，返回 `path/heading/lines/text/score`；
- `tests/test_agent_rag.py`：3 项测试；
- `ProjectToolbox.search_docs` 已接入 RAG（支持 `rebuild=True`）。

## 构建索引

```bat
python -m src.agent.rag.index --root . --out data/processed/agent_rag/index.json
```

索引文件 `data/processed/agent_rag/index.json`（约 580 KB），`data/processed/` 已 gitignore。

## 检索示例

```bat
python -m src.agent.cli call search_docs --args "{\"query\":\"为什么没有18号牙\",\"top_k\":3}"
```

实际 top-3：

| 问题 | top-1 |
|---|---|
| 为什么没有18号牙 | `docs/project_kb/06_faq.md` / 为什么没有 18 号牙？ |
| 单牙 STL 为什么不是 watertight | `docs/project_kb/06_faq.md` / 为什么单牙 STL 的 watertight=false？ |
| jaw=auto 怎么工作 | `docs/project_kb/06_faq.md` / jaw=auto 怎么工作？ |
| 为什么输出目录带 _upper | `docs/project_kb/06_faq.md` / 为什么上颌输出目录带 _upper？ |
| 判颌模型怎么训练 | `docs/project_kb/06_faq.md` / 判颌模型怎么训练？ |

引用字段形如：

```json
{
  "path": "docs/project_kb/06_faq.md",
  "heading": "为什么没有 18 号牙？",
  "lines": "11-14",
  "kind": "doc",
  "score": 32.13
}
```

## 设计说明

- 中文按字符 bigram 切分，英文/数字按单词；不依赖 jieba；
- BM25：k1=1.5，b=0.75；整句命中额外 +5；
- 索引同时包含：
  - README / docs/**/*.md；
  - src/**/*.py 的模块/类/函数 docstring；
- 运行时数据（manifest/metrics/render_summary）**不进索引**，由工具实时读取，避免索引过期。

## 已知限制

- 目前是 BM25，不是 embedding；同义改写（“牙龈边” vs “龈缘”）可能检索不到；
- 代码注释（非 docstring）未索引；
- 文档更新后需要 `rebuild=True` 或重新运行索引命令；
- `python -m src.agent.rag.index` 会出现 runpy warning，是包内提前 import 的提示，不影响索引生成。

## 测试

```text
tests/test_agent_rag.py   3/3 passed
tests/test_agent_tools.py 2/2 passed
```

## 下一步

Day 7：Chat Agent + Persona + Memory（规则版）。
