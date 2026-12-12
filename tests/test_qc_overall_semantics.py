# -*- coding: utf-8 -*-
"""QC overall 聚合语义回归（DSH 接管 T6 修复）。

缺陷（修复前，证据 reports/dsh_takeover_001/T6_qc_payloads.json）：
    run_output_qc 把 `agent/reports/` 判为 WARNING，而该目录只有
    export_report 才会创建。QCReport.finalize() 取「所有检查的最差值」，
    于是**每一个刚跑完分割的新样本都必然 output=WARNING**，
    qc_summary 再取最差值 → 整样本 WARNING。
    结果：告警无法区分「真有质量问题」和「可选产物还没生成」，
    告警信号被稀释成噪声。

修复：Check 增加 optional 字段；finalize() 只在非 optional 项中取最差值。
      optional 项仍如实列出（前端可见），只是不参与聚合。

本测试用 pytest 夹具 tmp 隔离，不触碰仓库真实 output/。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.agent.qc import (  # noqa: E402
    FAIL, PASS, WARNING, run_output_qc)
from src.imaging.qc_adapter import (  # noqa: E402
    assert_no_downgrade, qc_summary)


def _make_sample(base: Path, sample_id: str, *, reports: bool,
                 metrics: bool = True, renders: bool = True) -> None:
    d = base / "output" / sample_id
    (d / "agent").mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_text("{}", encoding="utf-8")
    if metrics:
        (d / "agent" / "metrics.json").write_text("{}", encoding="utf-8")
    (d / "agent" / "render_summary.json").write_text("{}", encoding="utf-8")
    if renders:
        (d / "agent" / "renders").mkdir(exist_ok=True)
    if reports:
        (d / "agent" / "reports").mkdir(exist_ok=True)


def _statuses(report) -> dict:
    return {c.name: c.status for c in report.checks}


def test_fresh_sample_without_reports_is_pass(tmp):
    """刚跑完分割、还没 export_report 的样本：overall 必须是 PASS。"""
    _make_sample(tmp, "fresh", reports=False)
    r = run_output_qc("fresh", tmp)
    assert r.overall == PASS, _statuses(r)


def test_missing_reports_still_listed_as_warning(tmp):
    """不参与聚合 ≠ 隐藏。该项仍要如实出现在 checks 里。"""
    _make_sample(tmp, "fresh2", reports=False)
    r = run_output_qc("fresh2", tmp)
    assert _statuses(r)["agent/reports/"] == WARNING
    assert any(c.name == "agent/reports/" and c.optional for c in r.checks)


def test_exported_sample_is_pass(tmp):
    """已 export_report 的样本：overall 同样 PASS。"""
    _make_sample(tmp, "exported", reports=True)
    r = run_output_qc("exported", tmp)
    assert r.overall == PASS, _statuses(r)
    assert _statuses(r)["agent/reports/"] == PASS


def test_missing_metrics_still_warns(tmp):
    """真缺派生产物（metrics）必须继续告警——修复不能把真告警一起吞掉。"""
    _make_sample(tmp, "no_metrics", reports=False, metrics=False)
    r = run_output_qc("no_metrics", tmp)
    assert r.overall == WARNING, _statuses(r)
    assert not any(c.name == "agent/metrics.json" and c.optional
                   for c in r.checks)


def test_missing_renders_is_fail(tmp):
    """核心产物缺失仍是 FAIL，不因 optional 机制被降级。"""
    _make_sample(tmp, "no_renders", reports=False, renders=False)
    r = run_output_qc("no_renders", tmp)
    assert r.overall == FAIL, _statuses(r)


def test_assert_no_downgrade_ignores_optional(tmp):
    """防伪造校验不得把 optional 项当成 overall 降级违规。

    修复前：fresh 样本 output=WARNING 且 checks 含 WARNING → 校验通过；
    修复后：overall=PASS 但 checks 仍含 1 个 optional WARNING →
            若校验不感知 optional，就会误报「伪造 PASS」。
    """
    from src.imaging.qc_adapter import _record

    _make_sample(tmp, "fresh3", reports=False)
    r = run_output_qc("fresh3", tmp)
    assert r.overall == PASS
    records = [_record(r, "fresh3")]
    assert assert_no_downgrade(records) == [], assert_no_downgrade(records)
    assert qc_summary(records)["overall"] == PASS


def test_assert_no_downgrade_still_catches_fake_pass(tmp):
    """真伪造仍要被抓住：非 optional 项非 PASS 却报 overall=PASS。"""
    from src.imaging.contracts import QCReportRecord

    fake = QCReportRecord(
        report_id="deadbeefdeadbeef", sample_id="s1", qc_type="output",
        overall="PASS",
        payload={"qc_type": "output", "overall": "PASS", "checks": [
            {"name": "output_dir", "status": "FAIL", "detail": "", "evidence": ""},
        ]})
    violations = assert_no_downgrade([fake])
    assert violations, "非 optional 的 FAIL 被伪造成 PASS 却未被发现"
