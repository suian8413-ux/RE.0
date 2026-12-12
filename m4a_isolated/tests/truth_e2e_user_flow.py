# -*- coding: utf-8 -*-
"""V5-AGENT-EXEC-TRUTH-001 §6 验证：完整复现用户操作流的真实分割测试。

前置：活服务 http://127.0.0.1:8123（迁移分支代码，含 executor fdi_ids 修复）。
记录：文件标识 / 任务 ID / 工具调用事件 / 执行时长 / 输出文件 / Manifest /
      QCReport / 最终任务状态。全程走 HTTP，与用户操作完全同构。

运行：D:/RE.0/.venv/Scripts/python.exe m4a_isolated/tests/truth_e2e_user_flow.py
"""
from __future__ import annotations

import io
import json
import sys
import time
import uuid
from pathlib import Path
from urllib import request as urlreq
from urllib.error import HTTPError

REPO = Path(__file__).resolve().parents[2]
# 融合回归（G-P8）：端口可经环境变量覆盖——多会话并存时 8123 常被
# 其他实例占用；本脚本只要求「BASE 指向被测树自己的活服务」。
import os  # noqa: E402
BASE = os.environ.get("RE0_E2E_BASE", "http://127.0.0.1:8123")
# 绕过系统代理：本机回环地址不走 HTTP(S)_PROXY
_opener = urlreq.build_opener(urlreq.ProxyHandler({}))
urlreq.install_opener(_opener)
EVIDENCE: dict = {"url": BASE, "steps": []}


def log(label: str, **kw) -> None:
    kw["step"] = label
    EVIDENCE["steps"].append(kw)
    print(f"  [{label}] " + json.dumps(kw, ensure_ascii=False)[:300])


