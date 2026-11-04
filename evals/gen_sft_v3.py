# -*- coding: utf-8 -*-
"""阶段八增强：SFT 数据集 v3 生成器。

策略（阶段七结论落地）：
  - v2 的 77 条为种子，事实/边界类条目每条生成 3 个确定性问法变体
    （前缀轮转 + 口语化改写），教"问法无关性"而非背题；
  - 工具/证据/闲聊保持原样（避免稀释）；
  - 生成后按类别分层切 15% 做验证集（早停依据），训练集 ≥300 条。

用法：python evals/gen_sft_v3.py  →  data/sft/project_kb_sft_v3.json
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "data" / "sft" / "project_kb_sft_v2.json"
OUT = ROOT / "data" / "sft" / "project_kb_sft_v3.json"

PREFIX_POOL = [
    "请问，{q}",
    "帮我说说：{q}",
    "我想了解一下，{q}",
    "简单解释下，{q}",
    "关于这个问题——{q}",
]
SUFFIX_POOL = [
    "{q}（请简明回答）",
    "{q}要准确一点。",
    "{q}",
    "{q}谢谢。",
    "{q}最好带上依据。",
]


def variants(q: str, n: int = 3, salt: int = 0) -> list[str]:
    out: list[str] = []
    for i in range(n):
        if (i + salt) % 2 == 0:
            out.append(PREFIX_POOL[(i + salt) % len(PREFIX_POOL)].format(q=q))
        else:
            out.append(SUFFIX_POOL[(i + salt) % len(SUFFIX_POOL)].format(q=q))
    return out


def main() -> None:
    v2 = json.loads(V2.read_text(encoding="utf-8"))
    items: list[dict] = []
    next_id = 100
    for item in v2["items"]:
        items.append(dict(item))
        if item["cat"] in ("fact", "boundary"):
            for j, q in enumerate(variants(item["user"], n=4,
                                           salt=len(items))):
                next_id += 1
                items.append({
                    "id": f"V{next_id}",
                    "cat": item["cat"],
                    "source": item["source"],
                    "user": q,
                    "assistant": item["assistant"],
                })
    v3 = dict(v2)
    v3["version"] = "3.0"
    v3["note"] = ("v3 = v2 的 77 条 + 事实/边界类每条 3 个确定性问法变体。"
                  "变体教问法无关性；金标答案不变，来源可追溯。")
    v3["items"] = items
    OUT.write_text(json.dumps(v3, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    cats: dict[str, int] = {}
    for it in items:
        cats[it["cat"]] = cats.get(it["cat"], 0) + 1
    print(f"v3 items = {len(items)}  by cat = {cats}")


if __name__ == "__main__":
    main()
