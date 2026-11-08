# -*- coding: utf-8 -*-
"""M4-C 视口联动——真实数据验收（真实派生库 + 真实产物文件）。

运行： <venv-python> m4a_isolated/tests/test_c2_viewport_real.py
输出： m4a_isolated/logs/c2.{log,json}

与 c1 的分工：
  c1 用临时根目录构造各种失败形态（快、可反复、覆盖错误分支）；
  c2 直接拿**已登记的真实样本**跑一遍「点开病例能看到牙」的完整数据路径，
      不构造任何夹具，不写任何文件。发现不了的数据问题它管，能发现的
      一定是真的。

它回答一个问题：现在库里这些样本，前端点进去是否真的每颗牙都能取到？
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from flask import Flask  # noqa: E402

from src.imaging.artifacts import ArtifactStore  # noqa: E402
from src.server.v5_artifacts_api import (  # noqa: E402
    register_v5_artifacts_blueprint,
)

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)
DB = REPO / "artifacts" / "artifact_registry.sqlite3"

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
EVIDENCE: dict = {}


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


def client():
    app = Flask("m4c_real")
    app.config["TESTING"] = True
    register_v5_artifacts_blueprint(app, root_dir=str(REPO))
    return app.test_client()


def main() -> int:
    log(f"=== M4-C 真实数据验收 {REPO} ===")
    if not DB.is_file():
        log(f"跳过：派生库不存在（{DB}）。先跑 g3_real_e2e.py 产生样本。")
        return 0

    store = ArtifactStore(DB)
    samples = store.list_samples(limit=100)
    EVIDENCE["sample_count"] = len(samples)
    if not samples:
        log("跳过：派生库里还没有已登记样本。")
        return 0

    c = client()
    total_objects = 0
    total_bytes = 0
    broken: list[str] = []

    section("R1 每个 V5 管线产物样本都能被视口取到清单")
    skipped_v4: list[str] = []
    v5_samples = []
    for rec in samples:
        # V4 时代目录（如 output/00OMSZGW，仅作为 QC 单测的磁盘固件被
        # reconcile 顺带登记）没有 V5 视口清单，端点 404 是正确行为——
        # 不能为了凑数把它们算成 V5 视口失败。判断依据是文件本身，
        # 不是 agent/ 目录（V4 目录里也有自己的 agent/ 子目录）。
        if not (REPO / "output" / rec["sample_id"]
                / "agent" / "viewport_manifest.json").is_file():
            skipped_v4.append(rec["sample_id"])
            continue
        v5_samples.append(rec)
    if skipped_v4:
        log(f"  跳过 {len(skipped_v4)} 个 V4 时代目录（无 agent/viewport_manifest.json，"
            f"本就不提供视口清单）：{', '.join(skipped_v4)}")
    for rec in v5_samples:
        sid = rec["sample_id"]
        resp = c.get(f"/api/v5/samples/{sid}/viewport-manifest")
        if resp.status_code != 200:
            body = resp.get_json() or {}
            broken.append(f"{sid}: HTTP {resp.status_code} {body.get('error_code')}")
            continue
        body = resp.get_json() or {}
        manifest = body.get("manifest") or {}
        objects = manifest.get("objects") or []
        total_objects += len(objects)

        ok_shape = (
            body.get("index_state") == "synced"
            and len(objects) == int(rec.get("tooth_count") or 0)
            and all(o["url"].startswith("/api/v5/artifacts/") for o in objects)
        )
        if not ok_shape:
            broken.append(
                f"{sid}: state={body.get('index_state')} "
                f"objects={len(objects)} tooth_count={rec.get('tooth_count')} "
                f"url0={(objects[0]['url'] if objects else '')}")
        log(f"  {sid}  objects={len(objects)}  jaw={manifest.get('jaw')}"
            f"  qc={(manifest.get('qc_summary') or {}).get('overall')}")
    eq(broken, [], f"R1 全部 {len(v5_samples)} 个 V5 样本的清单形态正确（4 类断言）")

    section("R2 manifest 里每个 URL 都能取到真实字节")
    missing: list[str] = []
    mismatch: list[str] = []
    for rec in v5_samples:
        sid = rec["sample_id"]
        body = c.get(f"/api/v5/samples/{sid}/viewport-manifest").get_json() or {}
        manifest = body.get("manifest") or {}
        rows = {str(r["artifact_id"]): r for r in store.records(sid)}
        for obj in manifest.get("objects") or []:
            url = obj["url"]
            aid = url.split("/")[4]
            row = rows.get(aid)
            resp = c.get(url)
            if resp.status_code != 200:
                missing.append(f"{sid}/{obj['id']}: HTTP {resp.status_code}")
                continue
            data = resp.get_data()
            total_bytes += len(data)
            if row is None:
                mismatch.append(f"{sid}/{obj['id']}: 未登记的 artifact_id {aid}")
            elif len(data) != int(row["size_bytes"]):
                mismatch.append(
                    f"{sid}/{obj['id']}: {len(data)}B != 登记 {row['size_bytes']}B")
    eq(missing, [], "R2 没有取不到的 GLB（0 个 404/409）")
    eq(mismatch, [], "R3 取到的字节数与登记一致")

    section("R3 编码与契约细节")
    first = samples[0]["sample_id"]
    body = c.get(f"/api/v5/samples/{first}/viewport-manifest").get_json() or {}
    manifest = body.get("manifest") or {}
    urls = [o["url"] for o in manifest.get("objects") or []]
    check("R4 没有任何 /m2-assets 死链",
          not any("m2-assets" in u for u in urls), f"{len(urls)} 个 URL")
    check("R5 URL 不含文件路径（只有 artifact_id）",
          not any(u.endswith((".glb", ".stl")) for u in urls), urls[0] if urls else "")

    if urls:
        resp = c.get(urls[0])
        eq(resp.headers.get("Content-Type"), "model/gltf-binary",
           "R6 GLB Content-Type 正确（浏览器可直接喂 GLTFLoader）")
        etag = resp.headers.get("ETag")
        eq(c.get(urls[0], headers={"If-None-Match": etag}).status_code, 304,
           "R7 条件请求返回 304（14 个模型不会每次全量重传）")
        stl = [r for r in store.records(first) if r["kind"] == "tooth_stl"][:1]
        if stl:
            resp = c.get(f"/api/v5/artifacts/{stl[0]['artifact_id']}/file")
            eq(resp.status_code, 200, "R8 STL 可取（下载/高精度查看走同一端点）")

    eq(manifest.get("dental_semantics"), "NOT_VERIFIED",
       "R9 医学语义恒 NOT_VERIFIED")

    section("R4 汇总")
    EVIDENCE["objects_served"] = total_objects
    EVIDENCE["bytes_served"] = total_bytes
    log(f"  样本 {len(samples)} 个 / 单牙对象 {total_objects} 个 / "
        f"实取字节 {total_bytes / (1024 * 1024):.1f} MB")
    check("R10 至少验证到一个真实可加载对象", total_objects > 0, str(total_objects))

    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} ===")
    (LOGS / "c2.json").write_text(json.dumps(
        {"pass": PASS, "fail": FAIL, "evidence": EVIDENCE, "results": RESULTS},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
