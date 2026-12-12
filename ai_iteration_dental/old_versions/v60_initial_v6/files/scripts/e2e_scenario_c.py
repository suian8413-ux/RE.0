"""场景 C 端到端：分割→缺牙→报告 组合工作流（brain=auto 真实决策）。

只读验证脚本：向运行中的 8913 服务器发起真实会话，走完整确认链。
"""
import json
import os
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8913"
SESSION = "e2e-scenario-c-v4"
GOAL = ("先分割牙齿网格 data/raw/inference/0Y047OQK_lower.stl，"
        "然后基于分割结果检查是否缺牙，最后整理一份分析报告。")


def chat(payload, timeout=1800.0):
    req = urllib.request.Request(
        BASE + "/api/v5/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def brief(r):
    t = ((r.get("message") or {}).get("text")) or ""
    return f"type={r.get('type')} status={r.get('task_status')} text={t[:200]}"


def main():
    print("── 1) 初始请求（brain 规划） ──")
    r = chat({"message": GOAL, "session_id": SESSION})
    print(brief(r))
    conf = ((r.get("data") or {}).get("confirmation") or {})
    if r.get("type") != "plan" or not conf:
        print("未进入待确认态，终止")
        print(json.dumps(r, ensure_ascii=False)[:800])
        return 1
    print(f"── 2) 确认步骤 {conf['step_id']}（票据 {conf['confirmation_token'][:16]}…） ──")
    r2 = chat({"message": "确认", "session_id": SESSION, "action": "confirm",
               "confirm_step": conf["step_id"],
               "confirmation_token": conf["confirmation_token"]})
    print(brief(r2))
    print("── 3) 票据重放（必须被拒绝） ──")
    r3 = chat({"message": "确认", "session_id": SESSION, "action": "confirm",
               "confirm_step": conf["step_id"],
               "confirmation_token": conf["confirmation_token"]})
    print(brief(r3))
    print("── 4) 最终计划状态 ──")
    tid = r2.get("task_id") or conf.get("task_id")
    with urllib.request.urlopen(f"{BASE}/api/tasks/{tid}", timeout=30) as resp:
        task = json.loads(resp.read().decode("utf-8"))
    plan = task.get("plan") or {}
    print(f"task={tid} status={task.get('status')}")
    for s in plan.get("steps") or []:
        print(f"  {s.get('step_id')} {s.get('action')} -> {s.get('status')}"
              + (f" err={str(s.get('error'))[:80]}" if s.get("error") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
