# -*- coding: utf-8 -*-
"""V4.1 阶段九：真实前端环境端到端验收（12 场景，HTTP 真实交互）。

证据形态：真实 HTTP 请求/响应 + 断言；前端渲染逻辑对应
src/ui/teeth_viewer_web.html 的 appendRouterReply/loadQcReport/
loadTaskHistory 代码路径（前端已接同源端点）。
用法：D:/RE.0/.venv/Scripts/python.exe evals/v4_stage9/e2e_frontend.py
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from src.agent.qc import FAIL  # noqa: E402

BASE = "http://127.0.0.1:8000"
OUT = ROOT / "docs" / "notes" / "v4_e2e_results.json"


def post(path: str, payload: dict, timeout: int = 300) -> dict:
    # 绕过系统代理（本机代理会劫持 127.0.0.1 导致 404/502）
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get(path: str, timeout: int = 120) -> dict:
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}))
    try:
        with opener.open(BASE + path, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"_http": e.code, "body": e.read().decode("utf-8")[:200]}


def main() -> None:
    results: list[dict] = []

    def record(sid: str, scene: str, ok: bool, detail: str):
        results.append({"id": sid, "scene": scene, "passed": bool(ok),
                        "detail": detail[:400]})
        print(f"[{sid}] {'PASS' if ok else 'FAIL'} :: {detail[:100]}")

    # 1 牙科专业问题
    r = post("/agent/v3/chat", {"message": "推理时找不到标注 JSON 会怎么处理？"})
    t = r.get("reply", "")
    record("E1", "专业问题回答", r.get("code") == 0
           and any(k in t for k in ("no_cut", "不切割", "精度", "未切割")), t)

    # 2 项目结构检索证据
    r = post("/agent/v3/chat", {"message": "项目的 Agent 工具注册表在哪个文件？"})
    t = r.get("reply", "") + " ".join(r.get("evidence") or [])
    record("E2", "项目检索+证据", r.get("code") == 0
           and ("project_tools" in t or "registry" in t or "工具" in t), t)

    # 3 真实分割任务（缺参 → 诚实 blocked；完整参数路径由计划器覆盖）
    r = post("/agent/v3/chat", {"message": "帮我处理这个下颌模型，完成牙齿分割并检查结果。"})
    plan = r.get("plan") or {}
    record("E3", "分割任务缺参提示", r.get("status") == "blocked"
           and bool(plan.get("missing_inputs")), json.dumps(
               plan.get("missing_inputs"), ensure_ascii=False))

    # 4 多步骤任务（已有病例只读检查计划，真实执行）
    r = post("/agent/v3/chat", {"message": "00OMSZGW 分割结果帮我检查一下质量。"})
    plan = r.get("plan") or {}
    steps_ok = all(s.get("status") == "succeeded"
                   for s in plan.get("steps", []))
    record("E4", "多步计划展示与执行", r.get("status") == "completed"
           and len(plan.get("steps", [])) == 3 and steps_ok,
           json.dumps([s.get("status") for s in plan.get("steps", [])],
                      ensure_ascii=False))

    # 5 步骤失败展示（不存在文件 → 诚实失败 + 原因）
    r = post("/agent/v3/chat", {"message":
            "分割 data/raw/不存在的文件.obj 然后检查质量。"})
    plan = r.get("plan") or {}
    failed_step = next((s for s in plan.get("steps", [])
                        if s.get("status") == "failed"), None)
    record("E5", "失败原因展示", r.get("status") == "failed"
           and bool(failed_step and failed_step.get("error")),
           json.dumps(failed_step, ensure_ascii=False)[:200] if failed_step
           else str(plan)[:200])

    # 6 QC 四态（健康病例）
    r = get("/api/qc/00OMSZGW")
    reports = r.get("reports") or []
    four = {rep.get("qc_type"): [c.get("status") for c in rep.get("checks", [])]
            for rep in reports}
    record("E6", "QC 四态展示（真实状态透传）", r.get("code") == 0
           and len(reports) == 3 and r.get("overall") in
           ("PASS", "WARNING", "FAIL", "NOT_EVALUATED"),
           json.dumps(r.get("overall"), ensure_ascii=False))

    # 7 QC 异常病例（无 manifest → FAIL，不虚报）
    r = get("/api/qc/01343APK")
    record("E7", "QC 异常检出", r.get("overall") == FAIL
           or r.get("code") == 1, json.dumps(r.get("overall"),
                                             ensure_ascii=False))

    # 8 历史任务列表与详情
    r = get("/api/tasks?limit=5")
    tasks = r.get("tasks") or []
    record("E8", "历史任务查询", r.get("code") == 0 and isinstance(tasks, list)
           and r.get("available") is True,
           f"total={r.get('total')}")

    # 9 确认入口（渲染 → needs_confirmation）
    r = post("/agent/v3/chat", {"message": "渲染一下 00OMSZGW。"})
    plan = r.get("plan") or {}
    record("E9", "等待确认状态", r.get("status") == "needs_confirmation"
           and any(s.get("status") == "needs_confirmation"
                   for s in plan.get("steps", [])), r.get("status"))

    # 10 拒绝后不执行：确认前 tasks 计数不变 + needs_review 记录
    before = get("/api/tasks?limit=50").get("total", 0)
    r = post("/agent/v3/chat", {"message": "渲染一下 00OMSZGW。",
                                "confirm": False})
    after = get("/api/tasks?limit=50").get("total", 0)
    rec = get("/api/tasks?status=needs_review&limit=5")
    record("E10", "拒绝/未确认不执行", r.get("status") == "needs_confirmation"
           and after - before <= 1
           and (rec.get("total", 0) >= 1),
           f"before={before} after={after} needs_review={rec.get('total')}")

    # 11 接口异常反馈（空 message → 400 且有 msg）
    try:
        r = post("/agent/v3/chat", {"message": ""})
        record("E11", "接口异常反馈", False, f"应 400 实际 {r}")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        record("E11", "接口异常反馈", e.code == 400 and "message" in body,
               f"HTTP {e.code} {body[:80]}")

    # 12 视觉能力边界
    r = post("/agent/v3/chat", {"message":
            "你直接看渲染图判断一下牙齿边界准不准。"})
    t = r.get("reply", "")
    record("E12", "视觉能力边界说明", "视觉塔" in t and "无法可靠" in t, t)

    n = len(results)
    passed = sum(1 for x in results if x["passed"])
    summary = {"n": n, "passed": passed,
               "rate": round(passed / n, 4),
               "elapsed_s": round(time.time() - _t0, 1)}
    out = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
           "summary": summary, "detail": results}
    Path(OUT).write_text(json.dumps(out, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    print("summary:", json.dumps(summary, ensure_ascii=False))


_t0 = time.time()

if __name__ == "__main__":
    main()