def post_json(path: str, payload: dict, timeout: int = 60):
    req = urlreq.Request(BASE + path, data=json.dumps(
        payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    try:
        with urlreq.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}


def get_json(path: str, timeout: int = 30):
    try:
        with urlreq.urlopen(BASE + path, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}


def upload(name: str, content: bytes, session: str):
    boundary = "----truth"
    body = io.BytesIO()
    body.write(f"--{boundary}\r\nContent-Disposition: form-data; "
               f"name=\"session_id\"\r\n\r\n{session}\r\n".encode())
    body.write(f"--{boundary}\r\nContent-Disposition: form-data; "
               f"name=\"files\"; filename=\"{name}\"\r\n"
               "Content-Type: application/octet-stream\r\n\r\n".encode())
    body.write(content)
    body.write(f"\r\n--{boundary}--\r\n".encode())
    req = urlreq.Request(BASE + "/api/v5/files", data=body.getvalue(),
                         headers={"Content-Type":
                                  f"multipart/form-data; boundary={boundary}"})
    with urlreq.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> int:
    session = f"s_truth_{uuid.uuid4().hex[:8]}"
    obj = REPO / "data/raw/train/lower/00OMSZGW_lower.obj"
    log("输入文件", path=str(obj), size_mb=round(obj.stat().st_size / 1048576, 1),
        sha_note="真实医学影像训练样本（工程验证用途）")

    # 1 上传
    up = upload(obj.name, obj.read_bytes(), session)
    file_id = up["files"][0]["file_id"]
    log("上传", file_id=file_id, session=session)

    # 2 用户消息（与真实工作台同构）
    code, d = post_json("/api/v5/chat", {
        "session_id": session, "message": "这个病例的下颌牙齿分割并检查质量",
        "file_ids": [file_id], "client_msg_id": f"cm_{uuid.uuid4()}"})
    plan = (d.get("plan") or {})
    task_id = d.get("task_id") or ""
    log("对话提交", http=code, type=d.get("type"), task_id=task_id,
        plan_status=plan.get("status"),
        steps=[(s.get("step_id"), s.get("action"), s.get("status"))
               for s in (plan.get("steps") or [])])
    if not task_id:
        print("FAIL: 未创建任务"); return 1

    # 3 取确认票据（与主仓前端同构：票据随 waiting/plan 响应的
    # data.confirmation 下发——GET /api/tasks 的票据是任务中心路径，
    # 绑定不同，不能混用）
    token = (((d.get("data") or {}).get("confirmation") or {})
             .get("confirmation_token") or "")
    log("确认凭据", source="chat-response",
        has_token=bool(token),
        status=d.get("task_status"))
    if not token:
        print("FAIL: 无确认凭据"); return 1

    # 4 确认链（与前端 confirmStep 同构：票据随每步响应的
    # data.confirmation 下发；迁移分支计划含 segment+collect 两个确认步骤）
    confirm_round = 0
    pending_step = "segment"
    while confirm_round < 4:
        confirm_round += 1
        code, d = post_json("/api/v5/chat", {
            "session_id": session, "message": f"确认步骤 {pending_step}",
            "action": "confirm", "confirm_step": pending_step,
            "confirmation_token": token,
            "client_msg_id": f"cm_{uuid.uuid4()}"})
        text = str((d.get("message") or {}).get("text") or "")
        log("确认点击", round=confirm_round, http=code, type=d.get("type"),
            step=pending_step, text=text[:90])
        if d.get("task_status") in ("RUNNING", "COMPLETED", "FAILED"):
            break
        nxt = (((d.get("data") or {}).get("confirmation") or {}))
        token = nxt.get("confirmation_token") or ""
        pending_step = str(nxt.get("step_id") or pending_step)
        if not token:
            break
        log("下一确认步骤", next_step=pending_step)

    # 5 轮询到终态（真实推理约 90-110s）
    t0 = time.time()
    final = None
    while time.time() - t0 < 240:
        code, d = get_json(f"/api/tasks/{task_id}")
        st = d.get("status")
        if st in ("COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"):
            final = (st, d)
            break
        time.sleep(4)
    if not final:
        print("FAIL: 240s 未到终态"); return 1
    st, d = final
    dur = round(time.time() - t0, 1)
    log("终态", status=st, wait_s=dur,
        progress=d.get("progress"),
        result_sample=(d.get("result") or {}).get("sample_id"),
        result_teeth=(d.get("result") or {}).get("teeth_count")
        or len((d.get("result") or {}).get("fdi_ids") or []),
        jaw=(d.get("result") or {}).get("jaw"))

    # 6 产物核验
    sid = (d.get("result") or {}).get("sample_id") or ""
    code, d2 = get_json(f"/api/v5/samples/{sid}/artifacts?limit=100")
    arts = d2.get("artifacts") or []
    log("产物登记", http=code, total=d2.get("total"), count=len(arts))
    code, d3 = get_json(f"/api/v5/samples/{sid}/viewport-manifest")
    vm = d3.get("manifest") or {}
    log("视口清单", objects=len(vm.get("objects") or []),
        jaw=vm.get("jaw"), qc_overall=(vm.get("qc_summary") or {}).get("overall"))
    code, d4 = get_json(f"/api/v5/samples/{sid}/qc")
    log("QC 报告", count=d4.get("count"),
        types=sorted({r.get("qc_type") for r in d4.get("reports") or []}))
    # G-P6：任务↔产物关联的真实路径在 v5 蓝图（/api/v5/tasks/<id>/artifacts），
    # task_artifacts 边表由 collect 步骤写入
    code, d5 = get_json(f"/api/v5/tasks/{task_id}/artifacts")
    log("任务↔产物关联", count=d5.get("count"), total=d5.get("total"),
        http=code)

    ok = (st == "COMPLETED" and len(arts) > 0
          and len(vm.get("objects") or []) > 0)
    log("裁定", verdict="SEGMENTATION_COMPLETED" if ok else "SEGMENTATION_FAILED")
    out = Path(__file__).parent.parent / "logs" / "truth_e2e.json"
    out.write_text(json.dumps(EVIDENCE, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\n证据已写 {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
