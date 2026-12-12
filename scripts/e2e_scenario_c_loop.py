"""场景 C 续跑：自动确认链，直到任务终态（真实分割→产物登记→QC→缺牙→报告）。"""
import json
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8913"
SESSION = "e2e-scenario-c-v5"
GOAL = ("先分割牙齿网格 data/raw/inference/0Y047OQK_lower.stl，"
        "然后基于分割结果检查是否缺牙，最后整理一份分析报告。")


def chat(payload, timeout=1800.0):
    req = urllib.request.Request(
        BASE + "/api/v5/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def task_of(task_id):
    with urllib.request.urlopen(f"{BASE}/api/tasks/{task_id}", timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    print("── 初始请求 ──")
    r = chat({"message": GOAL, "session_id": SESSION})
    conf = ((r.get("data") or {}).get("confirmation") or {})
    if r.get("type") != "plan" or not conf:
        print("未进入待确认态:", json.dumps(r, ensure_ascii=False)[:400])
        return 1
    tid = conf.get("task_id")
    print(f"task={tid} 第一步待确认: {conf['step_id']}")

    rounds = 0
    while rounds < 8:
        rounds += 1
        print(f"── 确认轮 {rounds}: {conf['step_id']} ──")
        t0 = time.time()
        r = chat({"message": "确认", "session_id": SESSION, "action": "confirm",
                  "confirm_step": conf["step_id"],
                  "confirmation_token": conf["confirmation_token"]},
                 timeout=2400.0)
        dur = time.time() - t0
        txt = ((r.get("message") or {}).get("text") or "")[:180]
        print(f"  ({dur:.0f}s) type={r.get('type')} text={txt}")
        conf = ((r.get("data") or {}).get("confirmation") or {})
        if conf:
            continue
        # 无新票据 → 检查任务终态
        task = task_of(tid)
        print(f"任务终态: {task.get('status')}")
        plan = task.get("plan") or {}
        for s in plan.get("steps") or []:
            print(f"  {s.get('step_id')} {s.get('action')} -> {s.get('status')}"
                  + (f" err={str(s.get('error'))[:100]}" if s.get("error") else ""))
        # 终态摘要
        print("── 最终回复 ──")
        final = ((r.get("message") or {}).get("text")) or ""
        print(final[:900])
        return 0 if task.get("status") in ("COMPLETED", "SUCCEEDED") else 1
    print("轮次超限")
    return 1


if __name__ == "__main__":
    sys.exit(main())
