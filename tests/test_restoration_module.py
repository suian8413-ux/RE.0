# -*- coding: utf-8 -*-
"""修复管理模块测试：数据契约 + 版本链 + 人工保护 + API 集成 + 方案生成。

不依赖运行时数据/权重/网络，任何 worktree 可跑。
运行：python tests/test_restoration_module.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from flask import Flask  # noqa: E402

from src.restoration.plan import build_plan  # noqa: E402
from src.restoration.states import (  # noqa: E402
    NeedStatus,
    RestorationEvidence,
    RestorationRecord,
    RestorationType,
)
from src.restoration.store import RestorationStore  # noqa: E402
from src.server.restoration_api import register_restoration_blueprint  # noqa: E402

_PASSED = 0
_FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


def expect_error(name: str, fn, frag: str = "") -> None:
    try:
        fn()
    except ValueError as exc:
        check(name, frag in str(exc) if frag else True, str(exc))
    except Exception as exc:                      # noqa: BLE001
        check(name, False, f"{type(exc).__name__}: {exc}")
    else:
        check(name, False, "未抛出 ValueError")


def main() -> int:
    # ── 1. 数据契约 ──
    rec = RestorationRecord(fdi=36, restoration_type="FILLING",
                            need_status="TREATED", source="human",
                            updated_at="2026-11-28 10:00:00",
                            material="composite", surfaces="MO")
    check("合法记录构造", rec.restoration_type == "FILLING")
    expect_error("非法修复体类型拒绝",
                 lambda: RestorationRecord(fdi=36, restoration_type="MAGIC",
                                           need_status="NONE", source="human",
                                           updated_at=""))
    expect_error("非法需求状态拒绝",
                 lambda: RestorationRecord(fdi=36, restoration_type="NATURAL",
                                           need_status="MAYBE", source="human",
                                           updated_at=""))
    expect_error("auto 来源不得写 CONFIRMED_NEED（辅助识别≠诊断）",
                 lambda: RestorationRecord(fdi=36, restoration_type="NATURAL",
                                           need_status="CONFIRMED_NEED",
                                           source="auto_import", updated_at=""))
    expect_error("auto 来源不得写 TREATED",
                 lambda: RestorationRecord(fdi=36, restoration_type="FILLING",
                                           need_status="TREATED",
                                           source="auto_import", updated_at=""))
    expect_error("未知证据 kind 拒绝（防伪造检测证据）",
                 lambda: RestorationEvidence(kind="magic_detector", value=0.9,
                                             source="x"))
    expect_error("detection_model 当前禁用（检测器未研发）",
                 lambda: RestorationEvidence(kind="detection_model", value=0.9,
                                             source="x"))
    expect_error("证据 value 越界拒绝",
                 lambda: RestorationEvidence(kind="human_annotation", value=1.5,
                                             source="x"))

    # ── 2. 版本链与人工保护 ──
    with tempfile.TemporaryDirectory() as td:
        store = RestorationStore(Path(td) / "restoration")
        check("空存储版本 0", store.latest_version() == 0 and store.load() == {})
        v1 = store.human_upsert(36, "FILLING", "TREATED", material="composite")
        check("人工写入 v1", v1 == 1)
        v2 = store.write([RestorationRecord(
            fdi=36, restoration_type="NATURAL", need_status="NONE",
            source="upstream_import", updated_at="")], source="upstream_import")
        r36 = store.load()[36]
        check("上游导入不覆盖人工记录（human 保留）",
              r36.source == "human" and r36.need_status == "TREATED",
              str(r36.to_dict()))
        v3 = store.human_upsert(46, "NATURAL", "SUSPECTED_NEED", note="近中可疑缺损")
        recs = store.load()
        check("第二颗牙写入 + 首颗保留",
              recs[46].need_status == "SUSPECTED_NEED"
              and recs[36].need_status == "TREATED" and v3 == 3)
        hist = store.history()
        check("版本历史可追溯", len(hist) == 3 and hist[-1]["version"] == 3)
        # 损坏版本显式报错（隔离目录——不污染上面的版本链）
        with tempfile.TemporaryDirectory() as td_bad:
            bad_store = RestorationStore(Path(td_bad) / "restoration")
            bad_store.root.mkdir(parents=True, exist_ok=True)
            (bad_store.root / "records_v4.json").write_text("{corrupt", encoding="utf-8")
            try:
                bad_store.load()
                check("损坏版本显式报错", False, "未抛 ValueError")
            except ValueError:
                check("损坏版本显式报错", True)

        # ── 3. 方案生成 ──
        plan = build_plan("demo", store)
        check("CONFIRMED 为空时方案无条目", plan["plan_items"] == [])
        store.human_upsert(47, "NATURAL", "SUSPECTED_NEED", note="远中可疑缺损")
        store.human_upsert(46, "NATURAL", "CONFIRMED_NEED",
                           material="composite", surfaces="O",
                           note="医生确认需充填")
        plan = build_plan("demo", store)
        check("CONFIRMED 进方案条目（含材料/面位）",
              len(plan["plan_items"]) == 1
              and plan["plan_items"][0]["fdi"] == 46
              and plan["plan_items"][0]["material"] == "composite"
              and plan["plan_items"][0]["surfaces"] == "O")
        check("TREATED 进已治疗清单", len(plan["treated_items"]) == 1)
        check("SUSPECTED 进待检查清单",
              len(plan["check_items"]) == 1 and plan["check_items"][0]["fdi"] == 47)
        check("方案如实声明无模型参与",
              plan["model_info"]["source"] == "HUMAN_RECORDS_ONLY")

        # ── 4. API 集成 ──
        with tempfile.TemporaryDirectory() as td2:
            root = Path(td2)
            sdir = root / "output" / "api_demo"
            sdir.mkdir(parents=True)
            app = Flask(__name__)
            register_restoration_blueprint(app, root_dir=str(root))
            client = app.test_client()

            r = client.get("/api/restoration/samples/api_demo/state")
            body = r.get_json()
            check("空状态可读（版本 0）",
                  r.status_code == 200 and body["version"] == 0
                  and body["capability"]["filling_detector"] == "NOT_IMPLEMENTED")
            r = client.post("/api/restoration/samples/api_demo/records",
                            json={"fdi": 36, "restoration_type": "FILLING",
                                  "need_status": "TREATED",
                                  "material": "composite"})
            check("写入记录 200", r.status_code == 200 and r.get_json()["version"] == 1)
            r = client.post("/api/restoration/samples/api_demo/records",
                            json={"fdi": 36, "restoration_type": "MAGIC",
                                  "need_status": "NONE"})
            check("非法类型 400", r.status_code == 400)
            r = client.post("/api/restoration/samples/api_demo/records",
                            json={"fdi": 36, "restoration_type": "NATURAL",
                                  "need_status": "CONFIRMED_NEED",
                                  "source": "auto_import"})
            check("auto 写 CONFIRMED 400（铁律穿透 API 层）", r.status_code == 400)
            r = client.post("/api/restoration/samples/api_demo/records",
                            json={"fdi": 46, "restoration_type": "NATURAL",
                                  "need_status": "CONFIRMED_NEED", "material": "amalgam"})
            check("医生确认需求 200", r.status_code == 200)
            r = client.get("/api/restoration/samples/api_demo/needs")
            needs = r.get_json()["needs"]
            check("需求五态视图",
                  needs["CONFIRMED_NEED"] == [46] and needs["TREATED"] == [36],
                  json.dumps(needs))
            r = client.post("/api/restoration/samples/api_demo/plan")
            body = r.get_json()
            check("方案生成 + 落盘结果包目录",
                  r.status_code == 200
                  and (sdir / "restoration" / "restoration_plan.json").is_file()
                  and len(body["plan"]["plan_items"]) == 1)
            r = client.get("/api/restoration/samples/nope/state")
            check("不存在样例 404", r.status_code == 404)
            r = client.post("/api/restoration/samples/api_demo/records",
                            json={"fdi": 36, "restoration_type": "FILLING",
                                  "need_status": "NONE", "source": "upstream_import"})
            body = r.get_json()
            rec36 = client.get("/api/restoration/samples/api_demo/state")\
                .get_json()["records"]["36"]
            check("上游不覆盖医生记录（穿透 API 层）",
                  rec36["source"] == "human" and rec36["need_status"] == "TREATED",
                  json.dumps(rec36, ensure_ascii=False))
            r = client.get("/api/restoration/samples/api_demo/history")
            check("历史端点可读", r.status_code == 200
                  and len(r.get_json()["history"]) >= 3)

            # ── 版本恢复（追加式：生成新版本，历史不删改） ──
            hist_before = client.get(
                "/api/restoration/samples/api_demo/history").get_json()["history"]
            v1_count = next(h["record_count"] for h in hist_before if h["version"] == 1)
            r = client.post("/api/restoration/samples/api_demo/records/restore",
                            json={"version": 1})
            body = r.get_json()
            check("恢复到 v1 → 新版本（restored_from 回显）", r.status_code == 200
                  and body.get("restored_from") == 1
                  and body.get("version") == len(hist_before) + 1)
            r = client.get("/api/restoration/samples/api_demo/state")
            state = r.get_json()
            check("恢复后当前态与 v1 内容一致（记录数相同、版本前进）",
                  r.status_code == 200 and state["version"] == body["version"]
                  and len(state["records"]) == v1_count)
            r = client.get("/api/restoration/samples/api_demo/history")
            check("历史仍含全部版本且新增一条（追加式不删改）",
                  r.status_code == 200
                  and len(r.get_json()["history"]) == len(hist_before) + 1)
            r = client.post("/api/restoration/samples/api_demo/records/restore",
                            json={"version": 99})
            check("恢复不存在版本 404", r.status_code == 404)
            r = client.post("/api/restoration/samples/api_demo/records/restore",
                            json={"version": "abc"})
            check("恢复非法 version 400", r.status_code == 400)

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
