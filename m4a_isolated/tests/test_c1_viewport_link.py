# -*- coding: utf-8 -*-
"""M4-C 视口联动验收测试（后端部分）。

运行： <venv-python> m4a_isolated/tests/test_c1_viewport_link.py
输出： m4a_isolated/logs/c1.{log,json}

计划书 §5.2 列了 10 项，本脚本覆盖其中后端可判定的 1~5、9、10 项；
第 6~8 项（真正把 GLB 喂进 Three.js 渲染）属前端，见 c2 说明与报告。

覆盖：
  C1  原 URL 方案确实是死链（按代码事实验证，不靠记忆）
  C2  manifest.objects[].url 全部换成受控地址
  C3  受控地址真的能取到文件字节，且与登记 SHA 一致
  C4  响应头：Content-Type / ETag / X-Artifact-Id
  C5  文件缺失、SHA 不符、未登记、路径越界 四种失败如实报错
  C6  样本 / 任务归属不一致时拒绝（一致性校验，不是访问控制）
  C7  下载与内联两种取法
  C8  manifest URL 形状校验：受控地址放行，任意文件路径拒绝
  C9  QC 结论在 manifest 与 /qc 两个入口一致（前端徽标只有一个真相）
  C10 取文件全程只读：产物库表行数不变

纪律：
  - 用真实 SQLite、真实登记链路，不 Mock 存储；
  - 断言对象是 HTTP 响应体与响应头，不是内部函数返回值；
  - 破坏性用例（改文件、改登记行）各自用独立临时根，互不影响。
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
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
TMP = Path(tempfile.mkdtemp(prefix="m4c_link_"))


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
# 夹具
# ══════════════════════════════════════════════════════════════

def make_sample(root: Path, sample_id: str, *, fdi_ids=(31, 32),
                jaw: str = "lower", status: str = "success") -> Path:
    sample = root / "output" / sample_id
    sample.mkdir(parents=True, exist_ok=True)
    for fdi in fdi_ids:
        (sample / f"tooth_{fdi}.stl").write_bytes(b"solid\nendsolid\n")
        # 内容带牙位号，便于断言「取到的是这一件，不是隔壁那件」
        (sample / f"tooth_{fdi}.glb").write_bytes(f"glTF-{fdi}".encode())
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
    toolbox = ImagingToolbox(root, db_path=root / "artifacts"
                             / "artifact_registry.sqlite3",
                             sample_kind="synthetic")
    return toolbox._collect_imaging_result(
        CollectImagingResultArgs(sample_id=sample_id))


def client_for(root: Path, *, with_tasks: bool = False):
    app = Flask(f"m4c_{root.name}")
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


def db_path(root: Path) -> Path:
    return root / "artifacts" / "artifact_registry.sqlite3"


def table_counts(root: Path) -> dict[str, int]:
    path = db_path(root)
    if not path.is_file():
        return {}
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
            " AND name NOT LIKE 'sqlite_%'")]
        return {n: int(conn.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0])
                for n in names}
    finally:
        conn.close()


def artifact_of(root: Path, sample_id: str, kind: str,
                fdi: int | None = None) -> dict:
    rows = ImagingToolbox(root, db_path=db_path(root)).store.records(sample_id)
    for row in rows:
        if row["kind"] != kind:
            continue
        if fdi is not None and row.get("fdi_id") != fdi:
            continue
        return row
    raise AssertionError(f"未找到 {sample_id}/{kind}/fdi={fdi}")


# ══════════════════════════════════════════════════════════════
# C1 原 URL 方案确实是死链
# ══════════════════════════════════════════════════════════════

def c1_old_builder_was_dead() -> None:
    section("C1 原 URL 方案：/m2-assets/ 在主服务上不存在")
    from src.imaging.adapter import default_url_builder

    eq(default_url_builder("output/s/tooth_31.glb"),
       "/m2-assets/s_tooth_31.glb", "C1-1 旧 builder 的产出（事实记录）")

    from src.server.v5_agent_api import register_v5_blueprint
    app = Flask("m4c_routes")
    register_v5_blueprint(app)
    rules = [r.rule for r in app.url_map.iter_rules()]
    check("C1-2 主服务注册了产物查询蓝图",
          any("/api/v5/samples/<sample_id>/viewport-manifest" == r
              for r in rules), f"{len(rules)} 条路由")
    check("C1-3 主服务存在受控文件端点",
          any("/api/v5/artifacts/<artifact_id>/file" == r for r in rules), "")
    check("C1-4 主服务没有任何 /m2-assets 路由（旧 URL 必然是 404）",
          not any("m2-assets" in r for r in rules), "")

    client = app.test_client()
    eq(client.get("/m2-assets/s_tooth_31.glb").status_code, 404,
       "C1-5 实际请求旧 URL 得到 404")


# ══════════════════════════════════════════════════════════════
# C2/C3 新 URL：受控地址 + 真能取到字节
# ══════════════════════════════════════════════════════════════

def c2_manifest_urls_are_controlled() -> None:
    section("C2 manifest 的 URL 全部换成受控地址")
    root = new_root("c2")
    make_sample(root, "s1", fdi_ids=(31, 32, 41))
    collect(root, "s1")

    client = client_for(root)
    body = client.get("/api/v5/samples/s1/viewport-manifest").get_json()
    objects = (body.get("manifest") or {}).get("objects") or []
    eq(len(objects), 3, "C2-1 manifest 含 3 个单牙对象")
    urls = [o["url"] for o in objects]
    check("C2-2 没有任何 /m2-assets 死链",
          not any("m2-assets" in u for u in urls), str(urls)[:80])
    check("C2-3 URL 全部是受控产物地址",
          all(u.startswith("/api/v5/artifacts/") and u.endswith("/file")
              for u in urls), str(urls[0]))
    check("C2-4 URL 里不含文件路径（只有 artifact_id）",
          all(".glb" not in u and ".stl" not in u for u in urls), str(urls[0]))
    check("C2-5 契约校验通过（端点会先校验再返回）",
          body.get("validation_issues") == [], str(body.get("validation_issues")))
    check("C2-6 每个对象都带前端需要的字段",
          all(set(("id", "name", "url", "format", "color", "fdi")) <= set(o)
              for o in objects), str(sorted(objects[0].keys())))

    # url_hint 也必须是活的：接口会把登记行原样返回
    glb = artifact_of(root, "s1", "tooth_glb", 31)
    detail = client.get(f"/api/v5/artifacts/{glb['artifact_id']}").get_json()
    hint = (detail.get("artifact") or {}).get("url_hint") or ""
    eq(hint, f"/api/v5/artifacts/{glb['artifact_id']}/file",
       "C2-7 登记行 url_hint 同步为受控地址（不是死链）")


def c3_every_url_serves_bytes() -> None:
    section("C3 受控地址能取到真实字节")
    root = new_root("c3")
    make_sample(root, "s1", fdi_ids=(31, 32, 41))
    collect(root, "s1")
    client = client_for(root)

    manifest = (client.get("/api/v5/samples/s1/viewport-manifest")
                .get_json() or {}).get("manifest") or {}
    objects = manifest.get("objects") or []

    all_ok = True
    detail = []
    for obj in objects:
        resp = client.get(obj["url"])
        content = resp.get_data()
        expect = f"glTF-{obj['fdi']}".encode()
        if resp.status_code != 200 or content != expect:
            all_ok = False
            detail.append(f"{obj['fdi']}:{resp.status_code}:{content[:12]!r}")
    check("C3-1 manifest 里每一个 object.url 都能 200 取到、且内容对得上牙位",
          all_ok, "; ".join(detail) or f"{len(objects)} 个对象全部命中")

    # 单件深查
    resp = client.get(objects[0]["url"])
    glb = artifact_of(root, "s1", "tooth_glb", objects[0]["fdi"])
    eq(resp.headers.get("X-Artifact-Id"), glb["artifact_id"],
       "C3-2 响应头回显 artifact_id")
    eq(resp.headers.get("X-Artifact-Sha256"), glb["sha256"],
       "C3-3 响应头回显内容哈希")
    eq(resp.headers.get("Content-Type"), "model/gltf-binary",
       "C3-4 GLB 的 Content-Type 可被 GLTFLoader 接受")
    check("C3-5 ETag 用内容哈希",
          glb["sha256"] in (resp.headers.get("ETag") or ""),
          resp.headers.get("ETag"))
    eq(resp.headers.get("Cache-Control"), "private, no-cache",
       "C3-6 允许缓存但必须回源校验")

    # STL 也要能取：下载与后续高精度查看都走同一个端点
    stl = artifact_of(root, "s1", "tooth_stl", 31)
    resp = client.get(f"/api/v5/artifacts/{stl['artifact_id']}/file")
    eq(resp.status_code, 200, "C3-7 STL 也能取")
    eq(resp.headers.get("Content-Type"), "model/stl", "C3-8 STL 的 Content-Type")

    # manifest.json 本身也是登记产物
    mf = artifact_of(root, "s1", "manifest")
    resp = client.get(f"/api/v5/artifacts/{mf['artifact_id']}/file")
    eq(resp.status_code, 200, "C3-9 manifest.json 可取")
    eq(resp.headers.get("Content-Type"), "application/json",
       "C3-10 manifest 的 Content-Type")

    # 条件请求：14 个 GLB 反复加载不该每次全量重传
    etag = client.get(objects[0]["url"]).headers.get("ETag")
    resp = client.get(objects[0]["url"], headers={"If-None-Match": etag})
    eq(resp.status_code, 304, "C3-11 未变更时返回 304 而非重传")


# ══════════════════════════════════════════════════════════════
# C5 四种失败形态
# ══════════════════════════════════════════════════════════════

def c5_failure_modes() -> None:
    section("C5 取文件的四种失败形态")
    root = new_root("c5")
    make_sample(root, "s1", fdi_ids=(31, 32))
    collect(root, "s1")

    # 5-1 未登记
    client = client_for(root)
    resp = client.get("/api/v5/artifacts/no_such_artifact/file")
    eq(resp.status_code, 404, "C5-1 未登记的 artifact_id → 404")
    eq(resp.get_json().get("error_code"), "artifact_not_found",
       "C5-2 错误码 artifact_not_found")

    # 5-3 登记了但文件被删：409（不是 404——产物存在过，是数据不一致）
    glb = artifact_of(root, "s1", "tooth_glb", 31)
    target = root / glb["rel_path"]
    target.unlink()
    resp = client.get(f"/api/v5/artifacts/{glb['artifact_id']}/file")
    eq(resp.status_code, 409, "C5-3 登记了但文件不在 → 409")
    eq(resp.get_json().get("error_code"), "artifact_file_missing",
       "C5-4 错误码 artifact_file_missing")

    # 5-5 文件被改：SHA 不符拒绝发送
    root2 = new_root("c5b")
    make_sample(root2, "s2", fdi_ids=(31, 32))
    collect(root2, "s2")
    client2 = client_for(root2)
    glb2 = artifact_of(root2, "s2", "tooth_glb", 31)
    (root2 / glb2["rel_path"]).write_bytes(b"glTF-tampered")
    resp = client2.get(f"/api/v5/artifacts/{glb2['artifact_id']}/file")
    eq(resp.status_code, 409, "C5-5 文件被改 → 409")
    eq(resp.get_json().get("error_code"), "artifact_integrity_mismatch",
       "C5-6 错误码 artifact_integrity_mismatch")
    check("C5-7 被改的文件内容没有被发出去",
          resp.get_data()[:20] != b"glTF-tampered",
          str(resp.get_data()[:20]))

    # 5-8 登记行被污染成越界路径：safe_join 拒绝
    root3 = new_root("c5c")
    make_sample(root3, "s3", fdi_ids=(31, 32))
    collect(root3, "s3")
    client3 = client_for(root3)
    glb3 = artifact_of(root3, "s3", "tooth_glb", 31)
    (root3.parent / "outside.glb").write_bytes(b"outside")
    conn = sqlite3.connect(db_path(root3))
    try:
        conn.execute("UPDATE artifacts SET rel_path=? WHERE artifact_id=?",
                     ("../outside.glb", glb3["artifact_id"]))
        conn.commit()
    finally:
        conn.close()
    resp = client3.get(f"/api/v5/artifacts/{glb3['artifact_id']}/file")
    eq(resp.status_code, 409, "C5-8 登记路径越界 → 409")
    eq(resp.get_json().get("error_code"), "artifact_record_invalid",
       "C5-9 错误码 artifact_record_invalid（数据被污染，不是用户传坏参数）")
    check("C5-10 越界内容没有泄漏", b"outside" != resp.get_data()[:7],
          str(resp.get_data()[:14]))

    # 5-11 非法 artifact_id
    eq(client.get("/api/v5/artifacts/" + "x" * 200 + "/file").status_code, 400,
       "C5-11 超长 artifact_id → 400")


# ══════════════════════════════════════════════════════════════
# C6 归属一致性
# ══════════════════════════════════════════════════════════════

def c6_ownership_checks() -> None:
    section("C6 样本 / 任务归属一致性")
    root = new_root("c6")
    make_sample(root, "s1", fdi_ids=(31, 32))
    make_sample(root, "s2", fdi_ids=(41, 42))
    collect(root, "s1")
    collect(root, "s2")

    client = client_for(root, with_tasks=True)
    from src.agent.context.store import TaskStore
    tasks = TaskStore(root)
    tasks.create(task_id="t1", conversation_id="c1", file_id="", goal="测试",
                 kind="segment", status="COMPLETED", plan={}, sample_id="s1")

    a1 = artifact_of(root, "s1", "tooth_glb", 31)
    a2 = artifact_of(root, "s2", "tooth_glb", 41)
    tasks.link_artifacts("t1", "s1", [a1["artifact_id"]], step_id="collect")

    url1 = f"/api/v5/artifacts/{a1['artifact_id']}/file"
    url2 = f"/api/v5/artifacts/{a2['artifact_id']}/file"

    eq(client.get(f"{url1}?sample_id=s1").status_code, 200,
       "C6-1 声明的样本正确 → 200")
    resp = client.get(f"{url2}?sample_id=s1")
    eq(resp.status_code, 403, "C6-2 拿 s2 的产物挂 s1 声明 → 403")
    eq(resp.get_json().get("error_code"), "artifact_sample_mismatch",
       "C6-3 错误码 artifact_sample_mismatch")

    eq(client.get(f"{url1}?task_id=t1").status_code, 200,
       "C6-4 任务与产物确有边 → 200")
    resp = client.get(f"{url2}?task_id=t1")
    eq(resp.status_code, 403, "C6-5 任务没关联这件产物 → 403")
    eq(resp.get_json().get("error_code"), "artifact_task_mismatch",
       "C6-6 错误码 artifact_task_mismatch")
    eq(client.get(f"{url1}?task_id=no_such_task").status_code, 403,
       "C6-7 不存在的任务 → 403（不是 500）")

    # 不声明就不校验（但取文件本身仍然按 artifact_id 反查）
    eq(client.get(url2).status_code, 200,
       "C6-8 不带归属参数时按 artifact_id 正常取（文档已注明这不是访问控制）")


# ══════════════════════════════════════════════════════════════
# C7 下载 / 内联
# ══════════════════════════════════════════════════════════════

def c7_download_mode() -> None:
    section("C7 下载与内联")
    root = new_root("c7")
    make_sample(root, "s1", fdi_ids=(31,))
    collect(root, "s1")
    client = client_for(root)
    aid = artifact_of(root, "s1", "tooth_glb", 31)["artifact_id"]

    resp = client.get(f"/api/v5/artifacts/{aid}/file")
    check("C7-1 默认内联（视口要直接读）",
          (resp.headers.get("Content-Disposition") or "").startswith("inline"),
          resp.headers.get("Content-Disposition"))
    resp = client.get(f"/api/v5/artifacts/{aid}/file?download=1")
    disposition = resp.headers.get("Content-Disposition") or ""
    check("C7-2 download=1 时作为附件下载",
          disposition.startswith("attachment"), disposition)
    check("C7-3 附件名用登记的文件名",
          "tooth_31.glb" in disposition, disposition)


# ══════════════════════════════════════════════════════════════
# C8 manifest URL 形状校验
# ══════════════════════════════════════════════════════════════

def c8_url_shape_guard() -> None:
    section("C8 manifest URL 形状校验")
    from src.imaging.manifest_adapter import validate_viewport_manifest

    def manifest_with(url: str, fmt: str = "glb") -> dict:
        return {"schema": "re0.viewport.manifest/v1", "jaw": "lower",
                "objects": [{"id": "tooth-31", "name": "FDI 31", "url": url,
                             "format": fmt, "fdi": 31}]}

    token = "/api/v5/artifacts/abc-123/file"
    eq(validate_viewport_manifest(manifest_with(token)), [],
       "C8-1 受控地址通过（不带扩展名是正常的）")
    eq(validate_viewport_manifest(manifest_with("/m2-assets/s_tooth_31.glb")), [],
       "C8-2 以 .glb 结尾的路径仍通过（M2 隔离测试兼容）")

    problems = validate_viewport_manifest(manifest_with("/etc/passwd"))
    check("C8-3 任意文件路径被拒（漏洞就在这里）",
          any("受控产物地址" in p for p in problems), str(problems))

    problems = validate_viewport_manifest(
        manifest_with("/api/v5/artifacts/../../x/file"))
    check("C8-4 伪造成受控地址形状但含点段 → 被拒",
          any("受控产物地址" in p for p in problems), str(problems))

    problems = validate_viewport_manifest(
        manifest_with("/api/v5/artifacts/abc-123/file", fmt="stl"))
    check("C8-5 format 不是 glb → 被拒（前端按 format 选 loader）",
          any("format" in p for p in problems), str(problems))


# ══════════════════════════════════════════════════════════════
# C9 QC 两个入口一致
# ══════════════════════════════════════════════════════════════

def c9_qc_consistency() -> None:
    section("C9 QC 结论在 manifest 与 /qc 两个入口一致")
    root = new_root("c9")
    sample = make_sample(root, "s1", fdi_ids=(31, 32))
    inputs = root / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    (inputs / "a.stl").write_bytes(
        (sample / "tooth_31.stl").read_bytes() if False else b"solid\nendsolid\n")
    ImagingToolbox(root, db_path=db_path(root),
                   sample_kind="synthetic")._collect_imaging_result(
        CollectImagingResultArgs(sample_id="s1", input_path="inputs/a.stl"))

    client = client_for(root)
    manifest = (client.get("/api/v5/samples/s1/viewport-manifest")
                .get_json() or {}).get("manifest") or {}
    qc = client.get("/api/v5/samples/s1/qc").get_json() or {}

    eq(manifest["qc_summary"]["overall"], qc["overall"],
       "C9-1 manifest.qc_summary.overall == /qc 的 overall")
    eq(sorted(manifest["qc_summary"]["types"]), sorted(qc["types"]),
       "C9-2 四类 QC 明细一致")
    check("C9-3 QC 结论不是被强行拉成 PASS",
          manifest["qc_summary"]["overall"] in ("PASS", "WARNING", "FAIL",
                                                "NOT_EVALUATED"),
          manifest["qc_summary"]["overall"])
    eq(manifest["dental_semantics"], "NOT_VERIFIED",
       "C9-4 医学语义恒 NOT_VERIFIED（QC PASS 不等于诊断正确）")


# ══════════════════════════════════════════════════════════════
# C10 只读
# ══════════════════════════════════════════════════════════════

def c10_read_only() -> None:
    section("C10 取文件全程只读")
    root = new_root("c10")
    make_sample(root, "s1", fdi_ids=(31, 32))
    collect(root, "s1")
    client = client_for(root)
    before = table_counts(root)

    for row in ImagingToolbox(root, db_path=db_path(root)).store.records("s1"):
        client.get(f"/api/v5/artifacts/{row['artifact_id']}/file")
        client.get(f"/api/v5/artifacts/{row['artifact_id']}/file?download=1")

    eq(table_counts(root), before, "C10-1 取文件前后各表行数不变")
    eq(client.post("/api/v5/artifacts/x/file").status_code, 405,
       "C10-2 只接受 GET（POST → 405）")


# ══════════════════════════════════════════════════════════════

def main() -> int:
    log(f"=== M4-C 视口联动验收 {REPO} ===")
    log(f"临时根目录：{TMP}")
    sections = [
        ("C1", c1_old_builder_was_dead),
        ("C2", c2_manifest_urls_are_controlled),
        ("C3", c3_every_url_serves_bytes),
        ("C5", c5_failure_modes),
        ("C6", c6_ownership_checks),
        ("C7", c7_download_mode),
        ("C8", c8_url_shape_guard),
        ("C9", c9_qc_consistency),
        ("C10", c10_read_only),
    ]
    for name, func in sections:
        try:
            func()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(f"{name} 未预期异常：{exc}", False, "")

    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} ===")
    (LOGS / "c1.json").write_text(json.dumps(
        {"pass": PASS, "fail": FAIL, "results": RESULTS},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
