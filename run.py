"""
一键启动牙齿分割服务器。

文件路径: run.py
作用: 启动 Flask 服务，自动打开浏览器
新增文件
依赖: src.server.app, webbrowser
"""

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
import threading

# ── 路径设置 ─────────────────────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
for _p in (PROJECT_ROOT, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from config import settings  # 集中配置（src/config.py；支持 RE0_* 覆盖）

_REQUIRED_MODULES = (
    ("flask", "Flask Web 服务"),
    ("torch", "分割推理"),
    ("pydantic", "工具参数校验"),
    ("trimesh", "网格解析"),
    ("mcp", "MCP 检索桥（专业版依赖）"),
)


def _project_venv_python() -> str:
    """V5：worktree 无独立 .venv，优先本地、回落主工作区环境。"""
    local = os.path.join(PROJECT_ROOT, ".venv", "Scripts", "python.exe")
    if os.path.isfile(local):
        return local
    return settings.python_executable or r"D:\RE.0\.venv\Scripts\python.exe"


def _check_runtime() -> None:
    """V4.3.1：启动前依赖自检，避免用错解释器后整条专业版 500。"""
    import importlib.util
    missing = [f"{name}（{label}）" for name, label in _REQUIRED_MODULES
               if importlib.util.find_spec(name) is None]
    if not missing:
        return

    # 用错解释器（常见：PowerShell 里直接 python run.py 命中全局 Python）
    # 时自动切换到项目 .venv，避免每次都要手动敲完整路径。
    venv_python = _project_venv_python()
    current = os.path.normcase(os.path.abspath(sys.executable))
    target = os.path.normcase(os.path.abspath(venv_python))
    if current != target and os.path.isfile(venv_python):
        print("[INFO] 当前 Python 解释器缺少依赖，自动切换到项目环境：")
        print(f"       {venv_python}")
        sys.stdout.flush()
        try:
            os.execv(venv_python, [venv_python, *sys.argv])
        except OSError as exc:
            print(f"[WARN] 自动切换失败: {exc}")
        # execv 成功后不会返回；失败则落到下面的报错。

    print("[ERROR] 当前 Python 解释器缺少依赖：")
    for item in missing:
        print(f"        - {item}")
    print(f"        当前解释器: {sys.executable}")
    print(f"        推荐使用项目环境：{venv_python} run.py")
    sys.exit(2)


HOST = settings.host
PORT = settings.port
# V5 默认接管：从根路径进入，服务端负责 302 到 V5 overview；
# V4 保留 /v4 与 /viewer 显式回退入口。
# RE0_ENTRY_URL 可覆盖浏览器打开地址；RE0_DEFAULT_UI=v4 可整体回退。
URL = os.environ.get("RE0_ENTRY_URL", f"http://localhost:{PORT}/")

# VLM 独立环境（Day 1 的 spike venv），主服务不依赖 transformers。
VLM_PYTHON = os.environ.get(
    "RE0_VLM_PYTHON",
    r"D:\RE.0_vlm_spike\.venv\Scripts\python.exe")
VLM_PORT = settings.vlm_port
VLM_URL = f"http://127.0.0.1:{VLM_PORT}"
# 看板娘渲染器（外部 RuiC-2D，端口由 config 集中管理）
RENDERER_PORT = settings.renderer_port
RENDERER_ROOT = settings.renderer_root
RENDERER_URL = f"http://127.0.0.1:{RENDERER_PORT}"
# 本机服务探活必须绕开系统代理，否则 http_proxy 会把 127.0.0.1 请求劫持走。
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
# 兼容旧符号（历史脚本/测试可能引用 _VLM_OPENER）
_VLM_OPENER = _LOCAL_OPENER


def open_browser():
    """延迟打开浏览器（等待服务器启动）。"""
    time.sleep(1.5)
    webbrowser.open(URL)


def _vlm_health() -> bool:
    try:
        with _VLM_OPENER.open(VLM_URL + "/health", timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return bool(payload.get("ok"))
    except Exception:  # noqa: BLE001
        return False


def start_vlm_service():
    """在自己的 venv 里启动 VLM 服务；失败则返回 None，规则版继续可用。

    云端 API 模式：存在可用云端模型时不拉起本地重型 VLM（本地小模型退出第一步），
    RE0_AI_MODE=local 才强制使用本地服务。医学分割 U-Net 属本地算法，不受此开关影响。
    """
    if os.environ.get("RE0_VLM_AUTOSTART", "1") in ("0", "false", "False"):
        print("[VLM] RE0_VLM_AUTOSTART=0，跳过 VLM 服务。")
        return None
    if os.environ.get("RE0_AI_LOCAL_DISABLE", "") in ("1", "true", "yes", "on"):
        print("[VLM] RE0_AI_LOCAL_DISABLE=1，本地小模型已退出（AI 由云端 API 提供）。")
        return None
    try:
        from src.agent.vlm.cloud import ai_mode, cloud_available
        if ai_mode() == "cloud" or (ai_mode() == "auto" and cloud_available()):
            print("[VLM] 云端 API 已配置，跳过本地 VLM 小模型加载。")
            return None
    except Exception:  # noqa: BLE001
        pass
    if os.environ.get("RE0_VLM_URL"):
        print(f"[VLM] 使用已有服务: {os.environ['RE0_VLM_URL']}")
        return None
    # 8010 已有健康服务时直接复用：避免重复启动失败后误判为“VLM 不可用”。
    if _vlm_health():
        print(f"[VLM] 复用已运行的服务: {VLM_URL}")
        os.environ["RE0_VLM_URL"] = VLM_URL
        return None
    script = os.path.join(PROJECT_ROOT, "scripts", "vlm_service.py")
    if not os.path.isfile(VLM_PYTHON):
        print(f"[WARN] VLM 环境不存在: {VLM_PYTHON}")
        print("       模型版会自动回退规则版；可用 RE0_VLM_PYTHON 指定解释器。")
        return None
    if not os.path.isfile(script):
        print(f"[WARN] 找不到 VLM 服务脚本: {script}")
        return None

    print(f"[VLM] 启动独立服务: {VLM_PYTHON}")
    environment = dict(os.environ)
    environment.setdefault("RE0_VLM_PORT", str(VLM_PORT))
    process = subprocess.Popen(
        [VLM_PYTHON, script],
        cwd=PROJECT_ROOT, env=environment)
    deadline = time.time() + 120
    while time.time() < deadline: 
        if process.poll() is not None:
            print(f"[WARN] VLM 服务退出（code={process.returncode}）")
            return None
        try:
            with _VLM_OPENER.open(VLM_URL + "/health", timeout=2) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if payload.get("ok"):
                print(f"[OK] VLM 服务就绪: {VLM_URL}")
                os.environ["RE0_VLM_URL"] = VLM_URL
                return process
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    print("[WARN] VLM 服务启动超时（120s），模型版回退规则版。")
    process.terminate()
    return None


# ── 看板娘渲染器（RuiC-2D，外部 Node 进程）────────────────────
def _renderer_health() -> bool:
    """探活 RuiC-2D 桥：/__bridge/hello 必须返回 {"ok": true}。

    只用连通性判断（no-cors 语义），跨源取不到状态码，ok 即视为渲染器可用。
    任何异常都视为不可用，绝不向外抛出（外部组件故障不影响主服务）。
    """
    try:
        with _LOCAL_OPENER.open(RENDERER_URL + "/__bridge/hello", timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return bool(payload.get("ok"))
    except Exception:  # noqa: BLE001
        return False


def start_renderer_service():
    """按需拉起看板娘渲染器；失败返回 None，主站与其余功能不受影响。

    根因修复：前端 iframe/全身层固定指向 127.0.0.1:<RENDERER_PORT>，但旧版
    ``run.py``（README 推荐入口）只启动 VLM+Flask，从不拉起外部渲染器 →
    看板娘必然空白。本函数把渲染器纳入与 VLM 对等的自启链路。

    设计纪律：
    - 端口已有健康渲染器时复用，避免重复启动；
    - 外部目录/脚本缺失时静默跳过（外部组件缺失是常态，非致命）；
    - 必须带 ``--import ./bridge-preload.mjs``，否则 /__bridge/* 全 404，
      后端判 bridge_online=false，iframe 显示但收不到角色命令（历史运维事故）；
    - 输出重定向到日志，进程随主服务退出而终止，不留孤儿。
    """
    if not settings.renderer_autostart:
        print("[RENDERER] RE0_RENDERER_AUTOSTART=0，跳过看板娘渲染器（看板娘将空白）。")
        return None
    if os.environ.get("RE0_RENDERER_URL"):
        print(f"[RENDERER] 使用已有服务: {os.environ['RE0_RENDERER_URL']}")
        return None
    if _renderer_health():
        print(f"[RENDERER] 复用已运行的渲染器: {RENDERER_URL}")
        return None

    root = RENDERER_ROOT
    server_js = os.path.join(root, "server.mjs")
    preload_js = os.path.join(root, "bridge-preload.mjs")
    if not (os.path.isfile(server_js) and os.path.isfile(preload_js)):
        print(f"[WARN] 看板娘渲染器未部署: {root}")
        print("       看板娘将显示空白（不影响主站）；可用 RE0_RENDERER_ROOT 指定目录，"
              "或运行 scripts/start_re0_workstation.bat 启动三件套。")
        return None
    if shutil.which("node") is None:
        print("[WARN] 找不到 node，无法启动看板娘渲染器（主站继续可用）。")
        return None

    print(f"[RENDERER] 启动 RuiC-2D 渲染器: {RENDERER_URL}")
    log_dir = os.path.join(PROJECT_ROOT, "logs", "renderer")
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(
        log_dir, "renderer_%s.log" % time.strftime("%Y%m%d_%H%M%S"))
    environment = dict(os.environ)
    environment["YOUXING_PORT"] = str(RENDERER_PORT)
    environment.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        with open(log_path, "ab") as log_fh:
            process = subprocess.Popen(
                ["node", "--import", "./bridge-preload.mjs", "server.mjs"],
                cwd=root, env=environment,
                stdout=log_fh, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )
    except OSError as exc:
        print(f"[WARN] 看板娘渲染器启动失败: {exc}")
        return None

    deadline = time.time() + 45
    while time.time() < deadline:
        if process.poll() is not None:
            print(f"[WARN] 渲染器提前退出（code={process.returncode}），日志: {log_path}")
            return None
        if _renderer_health():
            print(f"[OK] 看板娘渲染器就绪: {RENDERER_URL}")
            return process
        time.sleep(0.5)
    print(f"[WARN] 渲染器启动超时（45s），日志: {log_path}。看板娘将空白。")
    process.terminate()
    return None


def main():
    _check_runtime()
    from server.app import create_app, get_model
    from server.ui_switch import ui_info

    info = ui_info()
    print("=" * 55)
    print("  牙齿 3D 分割系统")
    print("=" * 55)
    print(f"  项目根目录: {PROJECT_ROOT}")
    print(f"  Python    : {sys.executable}")
    print(f"  UI 默认版本: {info['default'].upper()}（入口 {info['v5_entry']}）")
    print(f"  V4 回退入口: {info['v4_fallback']}（或 /viewer）")
    print(f"  回退开关  : {info['switch_env']}")
    print(f"  工作站地址: {URL}")
    print(f"  按 Ctrl+C 停止服务器")
    print("=" * 55)

    print(f"  VLM 解释器: {VLM_PYTHON}")
    print(f"  VLM 权重  : {os.environ.get('RE0_VLM_MODEL') or '(默认 Qwen2-VL-2B / auto≥4GiB→NF4)'}")
    print(f"  VLM 量化  : {os.environ.get('RE0_VLM_QUANTIZE', 'auto')}")
    print(f"  VLM 分辨率: {os.environ.get('RE0_VLM_MAX_PIXELS') or '(不限制，原图)'}")
    print(f"  看板娘渲染: {RENDERER_URL}（目录 {RENDERER_ROOT}）")

    # R6：启动期只校验权重文件是否存在，真正把 22MB×2 的 UNet 载入 CUDA
    # 推迟到首次分割请求（get_model 本身已是单例缓存）。原来这里同步
    # get_model 两次，实测让用户入口比 AI 的 dev_server 入口多 1.1~1.5s
    # 纯等待，且这些 GPU 显存/推理栈与 UI 首屏、页面切换毫无关系。
    # 需要旧行为时用 RE0_PRELOAD_MODELS=1 显式恢复，业务语义不变。
    from utils.paths import FINETUNED_DIR
    missing = []
    if os.environ.get("RE0_PRELOAD_MODELS", "0") == "1":
        print("\n[*] 正在预加载模型（RE0_PRELOAD_MODELS=1）...")
        for jaw in ("lower", "upper"):
            try:
                get_model(jaw)
            except FileNotFoundError as e:
                missing.append(jaw)
                print(f"[WARN] {jaw} 模型未找到: {e}")
    else:
        print("\n[*] 校验模型权重（按需加载，不阻塞启动）...")
        for jaw in ("lower", "upper"):
            if not os.path.isfile(os.path.join(FINETUNED_DIR, f"{jaw}_unet_best.pth")):
                missing.append(jaw)
                print(f"[WARN] {jaw} 模型权重未找到: {FINETUNED_DIR}")
    if len(missing) == 2:
        print("[ERROR] 上下颌权重都不存在，无法启动。")
        print("请把 *_unet_best.pth 放到 models/finetuned/ 下")
        sys.exit(1)
    if missing:
        print(f"[WARN] 缺少 {', '.join(missing)} 权重："
              f"选择该颌上传会返回加载失败。")
    print("[OK] 模型就绪!\n")

    # VLM 在自己的 venv 里作为独立进程启动；失败不影响规则版。
    vlm_process = start_vlm_service()
    # 看板娘渲染器（外部 RuiC-2D）：与 VLM 对等的自启链路（P0 根因修复）。
    renderer_process = start_renderer_service()
    if renderer_process is None and settings.renderer_autostart \
            and not os.environ.get("RE0_RENDERER_URL"):
        print("[提示] 看板娘渲染器不可用：角色小头像/全身层/角色页舞台将空白。")
        print("       其余功能正常；可运行 scripts/start_re0_workstation.bat 或设置 RE0_RENDERER_ROOT。")

    # 创建应用 
    app = create_app()

    # 后台打开浏览器
    threading.Thread(target=open_browser, daemon=True).start()

    # 启动服务器
    try:
        app.run(host=HOST, port=PORT, debug=settings.debug,
                use_reloader=False)
    except KeyboardInterrupt:
        print("\n[*] 服务器已停止")
    finally:
        if vlm_process is not None:
            print("[VLM] 停止独立服务...")
            vlm_process.terminate()
            try:
                vlm_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                vlm_process.kill()
        if renderer_process is not None:
            print("[RENDERER] 停止看板娘渲染器...")
            renderer_process.terminate()
            try:
                renderer_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                renderer_process.kill()


if __name__ == "__main__":
    main()