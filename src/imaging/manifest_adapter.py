"""V4 `schemas.Manifest` → M1 `re0.viewport.manifest/v1` 适配器。

M1 的 `viewport_core.js:284` 强校验 schema，且**前端不拼路径**：
URL 必须由后端给定。本模块是 M2-B 的核心适配点。

铁律：
  - 只有真实存在、FDI 合法的 tooth_<FDI>.glb 才进入 objects；
  - 智齿/非法 FDI 不得伪造为已分割；
  - warnings / mode 原样透传，WARNING 不得降级；
  - URL 不得含绝对路径、盘符或 .. 。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from .contracts import Artifact, is_artifact_file_url
from .fdi import FDIError, validate_fdi

SCHEMA = "re0.viewport.manifest/v1"
PALETTE = ("#14b8a6", "#06b6d4", "#0d9488", "#22d3ee",
           "#2dd4bf", "#0ea5e9", "#5eead4", "#67e8f9")
_URL_UNSAFE = re.compile(r"\.\.|\\|^[A-Za-z]:")


class ManifestAdapterError(ValueError):
    pass


def _safe_url(url: str) -> str:
    if not isinstance(url, str) or not url.startswith("/"):
        raise ManifestAdapterError(f"URL 必须是后端给定的绝对 URL 路径：{url!r}")
    if _URL_UNSAFE.search(url):
        raise ManifestAdapterError(f"URL 含不安全片段：{url!r}")
    return url


def build_viewport_manifest(
    manifest: Any,
    artifacts: list[Artifact],
    *,
    url_builder: Callable[[str], str] | None = None,
    url_from_artifact: Callable[[Artifact], str] | None = None,
    sample_kind: str = "synthetic",
    qc_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """把 V4 Manifest + 真实产物记录转换为前端可加载的 manifest。

    URL 签发有两条路，``url_from_artifact`` 优先：

      ``url_from_artifact(a)``  —— 生产用。按 **artifact_id** 签发受控端点，
        前端拿到的不是文件路径，而是「向后端要这件产物」的凭据。这样
        manifest 即使被篡改也读不到任意文件（§5.3 的硬约束）。
      ``url_builder(rel_path)`` —— 兼容 M2 的按路径签发，仅测试可用。

    两者都经 ``_safe_url`` 兜底：绝对路径、盘符、``..`` 一律拒绝。
    """
    data = (manifest.model_dump(mode="json")
            if hasattr(manifest, "model_dump") else dict(manifest))
    sample_id = str(data.get("sample_id", ""))
    jaw = str(data.get("jaw", ""))
    mode = str(data.get("mode", ""))
    warnings = list(data.get("warnings") or [])
    issues: list[str] = []

    stl_fdi = {a.fdi_id for a in artifacts
               if a.kind == "tooth_stl" and a.fdi_id is not None}
    glbs = sorted((a for a in artifacts if a.kind == "tooth_glb"),
                  key=lambda a: (a.fdi_id if a.fdi_id is not None else 10**6))

    objects: list[dict[str, Any]] = []
    for i, a in enumerate(glbs):
        if a.fdi_id is None:
            issues.append(f"忽略无 FDI 的 GLB：{a.rel_path}")
            continue
        try:
            validate_fdi(a.fdi_id, jaw or None)
        except FDIError as exc:
            issues.append(f"忽略非法 FDI 的 GLB：{a.rel_path}（{exc}）")
            continue
        if a.fdi_id not in stl_fdi:
            issues.append(f"忽略缺少配对 STL 的 GLB：{a.rel_path}")
            continue
        if url_from_artifact is not None:
            url = _safe_url(url_from_artifact(a))
        elif url_builder is not None:
            url = _safe_url(url_builder(a.rel_path))
        else:
            url = _safe_url(a.url_hint)
        objects.append({
            "id": f"tooth-{a.fdi_id}",
            "name": f"FDI {a.fdi_id}",
            "url": url,
            "format": "glb",
            "color": PALETTE[i % len(PALETTE)],
            "fdi": a.fdi_id,
        })

    declared = set(data.get("fdi_ids") or [])
    emitted = {o["fdi"] for o in objects}
    if declared != emitted:
        issues.append(
            f"manifest 声明 fdi_ids={sorted(declared)}，实际可用产物={sorted(emitted)}；以真实文件为准，不补齐缺失牙位")

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "source": "m2-isolated-adapter",
        "sample_id": sample_id,
        "jaw": jaw,
        "mode": mode,
        "warnings": warnings,
        "sample_kind": sample_kind,
        "qc_summary": qc_summary or {"overall": "NOT_EVALUATED", "types": {}},
        "status_meaning": (
            "适配层 status 只表示产物/QC/manifest 契约是否完整，"
            "不表示分割质量或医学正确性；质量结论以 qc_summary.overall 为准，"
            "WARNING/FAIL 不得改为 PASS，QC PASS 也不等于医学诊断正确。"),
        "dental_semantics": "NOT_VERIFIED",
        "objects": objects,
    }
    if issues:
        result["validation_issues"] = issues
    return result


def validate_viewport_manifest(m: dict[str, Any]) -> list[str]:
    """返回问题列表；空列表表示契约有效（供 M1 loadManifest 前置校验）。"""
    problems: list[str] = []
    if m.get("schema") != SCHEMA:
        problems.append(f"schema 不符：{m.get('schema')}")
    objects = m.get("objects")
    if not isinstance(objects, list):
        problems.append("objects 必须是数组")
        return problems
    seen: set[str] = set()
    for o in objects:
        if not isinstance(o, dict):
            problems.append("object 不是对象")
            continue
        for key in ("id", "name", "url", "format"):
            if not o.get(key):
                problems.append(f"object 缺 {key}")
        if o.get("id") in seen:
            problems.append(f"重复 id：{o.get('id')}")
        seen.add(o.get("id"))
        try:
            _safe_url(str(o.get("url", "")))
        except ManifestAdapterError as exc:
            problems.append(str(exc))
        fdi = o.get("fdi")
        if fdi is not None:
            try:
                validate_fdi(int(fdi), m.get("jaw") or None)
            except (FDIError, ValueError) as exc:
                problems.append(f"非法 fdi {fdi}: {exc}")
        # 前端按 ``format`` 选 loader（viewport_core.js:187），format 才是
        # 真正的格式声明。URL 形状另判：受控端点
        # ``/api/v5/artifacts/<aid>/file`` 不带扩展名，若强求 .glb 后缀会把
        # 合法产物判成非法；但若因此完全不看形状，``/etc/passwd`` 这类伪造
        # URL 就会被放行。所以只认两种形状：本系统签发的受控地址，或以
        # .glb/.gltf 结尾的路径。别的一律拒绝。
        fmt = str(o.get("format") or "").lower()
        if fmt not in ("glb", "gltf"):
            problems.append(
                f"object format 不是 glb：{fmt!r}（前端按 format 选 loader）")
        url = str(o.get("url") or "")
        if not (is_artifact_file_url(url)
                or Path(url).suffix.lower() in (".glb", ".gltf")):
            problems.append(
                f"object URL 既不是受控产物地址也不以 .glb 结尾：{url}")
    return problems
