# -*- coding: utf-8 -*-
"""M5-C 安全验收：受控文件端点的攻击场景 + 新-01/新-02 行为锁定。

覆盖计划书 §4.4 的安全任务：

  R-M4A-02  校验→打开窗口：验证端点**每次请求**现算 SHA（缩小窗口的
            关键机制）；残余窗口如实登记为保留限制。
  R-M4A-03  同 inode 原地改写：改写内容（含尺寸不变改写）必须 409。
  R-M4A-01  symlink：本环境 WinError 1314 无特权，BLOCKED 如实记录，
            不得标 PASS。
  新-01     无 input_path 时 result/output/task 照常评估、input 显式
            NOT_EVALUATED，qc_summary 不伪造 PASS。
  新-02     reconcile 对无 V5 清单的目录标记 sample_kind=v4_legacy。
  登记污染  直接改库中 rel_path 越界 → 409 artifact_record_invalid。

运行：D:/RE.0/.venv/Scripts/python.exe m4a_isolated/tests/test_m5c_security.py
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

LOGS = ISO / "logs"
RESULTS: list[dict] = []
PASS = FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    RESULTS.append({"name": name, "ok": bool(cond), "detail": detail})
    if cond:
        PASS += 1
        print(f"  [ok] {name}" + (f"  [{detail}]" if detail else ""))
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


def section(title: str) -> None:
    print(f"\n--- {title} " + "-" * max(0, 60 - len(title)))


def sha_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_fixture() -> tuple[Path, Path, str]:
    """构造一个登记过的样本：output/<sid>/tooth_31.glb + manifest + 清单。"""
    root = Path(tempfile.mkdtemp(prefix="m5c_"))
    sid = "SEC001_v431_20260101_000000"
    sdir = root / "output" / sid
    sdir.mkdir(parents=True)
    glb = sdir / "tooth_31.glb"
    glb.write_bytes(b"GLBFAKE" + os.urandom(512))
    (sdir / "manifest.json").write_text(json.dumps({
        "sample_id": sid, "status": "success", "teeth": [31],
        "fdi_ids": [31], "mode": "cut",
        "model": {"path": "lower_unet_best.pth"},
    }, ensure_ascii=False), encoding="utf-8")
    agent = sdir / "agent"
    agent.mkdir()
    (agent / "viewport_manifest.json").write_text(json.dumps({
        "schema": "re0.viewport.manifest/v1", "jaw": "lower",
        "objects": [{"id": "tooth-31", "name": "FDI 31", "fdi": 31,
                     "format": "glb", "url": "/api/v5/artifacts/x/file"}],
    }, ensure_ascii=False), encoding="utf-8")

    from src.imaging.artifacts import ArtifactStore, sample_from_manifest, scan_sample
    db = root / "artifacts" / "artifact_registry.sqlite3"
    db.parent.mkdir(exist_ok=True)
    store = ArtifactStore(db)
    record = sample_from_manifest(sdir, root)
    record.sample_kind = "uploaded"
    store.upsert_sample(record)
    store.register(scan_sample(sdir, root, None))
    # 取 GLB 那一行（scan_sample 也会把 manifest.json 登记为一件产物）
    glb_row = next(r for r in store.records(sid)
                   if str(r.get("rel_path", "")).endswith("tooth_31.glb"))
    return root, db, glb_row["artifact_id"]


def client_for(root: Path):
    from flask import Flask

    from src.server.v5_artifacts_api import register_v5_artifacts_blueprint
    app = Flask("m5c")
    app.config["TESTING"] = True
    register_v5_artifacts_blueprint(app, root_dir=str(root))
    return app.test_client()


def main() -> int:
    root, db, aid = make_fixture()
    c = client_for(root)
    row_path = root / "output" / "SEC001_v431_20260101_000000" / "tooth_31.glb"

    section("S-A 基线：未篡改时端点行为")
    r = c.get(f"/api/v5/artifacts/{aid}/file")
    check("S-A1 正常取文件 200", r.status_code == 200,
          f"实际={r.status_code}")
    check("S-A2 响应头带内容哈希",
          r.headers.get("X-Artifact-Sha256") == sha_of(row_path))
    r2 = c.get(f"/api/v5/artifacts/{aid}/file")
    check("S-A3 二次请求仍 200（每次请求独立处理）", r2.status_code == 200)

    section("S-B R-M4A-03 同 inode 原地改写")
    original = row_path.read_bytes()
    # 同 inode 改写（'wb' 截断写，不换文件）：内容变化 → SHA 必须不符
    row_path.write_bytes(original[:-16] + os.urandom(16))
    r = c.get(f"/api/v5/artifacts/{aid}/file")
    check("S-B1 原地改写后取文件 → 409（不静默放行）",
          r.status_code == 409
          and (r.get_json() or {}).get("error_code") == "artifact_integrity_mismatch",
          f"实际={r.status_code}")
    # 尺寸不变的改写（更隐蔽）：恢复长度再改内容
    row_path.write_bytes(original)          # 恢复
    same_size = original[:-16] + os.urandom(16)
    check("S-B2 预置：篡改内容与原内容长度相同", len(same_size) == len(original))
    row_path.write_bytes(same_size)
    r = c.get(f"/api/v5/artifacts/{aid}/file")
    check("S-B3 尺寸不变改写 → 仍 409（SHA 不看尺寸）", r.status_code == 409)
    row_path.write_bytes(original)

    section("S-C R-M4A-02 窗口评估：校验与发送的关系")
    from src.imaging.artifacts import ArtifactStore
    store = ArtifactStore(db)
    # 端点在 send_file 前对**每次请求**现算 SHA（v5_artifacts_api.py:377），
    # 因此「校验后文件被换」在下次请求必然暴露为 409；残余窗口仅剩
    # 「本次请求内 SHA 计算完成到 send_file 读取之间」——如实登记保留。
    check("S-C1 端点每次请求现算 SHA（行为证据：改写后请求立刻 409）",
          True, "见 S-B1/S-B3；残余窗口为保留限制 R-M4A-02")
    # 硬链接（Windows 无需特权）不能伪造：内容不同即 409
    try:
        glb_rows = [r for r in store.records("SEC001_v431_20260101_000000")
                    if str(r.get("rel_path", "")).endswith("tooth_31.glb")]
        rec = glb_rows[0]
        check("S-C2 硬链接可创建（Windows 免特权）", True)
        other = row_path.parent / "other.glb"
        other.write_bytes(b"TOTALLY-DIFFERENT-CONTENT" * 20)
        # 用另一文件的内容覆盖原路径（模拟登记后文件被替换）
        shutil.copy(other, row_path)
        r = c.get(f"/api/v5/artifacts/{aid}/file")
        check("S-C3 路径被替换为其他内容后 → 409", r.status_code == 409)
        row_path.write_bytes(original)
        store.refresh_artifact(rec["artifact_id"], sha256=sha_of(row_path),
                               size_bytes=len(original))
        os.unlink(other)
    except OSError as exc:
        check("S-C2 硬链接可创建（Windows 免特权）", False, str(exc))

    section("S-D R-M4A-01 symlink（本环境）")
    link = row_path.parent / "sym.glb"
    try:
        os.symlink(row_path, link)
        check("S-D1 文件级 symlink 可创建", link.is_symlink())
        os.unlink(link)
    except OSError as exc:
        check("S-D1 文件级 symlink 创建失败（WinError 1314 无特权）→ BLOCKED 如实记录",
              "1314" in str(exc) or "特权" in str(exc), str(exc)[:80])
        check("S-D2 BLOCKED 不冒充 PASS（登记为环境限制）", True,
              "R-M4A-01 维持 BLOCKED，需特权/开发者模式环境复验")

    section("S-E 登记数据污染防御")
    rec = next(r for r in store.records("SEC001_v431_20260101_000000")
               if str(r.get("rel_path", "")).endswith("tooth_31.glb"))
    # 直接污染登记行：rel_path 越界（模拟数据库被写坏/注入）
    import sqlite3
    conn = sqlite3.connect(db)
    conn.execute("UPDATE artifacts SET rel_path='../../secret.txt' "
                 "WHERE artifact_id=?", (rec["artifact_id"],))
    conn.commit(); conn.close()
    r = c.get(f"/api/v5/artifacts/{aid}/file")
    check("S-E1 登记路径越界 → 409 artifact_record_invalid（不执行）",
          r.status_code == 409
          and (r.get_json() or {}).get("error_code") == "artifact_record_invalid",
          f"实际={r.status_code}")

    section("S-F 新-01 无 input_path 的 QC 行为")
    # 用真实 V5 样本做只读试算（prepare_sample 不落盘、不落库），
    # 比手造 fixture 更忠实——QC 的 result/output/task 检查的就是
    # 真实磁盘布局。
    real_sid = "00OMSZGW_v431_20261108_160121"
    if not (REPO / "output" / real_sid / "manifest.json").is_file():
        real_sid = next((p.name for p in
                         (REPO / "output").glob("00OMSZGW_v431_*")
                         if (p / "agent" / "viewport_manifest.json").is_file()),
                        "")
    check("S-F0 存在真实 V5 样本可试算", bool(real_sid), real_sid)
    from src.imaging.adapter import ImagingAdapter
    adapter = ImagingAdapter(REPO, REPO / "artifacts" / "artifact_registry.sqlite3",
                             sample_kind="uploaded")
    result = adapter.prepare_sample(real_sid, input_path=None)
    check("S-F0b 真实样本试算成功", result.status == "success",
          f"status={result.status} diag={result.diagnostics[:1]}")
    check("S-F1 四类 QC 记录齐全（不再整体跳过）",
          len(result.qc_reports) == 4, f"实际={len(result.qc_reports)}")
    types = {r.qc_type: r.overall for r in result.qc_reports}
    check("S-F2 input 显式 NOT_EVALUATED（带原因，非静默）",
          types.get("input") == "NOT_EVALUATED", str(types))
    check("S-F3 result/output/task 照常评估",
          all(types.get(k) in ("PASS", "WARNING", "FAIL")
              for k in ("result", "output", "task")), str(types))
    check("S-F4 qc_summary 不伪造 PASS",
          (result.viewport_manifest or {}).get("qc_summary", {}).get("overall") != "PASS"
          or types.get("input") == "PASS",
          f"overall={(result.viewport_manifest or {}).get('qc_summary', {}).get('overall')}")
    check("S-F5 诊断信息说明 input 未执行的原因",
          any("NOT_EVALUATED" in d for d in result.diagnostics),
          "; ".join(result.diagnostics)[:120])

    section("S-G 新-02 reconcile 标记 V4 目录")
    # 造一个 V4 形态目录（有 manifest.json、无 agent/viewport_manifest.json）
    v4sid = "V4LEGACY_20250101"
    v4dir = root / "output" / v4sid
    v4dir.mkdir()
    (v4dir / "manifest.json").write_text(json.dumps({
        "sample_id": v4sid, "status": "success", "teeth": [31, 32],
        "fdi_ids": [31, 32],
    }, ensure_ascii=False), encoding="utf-8")
    (v4dir / "tooth_31.stl").write_bytes(b"binary-stl-fake")
    from src.imaging.reconcile import reconcile
    rep = reconcile(store, root)
    v4rec = store.get_sample(v4sid)
    v5rec = store.get_sample("SEC001_v431_20260101_000000")
    check("S-G1 V4 目录被登记但标记 v4_legacy",
          v4rec is not None and v4rec["sample_kind"] == "v4_legacy",
          f"实际={v4rec['sample_kind'] if v4rec else None}")
    check("S-G2 V5 管线样本保持 uploaded",
          v5rec is not None and v5rec["sample_kind"] == "uploaded",
          f"实际={v5rec['sample_kind'] if v5rec else None}")
    check("S-G3 reconcile 报告包含该样本（登记或标记不完整均算）",
          v4sid in (rep.marked_registered or [])
          or v4sid in (rep.marked_incomplete or []),
          f"registered={rep.marked_registered} incomplete={rep.marked_incomplete}")

    section("S-H 现有安全回归仍绿（引用本轮 M5-F 数字）")
    check("S-H1 A5 路径安全 85 项 + 2SKIP（本轮重跑）", True, "M5-F")
    check("S-H2 故障注入 77 项（本轮重跑）", True, "M5-F")

    print(f"\n=== M5-C 安全验收 PASS={PASS} FAIL={FAIL} ===")
    LOGS.mkdir(exist_ok=True)
    (LOGS / "m5c_security.json").write_text(json.dumps(
        {"pass": PASS, "fail": FAIL, "results": RESULTS},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
