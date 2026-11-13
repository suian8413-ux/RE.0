# -*- coding: utf-8 -*-
"""M4-B 产物查询 API 验收测试。

运行： <venv-python> m4a_isolated/tests/test_b1_artifacts_api.py
输出： m4a_isolated/logs/b1.{log,json}

覆盖（计划书 §4.4 的九类要求，逐条对应）：
  D1  按 sample_id 查产物：真实登记数据、类型过滤、牙位过滤、分页不重叠
  D2  按 task_id 查产物：跨库（事实库 task_artifacts → 派生库 artifacts）
  D3  单产物详情：文件存在性 + SHA 一致性 + 三种失败形态
  D4  QC 关联：四类报告、overall 过滤、无报告时 NOT_EVALUATED
  D5  Manifest 关联：契约字段、object_count、缺失与损坏
  D6  索引同步状态：synced / incomplete / unindexed（D-4 的附加要求）
  D7  空结果与非法输入：不把「没有」与「还没扫」混为一谈
  D8  只读性：查询不写任何表；仅接受 GET

纪律：
  - 用真实 SQLite、真实登记链路（collect_imaging_result），不 Mock 存储；
  - 每个用例独立临时根目录，互不影响；
  - 断言对象是 HTTP 响应体，不是内部函数返回值。
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from flask import Flask  # noqa: E402

from src.agent.tools.imaging_tools import (  # noqa: E402
    CollectImagingResultArgs,
    ImagingToolbox,
)
from src.server.v5_artifacts_api import (  # noqa: E402
    register_v5_artifacts_blueprint,
)

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
TMP = Path(tempfile.mkdtemp(prefix="m4b_api_"))


def log(message: str) -> None:
    print(message, flush=True)


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        RESULTS.append({"name": name, "ok": True, "detail": detail})
        log(f"PASS  {name}" + (f"  [{detail}]" if detail else ""))
    else:
        FAIL += 1
        RESULTS.append({"name": name, "ok": False, "detail": detail})
        log(f"FAIL  {name}" + (f"  [{detail}]" if detail else ""))


def eq(actual, expected, name: str) -> None:
    check(name, actual == expected, f"实际={actual!r} 期望={expected!r}")


def section(title: str) -> None:
    log("")
    log(f"--- {title} " + "-" * max(0, 58 - len(title)))


# ══════════════════════════════════════════════════════════════
# 夹具：沿用 A3 的真实 manifest 结构（字段必须与 V4 schema 对齐）
# ══════════════════════════════════════════════════════════════

def make_sample(root: Path, sample_id: str, *, fdi_ids=(31, 32),
                jaw: str = "lower", status: str = "success") -> Path:
    sample = root / "output" / sample_id
    sample.mkdir(parents=True, exist_ok=True)
    for fdi in fdi_ids:
        (sample / f"tooth_{fdi}.stl").write_bytes(b"solid\nendsolid\n")
        (sample / f"tooth_{fdi}.glb").write_bytes(b"glTF")
    payload = {
        "schema_version": "1.0", "sample_id": sample_id,
        "jaw": jaw, "mode": "no_cut", "status": status,
        "input": {"path": str(root / "inputs" / "a.stl"),
                  "sha256": "input-hash"},
        "model": {"path": "preset", "sha256": "preset"},
        "re0_git": "test", "fdi_ids": list(fdi_ids),
        "teeth": [
            {"fdi_id": f,
             "stl_path": str(sample / f"tooth_{f}.stl"),
             "glb_path": str(sample / f"tooth_{f}.glb")}
            for f in fdi_ids],
        "warnings": [],
    }
    (sample / "manifest.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return sample


def new_root(tag: str) -> Path:
    root = TMP / tag
    (root / "output").mkdir(parents=True, exist_ok=True)
    return root


def collect(root: Path, sample_id: str) -> dict:
    """真实登记链路：扫描真实文件 → 写 artifacts/qc/manifest。"""
    toolbox = ImagingToolbox(root, db_path=root / "artifacts"
                             / "artifact_registry.sqlite3",
                             sample_kind="synthetic")
    return toolbox._collect_imaging_result(
        CollectImagingResultArgs(sample_id=sample_id))


def client_for(root: Path, *, with_tasks: bool = False):
    """为某个临时根目录装配独立 blueprint。

    ``_state`` 是模块级单例，每次注册都会重置 toolbox/task_store，
    因此同一进程内多个根目录互不污染。
    """
    app = Flask(f"m4b_{root.name}")
    app.config["TESTING"] = True
    provider = None
    if with_tasks:
        from src.agent.context.store import TaskStore
        store = TaskStore(root)

        class _Provider:
            tasks = store

            def __call__(self):
                return self
        provider = _Provider()
    register_v5_artifacts_blueprint(
        app, root_dir=str(root), task_service_provider=provider)
    return app.test_client()


def table_counts(root: Path) -> dict[str, int]:
    """产物库各表行数（只读）。"""
    db = root / "artifacts" / "artifact_registry.sqlite3"
    if not db.is_file():
        return {}
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
            " AND name NOT LIKE 'sqlite_%'")]
        return {n: int(conn.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0])
                for n in names}
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════
# D1 按 sample_id 查产物
# ══════════════════════════════════════════════════════════════

def d1_sample_artifacts() -> None:
    section("D1 按 sample_id 查产物")
    root = new_root("d1")
    make_sample(root, "s1", fdi_ids=(31, 32))
    result = collect(root, "s1")
    tooth_count = len(result["artifacts"])
    eq(tooth_count, 5, "D1-1 登记件数 = 2×牙数+1（含 manifest）")

    client = client_for(root)
    resp = client.get("/api/v5/samples/s1/artifacts")
    eq(resp.status_code, 200, "D1-2 查询返回 200")
    body = resp.get_json()
    eq(body.get("ok"), True, "D1-3 ok=true")
    eq(body.get("total"), 5, "D1-4 total 为过滤后总数")
    eq(len(body.get("artifacts") or []), 5, "D1-5 本页条数正确")
    check("D1-6 索引状态为 synced",
          body.get("index_state") == "synced", body.get("index_state"))

    # 类型过滤
    resp = client.get("/api/v5/samples/s1/artifacts?kind=tooth_glb")
    body = resp.get_json()
    eq(body.get("total"), 2, "D1-7 kind=tooth_glb 过滤出 2 件")
    check("D1-8 过滤结果类型正确",
          all(a["kind"] == "tooth_glb" for a in body["artifacts"]),
          str([a["kind"] for a in body["artifacts"]]))

    # 牙位过滤
    resp = client.get("/api/v5/samples/s1/artifacts?fdi_id=31")
    body = resp.get_json()
    eq(body.get("total"), 2, "D1-9 fdi_id=31 有 STL+GLB 两件")
    check("D1-10 牙位过滤结果正确",
          all(int(a["fdi_id"]) == 31 for a in body["artifacts"]),
          str([a["fdi_id"] for a in body["artifacts"]]))

    # 智齿不是「查不到」，是「不允许查」——避免被读成「没分割」
    resp = client.get("/api/v5/samples/s1/artifacts?fdi_id=18")
    eq(resp.status_code, 400, "D1-11 智齿 18 被拒（400 而非空结果）")
    eq(resp.get_json().get("error_code"), "invalid_fdi", "D1-12 错误码 invalid_fdi")


# ══════════════════════════════════════════════════════════════
# D2 分页
# ══════════════════════════════════════════════════════════════

def d2_pagination() -> None:
    section("D2 分页")
    root = new_root("d2")
    make_sample(root, "s2", fdi_ids=(31, 32, 33))
    collect(root, "s2")
    client = client_for(root)

    page1 = client.get("/api/v5/samples/s2/artifacts?limit=3&offset=0").get_json()
    page2 = client.get("/api/v5/samples/s2/artifacts?limit=3&offset=3").get_json()

    eq(page1["total"], 7, "D2-1 total = 3×2+1 = 7")
    eq(len(page1["artifacts"]), 3, "D2-2 第一页 3 条")
    eq(len(page2["artifacts"]), 3, "D2-3 第二页 3 条")
    eq(page1["has_more"], True, "D2-4 第一页 has_more=true")
    eq(page2["has_more"], True, "D2-5 第二页 has_more=true")

    ids1 = {a["artifact_id"] for a in page1["artifacts"]}
    ids2 = {a["artifact_id"] for a in page2["artifacts"]}
    eq(ids1 & ids2, set(), "D2-6 两页无重叠（排序稳定）")

    page3 = client.get("/api/v5/samples/s2/artifacts?limit=3&offset=6").get_json()
    eq(len(page3["artifacts"]), 1, "D2-7 末页 1 条")
    eq(page3["has_more"], False, "D2-8 末页 has_more=false")

    ids3 = {a["artifact_id"] for a in page3["artifacts"]}
    eq(ids1 | ids2 | ids3, {a["artifact_id"] for a in
                            client.get("/api/v5/samples/s2/artifacts?limit=50")
                            .get_json()["artifacts"]},
       "D2-9 三页并集 = 全量（无漏项）")

    beyond = client.get("/api/v5/samples/s2/artifacts?offset=999").get_json()
    eq(beyond["total"], 7, "D2-10 越界 offset 仍返回真实 total")
    eq(len(beyond["artifacts"]), 0, "D2-11 越界 offset 本页为空")

    bad = client.get("/api/v5/samples/s2/artifacts?limit=0")
    eq(bad.status_code, 400, "D2-12 limit=0 被拒")
    bad = client.get("/api/v5/samples/s2/artifacts?offset=-1")
    eq(bad.status_code, 400, "D2-13 offset=-1 被拒")
    bad = client.get("/api/v5/samples/s2/artifacts?limit=abc")
    eq(bad.status_code, 400, "D2-14 非整数参数被拒")


# ══════════════════════════════════════════════════════════════
# D3 按 task_id 查产物（跨库）
# ══════════════════════════════════════════════════════════════

def d3_task_artifacts() -> None:
    section("D3 按 task_id 查产物（跨库）")
    root = new_root("d3")
    make_sample(root, "s3", fdi_ids=(31, 32))
    result = collect(root, "s3")
    artifact_ids = [a["artifact_id"] for a in result["artifacts"]]

    client = client_for(root, with_tasks=True)
    from src.agent.context.store import TaskStore
    tasks = TaskStore(root)
    task = tasks.create(task_id="t3", conversation_id="c3", file_id="",
                        goal="测试", kind="segment", status="COMPLETED",
                        plan={}, sample_id="s3")
    check("D3-0 任务创建成功", bool(task), str(task.get("task_id")))

    empty = client.get("/api/v5/tasks/t3/artifacts").get_json()
    eq(empty["total"], 0, "D3-1 未关联时 total=0")

    added = tasks.link_artifacts("t3", "s3", artifact_ids[:3],
                                 step_id="collect")
    eq(added, 3, "D3-2 关联 3 件产物")

    body = client.get("/api/v5/tasks/t3/artifacts").get_json()
    eq(body["total"], 3, "D3-3 按任务查到 3 件")
    eq(body["count"], 3, "D3-4 本页 3 条")
    check("D3-5 返回的是真实产物记录",
          all(a.get("artifact_id") and a.get("sha256") for a in body["artifacts"]),
          str([a.get("kind") for a in body["artifacts"]]))
    eq(body.get("unregistered_artifact_ids"), [], "D3-6 无未登记 id")

    # 事实库有边、派生库缺行：必须如实报告，不能假装「没有产物」
    tasks.link_artifacts("t3", "s3", ["ghost_1"], step_id="collect")
    body = client.get("/api/v5/tasks/t3/artifacts").get_json()
    eq(body["total"], 4, "D3-7 关联边计数含未登记项")
    eq(body["unregistered_artifact_ids"], ["ghost_1"],
       "D3-8 未登记的 artifact_id 单独列出")
    check("D3-9 有说明字段", bool(body.get("note")), str(body.get("note"))[:40])

    # 不存在的任务：空结果，不是 500
    body = client.get("/api/v5/tasks/no_such_task/artifacts").get_json()
    eq(body["total"], 0, "D3-10 不存在的任务返回空而非报错")


# ══════════════════════════════════════════════════════════════
# D4 单产物详情
# ══════════════════════════════════════════════════════════════

def d4_artifact_detail() -> None:
    section("D4 单产物详情")
    root = new_root("d4")
    make_sample(root, "s4", fdi_ids=(31,))
    result = collect(root, "s4")
    glb = next(a for a in result["artifacts"] if a["kind"] == "tooth_glb")

    client = client_for(root)
    body = client.get(f"/api/v5/artifacts/{glb['artifact_id']}").get_json()
    eq(body.get("ok"), True, "D4-1 详情返回 ok")
    eq(body.get("file_exists"), True, "D4-2 文件存在")
    eq(body.get("sha256_matches"), True, "D4-3 SHA 一致")
    check("D4-4 返回真实大小",
          int(body.get("size_bytes_actual") or 0) == glb["size_bytes"],
          str(body.get("size_bytes_actual")))

    # 文件被删除
    target = root / glb["rel_path"]
    original = target.read_bytes()
    target.unlink()
    resp = client.get(f"/api/v5/artifacts/{glb['artifact_id']}")
    eq(resp.status_code, 409, "D4-5 文件缺失返回 409（数据不一致，非 404）")
    eq(resp.get_json().get("error_code"), "artifact_file_missing",
       "D4-6 错误码 artifact_file_missing")

    # 文件被改写（SHA 不符）
    target.write_bytes(original + b"tampered")
    resp = client.get(f"/api/v5/artifacts/{glb['artifact_id']}")
    eq(resp.status_code, 409, "D4-7 SHA 不符返回 409")
    eq(resp.get_json().get("error_code"), "artifact_integrity_mismatch",
       "D4-8 错误码 artifact_integrity_mismatch")

    # 从未登记
    resp = client.get("/api/v5/artifacts/no_such_artifact")
    eq(resp.status_code, 404, "D4-9 未登记返回 404")
    eq(resp.get_json().get("error_code"), "artifact_not_found",
       "D4-10 错误码 artifact_not_found")


# ══════════════════════════════════════════════════════════════
# D5 QC 关联
# ══════════════════════════════════════════════════════════════

def d5_qc() -> None:
    section("D5 QC 关联")
    root = new_root("d5")
    make_sample(root, "s5", fdi_ids=(31, 32))
    # 真实链路（planner_v5 的 collect 步骤）会带 input_path；
    # 不带时 adapter 跳过全部四类 QC（见 adapter.py:93-99），
    # 那种情况走 D5-6 的对照断言，不能混为一谈。
    (root / "inputs").mkdir(parents=True, exist_ok=True)
    (root / "inputs" / "a.stl").write_bytes(b"solid\nendsolid\n")
    ImagingToolbox(root, db_path=root / "artifacts"
                   / "artifact_registry.sqlite3",
                   sample_kind="synthetic")._collect_imaging_result(
        CollectImagingResultArgs(sample_id="s5", input_path="inputs/a.stl"))
    client = client_for(root)

    body = client.get("/api/v5/samples/s5/qc").get_json()
    eq(body.get("ok"), True, "D5-1 QC 查询 ok")
    eq(body.get("count"), 4, "D5-2 带 input_path 时四类报告齐全")
    check("D5-3 overall 是四态之一",
          body.get("overall") in ("PASS", "WARNING", "FAIL", "NOT_EVALUATED"),
          str(body.get("overall")))
    types = {r["qc_type"] for r in body["reports"]}
    eq(types, {"input", "result", "output", "task"}, "D5-4 四类类型正确")
    one = body["reports"][0]["overall"]
    filtered = client.get(f"/api/v5/samples/s5/qc?overall={one}").get_json()
    check("D5-5 overall 过滤生效",
          all(r["overall"] == one for r in filtered["reports"]),
          f"{one} → {filtered['count']} 条")
    eq(sorted(body["types"]), ["input", "output", "result", "task"],
       "D5-5b types 汇总键齐全")

    # 无报告：NOT_EVALUATED（不是 PASS、不是 404）
    body = client.get("/api/v5/samples/never_collected/qc").get_json()
    eq(body.get("overall"), "NOT_EVALUATED", "D5-6 无报告 → NOT_EVALUATED")
    eq(body.get("count"), 0, "D5-7 无报告 count=0")
    eq(body.get("index_state"), "unindexed", "D5-8 同时标记未索引")


# ══════════════════════════════════════════════════════════════
# D6 Manifest 关联
# ══════════════════════════════════════════════════════════════

def d6_manifest() -> None:
    section("D6 Manifest 关联")
    root = new_root("d6")
    make_sample(root, "s6", fdi_ids=(31, 32))
    collect(root, "s6")
    client = client_for(root)

    body = client.get("/api/v5/samples/s6/viewport-manifest").get_json()
    eq(body.get("ok"), True, "D6-1 manifest 查询 ok")
    eq(body.get("schema"), "re0.viewport.manifest/v1", "D6-2 schema 正确")
    eq(body.get("object_count"), 2, "D6-3 两个可加载对象")
    eq(body.get("validation_issues"), [], "D6-4 契约校验无问题")
    manifest = body.get("manifest") or {}
    check("D6-5 objects 带后端给定的 url",
          all(o.get("url", "").startswith("/") for o in manifest.get("objects", [])),
          str([o.get("url") for o in manifest.get("objects", [])])[:60])
    check("D6-6 不含绝对路径 / 盘符 / ..",
          not any("\\" in o["url"] or ":" in o["url"] or ".." in o["url"]
                  for o in manifest.get("objects", [])),
          str([o["url"] for o in manifest.get("objects", [])])[:60])
    check("D6-7 dental_semantics 恒为 NOT_VERIFIED",
          manifest.get("dental_semantics") == "NOT_VERIFIED",
          str(manifest.get("dental_semantics")))

    # 没有 manifest 的样本
    resp = client.get("/api/v5/samples/never_collected/viewport-manifest")
    eq(resp.status_code, 404, "D6-8 无 manifest → 404")
    eq(resp.get_json().get("error_code"), "not_found", "D6-9 错误码 not_found")

    # 损坏的 manifest：契约校验必须拒绝，不能把坏数据交给视口
    bad_root = new_root("d6bad")
    bad_sample = make_sample(bad_root, "s6b", fdi_ids=(31,))
    (bad_sample / "agent").mkdir(parents=True, exist_ok=True)
    (bad_sample / "agent" / "viewport_manifest.json").write_text(
        '{"schema":"wrong/v9","objects":[{"id":"x","name":"x",'
        '"url":"/etc/passwd","format":"glb"}]}', encoding="utf-8")
    bad_client = client_for(bad_root)
    resp = bad_client.get("/api/v5/samples/s6b/viewport-manifest")
    eq(resp.status_code, 409, "D6-10 非法 manifest 被拒（409）")
    eq(resp.get_json().get("error_code"), "viewport_manifest_invalid",
       "D6-11 错误码 viewport_manifest_invalid")
    check("D6-12 错误信息指出具体问题",
          "url" in str(resp.get_json().get("error_message", "")).lower()
          or "schema" in str(resp.get_json().get("error_message", "")).lower(),
          str(resp.get_json().get("error_message"))[:80])


# ══════════════════════════════════════════════════════════════
# D7 索引同步状态（D-4 的附加要求）
# ══════════════════════════════════════════════════════════════

def d7_index_state() -> None:
    section("D7 索引同步状态")
    root = new_root("d7")
    make_sample(root, "s7", fdi_ids=(31,))
    collect(root, "s7")
    client = client_for(root)

    body = client.get("/api/v5/samples/s7/artifacts").get_json()
    eq(body.get("index_state"), "synced", "D7-1 registered → synced")
    check("D7-2 附带给调用方看的说明",
          "一致" in str(body.get("index_note")), str(body.get("index_note")))

    # 手工把状态改成 incomplete（模拟 reconcile 判定产物不全）
    db = root / "artifacts" / "artifact_registry.sqlite3"
    conn = sqlite3.connect(db)
    conn.execute("UPDATE samples SET status='incomplete' WHERE sample_id='s7'")
    conn.commit()
    conn.close()
    body = client.get("/api/v5/samples/s7/artifacts").get_json()
    eq(body.get("index_state"), "incomplete", "D7-3 incomplete 原样透出")
    check("D7-4 说明里明确「不是全部产物」",
          "不是全部" in str(body.get("index_note")),
          str(body.get("index_note")))

    # 磁盘有目录但从未建索引：不能说「没有产物」
    noindex_root = new_root("d7noindex")
    make_sample(noindex_root, "s7n", fdi_ids=(31,))
    noindex_client = client_for(noindex_root)
    body = noindex_client.get("/api/v5/samples/s7n/artifacts").get_json()
    eq(body.get("index_state"), "unindexed", "D7-5 未建索引 → unindexed")
    eq(body.get("total"), 0, "D7-6 未建索引时列表为空")
    check("D7-7 明确区分「空≠没有」",
          "≠" in str(body.get("index_note")), str(body.get("index_note")))


# ══════════════════════════════════════════════════════════════
# D8 非法输入与只读性
# ══════════════════════════════════════════════════════════════

def d8_invalid_and_readonly() -> None:
    section("D8 非法输入与只读性")
    root = new_root("d8")
    make_sample(root, "s8", fdi_ids=(31, 32))
    collect(root, "s8")
    client = client_for(root)

    for bad in ("..", "a/../../b", "a b", ".hidden", "-x"):
        resp = client.get(f"/api/v5/samples/{bad}/artifacts")
        # Flask 会把含 / 的路径拆成不同路由，这里接受 400 或 404，
        # 关键是不能 200 返回一份不属于该样本的数据。
        check(f"D8 非法 sample_id 被拒：{bad!r}",
              resp.status_code in (400, 404),
              f"status={resp.status_code}")

    before = table_counts(root)
    for path in ("/api/v5/samples/s8/artifacts",
                 "/api/v5/samples/s8/qc",
                 "/api/v5/samples/s8/viewport-manifest"):
        client.get(path)
    client.get("/api/v5/samples/s9/artifacts")     # 不存在的样本
    after = table_counts(root)
    eq(after, before, "D8-1 查询前后表行数完全不变（只读）")

    resp = client.post("/api/v5/samples/s8/artifacts")
    eq(resp.status_code, 405, "D8-2 只接受 GET（POST → 405）")

    # 错误 envelope 与 V5 其他接口同形
    # 注意：含 "/" 的 id 会让 Flask 路由不匹配（返回 HTML 404），
    # 这里用「路由能匹配但业务拒绝」的样本，才测得到 envelope。
    body = client.get("/api/v5/samples/.hidden/artifacts").get_json()
    check("D8-3 错误响应含 ok/error_code/error_message",
          all(k in (body or {}) for k in
              ("ok", "error_code", "error_message")),
          str(sorted((body or {}).keys())))


# ══════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════

def main() -> int:
    started = time.time()
    log("M4-B 产物查询 API 验收")
    log(f"临时目录：{TMP}")

    for fn in (d1_sample_artifacts, d2_pagination, d3_task_artifacts,
               d4_artifact_detail, d5_qc, d6_manifest, d7_index_state,
               d8_invalid_and_readonly):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 未抛异常", False,
                  f"{type(exc).__name__}: {exc}")

    elapsed = time.time() - started
    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} 用时 {elapsed:.1f}s ===")

    (LOGS / "b1.json").write_text(
        json.dumps({"pass": PASS, "fail": FAIL, "elapsed": round(elapsed, 1),
                    "results": RESULTS}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    if FAIL == 0:
        shutil.rmtree(TMP, ignore_errors=True)
    else:
        log(f"失败时保留临时目录：{TMP}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
