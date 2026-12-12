@echo off
REM ============================================================
REM RE.0 工作站一键启动（RE0-SYSTEM-WIDE-AUDIT-001 M1 交付）
REM
REM 启动三件套：
REM   1. RuiC-2D 渲染器  : 8797  —— 看板娘立绘（必须带 bridge-preload 预载，
REM      否则 /__bridge/* 落入静态 404，后端判 bridge_online=false，
REM      全身层 iframe 虽显示但收不到任何角色命令）
REM   2. Flask 主服务    : 8000  —— run.py 会自动拉起 VLM(8010)
REM   3. VLM 服务        : 8010  —— 由 run.py 在 spike venv 中自启（NF4 量化）
REM
REM 端口已占用时对应组件跳过启动（复用已运行实例），重复执行安全。
REM TTS Provider(8020) 已按 RE0-SYSTEM-WIDE-AUDIT-001 P2 移除，不再启动。
REM ============================================================
setlocal
echo [RE.0] 启动工作站...

REM ── 1. RuiC-2D 渲染器 :8797 ─────────────────────────────
netstat -ano | findstr /R /C":8797 .*LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [SKIP] 8797 已有渲染器在运行，复用。
) else (
    echo [START] RuiC-2D 渲染器 :8797 ...
    pushd D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\control-poc\ruic2d-lab
    set YOUXING_PORT=8797
    start "RE0-RuiC2D-Renderer-8797" cmd /c "node --import ./bridge-preload.mjs server.mjs"
    popd
)

REM ── 2.5 本地 ASR 服务 :8021（语音输入，RE0-SYSTEM-WIDE-AUDIT-001 P3 新增） ──
REM 纯 CPU 零显存；未部署（D:\RE.0_asr 不存在）时自动跳过，不影响其余组件。
netstat -ano | findstr /R /C":8021 .*LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [SKIP] 8021 已有 ASR 服务在运行，复用。
) else if exist "D:\RE.0_asr\.venv\Scripts\python.exe" (
    if exist "D:\RE.0_asr\models\sherpa-onnx-paraformer-zh-2023-03-28\model.int8.onnx" (
        echo [START] 本地 ASR 服务 :8021 ...
        pushd D:\RE.0
        start "RE0-ASR-8021" cmd /c "D:\RE.0_asr\.venv\Scripts\python.exe src\asr\service.py"
        popd
    ) else (
        echo [SKIP] ASR 模型未下载（D:\RE.0_asr\models），语音输入不可用但其余功能不受影响。
    )
) else (
    echo [SKIP] ASR 环境未部署（D:\RE.0_asr），语音输入不可用但其余功能不受影响。
)

REM ── 3. Flask 主服务 :8000（内含 VLM 自启） ──────────────
netstat -ano | findstr /R /C":8000 .*LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [SKIP] 8000 已有主服务在运行，复用。
) else (
    echo [START] Flask 主服务 :8000（VLM :8010 随 run.py 自启，首次加载约 1-2 分钟）...
    pushd D:\RE.0
    start "RE0-Flask-8000" cmd /c ".venv\Scripts\python.exe run.py"
    popd
)

echo [RE.0] 完成。浏览器访问 http://localhost:8000/
echo        如看板娘不显示：先确认本窗口三个组件均为 START 或已运行，
echo        然后刷新页面（角色小头像/助手 chip/全身展开层均依赖 8000+8797）。
endlocal
pause
