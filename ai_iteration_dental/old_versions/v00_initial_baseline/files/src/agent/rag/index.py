"""知识库索引：chunks → tokens → BM25 统计 → JSON。"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.agent.rag.ingest import collect_chunks, iter_source_files

_ASCII_RE = re.compile(r"[a-z0-9][a-z0-9_.+\-]*")
_CHINESE_RE = re.compile(r"[一-鿿]+")


def tokenize(text: str) -> list[str]:
    """英文/数字按单词，中文按字符 bigram（单字保留）。"""
    lowered = text.lower()
    tokens = _ASCII_RE.findall(lowered)
    for run in _CHINESE_RE.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    return tokens


def default_index_path(root_dir: str | Path) -> Path:
    return Path(root_dir).resolve() / "data" / "processed" / "agent_rag" / "index.json"


def build_index(root_dir: str | Path,
                index_path: str | Path | None = None) -> Path:
    """重建索引；返回写入路径。"""
    root = Path(root_dir).resolve()
    output_path = Path(index_path) if index_path else default_index_path(root)
    chunks = collect_chunks(root)

    documents: list[dict[str, Any]] = []
    document_frequency: dict[str, int] = {}
    total_length = 0
    for chunk in chunks:
        tokens = tokenize(chunk["text"])
        if not tokens:
            continue
        tf: dict[str, int] = {}
        for token in tokens:
            tf[token] = tf.get(token, 0) + 1
        for token in tf:
            document_frequency[token] = document_frequency.get(token, 0) + 1
        total_length += len(tokens)
        documents.append({
            **chunk,
            "tokens": tokens,
            "tf": tf,
            "length": len(tokens),
        })

    count = len(documents)
    average_length = total_length / count if count else 0.0
    idf = {
        token: round(math.log((count - df + 0.5) / (df + 0.5) + 1.0), 6)
        for token, df in document_frequency.items()
    }

    payload = {
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "k1": 1.5,
        "b": 0.75,
        "document_count": count,
        "average_length": round(average_length, 6),
        "documents": documents,
        "idf": idf,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    temporary.replace(output_path)
    return output_path


def load_index(index_path: str | Path) -> dict[str, Any]:
    with open(index_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def index_is_stale(index_path: str | Path,
                   root_dir: str | Path) -> bool:
    """索引缺失、损坏，或任一源文件比索引新时返回 True。

    只做 stat 比较，不读文档内容，可在每次 search_docs 时调用。
    源清单复用 ingest.iter_source_files，保证与索引构建口径一致。
    """
    path = Path(index_path)
    if not path.is_file():
        return True
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("version") != 1 or not isinstance(
                payload.get("documents"), list):
            return True
        index_mtime = path.stat().st_mtime
    except (OSError, ValueError, TypeError):
        return True
    for source, _kind in iter_source_files(root_dir):
        try:
            if source.stat().st_mtime > index_mtime:
                return True
        except OSError:
            continue
    return False


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="重建 RE.0 知识库索引")
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    path = build_index(args.root, args.out)
    print(f"written: {path}")
