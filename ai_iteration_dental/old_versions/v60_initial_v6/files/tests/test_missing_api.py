# -*- coding: utf-8 -*-
"""缺牙分析 API 集成测试：真实 TaskService + Flask test client + 临时数据根。

验证（计划书 §9）：真实 task_id、状态后端维护、失败如实落库、
标注版本化、事件入 task_events（Character 可见）。
运行：python tests/test_missing_api.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import trimesh  # noqa: E402
from flask import Flask  # noqa: E402

from src.agent.runtime.service import TaskService  # noqa: E402
from src.server.missing_api import register_missing_blueprint  # noqa: E402

_PASSED = 0
_FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


def make_sample(root: Path, sample_id: str, teeth: tuple[int, ...]) -> Path:
    """构造合成样例产物（逐牙 STL + manifest 带模型 sha）。

    质心按弓模板 t 线性摆放（与 test_missing_pipeline 场景 A 同构）——
    E5 阻生偏移检测会把"非弓形排列"如实标记为弓外线索，
    因此 fixture 必须建模真实弓形而不是按索引排直线。
    """
    from src.missing.arch import SLOT_T
    pdir = root / "output" / sample_id
    pdir.mkdir(parents=True, exist_ok=True)
    for fdi in teeth:
        m = trimesh.creation.icosphere(subdivisions=1, radius=1.5)
        m.apply_translation([SLOT_T[fdi] * 40.0, 10.0, 2.0])
        m.export(str(pdir / f"tooth_{fdi}.stl"))
    (pdir / "manifest.json").write_text(json.dumps({
        "schema_version": "1.0", "sample_id": sample_id, "jaw": "lower",
        "status": "success",
        "model": {"source": "RE0_SELF_TRAINED",
                  "path": "models/finetuned/lower_unet_best.pth",
                  "sha256": "abc123def456"},
    }, ensure_ascii=False), encoding="utf-8")
    return pdir


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        pdir = make_sample(root, "api_demo", (31, 32, 33, 34, 35, 41, 42, 43, 44, 45, 46, 47))

        service = TaskService(root_dir=str(root), registry=None)
        app = Flask(__name__)
        register_missing_blueprint(app, lambda: service, root_dir=str(root))
        client = app.test_client()

        # 1. 分析（36/46 缺产物 → 缺位）
        r = client.post("/api/missing/analyze",
                        json={"sample_id": "api_demo", "jaw": "lower"})
        body = r.get_json()
        check("analyze 200 且 ok", r.status_code == 200 and body.get("ok"),
              json.dumps(body, ensure_ascii=False)[:200])
        task_id = body.get("task_id", "")
        states = {f["fdi"]: f["state"] for f in body.get("findings", [])}
        check("检出牙=PRESENT、缺位=UNDETERMINED、智齿=UNSUPPORTED",
              states.get(31) == "PRESENT" and states.get(36) == "UNDETERMINED"
              and states.get(38) == "UNSUPPORTED", str(states))

        # 2. 任务详情：真实 task_id、COMPLETED、报告可回读
        r = client.get(f"/api/missing/tasks/{task_id}")
        detail = r.get_json()
        check("任务详情 COMPLETED + 报告可回读",
              r.status_code == 200
              and detail.get("task", {}).get("status") == "COMPLETED"
              and (detail.get("report") or {}).get("sample_id") == "api_demo")

        # 3. 产物落独立命名空间（不污染分割产物）
        report_file = pdir / "missing" / task_id / "missing_analysis.json"
        check("报告落 missing/<task_id>/", report_file.exists())
        check("分割产物目录无缺牙文件混入",
              not any(p.name.startswith("missing_analysis") for p in pdir.glob("*.json")))

        # 4. 事件入 task_events（Character 可见）
        events = service.tasks.events(task_id)
        kinds = [e["event_type"] for e in events]
        check("事件链 task_created→started→succeeded→finished",
              {"task_created", "task_started", "step_succeeded",
               "task_finished"} <= set(kinds), str(kinds))

        # 5. 标注：auto v1 → 人工确认 v2
        r = client.get(f"/api/missing/tasks/{task_id}/annotations")
        ann = r.get_json()
        check("auto 标注 v1 可读", ann.get("ok") and ann.get("version") == 1
              and ann["records"]["36"]["state"] == "UNDETERMINED")
        r = client.post(f"/api/missing/tasks/{task_id}/annotations",
                        json={"fdi": 36, "state": "MISSING", "note": "人工复核确认"})
        v2 = r.get_json()
        check("人工确认写 v2", v2.get("ok") and v2.get("version") == 2)
        r = client.get(f"/api/missing/tasks/{task_id}/annotations")
        rec36 = r.get_json()["records"]["36"]
        check("人工状态生效且 source=human",
              rec36["state"] == "MISSING" and rec36["source"] == "human")

        # 6. 再次自动分析：不得覆盖人工确认
        r = client.post("/api/missing/analyze",
                        json={"sample_id": "api_demo", "jaw": "lower"})
        task2 = r.get_json()["task_id"]
        r = client.get(f"/api/missing/tasks/{task2}/annotations")
        rec36b = r.get_json()["records"]["36"]
        check("新任务的 auto 分析不覆盖旧人工确认（human 保留）",
              rec36b["source"] == "human", str(rec36b))

        # 6b. 样例级标注端点 + 样例级标准报告刷新（工作台闭环依赖）
        r = client.get("/api/missing/samples/api_demo/annotations")
        sann = r.get_json()
        check("样例级标注端点返回人工版本",
              r.status_code == 200 and sann.get("ok")
              and sann.get("version", 0) >= 2
              and sann["records"]["36"]["source"] == "human",
              json.dumps(sann, ensure_ascii=False)[:200])
        check("样例级标准报告已刷新（只读端点可读最新结论）",
              (pdir / "missing" / "missing_analysis.json").is_file())
        r = client.get("/api/missing/samples/nope/annotations")
        check("样例级标注：不存在样例 404", r.status_code == 404)

        # 7. 失败如实落库：不存在的样例 404；损坏产物 → 任务 FAILED 带真实错误
        r = client.post("/api/missing/analyze", json={"sample_id": "nope"})
        check("不存在样例 404", r.status_code == 404)
        bad = root / "output" / "bad_demo"
        bad.mkdir(parents=True)
        (bad / "tooth_31.stl").write_text("corrupt", encoding="utf-8")
        r = client.post("/api/missing/analyze", json={"sample_id": "bad_demo"})
        body = r.get_json()
        check("损坏产物 → FAILED 带真实错误（不伪造成功）",
              r.status_code == 500 and body.get("task_id")
              and "Error" in body.get("error", ""), str(body)[:160])
        detail = client.get(f"/api/missing/tasks/{body['task_id']}").get_json()
        check("失败任务状态=FAILED 且 error 可查",
              detail["task"]["status"] == "FAILED")

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
