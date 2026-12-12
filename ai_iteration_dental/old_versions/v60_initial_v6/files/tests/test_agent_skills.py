"""阶段三测试：Skills 触发与工作流。

- 触发/声明完整性：8 个 Skill 全覆盖；
- 工作流：用真实 ToolRegistry + 桩 handler 验证权限/确认语义；
- 证据类 Skill（codebase-exploration / debugging / onboarding / model-training）
  直接对真实项目只读运行，验证 path:line 证据真实可回查。

运行：python tests/test_agent_skills.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pydantic import BaseModel  # noqa: E402

from src.agent.skills import build_skill_registry  # noqa: E402
from src.agent.skills.base import SkillContext  # noqa: E402
from src.agent.tools.registry import (  # noqa: E402
    PermissionLevel, ToolRegistry, ToolSpec)

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        _PASSED.append(name)
        print(f"  [ok] {name}")
    else:
        raise AssertionError(f"{name} {detail}")


# ── 桩工具 ────────────────────────────────────────────────

class _PathArgs(BaseModel):
    input_path: str


class _SampleArgs(BaseModel):
    sample_id: str


def make_fake_registry(tmp: Path, *, detect="upper|0.93",
                       manifest=None) -> ToolRegistry:
    reg = ToolRegistry()

    def _detect(args):
        jaw, conf = detect.split("|")
        return {"jaw": jaw, "confidence": float(conf)}

    def _segment(args):
        return {"sample_id": "demo", "teeth": manifest["teeth"]
                if manifest else 14, "jaw": args.jaw}

    def _info(args):
        return manifest or {"sample_id": args.sample_id,
                            "teeth": 14, "warnings": []}

    def _metrics(args):
        if manifest is None:
            from src.agent.tools.registry import ToolExecutionError
            raise ToolExecutionError("not_found", "metrics.json 不存在")
        return {"mean_iou": 0.91, "defects": []}

    def _render(args):
        return {"problem_teeth": manifest.get("problem_teeth", [])
                if manifest else []}

    def _fdi(args):
        names = {36: "下颌第一磨牙", 11: "上颌中切牙"}
        return {"tooth_id": args.tooth_id, "name": names.get(args.tooth_id, "?"),
                "in_model": args.tooth_id in (11, 36)}

    reg.register(ToolSpec("detect_jaw", "桩", PermissionLevel.READ,
                          _PathArgs, _detect))
    reg.register(ToolSpec("run_segmentation", "桩", PermissionLevel.SAFE_ACTION,
                          _SegmentArgs, _segment, requires_confirmation=True))
    reg.register(ToolSpec("get_sample_info", "桩", PermissionLevel.READ,
                          _SampleArgs, _info))
    reg.register(ToolSpec("get_metrics", "桩", PermissionLevel.READ,
                          _SampleArgs, _metrics))
    reg.register(ToolSpec("get_render_summary", "桩", PermissionLevel.READ,
                          _SampleArgs, _render))
    reg.register(ToolSpec("explain_fdi", "桩", PermissionLevel.READ,
                          _FdIArgs, _fdi))
    return reg


class _FdIArgs(BaseModel):
    tooth_id: int


class _SegmentArgs(BaseModel):
    input_path: str
    jaw: str = "auto"


def _ctx(tmp: Path, **params) -> SkillContext:
    registry = params.pop("registry", None)
    confirm = bool(params.pop("confirm", False))
    # 融合统一授权（CORE-CONTRACT-FUSION-001 P4）：human_approved 表示
    # 「人的批准时刻」已发生（dispatcher 回调批准后置位）；纯布尔
    # confirm=True 不再构成授权，需确认工具将由门禁如实拒绝。
    human_approved = bool(params.pop("human_approved", False))
    return SkillContext(root_dir=tmp, registry=registry,
                        confirm=confirm, human_approved=human_approved,
                        params=params)


def _write_demo_mesh(tmp: Path, name: str = "case.obj") -> Path:
    p = tmp / name
    p.write_text("# fake obj\nv 0 0 0\n", encoding="utf-8")
    return p


# ── 1. 声明完整性与触发 ──────────────────────────────────

def test_spec_and_triggers() -> None:
    print("[1] Skill 声明完整性与触发匹配")
    reg = build_skill_registry(ROOT)
    check("8 个 Skill 注册", len(reg.names()) == 8, f"实际 {reg.names()}")

    required = ("triggers", "required_inputs", "steps",
                "tool_dependencies", "outputs", "error_handling", "acceptance")
    for name in reg.names():
        spec = reg.get(name).spec
        for field in required:
            check(f"{name}.{field} 非空", len(getattr(spec, field)) > 0)
        check(f"{name}.tier 合法", spec.tier in ("P0", "P1"))

    cases = [
        ("帮我跑一个分割", "segmentation-workflow"),
        ("这个网格是上颌还是下颌", "jaw-classification"),
        ("检查一下这个病例的 QC 结果", "segmentation-quality-check"),
        ("训练时报错 FileNotFoundError 怎么排查", "debugging"),
        ("UNet3D 这个类在哪定义", "codebase-exploration"),
        ("FDI 36 是什么牙", "dental-domain"),
        ("介绍一下项目结构", "project-onboarding"),
        ("训练前的数据集预检", "model-training"),
    ]
    for query, expected in cases:
        hits = reg.match_query(query)
        check(f"触发 {expected}",
              hits and hits[0]["skill"] == expected,
              f"实际 {[h['skill'] for h in hits[:2]]}")

    check("无关查询不触发", reg.match_query("今天天气怎么样") == [])
    check("match_query 带命中词", all(h["hits"] for h in
                                     reg.match_query("帮我跑一个分割")))


# ── 2. jaw-classification 工作流 ─────────────────────────

def test_jaw_classification(tmp: Path) -> None:
    print("[2] jaw-classification 工作流")
    mesh = _write_demo_mesh(tmp)

    reg = build_skill_registry(tmp)
    ctx = _ctx(tmp, input_path=str(mesh),
               registry=make_fake_registry(tmp, detect="upper|0.93"))
    r = reg.get("jaw-classification").run(ctx)
    check("高置信完成", r.ok and r.status == "completed", r.summary())
    check("jaw=upper", r.data["jaw"] == "upper")
    check("无警告", r.warnings == [], str(r.warnings))

    ctx = _ctx(tmp, input_path=str(mesh),
               registry=make_fake_registry(tmp, detect="lower|0.42"))
    r = reg.get("jaw-classification").run(ctx)
    check("低置信产生警告", any("人工复核" in w for w in r.warnings),
          str(r.warnings))
    check("低置信仍 completed", r.status == "completed")

    r = reg.get("jaw-classification").run(_ctx(tmp))
    check("缺输入 blocked", r.status == "blocked")

    r = reg.get("jaw-classification").run(
        _ctx(tmp, input_path=str(tmp / "no.obj")))
    check("文件不存在 blocked", r.status == "blocked")

    r = reg.get("jaw-classification").run(
        _ctx(tmp, input_path=str(_write_demo_mesh(tmp, "x.txt")),
             registry=make_fake_registry(tmp)))
    check("非法后缀 blocked", r.status == "blocked")

    r = reg.get("jaw-classification").run(
        _ctx(tmp, input_path=str(mesh)))  # 无 registry
    check("无 registry blocked", r.status == "blocked")


# ── 3. segmentation-workflow 工作流 ──────────────────────

def test_segmentation_workflow(tmp: Path) -> None:
    print("[3] segmentation-workflow 工作流")
    mesh = _write_demo_mesh(tmp)
    fake = make_fake_registry(tmp, detect="upper|0.95",
                              manifest={"teeth": 14, "problem_teeth": []})

    reg = build_skill_registry(tmp)
    r = reg.get("segmentation-workflow").run(
        _ctx(tmp, input_path=str(mesh), registry=fake))  # 未确认
    check("未确认 → needs_confirmation", r.status == "needs_confirmation",
          r.summary())
    check("未确认不产出 teeth", "teeth" not in r.data)

    # 融合统一授权：裸布尔 confirm=True 不再是授权（E3 收口）——
    # 无人批准时刻（human_approved=False）时门禁必须拒绝
    r = reg.get("segmentation-workflow").run(
        _ctx(tmp, input_path=str(mesh), registry=fake, confirm=True))
    check("裸 confirm=True 无票据 → needs_confirmation",
          r.status == "needs_confirmation", r.summary())

    r = reg.get("segmentation-workflow").run(
        _ctx(tmp, input_path=str(mesh), registry=fake, confirm=True,
             human_approved=True))
    check("确认后完成", r.ok and r.status == "completed", r.summary())
    check("teeth=14 来自 manifest 核验", r.data["teeth"] == 14)
    check("jaw_used=upper（判颌结果）", r.data["jaw_used"] == "upper")
    check("无警告", r.warnings == [], str(r.warnings))

    fake_bad = make_fake_registry(tmp, detect="|0")  # 返回缺 jaw
    r = reg.get("segmentation-workflow").run(
        _ctx(tmp, input_path=str(mesh), registry=fake_bad, confirm=True,
             human_approved=True))
    check("判颌失败降级 auto", r.data["jaw_used"] == "auto")
    check("判颌失败有警告", len(r.warnings) >= 1, str(r.warnings))

    r = reg.get("segmentation-workflow").run(
        _ctx(tmp, input_path=str(_write_demo_mesh(tmp, "bad.txt")),
             registry=fake, confirm=True, human_approved=True))
    check("非法后缀 blocked", r.status == "blocked")


# ── 4. segmentation-quality-check ────────────────────────

def test_quality_check(tmp: Path) -> None:
    print("[4] segmentation-quality-check")
    fake = make_fake_registry(tmp, manifest={"teeth": 14,
                                             "problem_teeth": ["17"]})
    reg = build_skill_registry(tmp)

    r = reg.get("segmentation-quality-check").run(
        _ctx(tmp, sample_id="demo", registry=fake))
    check("确定性 QC 完成", r.ok and r.status == "completed", r.summary())
    check("标注未跑 VLM", any("未运行 VLM" in w for w in r.warnings),
          str(r.warnings))
    check("问题牙提取", r.data["conclusion"]["problem_teeth"] == ["17"])
    check("vlm_qc_ran=False", r.data["conclusion"]["vlm_qc_ran"] is False)

    r = reg.get("segmentation-quality-check").run(_ctx(tmp, registry=fake))
    check("缺 sample_id blocked", r.status == "blocked")

    empty = ToolRegistry()  # 无任何工具
    r = reg.get("segmentation-quality-check").run(
        _ctx(tmp, sample_id="demo", registry=empty))
    check("指标缺失 failed", r.status == "failed")


# ── 5. 证据类 Skill（真实项目只读） ──────────────────────

def test_codebase_and_debugging() -> None:
    print("[5] codebase-exploration / debugging（真实项目）")
    reg = build_skill_registry(ROOT)
    ctx = SkillContext(root_dir=ROOT,
                       params={"query": "UNet3D 这个类在哪定义"})

    r = reg.get("codebase-exploration").run(ctx)
    check("codebase 完成", r.ok and r.status == "completed", r.summary())
    defs = r.data["definitions"]
    check("命中 UNet3D", any(d["symbol"] == "UNet3D" for d in defs),
          str(defs[:2]))
    target = [d for d in defs if d["symbol"] == "UNet3D"][0]
    check("路径与行号正确", target["path"] == "src/train/model.py"
          and target["lineno"] == 72, f"{target}")
    check("snippet 可回查", r.data["snippet"] is not None
          and any("class UNet3D" in ln["text"]
                  for ln in r.data["snippet"]["lines"]))

    r = reg.get("debugging").run(SkillContext(
        root_dir=ROOT,
        params={"symptom": "加载时报 FileNotFoundError，权重不存在"}))
    check("debugging 完成", r.ok and r.status == "completed", r.summary())
    check("识别异常类型", "FileNotFoundError" in r.data["error_types"])
    check("代码命中含证据", all(":" in h["evidence"]
                              for h in r.data["code_hits"][:3]))
    check("检查清单非空", len(r.data["hints"]) >= 1)

    r = reg.get("debugging").run(SkillContext(root_dir=ROOT))
    check("debugging 缺输入 blocked", r.status == "blocked")


def test_aux_skills() -> None:
    print("[6] dental-domain / project-onboarding / model-training")
    reg = build_skill_registry(ROOT)
    tmp = Path(tempfile.mkdtemp(prefix="re0_skills_aux_"))
    fake = make_fake_registry(tmp)

    r = reg.get("dental-domain").run(SkillContext(
        root_dir=ROOT, registry=fake,
        params={"tooth_id": 36, "query": ""}))
    check("dental 完成", r.ok and r.status == "completed", r.summary())
    check("FDI 36 名称", r.data["explain"]["name"] == "下颌第一磨牙")
    check("文档证据", any("04_fdi" in e for e in r.data["evidence"]))

    r = reg.get("dental-domain").run(
        SkillContext(root_dir=ROOT, registry=fake,
                     params={"tooth_id": 99}))
    check("FDI 越界 blocked", r.status == "blocked")

    r = reg.get("dental-domain").run(
        SkillContext(root_dir=ROOT, params={"query": "36 号牙位是什么"}))
    check("从 query 提取牙位", r.data["tooth_id"] == 36)

    r = reg.get("project-onboarding").run(SkillContext(root_dir=ROOT))
    check("onboarding 完成", r.ok and r.status == "completed", r.summary())
    check("顶层含 src", "src" in r.data["top_dirs"])
    check("README 证据", "README.md:1" in r.data["evidence"])

    r = reg.get("model-training").run(SkillContext(root_dir=ROOT))
    if not (ROOT / "data" / "processed" / "train").is_dir():
        # 隔离工作树缺 gitignored 真实训练数据集（M4-A 已知边界）：
        # 预检如实 blocked 恰是正确行为，数据相关断言在无数据环境跳过
        print("  [SKIP] model-training 数据断言（data/processed/train 不存在）")
        return
    check("预检完成（只读）", r.ok and r.status == "completed", r.summary())
    counts = r.data["counts"]
    check("voxel=600 label=600 curv=0（顶层，与 ToothDataset 语义一致）",
          (counts["voxel"], counts["label"], counts["curv"]) == (600, 600, 0),
          str(counts))
    check("发现旧版标注子目录",
          any("label_v1_firstwin" in s for s in r.data["subdirs"]),
          str(r.data["subdirs"]))
    check("缺 _curv 如实报告",
          any("_curv" in i for i in r.data["pairing_issues"]),
          str(r.data["pairing_issues"]))
    check("预检不通过", r.data["preflight_ok"] is False)
    check("入口定位真实", any(e["path"].startswith("src/")
                              for e in r.data["entrypoints"]))


def main() -> int:
    test_spec_and_triggers()
    with tempfile.TemporaryDirectory(prefix="re0_skills_") as d:
        tmp = Path(d)
        test_jaw_classification(tmp)
        test_segmentation_workflow(tmp)
        test_quality_check(tmp)
    test_codebase_and_debugging()
    test_aux_skills()
    print(f"\n全部通过：{len(_PASSED)} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
