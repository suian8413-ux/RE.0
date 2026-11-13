# -*- coding: utf-8 -*-
"""病例上下文组装器测试（Phase 6）。

用临时目录构造四源夹具，验证：
  - 无样本 / 不存在样本 / 正常样本 三态输出；
  - 各来源缺失时**如实标注**（不静默跳过、不编造）；
  - 只读：组装前后目录内容不变。
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent.v5.case_context import (  # noqa: E402
    assemble_case_context, assemble_case_context_dict)

_PASSED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED
    mark = "[PASS]" if ok else "[FAIL]"
    print(f"  {mark} {name}" + (f" <- {detail}" if (detail and not ok) else ""))
    if not ok:
        raise AssertionError(name + (f" <- {detail}" if detail else ""))
    _PASSED += 1


def main() -> int:
    # ── 无样本 ──
    text = assemble_case_context(ROOT, None)
    check("无样本：返回提示而非空串", "未关联病例" in text, text[:80])
    check("无样本：结构化 ctx 有 note", "note" in assemble_case_context_dict(ROOT, None))

    # ── 不存在样本 ──
    text = assemble_case_context(ROOT, "NOPE_CASE_XYZ")
    check("不存在样本：如实说明目录不存在", "不存在" in text, text[:80])

    # ── 正常样本（真实夹具 + 只读验证） ──
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        sample = root / "output" / "TESTCTX"
        sample.mkdir(parents=True)
        (sample / "manifest.json").write_text(json.dumps({
            "schema_version": "1", "sample_id": "TESTCTX", "jaw": "lower",
            "mode": "no_cut", "status": "success",
            "input": {"path": "data/x.stl", "sha256": "abc"},
            "model": {"source": "RE0_SELF_TRAINED", "path": "m.pth"},
            "re0_git": "test", "fdi_ids": [31, 32, 33], "teeth": [{}, {}, {}],
            "warnings": [], "detected": {},
        }, ensure_ascii=False), encoding="utf-8")
        (sample / "missing").mkdir()
        (sample / "missing" / "missing_analysis.json").write_text(json.dumps({
            "findings": [
                {"fdi": 36, "state": "UNDETERMINED", "confidence": 0.42},
                {"fdi": 31, "state": "PRESENT", "confidence": 0.9}],
            "warnings": ["v1 证据链限制"],
        }, ensure_ascii=False), encoding="utf-8")
        before = sorted(str(p.relative_to(root))
                        for p in root.rglob("*") if p.is_file())

        d = assemble_case_context_dict(root, "TESTCTX")
        text = assemble_case_context(root, "TESTCTX")
        check("case_exists=True", d["case_exists"] is True)
        check("manifest 源可用且牙数正确",
              (d["sources"]["manifest"] or {}).get("tooth_count") == 3)
        check("缺牙源可用且 UNDETERMINED 被如实透传",
              any(x["fdi"] == 36 and x["state"] == "UNDETERMINED"
                  for x in (d["sources"]["missing"] or {}).get("non_present", [])))
        check("产物注册库缺失被如实标注（不编造）",
              "产物注册库不存在" in text, text)
        check("任务库缺失不产生虚假任务行", "近期任务" not in text)
        check("摘要包含分割状态", "分割已完成" in text, text)
        check("摘要包含缺牙状态计数", "UNDETERMINED" in text, text)

        after = sorted(str(p.relative_to(root))
                       for p in root.rglob("*") if p.is_file())
        check("组装器只读：文件集合不变", before == after)

    print(f"\n病例上下文组装回归全部通过：{_PASSED} 项")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
