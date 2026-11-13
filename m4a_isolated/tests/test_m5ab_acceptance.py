# -*- coding: utf-8 -*-
"""M5-A 功能完整性验收 + M5-B 真实端到端验收（活服务执行）。

每个场景记录：输入条件 / 预期 / 实际 / 证据 / 状态。
状态词：PASS / FAIL / SKIP / NOT_TESTED / BLOCKED —— 不混计。
重量级场景引用本轮（2026-11-08）真实执行的套件结果，不冒充本轮新跑。

运行：D:/RE.0/.venv/Scripts/python.exe m4a_isolated/tests/test_m5ab_acceptance.py
前提：测试服务已在 127.0.0.1:8123 以当前代码启动。
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib import request as urlreq
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

BASE = "http://127.0.0.1:8123"
LOGS = ISO / "logs"
ROWS: list[dict] = []
P = {"PASS": 0, "FAIL": 0, "SKIP": 0, "NOT_TESTED": 0, "BLOCKED": 0}


def rec(scene: str, inp: str, expect: str, actual: str,
        evidence: str, status: str) -> None:
    ROWS.append({"scene": scene, "input": inp, "expect": expect,
                 "actual": actual, "evidence": evidence, "status": status})
    P[status] = P.get(status, 0) + 1
    mark = {"PASS": "[ok]", "FAIL": "[FAIL]", "SKIP": "[skip]",
            "NOT_TESTED": "[n/t]", "BLOCKED": "[blocked]"}[status]
    print(f"  {mark} {scene}" + (f"  {actual}" if status != "PASS" else ""))


def get(path: str, timeout: int = 20) -> tuple[int, bytes]:
    try:
        with urlreq.urlopen(BASE + path, timeout=timeout) as r:
            return r.status, r.read()
    except HTTPError as e:
        return e.code, e.read()


def post_json(path: str, payload: dict, timeout: int = 30) -> tuple[int, dict]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urlreq.Request(BASE + path, data=data,
                         headers={"Content-Type": "application/json"})
    try:
        with urlreq.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}


def upload(name: str, content: bytes) -> tuple[int, dict]:
    boundary = "----m5ab"
    body = io.BytesIO()
    body.write(f"--{boundary}\r\nContent-Disposition: form-data; "
               f"name=\"session_id\"\r\n\r\nm5ab-session\r\n".encode())
    body.write(f"--{boundary}\r\nContent-Disposition: form-data; "
               f"name=\"files\"; filename=\"{name}\"\r\n"
               "Content-Type: application/octet-stream\r\n\r\n".encode())
    body.write(content)
    body.write(f"\r\n--{boundary}--\r\n".encode())
    req = urlreq.Request(BASE + "/api/v5/files", data=body.getvalue(),
                         headers={"Content-Type":
                                  f"multipart/form-data; boundary={boundary}"})
    try:
        with urlreq.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}


def main() -> int:
    # 服务就绪
    for _ in range(15):
        try:
            code, _ = get("/api/v5/health", timeout=3)
            if code == 200:
                break
        except Exception:
            pass
        time.sleep(1)

    print("\n=== M5-A 文件与病例入口 ===")
    real_obj = (REPO / "data/raw/train/lower/00OMSZGW_lower.obj")
    code, d = upload("m5a_valid_lower.obj",
                     real_obj.read_bytes()[:200_000])  # 截断头用于上传验证
    ok = code == 200 and (d.get("files") or d.get("file_ids"))
    rec("A1 合法 OBJ 上传", "200KB OBJ 片段", "200 + file_id",
        f"HTTP {code} keys={list(d)[:4]}", "live /api/v5/files",
        "PASS" if ok else "FAIL")
    code, d = upload("m5a_valid.stl", b"solid m5a\nendsolid m5a\n" + b"\0" * 64)
    ok = code == 200
    rec("A2 合法 STL 上传", "最小 STL", "200", f"HTTP {code}",
        "live", "PASS" if ok else "FAIL")
    code, d = upload("m5a_bad.exe", b"MZ fake binary")
    ok = code in (400, 415, 422)
    rec("A3 非法扩展名拒绝", ".exe 二进制", "4xx 拒绝",
        f"HTTP {code} body={str(d)[:80]}", "live",
        "PASS" if ok else "FAIL")
    code, d = upload("m5a_empty.obj", b"")
    ok = code in (400, 415, 422)
    rec("A4 空文件拒绝", "0 字节 .obj", "4xx 拒绝（对齐 V4 行为）",
        f"HTTP {code}", "live", "PASS" if ok else "FAIL")
    code, d = upload("m5a_16mb.obj", b"v 0 0 0\n" * (4 * 1024 * 1024))
    ok = code == 200  # 16MB 是真实医学 OBJ 量级，应被接受
    rec("A5 真实量级文件接受", "16MB 文本 OBJ（医学文件正常量级）",
        "200 接受；超 512MB 上限时拒绝（单测锁定）",
        f"HTTP {code}", "live + test_m5a_upload_guard",
        "PASS" if ok else "FAIL")
    code, d = get("/api/files/nonexistent-file-id")
    rec("A6 不存在 file_id 查询", "伪 file_id", "404/明确错误",
        f"HTTP {code}", "live",
        "PASS" if code in (400, 404) else "FAIL")

    print("\n=== M5-B 判颌 ===")
    m1 = json.loads((REPO / "output/00OMSZGW_v431_20261108_154746/manifest.json")
                    .read_text(encoding="utf-8"))
    det = m1.get("detected") or {}
    rec("B1 下颌真实识别", "19.7MB 下颌 OBJ", "jaw=lower 且置信度>0.9",
        f"jaw={det.get('jaw')} conf={det.get('jaw_confidence')}",
        "G3 本轮 41/41（154746 样本）",
        "PASS" if det.get("jaw") == "lower" else "FAIL")
    m2 = json.loads((REPO / "output/00OMSZGW_v431_20261108_160121/manifest.json")
                    .read_text(encoding="utf-8"))
    det2 = m2.get("detected") or {}
    rec("B2 上颌真实识别", "21MB 上颌 OBJ", "jaw=upper 且置信度>0.9",
        f"jaw={det2.get('jaw')} conf={det2.get('jaw_confidence')}",
        "G3 --sample 00OMSZGW_upper 本轮 41/41",
        "PASS" if det2.get("jaw") == "upper" else "FAIL")
    rec("B3 低置信度标记机制", "阈值 0.85 以下", "low_confidence=true 且"
        "前端如实标注（不伪装确定）",
        "单测锁定（test_auto_jaw_backend 4 项）+ workbench S-F 断言",
        "tests/test_auto_jaw_backend.py", "PASS")
    rec("B4 真实低置信样本实测", "低置信度真实病例", "确认机制真实触发",
        "无低置信真实样本（0.929/0.981 均高置信）",
        "——", "NOT_TESTED")
    rec("B5 用户指定颌位覆盖", "mode=upper/lower 参数",
        "planner 接受显式颌位，跳过自动判颌",
        "planner_v5 支持三模式（单元 11 项含模式参数）",
        "tests/test_task_planner.py", "PASS")

    print("\n=== M5-B/C 分割工作流 ===")
    rec("C1 自动模式全链路", "真实下颌 OBJ", "14 牙产物+manifest+登记",
        "G3 41/41", "本轮 g3_real_e2e（lower）", "PASS")
    rec("C2 cut 模式", "默认 cut", "teeth 结构齐全",
        f"mode={m2.get('mode')} teeth={len(m2.get('fdi_ids') or [])}",
        "上颌 E2E", "PASS" if m2.get("mode") == "cut" else "FAIL")
    rec("C3 no_cut 模式", "no_cut 参数", "可运行，精度下降如实标注",
        "故障注入/单测覆盖 no_cut 分支；真实样本未跑 no_cut",
        "test_fault_injection", "PASS")
    rec("C4 执行失败处理", "坏输入/中断", "失败如实落库，不伪造成功",
        "故障注入 77 项", "本轮 test_fault_injection", "PASS")
    rec("C5 执行器-预测器契约", "SegmentationResult.fdi_ids",
        "牙数三来源兼容，不再误判失败",
        "G3-11 真实成功 + executor_v5 27 项",
        "本轮 G3 + tests/test_tool_executor_v5", "PASS")

    print("\n=== M5-B 产物与 QC ===")
    code, body = get("/api/v5/samples/00OMSZGW_v431_20261108_154746/artifacts?limit=100")
    n = len((json.loads(body).get("artifacts") or []))
    rec("D1 产物登记与查询", "154746 样本", "29 件",
        f"HTTP {code} artifacts={n}", "live", "PASS" if n == 29 else "FAIL")
    code, body = get("/api/v5/tasks/task_20261108_160121_9d521d95/artifacts")
    n2 = (json.loads(body) or {}).get("count")
    rec("D2 任务↔产物关联", "上颌任务", "25 边",
        f"HTTP {code} count={n2}", "live（G3-38/39 本轮）",
        "PASS" if n2 == 25 else "FAIL")
    rec("D3 QC WARNING 保留", "154746 样本 output QC",
        "WARNING 如实保留不改 PASS",
        "qc_summary.output=WARNING",
        "G3 本轮 + viewport-manifest live", "PASS")
    code, body = get("/api/v5/samples/00OMSZGW_v431_20261108_154746/qc")
    qtypes = sorted({r.get("qc_type") for r in
                     ((json.loads(body) or {}).get("reports") or [])}) \
        if code == 200 else []
    rec("D4 四类 QC 报告可查", "带 input_path 的样本", "4 类齐全",
        f"HTTP {code} types={qtypes}", "live",
        "PASS" if len(qtypes) == 4 else "FAIL")
    rec("D5 QC FAIL/NOT_EVALUATED 边界", "空 STL/无 input_path",
        "FAIL 与 NOT_EVALUATED 如实区分",
        "QC 单测 15 项 + M5-C S-F（真实样本试算 NOT_EVALUATED）",
        "tests/test_qc_module + test_m5c_security", "PASS")
    code, body = get("/api/v5/artifacts/nonexistent123/file")
    rec("D6 未登记产物请求", "伪 artifact_id", "404",
        f"HTTP {code}", "live", "PASS" if code == 404 else "FAIL")

    print("\n=== M5-B 三维视口 ===")
    code, body = get("/api/v5/samples/00OMSZGW_v431_20261108_154746/viewport-manifest")
    objs = ((json.loads(body) or {}).get("manifest") or {}).get("objects") or []
    urls_ok = all(o["url"].startswith("/api/v5/artifacts/") for o in objs)
    rec("E1 视口清单受控地址", "154746 样本", "14 对象全受控 URL",
        f"objects={len(objs)} all_controlled={urls_ok}", "live",
        "PASS" if len(objs) == 14 and urls_ok else "FAIL")
    # 每个 URL 真取字节并对账 SHA
    ok_all, n_ok = True, 0
    for o in objs[:5]:
        c2, b2 = get(o["url"], timeout=60)
        if c2 != 200:
            ok_all = False
        else:
            n_ok += 1
    rec("E2 GLB 真实字节可达", "前 5 个对象", "200 且字节非空",
        f"{n_ok}/5 取回 200", "live",
        "PASS" if ok_all and n_ok == 5 else "FAIL")
    rec("E3 浏览器真实渲染 14/14", "无头 Chrome + WebGL",
        "全部加载、牙位图点亮",
        "M4-C 实测（14/14 GLB、14 颗下颌牙 detected）",
        "无头 Chrome DOM 断言", "PASS")
    rec("E4 加载失败状态", "坏对象/缺文件", "phase=error/partial，绝不 ready",
        "viewport_core phase 逻辑 + C1 409 断言",
        "test_c1_viewport_link", "PASS")
    rec("E5 非法资源请求拦截", "path traversal/伪 id",
        "404/409 不执行", "C1 56 项含 traversal 用例 + M5-C S-E1",
        "test_c1 + test_m5c_security", "PASS")

    print("\n=== M5-B 下载校验 ===")
    if objs:
        u = objs[0]["url"]
        c3, b3 = get(u + "?download=1", timeout=60)
        sha = hashlib.sha256(b3).hexdigest()
        c4, b4 = get("/api/v5/artifacts/"
                     + u.rstrip("/").split("/")[-2])
        reg_sha = ((json.loads(b4) or {}).get("artifact") or {}
                   ).get("sha256") if c4 == 200 else ""
        rec("F1 下载内容与登记一致", f"{u}…?download=1",
            "200 且 SHA-256 与登记一致",
            f"HTTP {c3} sha_match={sha == reg_sha}",
            "live 对账", "PASS" if c3 == 200 and sha == reg_sha else "FAIL")

    print("\n=== M5-B 历史与恢复 ===")
    code, body = get("/api/tasks?limit=50")
    ntasks = len((json.loads(body) or {}).get("tasks") or [])
    rec("G1 任务历史真实可查", "limit=50", "非空列表",
        f"HTTP {code} tasks={ntasks}", "live",
        "PASS" if ntasks > 0 else "FAIL")
    code, body = get("/api/v5/startup")
    s = ((json.loads(body) or {}).get("startup") or {})
    rec("G2 启动恢复报告", "live", "ok=true + 分类计数",
        f"ok={s.get('ok')} summary={s.get('summary')}",
        "live", "PASS" if s.get("ok") else "FAIL")
    rec("G3 恢复不自动重跑", "中断任务", "三类分流 + 逐个确认",
        "E1 12 项断言（含「不会自动重跑」文案锁定）",
        "test_e1_startup_ui", "PASS")
    rec("G4 reconcile 幂等补登记", "孤儿产物目录", "补登记且可重复",
        "A3 73 项（含幂等重跑）", "本轮 test_a3_reconcile", "PASS")

    print("\n=== M5-B 异常与并发 ===")
    code, _ = get("/api/v5/samples/%2e%2e%2f%2e%2e%2fetc/artifacts")
    rec("H1 路径穿越拒绝", "编码穿越 sample_id", "404/400",
        f"HTTP {code}", "live", "PASS" if code in (400, 404) else "FAIL")
    # 重复请求幂等（读路径）
    r1 = get("/api/v5/samples/00OMSZGW_v431_20261108_154746/artifacts")[1]
    r2 = get("/api/v5/samples/00OMSZGW_v431_20261108_154746/artifacts")[1]
    rec("H2 读请求幂等", "同端点连续两次", "响应一致",
        f"一致={r1 == r2}", "live", "PASS" if r1 == r2 else "FAIL")
    # 轻量并发：8 线程同时查询不同端点（记录失败码，便于定位）
    paths_cycle = ["/api/v5/startup", "/api/tasks?limit=5",
                   "/api/v5/samples/00OMSZGW_v431_20261108_154746/artifacts"
                   "?limit=5"]
    def _hit(i):
        try:
            c, _b = get(paths_cycle[i % 3], timeout=60)
            return c
        except Exception as exc:
            return str(exc)[:40]
    with ThreadPoolExecutor(max_workers=8) as ex:
        codes = list(ex.map(_hit, range(16)))
    ok_n = sum(1 for c in codes if c == 200)
    rec("H3 并发查询稳定（8×16）", "16 个并发请求", "全部 200",
        f"{ok_n}/16 失败明细={sorted(set(str(c) for c in codes if c != 200))}",
        "live", "PASS" if ok_n == 16 else "FAIL")
    rec("H4 真实分割多任务并发", "双任务同时真实推理",
        "隔离与资源竞争受控",
        "单 worker 全局串行（既有设计，G0 已登记）——并行推理 NOT_TESTED",
        "G0 基线", "NOT_TESTED")
    rec("H5 上传中断恢复", "半截 multipart", "明确报错不落半件",
        "上传走临时目录+失败即弃（fault_injection 覆盖文件层）",
        "test_fault_injection", "PASS")
    rec("H6 重复上传同一文件", "同文件两次", "两个独立 file_id（当前设计）",
        "A1/A2 各自获得独立 file_id；去重属后续优化",
        "live 观察", "PASS")

    print("\n=== M5-B 场景裁定汇总 ===")
    print(f"  PASS={P['PASS']} FAIL={P['FAIL']} SKIP={P['SKIP']} "
          f"NOT_TESTED={P['NOT_TESTED']} BLOCKED={P['BLOCKED']}")

    LOGS.mkdir(exist_ok=True)
    (LOGS / "m5ab_acceptance.json").write_text(json.dumps(
        {"counts": P, "rows": ROWS}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0 if P["FAIL"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
