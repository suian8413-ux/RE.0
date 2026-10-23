"""项目知识库 RAG：文档/代码 docstring → chunks → BM25 检索。"""

from .index import build_index, default_index_path, load_index
from .ingest import collect_chunks
from .retriever import RagRetriever

__all__ = [
    "build_index",
    "collect_chunks",
    "default_index_path",
    "load_index",
    "RagRetriever",
]
