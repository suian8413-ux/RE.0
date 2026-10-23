"""BM25 检索器：给 Agent/VLM 返回带引用的项目知识片段。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.rag.index import load_index, tokenize


class RagRetriever:
    def __init__(self, index: dict[str, Any]) -> None:
        self.index = index
        self.k1 = float(index.get("k1", 1.5))
        self.b = float(index.get("b", 0.75))
        self.average_length = float(index.get("average_length", 0.0)) or 1.0
        self.idf: dict[str, float] = index.get("idf", {})
        self.documents: list[dict[str, Any]] = index.get("documents", [])

    @classmethod
    def load(cls, index_path: str | Path) -> "RagRetriever":
        return cls(load_index(index_path))

    def search(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        query_tokens = tokenize(query)
        if not query_tokens or not self.documents:
            return []
        query_lower = query.strip().lower()
        scored: list[tuple[float, dict[str, Any]]] = []
        for document in self.documents:
            length = float(document.get("length", 1)) or 1.0
            frequency = document.get("tf", {})
            score = 0.0
            for token in query_tokens:
                tf = frequency.get(token, 0)
                if tf <= 0:
                    continue
                idf = self.idf.get(token, 0.0)
                denominator = tf + self.k1 * (
                    1.0 - self.b + self.b * length / self.average_length)
                score += idf * tf * (self.k1 + 1.0) / denominator
            if score <= 0:
                continue
            if query_lower and query_lower in document.get("text", "").lower():
                score += 5.0  # 整句命中加分
            scored.append((score, document))

        scored.sort(key=lambda item: item[0], reverse=True)
        results = []
        for score, document in scored[:max(1, int(top_k))]:
            results.append({
                "path": document.get("path"),
                "heading": document.get("heading"),
                "lines": document.get("lines"),
                "kind": document.get("kind"),
                "text": document.get("text", "")[:1500],
                "score": round(float(score), 4),
            })
        return results

    def search_result(self, query: str, top_k: int = 5) -> dict[str, Any]:
        results = self.search(query, top_k=top_k)
        return {
            "query": query,
            "results": results,
            "available": True,
            "note": "BM25 检索；每条结果带 path/heading/lines 引用",
            "document_count": len(self.documents),
        }
