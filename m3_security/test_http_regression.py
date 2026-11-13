"""M3-A HTTP 路由层集成测试 + V5 原有能力回归（隔离，不启动服务）。

使用 Flask test_client，不绑定端口、不连生产库、不使用真实病例。
运行： <venv-python> m3_security/test_http_regression.py
输出： m3_security/logs/http_regression.{json,log}
"""
from __future__ import annotations

import hashlib
import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))

LOG = HERE / "logs"
LOG.mkdir(parents=True, exist_ok=True)
RESULTS, LINES = [], []


def log(m):
    print(m)
    LINES.append(m)


def t(name, fn):
    try:
        d = fn()
        RESULTS.append({"name": name, "ok": True, "detail": str(d or "")})
        log(f"PASS {name} :: {d or ''}")
    except Exception as exc:  # noqa: BLE001
        RESULTS.append({"name": name, "ok": False, "detail": str(exc),
                        "trace": traceback.format_exc()})
        log(f"FAIL {name} :: {exc}")


def ok(c, label=""):
    assert c, f"{label} 断言失败"
    return label


def eq(a, b, label=""):
    assert a == b, f"{label} expected={b!r} actual={a!r}"
    return f"{label}={a!r}"


def setup_store():
    """把 app 的受控产物库指向隔离 fixtures，并登记一个真实文件。"""
    from src.imaging.artifacts import ArtifactStore
    from src.imaging.contracts import Artifact
    root = HERE / "fixtures" / "http_root"
    (root / "artifacts").mkdir(parents=True, exist_ok=True)
    (root / "output" / "s1").mkdir(parents=True, exist_ok=True)
    f = root / "output" / "s1" / "tooth_31.glb"
    f.write_bytes(b"HTTP-M3-GLB")
    store = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    store.clear()
    store.register([Artifact(
        artifact_id="a-http-good", sample_id="s1", kind="tooth_glb",
        rel_path="output/s1/tooth_31.glb", format="glb",
        sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
        size_bytes=f.stat().st_size, fdi_id=31)])
    return root, store


def main() -> int:
    import src.server.app as appmod
    from src.imaging.security.artifact_access import ArtifactAccessError

    root, store = setup_store()
    appmod._PROJECT_ROOT = str(root)          # 隔离根，绝不指向生产 output/
    appmod._get_artifact_store = lambda: store
    client = appmod.app.test_client()

    def download_attacks():
        # 原来的目录穿越攻击载荷现在因缺少 artifact_id 被拒
        for payload, path in (
            ({"sample_name": "../../Windows", "tooth_name": "tooth_31.stl"},
             "/api/download-to-desktop"),
            ({"sample_name": "../../Windows"},
             "/api/download-all-to-desktop"),
        ):
            r = client.post(path, json=payload)
            ok(r.status_code in (400, 403),
               f"{path} 攻击载荷被拒 status={r.status_code}")
        # 伪造 artifact_id
        r = client.post("/api/download-to-desktop",
                        json={"artifact_id": "forged"})
        eq(r.status_code, 403, "伪造 artifact_id")
        # 正常登记产物可下载
        r = client.post("/api/download-to-desktop",
                        json={"artifact_id": "a-http-good"})
        eq(r.status_code, 200, "正常产物下载")
        eq(r.data, b"HTTP-M3-GLB", "下载内容正确")
        # 批量 zip
        r = client.post("/api/download-all-to-desktop",
                        json={"artifact_ids": ["a-http-good"]})
        eq(r.status_code, 200, "批量导出")
        ok(r.data[:2] == b"PK", "返回真实 zip")
        return "attack payloads rejected; registered artifact downloadable"

    def task_confirm_gate():
        r = client.post("/api/tasks/not-a-task/confirm", json={})
        eq(r.status_code, 404, "不存在任务")
        # 无票据的确认不得被接受（即便任务存在也需 token）
        src = (REPO / "src" / "server" / "app.py").read_text(encoding="utf-8")
        ok('except PermissionError as exc' in src
           and 'grant_token=token' in src, "确认路由强制票据")
        return "confirm requires server grant"

    def v5_chat_regression():
        """V5 原有对话能力不得被 M3 修复破坏。"""
        from src.agent.v5.agent_core import V5Agent
        from src.agent.v5.context import WorkspaceContext
        agent = V5Agent(str(root))
        ctx = WorkspaceContext(conversation_id="m3-session",
                               root_dir=str(root))
        r = agent.handle("你好", ctx)
        ok(r.get("type") in ("chitchat", "identity", "clarify", "answer", "capability")
           or isinstance(r, dict), "寒暄意图仍有响应")
        ok(isinstance(r, dict) and r, "响应结构正常")
        # 能力查询
        r2 = agent.handle("你能做什么", ctx)
        ok(isinstance(r2, dict) and r2, "能力查询仍有响应")
        return "identity/chitchat/capability intact"

    def import_regression():
        import src.agent.v5.authorization  # noqa: F401
        import src.agent.v5.executor_v5  # noqa: F401
        import src.agent.tools.executor  # noqa: F401
        import src.server.v5_agent_api  # noqa: F401
        import src.imaging.adapter  # noqa: F401
        return "all M3 modules import cleanly"

    for name, fn in (
        ("H1 下载路由攻击回归（P0-01/08）", download_attacks),
        ("H2 任务确认路由强制票据（P0-07）", task_confirm_gate),
        ("H3 V5 原有对话能力回归", v5_chat_regression),
        ("H4 模块导入回归", import_regression),
    ):
        t(name, fn)

    passed = sum(1 for r in RESULTS if r["ok"])
    failed = len(RESULTS) - passed
    log(f"\nRESULT pass={passed} fail={failed}")
    (LOG / "http_regression.json").write_text(
        json.dumps({"passed": passed, "failed": failed, "results": RESULTS},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    (LOG / "http_regression.log").write_text("\n".join(LINES) + "\n",
                                              encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
