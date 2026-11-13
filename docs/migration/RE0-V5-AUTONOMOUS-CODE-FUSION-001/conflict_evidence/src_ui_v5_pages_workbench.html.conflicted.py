<<<<<<< HEAD
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>RE.0 V5.0 · 智能工作台</title>
<script type="importmap">
{
  "imports": {
    "three": "/v5/vendor/three/three.module.js",
    "three/addons/": "/v5/vendor/three/addons/"
  }
}
</script>
<meta name="re0-viewport-manifest" content="">
<link rel="stylesheet" href="/v5/css/tokens.css">
<link rel="stylesheet" href="/v5/css/components.css">
<style>
/* ── 布局骨架：顶部导航 / 左浮动菜单 / 主区三列 / 底部三面板 ── */
.wb { display: flex; flex-direction: column; height: 100vh; overflow: hidden; }

/* 顶部三段导航（参考图：白底通栏 ~8%） */
.wb-top { height: 52px; background: var(--surface); display: flex; align-items: center; padding: 0 var(--sp-5); gap: var(--sp-5); border-bottom: 1px solid var(--line); flex-shrink: 0; }
.wb-logo { display: flex; align-items: center; gap: var(--sp-2); }
.wb-logo-mark { width: 30px; height: 30px; border-radius: 8px; background: linear-gradient(135deg, var(--teal), var(--cyan)); color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 13px; }
.wb-logo-name { font-size: var(--fs-lg); font-weight: 800; letter-spacing: .5px; }
.wb-logo-sub { font-size: 11px; color: var(--ink-3); }
.wb-tabs { display: flex; gap: var(--sp-6); margin: 0 auto; }
.wb-tab { font-size: var(--fs-sm); font-weight: 600; color: var(--ink-2); padding: var(--sp-2) 2px; border-bottom: 2px solid transparent; }
.wb-tab.active { color: var(--teal-deep); border-bottom-color: var(--teal); }
.wb-right { display: flex; align-items: center; gap: var(--sp-4); }
.wb-sysdot { display: flex; align-items: center; gap: 6px; font-size: var(--fs-xs); color: var(--ink-2); }
.wb-sysdot i { width: 8px; height: 8px; border-radius: 50%; background: var(--st-success); }
.wb-sysdot i.unknown { background: var(--ink-3); }
.wb-avatar { width: 30px; height: 30px; border-radius: 50%; background: var(--surface-3); display: flex; align-items: center; justify-content: center; font-size: var(--fs-xs); color: var(--ink-2); }

/* 主体区 */
.wb-main { flex: 1; display: flex; padding: var(--sp-4); gap: var(--sp-4); overflow: hidden; }

/* 左浮动菜单（参考图：白卡 ~13%） */
.wb-nav { width: 150px; flex-shrink: 0; background: var(--surface); border-radius: var(--r-xl); box-shadow: var(--shadow-card); padding: var(--sp-4) var(--sp-2); display: flex; flex-direction: column; gap: 2px; }
.wb-nav-item { display: flex; align-items: center; gap: 8px; padding: 9px 12px; border-radius: 999px; font-size: var(--fs-sm); font-weight: 600; color: var(--ink-2); }
.wb-nav-item .ni { font-size: 14px; }
.wb-nav-item.active { background: linear-gradient(135deg, var(--teal), var(--cyan)); color: #fff; }
.wb-nav-foot { margin-top: auto; text-align: center; font-size: 10px; color: var(--ink-3); padding-top: var(--sp-3); }

/* 中央列：影像缩略 + 3D 视口（视觉重心 ~55%） */
.wb-center { flex: 1.6; display: flex; flex-direction: column; gap: var(--sp-3); min-width: 0; }
.wb-viewport-row { flex: 1; display: flex; gap: var(--sp-3); min-height: 0; }
.wb-thumbs { width: 150px; flex-shrink: 0; display: flex; flex-direction: column; gap: var(--sp-3); }
.thumb-card { flex: 1; background: var(--surface); border-radius: var(--r-md); box-shadow: var(--shadow-card); padding: 6px; display: flex; flex-direction: column; }
.thumb-view { flex: 1; border-radius: var(--r-sm); background: linear-gradient(150deg, var(--viewport-bg-1), var(--viewport-bg-2)); position: relative; min-height: 52px; }
.thumb-label { font-size: 10px; color: var(--ink-2); padding: 5px 2px 1px; font-weight: 600; }
/* 3D 主视口 */
.wb-viewport { flex: 1; border-radius: var(--r-lg); background: #0f3d33; position: relative; overflow: hidden; box-shadow: var(--shadow-card); display: block; min-height: 260px; }
.wb-viewport canvas { display: block; width: 100%; height: 100%; }
.vp-toolbar { position: absolute; z-index: 3; top: 10px; left: 50%; transform: translateX(-50%); background: rgba(255,255,255,.92); border-radius: 999px; padding: 5px 10px; display: flex; gap: 4px; }
.vp-tools-r { position: absolute; z-index: 3; right: 12px; top: 50%; transform: translateY(-50%); display: flex; flex-direction: column; gap: 6px; background: rgba(255,255,255,.92); border-radius: 10px; padding: 5px; }
.vp-toolbar button, .vp-tools-r button { border: 0; background: transparent; color: var(--ink-2); font-size: 14px; cursor: pointer; border-radius: 6px; padding: 4px 7px; }
.vp-toolbar button:hover, .vp-tools-r button:hover { background: #ccfbf1; color: var(--teal-deep); }
.vp-toolbar button[data-active="true"] { background: #ccfbf1; color: var(--teal-deep); }
.vp-status { position: absolute; z-index: 3; bottom: 12px; right: 12px; display: flex; gap: 8px; align-items: center; }
.vp-status .v5-badge { background: rgba(255,255,255,.15); backdrop-filter: blur(4px); }
.vp-empty { position: absolute; z-index: 2; left: 50%; top: 50%; transform: translate(-50%,-50%); color: rgba(255,255,255,.8); text-align: center; font-size: var(--fs-sm); max-width: 320px; line-height: 1.7; pointer-events: none; }
.vp-empty b { color: #fff; font-size: var(--fs-md); display: block; margin-bottom: 6px; }
.thumb-empty { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: 10px; color: rgba(255,255,255,.65); }
.thumb-view .thumb-ok { position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:2px; color:#fff; font-size:11px; font-weight:800; line-height:1.25; text-align:center; padding:0 4px; }
.thumb-view .thumb-ok small { font-weight:600; opacity:.85; font-size:9px; }
/* 单牙对象列表（M4-C：真实产物驱动，不伪造牙位） */
.vp-objects { position: absolute; z-index: 3; left: 12px; bottom: 12px; width: 132px; max-height: 64%; display: flex; flex-direction: column; background: rgba(255,255,255,.93); border-radius: 10px; padding: 6px; }
.vp-objects[hidden] { display: none; }
.vp-obj-head { font-size: 10px; font-weight: 800; color: var(--ink-2); display: flex; justify-content: space-between; padding: 1px 3px 4px; }
.vp-obj-note { font-size: 9px; color: #92400e; padding: 0 3px 4px; line-height: 1.3; }
.vp-obj-note[hidden] { display: none; }
.vp-obj-list { overflow-y: auto; display: flex; flex-direction: column; gap: 3px; }
.vp-obj { display: flex; align-items: center; gap: 5px; padding: 3px 5px; border-radius: 6px; font-size: 11px; font-weight: 700; color: var(--ink-2); cursor: pointer; border: 1px solid transparent; }
.vp-obj:hover { background: #f0fdfa; }
.vp-obj.sel { background: #ccfbf1; color: var(--teal-deep); border-color: #5eead4; }
.vp-obj.off { opacity: .42; }
.vp-obj .dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor; opacity: .7; flex-shrink: 0; }
.vp-obj .lbl { flex: 1; text-align: left; }
.vp-obj .eye { border: 0; background: transparent; font-size: 10px; cursor: pointer; padding: 0; color: inherit; }
.vp-obj .dl { font-size: 10px; text-decoration: none; color: var(--ink-3); padding: 0 1px; }
.vp-obj .dl:hover { color: #0d9488; }
.vp-obj.err { color: var(--st-danger); }

/* AI 助手列 */
.wb-chat { width: 320px; flex-shrink: 0; background: var(--surface); border-radius: var(--r-lg); box-shadow: var(--shadow-card); display: flex; flex-direction: column; overflow: hidden; position: relative; }
.chat-head { padding: var(--sp-3) var(--sp-4); border-bottom: 1px solid var(--line); display: flex; align-items: center; justify-content: space-between; }
.chat-head-t { font-weight: 800; font-size: var(--fs-md); display: flex; gap: 8px; align-items: center; }
.chat-online { font-size: 10px; color: var(--st-success); background: #ecfdf5; border-radius: 999px; padding: 2px 8px; font-weight: 700; }
.chat-body { flex: 1; overflow-y: auto; padding: var(--sp-4); display: flex; flex-direction: column; gap: var(--sp-3); }
.msg { max-width: 92%; font-size: var(--fs-sm); line-height: 1.6; border-radius: var(--r-md); padding: 9px 12px; white-space: pre-wrap; word-break: break-word; }
.msg.user { align-self: flex-end; background: linear-gradient(135deg, #ccfbf1, #cffafe); color: var(--teal-dark); border-bottom-right-radius: 4px; }
.msg.agent { align-self: flex-start; background: var(--surface-2); border: 1px solid var(--line); border-bottom-left-radius: 4px; }
.msg.agent.err { border-color: #fecaca; background: #fef2f2; color: #b91c1c; }
.msg .m-tag { display: block; font-size: 10px; color: var(--ink-3); margin-bottom: 3px; font-weight: 700; }
/* Plan 卡片 */
.plan-card { align-self: flex-start; width: 95%; background: var(--surface-2); border: 1px solid var(--line-2); border-radius: var(--r-md); padding: var(--sp-3); font-size: var(--fs-xs); }
.plan-card .pc-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; font-weight: 700; font-size: var(--fs-sm); }
.plan-step { display: flex; align-items: center; gap: 7px; padding: 3px 0; color: var(--ink-2); }
.plan-step i { width: 14px; height: 14px; border-radius: 50%; border: 2px solid var(--line-2); flex-shrink: 0; }
.plan-step.s-done i { background: var(--st-success); border-color: var(--st-success); }
.plan-step.s-run i { border-color: var(--st-running); animation: pulse 1s infinite; }
.plan-step.s-fail i { background: var(--st-danger); border-color: var(--st-danger); }
.plan-step.s-wait i { border-color: var(--st-warning); }
@keyframes pulse { 50% { opacity: .4; } }
.chat-chips { padding: 0 var(--sp-4) var(--sp-2); display: flex; flex-wrap: wrap; gap: 6px; }
.chip { font-size: 11px; color: var(--teal-deep); background: #ecfdf5; border-radius: 999px; padding: 4px 10px; font-weight: 600; }
.chip:hover { background: #d1fae5; }
/* 文件附件：拖拽 + 选择（白名单 .obj/.stl/.ply） */
.chat-attach { width: 38px; height: 38px; border-radius: 50%; background: var(--surface-2); border: 1.5px solid var(--line-2); font-size: 15px; flex-shrink: 0; cursor: pointer; transition: border-color .15s, background .15s; }
.chat-attach:hover { border-color: var(--teal); background: #f0fdfa; }
.chat-att-box { padding: 0 var(--sp-4) 0; display: flex; flex-wrap: wrap; gap: 6px; }
.chat-att-box:empty { display: none; }
.att-chip { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; color: var(--teal-deep); background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 999px; padding: 3px 6px 3px 10px; font-weight: 600; max-width: 100%; }
.att-chip .att-name { max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.att-chip .att-x { width: 15px; height: 15px; border-radius: 50%; background: #d1fae5; border: none; color: var(--teal-deep); font-size: 10px; line-height: 15px; text-align: center; cursor: pointer; padding: 0; }
.att-chip.uploading { background: #fffbeb; border-color: #fde68a; color: #92400e; }
.att-chip.failed { background: #fef2f2; border-color: #fecaca; color: #b91c1c; }
.wb-chat.dragover { outline: 2px dashed var(--teal); outline-offset: -6px; border-radius: var(--r-lg); background: rgba(20,184,166,.04); }
.chat-drop-hint { position: absolute; inset: 0; display: none; align-items: center; justify-content: center; background: rgba(240,253,250,.92); color: var(--teal-deep); font-weight: 700; font-size: var(--fs-md); z-index: 5; pointer-events: none; border-radius: inherit; }
.wb-chat.dragover .chat-drop-hint { display: flex; }
.chat-input-row { padding: var(--sp-3) var(--sp-4) var(--sp-4); display: flex; gap: var(--sp-2); }
.chat-input { flex: 1; border: 1.5px solid var(--line-2); border-radius: 999px; padding: 9px 14px; font-size: var(--fs-sm); background: var(--surface-2); }
.chat-input:focus { border-color: var(--teal); }
.chat-send { width: 38px; height: 38px; border-radius: 50%; background: linear-gradient(135deg, var(--teal), var(--cyan)); color: #fff; font-size: 15px; flex-shrink: 0; }
.chat-send[disabled] { opacity: .5; }

/* 底部三面板 */
.wb-bottom { height: 148px; flex-shrink: 0; display: flex; gap: var(--sp-3); padding: 0 var(--sp-4) var(--sp-4); }
.wb-panel { background: var(--surface); border-radius: var(--r-lg); box-shadow: var(--shadow-card); padding: var(--sp-3) var(--sp-4); }
.wb-flow { flex: 1.6; }
.wb-taskinfo { flex: 1; }
.wb-teethmap { flex: .9; }
.panel-title { font-size: var(--fs-xs); font-weight: 800; color: var(--ink-2); margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
/* stepper */
.flow-steps { display: flex; align-items: flex-start; justify-content: space-between; position: relative; }
.flow-steps::before { content: ""; position: absolute; top: 11px; left: 6%; right: 6%; height: 2px; background: var(--line-2); }
.fstep { display: flex; flex-direction: column; align-items: center; gap: 5px; z-index: 1; width: 19%; }
.fstep i { width: 22px; height: 22px; border-radius: 50%; background: var(--surface-3); border: 2px solid var(--line-2); display: flex; align-items: center; justify-content: center; font-size: 10px; font-style: normal; color: var(--ink-3); }
.fstep.done i { background: var(--st-success); border-color: var(--st-success); color: #fff; }
.fstep.cur i { background: var(--teal); border-color: var(--teal); color: #fff; }
.fstep .fl { font-size: 10px; font-weight: 600; color: var(--ink-2); text-align: center; }
.fstep .ft { font-size: 9px; color: var(--ink-3); }
/* 任务信息 */
.task-kv { display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; font-size: 11px; }
.task-kv .k { color: var(--ink-3); }
.task-kv .v { color: var(--ink); font-weight: 600; }
/* M4-E 启动恢复横幅：三类状态分流展示，绝不自动重跑 */
#recoveryBanner { position: fixed; z-index: 997; top: 10px; left: 50%; transform: translateX(-50%); max-width: 860px; border-radius: 999px; padding: 6px 18px; font-size: 12px; line-height: 1.5; box-shadow: var(--shadow-card); }
#recoveryBanner.rb-warn { background: #fffbeb; border: 1px solid #fde68a; color: #92400e; }
#recoveryBanner.rb-ok { background: #f0fdfa; border: 1px solid #99f6e4; color: #115e59; }
#recoveryBanner.rb-error { background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; }
#recoveryBanner a { color: inherit; font-weight: 700; }
.rb-chip { display: inline-block; background: rgba(0,0,0,.06); border-radius: 999px; padding: 1px 10px; margin-right: 6px; font-weight: 700; }
/* 牙位图谱：上颌 2 行 + 下颌 2 行，共 4 行，压缩行高以放进 148px 面板 */
.teeth-row { display: grid; grid-template-columns: repeat(8, 1fr); gap: 3px; }
.tooth { height: 15px; border-radius: 4px; background: var(--surface-3); display: flex; align-items: center; justify-content: center; font-size: 8.5px; font-weight: 700; color: var(--ink-3); border: 1.5px solid transparent; }
.tooth.t-detected { background: #ccfbf1; color: var(--teal-dark); }
.tooth.t-undetected { background: #fef3c7; color: #92400e; }
.tooth.t-empty { background: var(--surface); border-color: var(--line); color: var(--ink-3); }
.tooth.t-unsupported { background: transparent; border: 1.5px dashed var(--st-unsupported); color: var(--st-unsupported); }
.teeth-legend { display: flex; gap: 10px; margin-top: 8px; font-size: 9px; color: var(--ink-3); flex-wrap: wrap; }
.teeth-legend i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 3px; vertical-align: -1px; }

/* 响应式（计划书 11.1：常见桌面窗口布局正常） */
@media (max-width: 1180px) {
  .wb-thumbs { display: none; }
  .wb-chat { width: 280px; }
}
@media (max-width: 960px) {
  .wb-nav { display: none; }
  .wb-tabs { gap: var(--sp-3); }
  .wb-bottom { height: auto; flex-wrap: wrap; }
  .wb-panel { min-width: 46%; }
}
</style>
</head>
<body>
<div class="wb">

  <!-- A. 全局导航（顶部三段） -->
  <header class="wb-top">
    <div class="wb-logo">
      <div class="wb-logo-mark">RE</div>
      <div><div class="wb-logo-name">RE.0</div><div class="wb-logo-sub">AI-Powered Medical Imaging Workstation</div></div>
    </div>
    <nav class="wb-tabs">
      <span class="wb-tab active">工作台</span>
      <a class="wb-tab" href="/v5/pages/tasks.html">任务中心</a>
      <a class="wb-tab" href="/v5/pages/viewer.html">三维工作区</a>
      <a class="wb-tab" href="/v5/pages/settings.html">设置</a>
    </nav>
    <div class="wb-right">
      <span class="wb-sysdot"><i id="sysDot" class="unknown"></i><span id="sysText">检测中…</span></span>
      <div class="wb-avatar">Dr.</div>
    </div>
  </header>

  <div class="wb-main">
    <!-- 左浮动菜单 -->
    <aside class="wb-nav">
      <span class="wb-nav-item active"><span class="ni">🗂</span>病例管理</span>
      <a class="wb-nav-item" href="/v5/pages/viewer.html"><span class="ni">🧊</span>三维分析</a>
      <span class="wb-nav-item"><span class="ni">🤖</span>AI 助手</span>
      <a class="wb-nav-item" href="/v5/pages/tasks.html"><span class="ni">📋</span>任务中心</a>
      <span class="wb-nav-item"><span class="ni">✅</span>QC 质控</span>
      <span class="wb-nav-item"><span class="ni">📤</span>导出管理</span>
      <a class="wb-nav-item" href="/v5/pages/settings.html"><span class="ni">⚙️</span>系统设置</a>
      <div class="wb-nav-foot">RE.0 v5.0<br>专业·智能·可信</div>
    </aside>

    <!-- 中央列：影像缩略 + 3D 视口 -->
    <section class="wb-center">
      <div class="wb-viewport-row">
        <div class="wb-thumbs">
          <div class="thumb-card"><div class="thumb-view" id="thumbInput"><span class="thumb-empty">未加载</span></div><div class="thumb-label" id="thumbInputLabel">输入模型</div></div>
          <div class="thumb-card"><div class="thumb-view" id="thumbSeg"><span class="thumb-empty">未生成</span></div><div class="thumb-label" id="thumbSegLabel">分割结果</div></div>
          <div class="thumb-card"><div class="thumb-view" id="thumbQc"><span class="thumb-empty">未检查</span></div><div class="thumb-label" id="thumbQcLabel">QC 概览</div></div>
        </div>
        <div class="wb-viewport" id="viewport">
          <div class="vp-toolbar">
            <button id="wbVpReset" type="button" title="重置视角">⟳</button>
            <button id="wbVpWire" type="button" title="线框" data-active="false">▦</button>
            <button id="wbVpSpin" type="button" title="自动旋转" data-active="false">↻</button>
            <button id="wbVpShot" type="button" title="截图">⬇</button>
            <button id="wbVpFit" type="button" title="适应视图">⤢</button>
          </div>
          <div class="vp-tools-r">
            <button id="wbVpShowAll" type="button" title="全部显示">👁</button>
            <button id="wbVpSelect" type="button" title="选择下一个对象">🦷</button>
            <button id="wbVpFocus" type="button" title="聚焦选中对象">🎯</button>
          </div>
          <div class="vp-objects" id="vpObjects" hidden>
            <div class="vp-obj-head"><span>单牙产物</span><span id="vpObjCount">0</span></div>
            <div class="vp-obj-note" id="vpObjNote" hidden></div>
            <div class="vp-obj-list" id="vpObjList"></div>
          </div>
          <div class="vp-empty" id="vpEmpty">
            <b>等待影像数据</b>
            三维视口已就绪（WebGL）。<br>由后端提供影像对象清单后加载；<br>未加载时不显示任何模型，也不伪造牙位状态。
          </div>
          <div class="vp-status"><span class="v5-badge b-muted" id="vpQc" hidden>QC —</span><span class="v5-badge b-muted" id="vpStatus">视口：空态</span></div>
        </div>
      </div>
    </section>

    <!-- AI 助手列 -->
    <aside class="wb-chat">
      <div class="chat-head">
        <div class="chat-head-t">🤖 AI 助手</div>
        <span class="chat-online" id="chatOnline">● 连接检测中</span>
      </div>
      <div class="chat-body" id="chatBody">
        <div class="msg agent">您好！我是 RE.0 智能助手 🦷<br>可以通过自然语言交办任务，例如：<br>「这个病例的下颌牙齿分割并检查质量」</div>
      </div>
      <div class="chat-chips">
        <span class="chip" data-fill="这个病例的下颌牙齿分割并检查质量">分割+质检</span>
        <span class="chip" data-fill="查看病例信息">病例信息</span>
        <span class="chip" data-fill="判断上颌还是下颌">判颌</span>
        <span class="chip" data-fill="检查病例质量">质量检查</span>
      </div>
      <div class="chat-att-box" id="chatAttBox"></div>
      <div class="chat-input-row">
        <button class="chat-attach" id="chatAttach" title="选择文件（.obj / .stl / .ply）">📎</button>
        <input class="chat-input" id="chatInput" placeholder="输入目标，或拖入病例文件，交给 Agent 执行…" maxlength="4000">
        <button class="chat-send" id="chatSend" title="发送">➤</button>
        <input type="file" id="chatFileInput" multiple accept=".obj,.stl,.ply" hidden>
      </div>
      <div class="chat-drop-hint">📂 松开以添加病例文件（.obj / .stl / .ply）</div>
    </aside>
  </div>

  <!-- 底部三面板 -->
  <footer class="wb-bottom">
    <div class="wb-panel wb-flow">
      <div class="panel-title">工作流程 <span id="flowPlanTag" class="v5-badge b-muted">Plan 待生成</span></div>
      <div class="flow-steps" id="flowSteps">
        <div class="fstep"><i>1</i><span class="fl">导入影像</span><span class="ft">待执行</span></div>
        <div class="fstep"><i>2</i><span class="fl">智能分割</span><span class="ft">待执行</span></div>
        <div class="fstep"><i>3</i><span class="fl">质量检查</span><span class="ft">待执行</span></div>
        <div class="fstep"><i>4</i><span class="fl">分析报告</span><span class="ft">待执行</span></div>
        <div class="fstep"><i>5</i><span class="fl">导出结果</span><span class="ft">待执行</span></div>
      </div>
    </div>
    <div class="wb-panel wb-taskinfo">
      <div class="panel-title">任务信息 <span id="taskBadge" class="v5-badge b-muted">空闲</span></div>
      <div class="task-kv">
        <span class="k">任务 ID</span><span class="v" id="kvTaskId">—</span>
        <span class="k">Plan 版本</span><span class="v" id="kvPlanV">—</span>
        <span class="k">当前病例</span><span class="v" id="kvCase">未选择</span>
        <span class="k">步骤进度</span><span class="v" id="kvSteps">—</span>
      </div>
    </div>
    <div class="wb-panel wb-teethmap">
      <div class="panel-title">牙位图谱 <span class="v5-devtag">上颌/下颌各 2 行 · 只标真实产物</span></div>
      <div class="teeth-row" id="teethRow"></div>
      <div class="teeth-legend">
        <span><i style="background:#ccfbf1"></i>已分割</span>
        <span><i style="background:#fef3c7"></i>未检出/待复核</span>
        <span><i style="background:#f1f5f9;border:1px solid var(--line)"></i>本例未分析</span>
        <span><i style="border:1.5px dashed #a78bfa"></i>不支持</span>
      </div>
    </div>
  </footer>
</div>

<div class="v5-mock-banner">V5 工作站 · 上传→分割→三维查看→QC→产物下载→任务历史 全链路真实数据驱动（manifest 受控地址，前端不拼路径）</div>
<div id="recoveryBanner" hidden></div>

<script type="module">
import { api, newClientMsgId, newSessionId } from '/v5/js/api_client.js';
import { store, subscribe, toast, startPolling } from '/v5/js/store.js';
import { taskState, stepState, FEATURE_FLAGS } from '/v5/js/states.js';
import { toothCells, countByState } from '/v5/js/teeth_map.js';
import { createViewport } from '/v5/js/viewport_core.js';

const $ = id => document.getElementById(id);
const chatBody = $('chatBody'), input = $('chatInput'), sendBtn = $('chatSend');

// ── 会话恢复（api_contract_final：sessions → messages → active tasks） ──
store.sessionId = sessionStorage.getItem('v5_session') || newSessionId();
sessionStorage.setItem('v5_session', store.sessionId);

async function restoreSession() {
  try {
    const d = await api.messages(store.sessionId);
    d.messages.forEach(m => appendMsg(m.role === 'user' ? 'user' : 'agent', m.content, m.message_type, m.metadata, false));
    chatBody.scrollTop = chatBody.scrollHeight;
  } catch { /* 新会话无历史 */ }
}

// ── 健康探测（六层分离；GPU not_monitored 如实展示） ──
async function checkHealth() {
  try {
    const d = await api.health();
    const core = d.layers.agent_core?.status === 'ok';
    $('sysDot').className = core ? '' : 'unknown';
    $('sysText').textContent = core ? '系统正常' : '部分功能降级';
    $('chatOnline').textContent = core ? '● 在线' : '● 降级';
    store.health = d;
  } catch {
    $('sysDot').className = 'unknown';
    $('sysText').textContent = '服务不可达';
    $('chatOnline').textContent = '● 离线';
  }
}

// ── Agent 对话（真实 /api/v5/chat；client_msg_id 幂等；支持文件附件） ──
let sending = false;
let pendingFiles = [];   // 待发送附件：{file, chip}
const ALLOWED_EXT = ['.obj', '.stl', '.ply'];

function addFiles(fileList) {
  const box = $('chatAttBox');
  for (const f of fileList) {
    const ext = '.' + (f.name.split('.').pop() || '').toLowerCase();
    if (!ALLOWED_EXT.includes(ext)) {
      toast(`不支持的文件格式：${f.name}（仅 .obj / .stl / .ply）`, true);
      continue;
    }
    if (pendingFiles.some(p => p.file === f)) continue;
    const chip = document.createElement('span');
    chip.className = 'att-chip';
    chip.innerHTML = `<span class="att-name">📎 ${f.name}</span><button class="att-x" title="移除">✕</button>`;
    chip.querySelector('.att-x').onclick = () => {
      pendingFiles = pendingFiles.filter(p => p.file !== f);
      chip.remove();
    };
    $('chatAttBox').appendChild(chip);
    pendingFiles.push({ file: f, chip });
  }
}

async function uploadPending() {
  // 批量上传 → file_ids；全部失败则抛错中止发送，部分失败以真实结果继续
  const toUpload = pendingFiles.filter(p => !p.fileId);
  if (!toUpload.length) return pendingFiles.map(p => p.fileId);
  toUpload.forEach(p => p.chip.classList.add('uploading'));
  try {
    const d = await api.uploadFiles(store.sessionId, toUpload.map(p => p.file));
    for (const p of toUpload) {
      const hit = (d.files || []).find(x => x.original_filename === p.file.name);
      if (hit) { p.fileId = hit.file_id; p.chip.classList.remove('uploading'); }
      else { p.chip.classList.remove('uploading'); p.chip.classList.add('failed'); }
    }
    const okIds = pendingFiles.filter(p => p.fileId).map(p => p.fileId);
    if (!okIds.length) throw { code: 'UPLOAD_FAILED', message: '文件上传失败，请重试' };
    return okIds;
  } catch (e) {
    toUpload.forEach(p => { p.chip.classList.remove('uploading'); p.chip.classList.add('failed'); });
    throw e.code ? e : { code: 'UPLOAD_FAILED', message: e.message || '文件上传失败' };
  }
}

async function sendMessage() {
  const text = input.value.trim();
  if ((!text && !pendingFiles.length) || sending) return;
  sending = true; sendBtn.disabled = true;
  const displayText = text || `📎 已上传 ${pendingFiles.length} 个病例文件，请检查并给出建议`;
  appendMsg('user', displayText + (pendingFiles.length
    ? '\n' + pendingFiles.map(p => `📎 ${p.file.name}`).join('\n') : ''));
  input.value = '';
  const cmid = newClientMsgId();
  try {
    let fileIds = [];
    if (pendingFiles.length) fileIds = await uploadPending();
    const d = await api.chat({ sessionId: store.sessionId, message: text, clientMsgId: cmid, fileIds });
    clearAttachments();
    handleAgentReply(d);
  } catch (e) {
    appendMsg('agent', e.message || '请求失败', 'error');
    toast(e.message || '请求失败', true);
  } finally {
    sending = false; sendBtn.disabled = false; input.focus();
  }
}

function clearAttachments() {
  pendingFiles.forEach(p => p.chip.remove());
  pendingFiles = [];
}

function handleAgentReply(d) {
  if (!d.ok) { appendMsg('agent', d.error_message || '请求失败', 'error'); return; }
  appendMsg('agent', d.message?.text || '', d.type, d.plan);
  // TRUTH-001 D-2：缓存服务端下发的确认凭据（多步计划会逐步下发：
  // segment → collect，每步一个一次性票据）。
  const conf = (d.data && d.data.confirmation) || null;
  store.pendingConfirmToken = conf ? conf.confirmation_token : '';
  if (d.plan) {
    store.lastPlan = d.plan;
    store.lastTaskId = d.task_id || store.lastTaskId;
    renderPlan(d.plan, d.task_id, d.task_status);
  }
}

function appendMsg(role, text, type, meta = {}, scroll = true) {
  const el = document.createElement('div');
  el.className = 'msg ' + role + (type === 'error' ? ' err' : '');
  el.textContent = text;
  chatBody.appendChild(el);
  if (scroll) chatBody.scrollTop = chatBody.scrollHeight;
}

function renderPlan(plan, taskId, taskStatus) {
  // 任务信息卡
  $('kvTaskId').textContent = taskId || '—';
  $('kvPlanV').textContent = `v${plan.version || plan.plan_version || 1}`;
  $('kvCase').textContent = store.currentCase || '（随任务确定）';
  const steps = plan.steps || [];
  const done = steps.filter(s => s.status === 'succeeded').length;
  $('kvSteps').textContent = `${done}/${steps.length} 步`;
  const st = taskState(taskStatus);
  $('taskBadge').className = 'v5-badge ' + st.cls;
  $('taskBadge').textContent = st.label;
  // 工作流程 stepper
  $('flowPlanTag').className = 'v5-badge ' + st.cls;
  $('flowPlanTag').textContent = `Plan v${plan.version || plan.plan_version || 1} · ${steps.length} 步`;
  const flow = $('flowSteps');
  flow.querySelectorAll('.fstep').forEach((f, i) => {
    const s = steps[i];
    f.className = 'fstep' + (s ? (s.status === 'succeeded' ? ' done' : s.status === 'running' ? ' cur' : '') : '');
    f.querySelector('.ft').textContent = s ? stepState(s.status) : (steps.length ? '—' : '待执行');
  });
  // 确认门禁（WAITING_CONFIRMATION 才渲染；未实现能力不渲染）
  const canConfirm = taskStatus === 'WAITING_CONFIRMATION';
  const waitStep = steps.find(s => s.status === 'needs_confirmation');
  document.querySelectorAll('.plan-confirm-row').forEach(e => e.remove());
  if (canConfirm && waitStep) {
    const row = document.createElement('div');
    row.className = 'plan-confirm-row';
    row.style.cssText = 'display:flex;gap:6px;margin-top:8px;';
    row.innerHTML = `<button class="v5-btn v5-btn-primary" data-step="${waitStep.step_id}" style="flex:1">✓ 确认执行 ${waitStep.step_id}</button>
                     <button class="v5-btn v5-btn-danger" data-act="reject">✕ 拒绝</button>`;
    row.querySelector('[data-step]').onclick = e => confirmStep(e.target.dataset.step);
    row.querySelector('[data-act="reject"]').onclick = () => rejectPlan();
    chatBody.appendChild(row);
    chatBody.scrollTop = chatBody.scrollHeight;
  }
}

async function confirmStep(stepId) {
  // V5-AGENT-EXEC-TRUTH-001 D-2：确认必须携带服务端签发的一次性凭据
  // （随 waiting/plan 响应的 data.confirmation 下发）；点击即禁用，
  // 防止重复点击消耗新票据后收到「凭据无效」噪音。
  const token = store.pendingConfirmToken || '';
  if (!token) {
    toast('没有可用的确认凭据，请重新发起计划', true);
    return;
  }
  document.querySelectorAll('.plan-confirm-row button').forEach(b => b.disabled = true);
  try {
    const d = await api.chat({ sessionId: store.sessionId, message: `确认步骤 ${stepId}`, action: 'confirm', confirmStep: stepId, confirmationToken: token, clientMsgId: newClientMsgId() });
    handleAgentReply(d);
    if (d.task_id) pollTaskStatus(d.task_id);
  } catch (e) { toast(e.message, true); }
    finally { store.pendingConfirmToken = ''; }
}
async function rejectPlan() {
  try {
    const d = await api.chat({ sessionId: store.sessionId, message: '拒绝该计划', action: 'reject', clientMsgId: newClientMsgId() });
    appendMsg('agent', d.message?.text || '已拒绝该计划');
    document.querySelectorAll('.plan-confirm-row').forEach(e => e.remove());
    $('taskBadge').className = 'v5-badge b-muted'; $('taskBadge').textContent = '空闲';
  } catch (e) { toast(e.message, true); }
}
function pollTaskStatus(taskId) {
  startPolling('task:' + taskId, async () => {
    const t = await api.task(taskId);
    const task = t.task || t;
    const st = taskState(task.status);
    $('taskBadge').className = 'v5-badge ' + st.cls;
    $('taskBadge').textContent = st.label;
    if (['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(task.status)) {
      import('/v5/js/store.js').then(m => m.stopPolling('task:' + taskId));
      appendMsg('agent', `任务 ${taskId} 状态：${st.label}`);
      if (task.status === 'COMPLETED') {
        // M4-C：完成才去取产物。取不到就说取不到，不画一个空病例当结果。
        const sid = taskSampleId(task);
        if (sid) loadSampleViewport(sid, { taskId });
        else appendMsg('agent', '任务已完成，但响应里没有样本标识，无法载入产物（未使用缓存或猜测值）。', 'error');
      } else if (task.error) {
        appendMsg('agent', `失败原因：${task.error}`, 'error');
        $('vpStatus').textContent = '视口：任务未成功，未载入产物';
      }
    }
  }, 2000);
}

// 牙位图谱（FDI 11-17/21-27 上颌；31-37/41-47 下颌）
// M1 修复：无真实产物数据时一律渲染空态，绝不出现「已检出」。
// M4-C：detectedFdi 来自 manifest.objects[].fdi；jaw 来自 manifest.jaw，
// 用来把「本例未分析的另一颌」标成中性空态，而不是「未检出」。
function renderTeeth(detectedFdi = null, jaw = null) {
  const row = $('teethRow');
  if (!row) return null;
  const cells = toothCells(detectedFdi, jaw);
  row.innerHTML = '';
  cells.forEach(c => {
    const d = document.createElement('div');
    d.className = c.state === 'hidden' ? 'tooth' : `tooth t-${c.state}`;
    if (c.state === 'hidden') { d.style.visibility = 'hidden'; d.setAttribute('aria-hidden', 'true'); }
    d.textContent = c.label;
    d.title = c.title;
    d.dataset.fdi = c.fdi === '' ? '' : String(c.fdi);
    d.dataset.state = c.state;
    row.appendChild(d);
  });
  row.dataset.hasRealData = detectedFdi === null ? 'false' : 'true';
  row.dataset.jaw = jaw || '';
  return countByState(cells);
}

// 供 M2 接入真实单牙产物时调用；M1 不调用，避免伪造。
window.__v5_setTeethFromArtifacts = (fdiList, jaw = null) => renderTeeth(fdiList, jaw);

// ══════════════════════════════════════════════════════════════
// M4-C：任务完成 → 取 manifest → 视口 / 牙位图 / QC 三处同步
//
// 数据源只有一个：GET /api/v5/samples/<sid>/viewport-manifest。
// 该端点已做契约校验，objects[].url 是后端签发的受控地址（不是文件路径），
// 前端零拼接。取不到就明确报错，不拿上一次的病例凑数。
// ══════════════════════════════════════════════════════════════
let currentSampleId = '';     // 当前视口正在展示的样本
let loadedSampleId = '';      // 已成功载入的样本（防重复载入）

const INDEX_NOTE = {
  synced: '',
  incomplete: '索引不完整：这里不是全部产物',
  failed: 'manifest 声明失败：产物不可信',
  unindexed: '该样本尚未建索引：0 个对象 ≠ 没有产物',
};
const JAW_TEXT = { lower: '下颌', upper: '上颌', unknown: '未知颌位' };
const QC_CLS = { PASS: 'b-success', WARNING: 'b-warning', FAIL: 'b-danger' };
const QC_BG = {
  PASS: 'linear-gradient(150deg,#064e3b,#065f46)',
  WARNING: 'linear-gradient(150deg,#78350f,#92400e)',
  FAIL: 'linear-gradient(150deg,#7f1d1d,#991b1b)',
};

function taskSampleId(task) {
  const r = task?.result || {};
  if (r.sample_id) return String(r.sample_id);
  if (Array.isArray(task?.sample_ids) && task.sample_ids.length) return String(task.sample_ids[0]);
  const step = (task?.plan?.steps || []).find(s => s && s.args && s.args.sample_id);
  return step ? String(step.args.sample_id) : '';
}

function resetCaseView() {
  renderTeeth();                                   // 空态，不沿用上一个病例
  $('vpObjects').hidden = true;
  $('vpObjList').innerHTML = '';
  $('vpObjCount').textContent = '0';
  $('vpObjNote').hidden = true;
  $('vpQc').hidden = true;
  ['thumbInput', 'thumbSeg', 'thumbQc'].forEach((id) => {
    $(id).style.background = '';
    $(id).innerHTML = '<span class="thumb-empty">未载入</span>';
  });
  $('thumbInputLabel').textContent = '输入模型';
  $('thumbSegLabel').textContent = '分割结果';
  $('thumbQcLabel').textContent = 'QC 概览';
}

function renderThumb(id, big, small) {
  // 用 DOM 组装而不是拼 innerHTML：jaw/mode 来自 manifest 文本字段，
  // 一旦 manifest 被篡改成带标签的字符串，拼接就等于执行它。
  const box = $(id);
  box.innerHTML = '';
  const wrap = document.createElement('span');
  wrap.className = 'thumb-ok';
  const head = document.createElement('span');
  head.textContent = big == null ? '' : String(big);
  const sub = document.createElement('small');
  sub.textContent = small ? String(small) : '';
  wrap.append(head, sub);
  box.appendChild(wrap);
}

function showEmpty(title, detail, foot) {
  const box = $('vpEmpty');
  box.innerHTML = '';
  const b = document.createElement('b');
  b.textContent = title;
  box.append(b, document.createTextNode(detail || ''));
  if (foot) box.append(document.createElement('br'), document.createTextNode(foot));
  box.style.display = '';
}

function renderQcBadge(qcSummary) {
  const overall = (qcSummary && qcSummary.overall) || 'NOT_EVALUATED';
  const types = (qcSummary && qcSummary.types) || {};
  const names = Object.keys(types);
  const badge = $('vpQc');
  badge.hidden = false;
  badge.className = 'v5-badge ' + (QC_CLS[overall] || 'b-muted');
  badge.textContent = 'QC ' + overall;
  badge.title = names.length
    ? names.map(k => `${k}=${types[k]}`).join(' / ')
    : '后端未返回 QC 明细';
  // WARNING / FAIL 如实显示：不因为「看起来不好」就改成 PASS
  $('thumbQc').style.background = QC_BG[overall] || '';
  renderThumb('thumbQc', overall, names.length ? names.length + ' 项已评' : '无明细');
  $('thumbQcLabel').textContent = 'QC · ' + (names.join('/') || '未评估');
  return overall;
}

function renderObjectList() {
  const list = wbViewport.getObjectList();
  const box = $('vpObjList');
  box.innerHTML = '';
  $('vpObjCount').textContent = String(list.length);
  $('vpObjects').hidden = list.length === 0;
  list.forEach((o) => {
    const row = document.createElement('div');
    row.className = 'vp-obj'
      + (o.state === 'error' ? ' err' : '')
      + (o.visible === false ? ' off' : '');
    row.dataset.id = o.id;
    row.title = o.state === 'error'
      ? `FDI ${o.fdi ?? '—'} 加载失败`
      : `FDI ${o.fdi ?? '—'} · ${o.triangles || 0} 三角面`;
    row.innerHTML = `<span class="dot"></span><span class="lbl">FDI ${o.fdi ?? '—'}</span>`
      + `<button class="eye" type="button" title="${o.visible === false ? '显示' : '隐藏'}">${o.visible === false ? '🚫' : '👁'}</button>`
      + (o.url ? `<a class="dl" href="${encodeURI(o.url)}" download="tooth_${o.fdi ?? o.id}.glb" title="下载单牙 GLB">⬇</a>` : '');
    row.onclick = () => {
      wbViewport.selectObject(o.id);
      wbViewport.focusObject(o.id);
      syncObjectSelection();
    };
    row.querySelector('.eye').onclick = (ev) => {
      ev.stopPropagation();
      const cur = wbViewport.getObjectList().find(x => x.id === o.id);
      wbViewport.setObjectVisible(o.id, !(cur && cur.visible));
      renderObjectList();
    };
    const dl = row.querySelector('.dl');
    if (dl) dl.onclick = (ev) => ev.stopPropagation();
    box.appendChild(row);
  });
  syncObjectSelection();
}

function syncObjectSelection() {
  // createViewport 内部会在 return 之前就 emit() 一次 → 回调 onState，
  // 而那一刻 `wbViewport` 这个 const 还在 TDZ。直接读它会抛 ReferenceError，
  // 把整个模块脚本打断（页面看着有 canvas，实际后面全没执行）。
  if (!vpReady) return;
  const sel = wbViewport.getState().selectedId;
  document.querySelectorAll('.vp-obj').forEach((el) => {
    el.classList.toggle('sel', el.dataset.id === sel);
  });
}

async function loadSampleViewport(sampleId, { taskId = '' } = {}) {
  if (!sampleId) return;
  if (sampleId === loadedSampleId && sampleId === currentSampleId) return;
  currentSampleId = sampleId;
  loadedSampleId = '';
  resetCaseView();
  store.currentCase = sampleId;
  $('kvCase').textContent = sampleId;
  $('vpStatus').textContent = '视口：加载中';

  let env;
  try {
    env = await api.viewportManifest(sampleId);
  } catch (e) {
    $('vpStatus').textContent = `视口：加载失败（${e.code || 'ERROR'}）`;
    showEmpty('产物未载入',
      `${e.message || '请求失败'}（错误码 ${e.code || 'UNKNOWN'}）`,
      taskId ? `任务 ${taskId}` : '');
    appendMsg('agent', `载入病例产物失败：${e.message || e.code}`, 'error');
    return;
  }

  const manifest = env.manifest || {};
  const objects = manifest.objects || [];
  const state = env.index_state || 'synced';
  const note = INDEX_NOTE[state] || '';
  $('vpObjNote').hidden = !note;
  $('vpObjNote').textContent = note;

  // 输入 / 分割两张缩略卡：数值全部来自 manifest，不推算
  renderThumb('thumbInput', JAW_TEXT[manifest.jaw] || manifest.jaw || '未知颌位',
    manifest.mode ? `模式 ${manifest.mode}` : '模式未记录');
  renderThumb('thumbSeg', `${objects.length} 个对象`,
    `${manifest.sample_kind || ''} ${
      (manifest.validation_issues || []).length ? '· 有校验提示' : ''}`.trim());
  $('thumbSegLabel').textContent = '分割结果';
  renderQcBadge(manifest.qc_summary);

  // 牙位图谱只认 manifest 里的真实 FDI（智齿/非法牙位已被后端剔除）
  const fdis = objects.map(o => o.fdi).filter(f => typeof f === 'number');
  renderTeeth(fdis.length ? fdis : null, manifest.jaw || null);

  if (!objects.length) {
    $('vpStatus').textContent = `视口：无可加载对象（${objects.length}）`;
    const why = (manifest.validation_issues || [])[0] || note || '后端未返回可加载的单牙产物';
    showEmpty('没有可渲染的单牙产物', why,
      '牙位图谱保持空态：不把「未检出」显示成「已分割」。');
    appendMsg('agent', `病例 ${sampleId} 已载入，但没有可渲染的单牙产物：${why}`);
    return;
  }

  try {
    await wbViewport.loadObjects(objects);
    $('vpEmpty').style.display = 'none';
    renderObjectList();
    loadedSampleId = sampleId;
  } catch (e) {
    $('vpStatus').textContent = '视口：加载失败';
    showEmpty('三维加载失败', `${e.message || e}`,
      '对象清单已取到，但模型未能加载。');
    appendMsg('agent', `三维模型加载失败：${e.message || e}`, 'error');
  }
}

// 事件绑定
sendBtn.onclick = sendMessage;
input.addEventListener('keydown', e => { if (e.key === 'Enter') sendMessage(); });
document.querySelectorAll('.chip').forEach(c => c.onclick = () => { input.value = c.dataset.fill; input.focus(); });

// 文件附件：选择按钮 + 整列拖拽（白名单 .obj/.stl/.ply）
const chatAside = document.querySelector('.wb-chat');
$('chatAttach').onclick = () => $('chatFileInput').click();
$('chatFileInput').addEventListener('change', e => {
  addFiles([...e.target.files]); e.target.value = '';
});
['dragenter', 'dragover'].forEach(ev => chatAside.addEventListener(ev, e => {
  e.preventDefault(); chatAside.classList.add('dragover');
}));
['dragleave', 'drop'].forEach(ev => chatAside.addEventListener(ev, e => {
  e.preventDefault();
  if (ev === 'dragleave' && chatAside.contains(e.relatedTarget)) return;
  chatAside.classList.remove('dragover');
  if (ev === 'drop' && e.dataTransfer?.files?.length) addFiles([...e.dataTransfer.files]);
}));
window.addEventListener('dragover', e => e.preventDefault());
window.addEventListener('drop', e => e.preventDefault());

// 启动
restoreSession();
checkHealth();
renderTeeth();
startPolling('health', checkHealth, 30000);

// ── 三维视口（M1 真实 WebGL，复用 viewport_core.js） ──
// 对象 URL 一律由后端 manifest 提供；未配置时保持空态，不加载、不伪造。
const vpSource = new URLSearchParams(location.search).get('manifest')
  || window.RE0_VIEWPORT_MANIFEST
  || document.querySelector('meta[name="re0-viewport-manifest"]')?.content
  || null;

let vpReady = false;
const wbViewport = createViewport({
  container: $('viewport'),
  onState: s => {
    const badge = $('vpStatus');
    const phaseLabel = { idle: '空态', loading: '加载中', ready: '就绪', partial: '部分加载', error: '加载失败' };
    badge.textContent = s.phase === 'ready'
      ? `视口：${s.loaded} 个对象`
      : `视口：${phaseLabel[s.phase] || s.phase}`;
    badge.className = 'v5-badge ' + (s.phase === 'ready' ? 'b-success' : s.failed ? 'b-warning' : 'b-muted');
    $('vpEmpty').style.display = s.loaded > 0 ? 'none' : '';
    $('wbVpWire').dataset.active = String(s.wireframe);
    $('wbVpSpin').dataset.active = String(s.autoRotate);
    // 牙位图谱不随视口加载变化：只有真实单牙产物（含 fdi）才允许标 detected。
    syncObjectSelection();
  },
  onError: ({ id, error }) => {
    // 单个对象失败不影响其他对象，但必须留痕：列表里那一行会标红。
    console.warn('[viewport] 对象加载失败', id, error);
    $('vpStatus').textContent = '视口：部分对象加载失败';
    $('vpStatus').className = 'v5-badge b-warning';
  },
});

$('wbVpReset').onclick = () => wbViewport.resetView();
$('wbVpFit').onclick = () => wbViewport.resetView();
$('wbVpWire').onclick = () => wbViewport.setWireframe(!wbViewport.getState().wireframe);
$('wbVpSpin').onclick = () => wbViewport.setAutoRotate(!wbViewport.getState().autoRotate);
$('wbVpShot').onclick = () => {
  const a = document.createElement('a');
  a.href = wbViewport.screenshot(); a.download = 're0_viewport.png'; a.click();
};
$('wbVpShowAll').onclick = () => {
  wbViewport.getObjectList().forEach(o => wbViewport.setObjectVisible(o.id, true));
  renderObjectList();
};
$('wbVpSelect').onclick = () => {
  const list = wbViewport.getObjectList();
  if (!list.length) return;
  const cur = wbViewport.getState().selectedId;
  const i = list.findIndex(o => o.id === cur);
  wbViewport.selectObject(list[(i + 1) % list.length].id);
};
$('wbVpFocus').onclick = () => {
  const id = wbViewport.getState().selectedId;
  if (id) wbViewport.focusObject(id);
};
window.__v5Viewport = wbViewport;
vpReady = true;

// 深链接：?case=<sample_id> 直接载入该样本的真实产物（供任务中心跳转与验收使用）。
// 只接受 sample_id，不接受路径：产物地址一律由后端 manifest 给出。
const caseParam = new URLSearchParams(location.search).get('case');
if (caseParam) {
  loadSampleViewport(caseParam);
} else if (vpSource) {
  wbViewport.loadManifest(vpSource).catch(e => {
    $('vpStatus').textContent = '视口：加载失败';
    console.error('[viewport]', e);
  });
}

// ── M4-E 启动恢复：消费 /api/v5/startup 真实恢复报告 ──
// 三类状态分流展示（待重新确认 / 执行中断 / 等待输入），
// 只提示、不自动重跑——恢复动作由用户在任务历史页逐个决定。
// 检查失败也如实显示：不因为「横幅难看」就假装检查通过。
async function checkStartupRecovery() {
  const box = $('recoveryBanner');
  if (!box) return;
  let d;
  try {
    const res = await fetch('/api/v5/startup', { cache: 'no-store' });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      box.className = 'rb-error';
      box.hidden = false;
      box.textContent = `启动检查失败（HTTP ${res.status}）${body && body.msg ? '：' + body.msg : ''}。服务可用性未知，产物与任务信息以任务历史页为准。`;
      return;
    }
    d = await res.json();
  } catch (e) {
    box.className = 'rb-error';
    box.hidden = false;
    box.textContent = `启动检查请求失败（${e.message || e}）。未验证恢复状态，不做任何恢复假设。`;
    return;
  }
  const s = (d && d.startup) || {};
  const sum = s.summary || {};
  const total = sum.total || 0;
  if (!d.ok || !s.ok) {
    box.className = 'rb-warn';
    box.hidden = false;
    box.innerHTML = `启动检查有警告：${(s.warnings || []).slice(0, 2).map(escHtml).join('；')}`
      + `　<a href="/v5/pages/tasks.html">查看任务历史 →</a>`;
    return;
  }
  if (total === 0) {
    box.className = 'rb-ok';
    box.hidden = false;
    const rec = s.reconcile || {};
    box.textContent = `启动检查通过：无待恢复任务。磁盘核对 ${rec.checked_samples ?? 0} 个样本（补登记 ${rec.added_samples ?? 0} 样本 / ${rec.added_artifacts ?? 0} 件产物）。`;
    return;
  }
  const chips = [];
  if (sum.needs_reconfirmation) chips.push(`<span class="rb-chip">待重新确认 ${sum.needs_reconfirmation}</span>`);
  if (sum.interrupted) chips.push(`<span class="rb-chip">执行中断 ${sum.interrupted}</span>`);
  if (sum.awaiting_input) chips.push(`<span class="rb-chip">等待输入 ${sum.awaiting_input}</span>`);
  box.className = 'rb-warn';
  box.hidden = false;
  box.innerHTML = `上次会话有未完成任务：${chips.join('')}`
    + `恢复需逐个确认，不会自动重跑。　<a href="/v5/pages/tasks.html">去任务历史处理 →</a>`;
}

function escHtml(s) {
  const d = document.createElement('div'); d.textContent = String(s ?? '');
  return d.innerHTML;
}
checkStartupRecovery();

window.__v5_debug = {
  store, api, renderTeeth, toothCells, countByState, wbViewport,
  loadSampleViewport, renderObjectList, renderQcBadge,
  get currentSampleId() { return currentSampleId; },
}; // 控制台与真实浏览器验收的检查辅助
</script>
</body>
</html>
=======
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>RE.0 V5.0 · 智能工作台</title>
<link rel="stylesheet" href="/v5/css/tokens.css">
<link rel="stylesheet" href="/v5/css/components.css">
<style>
/* ── 布局骨架：顶部导航 / 左浮动菜单 / 主区三列 / 底部三面板 ── */
.wb { display: flex; flex-direction: column; height: 100vh; overflow: hidden; }

/* 顶部三段导航（参考图：白底通栏 ~8%） */
.wb-top { height: 52px; background: var(--surface); display: flex; align-items: center; padding: 0 var(--sp-5); gap: var(--sp-5); border-bottom: 1px solid var(--line); flex-shrink: 0; }
.wb-logo { display: flex; align-items: center; gap: var(--sp-2); }
.wb-logo-mark { width: 30px; height: 30px; border-radius: 8px; background: linear-gradient(135deg, var(--teal), var(--cyan)); color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 13px; }
.wb-logo-name { font-size: var(--fs-lg); font-weight: 800; letter-spacing: .5px; }
.wb-logo-sub { font-size: 11px; color: var(--ink-3); }
.wb-tabs { display: flex; gap: var(--sp-6); margin: 0 auto; }
.wb-tab { font-size: var(--fs-sm); font-weight: 600; color: var(--ink-2); padding: var(--sp-2) 2px; border-bottom: 2px solid transparent; }
.wb-tab.active { color: var(--teal-deep); border-bottom-color: var(--teal); }
.wb-right { display: flex; align-items: center; gap: var(--sp-4); }
.wb-sysdot { display: flex; align-items: center; gap: 6px; font-size: var(--fs-xs); color: var(--ink-2); }
.wb-sysdot i { width: 8px; height: 8px; border-radius: 50%; background: var(--st-success); }
.wb-sysdot i.unknown { background: var(--ink-3); }
.wb-avatar { width: 30px; height: 30px; border-radius: 50%; background: var(--surface-3); display: flex; align-items: center; justify-content: center; font-size: var(--fs-xs); color: var(--ink-2); }

/* 主体区 */
.wb-main { flex: 1; display: flex; padding: var(--sp-4); gap: var(--sp-4); overflow: hidden; }

/* 左浮动菜单（参考图：白卡 ~13%） */
.wb-nav { width: 150px; flex-shrink: 0; background: var(--surface); border-radius: var(--r-xl); box-shadow: var(--shadow-card); padding: var(--sp-4) var(--sp-2); display: flex; flex-direction: column; gap: 2px; }
.wb-nav-item { display: flex; align-items: center; gap: 8px; padding: 9px 12px; border-radius: 999px; font-size: var(--fs-sm); font-weight: 600; color: var(--ink-2); }
.wb-nav-item .ni { font-size: 14px; }
.wb-nav-item.active { background: linear-gradient(135deg, var(--teal), var(--cyan)); color: #fff; }
.wb-nav-foot { margin-top: auto; text-align: center; font-size: 10px; color: var(--ink-3); padding-top: var(--sp-3); }

/* 中央列：影像缩略 + 3D 视口（视觉重心 ~55%） */
.wb-center { flex: 1.6; display: flex; flex-direction: column; gap: var(--sp-3); min-width: 0; }
.wb-viewport-row { flex: 1; display: flex; gap: var(--sp-3); min-height: 0; }
.wb-thumbs { width: 150px; flex-shrink: 0; display: flex; flex-direction: column; gap: var(--sp-3); }
.thumb-card { flex: 1; background: var(--surface); border-radius: var(--r-md); box-shadow: var(--shadow-card); padding: 6px; display: flex; flex-direction: column; }
.thumb-view { flex: 1; border-radius: var(--r-sm); background: linear-gradient(150deg, var(--viewport-bg-1), var(--viewport-bg-2)); position: relative; min-height: 52px; }
.thumb-label { font-size: 10px; color: var(--ink-2); padding: 5px 2px 1px; font-weight: 600; }
/* 3D 主视口 */
.wb-viewport { flex: 1; border-radius: var(--r-lg); background: linear-gradient(150deg, var(--viewport-bg-1) 0%, var(--viewport-bg-2) 100%); position: relative; overflow: hidden; box-shadow: var(--shadow-card); display: flex; align-items: center; justify-content: center; }
.vp-toolbar { position: absolute; top: 10px; left: 50%; transform: translateX(-50%); background: rgba(255,255,255,.92); border-radius: 999px; padding: 6px 14px; display: flex; gap: 12px; font-size: 14px; color: var(--ink-2); }
.vp-tools-r { position: absolute; right: 12px; top: 50%; transform: translateY(-50%); display: flex; flex-direction: column; gap: 8px; }
.vp-tool { width: 34px; height: 34px; border-radius: 50%; background: rgba(255,255,255,.92); display: flex; align-items: center; justify-content: center; font-size: 15px; color: var(--teal-deep); }
.vp-cube { position: absolute; left: 12px; bottom: 12px; width: 42px; height: 42px; }
.vp-status { position: absolute; bottom: 12px; right: 12px; display: flex; gap: 8px; align-items: center; }
.vp-status .v5-badge { background: rgba(255,255,255,.15); backdrop-filter: blur(4px); }
.vp-empty { color: rgba(255,255,255,.75); text-align: center; font-size: var(--fs-sm); max-width: 320px; line-height: 1.7; }
.vp-empty b { color: #fff; font-size: var(--fs-md); display: block; margin-bottom: 6px; }

/* AI 助手列 */
.wb-chat { width: 320px; flex-shrink: 0; background: var(--surface); border-radius: var(--r-lg); box-shadow: var(--shadow-card); display: flex; flex-direction: column; overflow: hidden; position: relative; }
.chat-head { padding: var(--sp-3) var(--sp-4); border-bottom: 1px solid var(--line); display: flex; align-items: center; justify-content: space-between; }
.chat-head-t { font-weight: 800; font-size: var(--fs-md); display: flex; gap: 8px; align-items: center; }
.chat-online { font-size: 10px; color: var(--st-success); background: #ecfdf5; border-radius: 999px; padding: 2px 8px; font-weight: 700; }
.chat-body { flex: 1; overflow-y: auto; padding: var(--sp-4); display: flex; flex-direction: column; gap: var(--sp-3); }
.msg { max-width: 92%; font-size: var(--fs-sm); line-height: 1.6; border-radius: var(--r-md); padding: 9px 12px; white-space: pre-wrap; word-break: break-word; }
.msg.user { align-self: flex-end; background: linear-gradient(135deg, #ccfbf1, #cffafe); color: var(--teal-dark); border-bottom-right-radius: 4px; }
.msg.agent { align-self: flex-start; background: var(--surface-2); border: 1px solid var(--line); border-bottom-left-radius: 4px; }
.msg.agent.err { border-color: #fecaca; background: #fef2f2; color: #b91c1c; }
.msg .m-tag { display: block; font-size: 10px; color: var(--ink-3); margin-bottom: 3px; font-weight: 700; }
/* Plan 卡片 */
.plan-card { align-self: flex-start; width: 95%; background: var(--surface-2); border: 1px solid var(--line-2); border-radius: var(--r-md); padding: var(--sp-3); font-size: var(--fs-xs); }
.plan-card .pc-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; font-weight: 700; font-size: var(--fs-sm); }
.plan-step { display: flex; align-items: center; gap: 7px; padding: 3px 0; color: var(--ink-2); }
.plan-step i { width: 14px; height: 14px; border-radius: 50%; border: 2px solid var(--line-2); flex-shrink: 0; }
.plan-step.s-done i { background: var(--st-success); border-color: var(--st-success); }
.plan-step.s-run i { border-color: var(--st-running); animation: pulse 1s infinite; }
.plan-step.s-fail i { background: var(--st-danger); border-color: var(--st-danger); }
.plan-step.s-wait i { border-color: var(--st-warning); }
@keyframes pulse { 50% { opacity: .4; } }
.chat-chips { padding: 0 var(--sp-4) var(--sp-2); display: flex; flex-wrap: wrap; gap: 6px; }
.chip { font-size: 11px; color: var(--teal-deep); background: #ecfdf5; border-radius: 999px; padding: 4px 10px; font-weight: 600; }
.chip:hover { background: #d1fae5; }
/* 文件附件：拖拽 + 选择（白名单 .obj/.stl/.ply） */
.chat-attach { width: 38px; height: 38px; border-radius: 50%; background: var(--surface-2); border: 1.5px solid var(--line-2); font-size: 15px; flex-shrink: 0; cursor: pointer; transition: border-color .15s, background .15s; }
.chat-attach:hover { border-color: var(--teal); background: #f0fdfa; }
.chat-att-box { padding: 0 var(--sp-4) 0; display: flex; flex-wrap: wrap; gap: 6px; }
.chat-att-box:empty { display: none; }
.att-chip { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; color: var(--teal-deep); background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 999px; padding: 3px 6px 3px 10px; font-weight: 600; max-width: 100%; }
.att-chip .att-name { max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.att-chip .att-x { width: 15px; height: 15px; border-radius: 50%; background: #d1fae5; border: none; color: var(--teal-deep); font-size: 10px; line-height: 15px; text-align: center; cursor: pointer; padding: 0; }
.att-chip.uploading { background: #fffbeb; border-color: #fde68a; color: #92400e; }
.att-chip.failed { background: #fef2f2; border-color: #fecaca; color: #b91c1c; }
.wb-chat.dragover { outline: 2px dashed var(--teal); outline-offset: -6px; border-radius: var(--r-lg); background: rgba(20,184,166,.04); }
.chat-drop-hint { position: absolute; inset: 0; display: none; align-items: center; justify-content: center; background: rgba(240,253,250,.92); color: var(--teal-deep); font-weight: 700; font-size: var(--fs-md); z-index: 5; pointer-events: none; border-radius: inherit; }
.wb-chat.dragover .chat-drop-hint { display: flex; }
.chat-input-row { padding: var(--sp-3) var(--sp-4) var(--sp-4); display: flex; gap: var(--sp-2); }
.chat-input { flex: 1; border: 1.5px solid var(--line-2); border-radius: 999px; padding: 9px 14px; font-size: var(--fs-sm); background: var(--surface-2); }
.chat-input:focus { border-color: var(--teal); }
.chat-send { width: 38px; height: 38px; border-radius: 50%; background: linear-gradient(135deg, var(--teal), var(--cyan)); color: #fff; font-size: 15px; flex-shrink: 0; }
.chat-send[disabled] { opacity: .5; }

/* 底部三面板 */
.wb-bottom { height: 148px; flex-shrink: 0; display: flex; gap: var(--sp-3); padding: 0 var(--sp-4) var(--sp-4); }
.wb-panel { background: var(--surface); border-radius: var(--r-lg); box-shadow: var(--shadow-card); padding: var(--sp-3) var(--sp-4); }
.wb-flow { flex: 1.6; }
.wb-taskinfo { flex: 1; }
.wb-teethmap { flex: .9; }
.panel-title { font-size: var(--fs-xs); font-weight: 800; color: var(--ink-2); margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
/* stepper */
.flow-steps { display: flex; align-items: flex-start; justify-content: space-between; position: relative; }
.flow-steps::before { content: ""; position: absolute; top: 11px; left: 6%; right: 6%; height: 2px; background: var(--line-2); }
.fstep { display: flex; flex-direction: column; align-items: center; gap: 5px; z-index: 1; width: 19%; }
.fstep i { width: 22px; height: 22px; border-radius: 50%; background: var(--surface-3); border: 2px solid var(--line-2); display: flex; align-items: center; justify-content: center; font-size: 10px; font-style: normal; color: var(--ink-3); }
.fstep.done i { background: var(--st-success); border-color: var(--st-success); color: #fff; }
.fstep.cur i { background: var(--teal); border-color: var(--teal); color: #fff; }
.fstep .fl { font-size: 10px; font-weight: 600; color: var(--ink-2); text-align: center; }
.fstep .ft { font-size: 9px; color: var(--ink-3); }
/* 任务信息 */
.task-kv { display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; font-size: 11px; }
.task-kv .k { color: var(--ink-3); }
.task-kv .v { color: var(--ink); font-weight: 600; }
/* 牙位图谱 */
.teeth-row { display: grid; grid-template-columns: repeat(8, 1fr); gap: 4px; }
.tooth { aspect-ratio: 1; border-radius: 5px; background: var(--surface-3); display: flex; align-items: center; justify-content: center; font-size: 9px; font-weight: 700; color: var(--ink-3); border: 1.5px solid transparent; }
.tooth.t-detected { background: #ccfbf1; color: var(--teal-dark); }
.tooth.t-undetected { background: #fef3c7; color: #92400e; }
.tooth.t-unsupported { background: transparent; border: 1.5px dashed var(--st-unsupported); color: var(--st-unsupported); }
.teeth-legend { display: flex; gap: 10px; margin-top: 8px; font-size: 9px; color: var(--ink-3); flex-wrap: wrap; }
.teeth-legend i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 3px; vertical-align: -1px; }

/* ── VISUAL-001 V1：Liquid Glass 画布 + 玻璃主板 + 交互分层 ── */
body{background:var(--bg-page)}
.wb{margin:14px;height:calc(100vh - 28px);border-radius:26px;overflow:hidden;
  border:1.5px solid rgba(255,255,255,.78);
  background:linear-gradient(160deg,rgba(255,255,255,.62),rgba(255,255,255,.30));
  backdrop-filter:blur(26px) saturate(1.4);
  box-shadow:0 30px 80px rgba(31,64,55,.24),inset 0 1px 0 rgba(255,255,255,.9)}
.wb-top{background:rgba(255,255,255,.55);border-bottom:1px solid rgba(255,255,255,.65)}
.wb-tabs{background:var(--n-1);border-radius:12px;padding:4px}
.wb-tab{border-radius:9px;padding:6px 18px}
.wb-tab.active{background:var(--surface);box-shadow:var(--shadow-card);border-bottom-color:transparent;color:var(--teal-deep)}
.wb-nav{background:rgba(255,255,255,.6);border:1px solid rgba(255,255,255,.7)}
.nav-group{font-size:10px;font-weight:800;color:var(--ink-3);letter-spacing:1.1px;padding:10px 12px 3px;
  text-transform:uppercase}
.wb-nav-item:not(.active):hover{background:rgba(255,255,255,.62);color:var(--teal-deep)}
.wb-nav-item{transition:background var(--dur),color var(--dur)}
.wb-chat{background:rgba(255,255,255,.72);border:1px solid rgba(255,255,255,.7)}
.wb-viewport{background:radial-gradient(115% 110% at 50% 0%,var(--vp3) 0%,var(--vp2) 58%,var(--vp1) 100%);
  border:1px solid rgba(255,255,255,.10);box-shadow:0 18px 44px rgba(6,32,28,.35)}
.vp-toolbar{background:rgba(6,32,28,.62);backdrop-filter:blur(12px);border:1px solid rgba(255,255,255,.14);
  border-radius:14px;padding:5px}
.vp-toolbar span{width:34px;height:32px;display:flex;align-items:center;justify-content:center;border-radius:9px;
  color:rgba(234,244,240,.72);font-size:14px}
.vp-toolbar span:first-child{background:rgba(45,212,191,.26);color:#6ee7b7;box-shadow:inset 0 0 0 1px rgba(94,234,212,.45)}
.vp-tool{background:rgba(6,32,28,.6);backdrop-filter:blur(10px);border:1px solid rgba(255,255,255,.14);color:rgba(234,244,240,.75)}
.vp-corner{position:absolute;width:18px;height:18px;border:2px solid rgba(94,234,212,.42);z-index:3}
.vp-corner.c1{top:10px;left:10px;border-right:none;border-bottom:none;border-radius:6px 0 0 0}
.vp-corner.c2{top:10px;right:10px;border-left:none;border-bottom:none;border-radius:0 6px 0 0}
.vp-corner.c3{bottom:10px;left:10px;border-right:none;border-top:none;border-radius:0 0 0 6px}
.vp-corner.c4{bottom:10px;right:10px;border-left:none;border-top:none;border-radius:0 0 6px 0}
.vp-meta{position:absolute;top:14px;left:38px;color:rgba(234,244,240,.82);font-size:11px;line-height:1.7;z-index:3}
.vp-meta b{color:#fff;font-size:12.5px}
.vp-status .v5-badge{background:rgba(6,32,28,.62);backdrop-filter:blur(10px);border:1px solid rgba(255,255,255,.14);
  color:rgba(234,244,240,.85)}
.vp-status .v5-badge.b-muted{color:rgba(234,244,240,.75)}
.wb-bottom .wb-panel{background:rgba(255,255,255,.62);border:1px solid rgba(255,255,255,.7);backdrop-filter:blur(12px)}
.vp-empty b{color:#fff;font-size:15px}
/* 响应式（计划书 11.1：常见桌面窗口布局正常） */
@media (max-width: 1180px) {
  .wb-thumbs { display: none; }
  .wb-chat { width: 280px; }
}
@media (max-width: 960px) {
  .wb-nav { display: none; }
  .wb-tabs { gap: var(--sp-3); }
  .wb-bottom { height: auto; flex-wrap: wrap; }
  .wb-panel { min-width: 46%; }
}
</style>
</head>
<body>
<div class="wb">

  <!-- A. 全局导航（顶部三段） -->
  <header class="wb-top">
    <div class="wb-logo">
      <div class="wb-logo-mark">RE</div>
      <div><div class="wb-logo-name">RE.0</div><div class="wb-logo-sub">AI-Powered Medical Imaging Workstation</div></div>
    </div>
    <nav class="wb-tabs">
      <span class="wb-tab active">工作台</span>
      <a class="wb-tab" href="/v5/pages/tasks.html">任务中心</a>
      <a class="wb-tab" href="/v5/pages/viewer.html">三维工作区</a>
      <a class="wb-tab" href="/v5/pages/settings.html">设置</a>
    </nav>
    <div class="wb-right">
      <span class="wb-sysdot"><i id="sysDot" class="unknown"></i><span id="sysText">检测中…</span></span>
      <div class="wb-avatar">Dr.</div>
    </div>
  </header>

  <div class="wb-main">
    <!-- 左浮动菜单 -->
    <aside class="wb-nav">
      <div class="nav-group">工作区</div>
      <span class="wb-nav-item active"><span class="ni">🗂</span>病例管理</span>
      <a class="wb-nav-item" href="/v5/pages/viewer.html"><span class="ni">🧊</span>三维分析</a>
      <div class="nav-group">智能</div>
      <span class="wb-nav-item"><span class="ni">🤖</span>AI 助手</span>
      <div class="nav-group">流程</div>
      <a class="wb-nav-item" href="/v5/pages/tasks.html"><span class="ni">📋</span>任务中心</a>
      <span class="wb-nav-item"><span class="ni">✅</span>QC 质控</span>
      <span class="wb-nav-item"><span class="ni">📤</span>导出管理</span>
      <a class="wb-nav-item" href="/v5/pages/settings.html"><span class="ni">⚙️</span>系统设置</a>
      <a class="wb-nav-item" href="/v5/pages/character.html" style="text-decoration:none">
      <span class="ni">🎭</span> Character 工作台</a>
    <a class="wb-nav-item" href="/v5/pages/settings.html" style="text-decoration:none">
      <span class="ni">⚙️</span> 设置</a>
    <div class="wb-nav-foot">RE.0 v5.0<br>专业·智能·可信</div>
    </aside>

    <!-- 中央列：影像缩略 + 3D 视口 -->
    <section class="wb-center">
      <div class="wb-viewport-row">
        <div class="wb-thumbs">
          <div class="thumb-card"><div class="thumb-view"></div><div class="thumb-label">输入模型</div></div>
          <div class="thumb-card"><div class="thumb-view"></div><div class="thumb-label">分割结果</div></div>
          <div class="thumb-card"><div class="thumb-view"></div><div class="thumb-label">QC 概览</div></div>
        </div>
        <div class="wb-viewport" id="viewport">
          <div class="vp-toolbar"><span>🖐</span><span>⟳</span><span>🔍</span><span>📏</span><span>💡</span><span>⬇</span></div>
          <div class="vp-tools-r">
            <div class="vp-tool">👁</div><div class="vp-tool">🦷</div><div class="vp-tool">🎯</div><div class="vp-tool">▦</div><div class="vp-tool">⤢</div>
          </div>
          <svg class="vp-cube" viewBox="0 0 42 42"><polygon points="21,4 38,13 21,22 4,13" fill="#0d9488" opacity=".85"/><polygon points="4,13 21,22 21,40 4,31" fill="#14b8a6" opacity=".65"/><polygon points="38,13 38,31 21,40 21,22" fill="#06b6d4" opacity=".7"/><text x="21" y="17" text-anchor="middle" font-size="8" fill="#fff" font-weight="700">A</text></svg>
          <div class="vp-empty" id="vpEmpty">
            <b>三维视口容器已就绪</b>
            <span class="v5-devtag">开发状态 · Three.js 视口阶段 3 接入</span><br><br>
            当前阶段提供布局容器与交互框架；<br>真实病例模型加载、旋转缩放与牙位聚焦<br>将在阶段 3（医学工具与三维影像）接通。
          </div>
          <div class="vp-corner c1"></div><div class="vp-corner c2"></div>
          <div class="vp-corner c3"></div><div class="vp-corner c4"></div>
          <div class="vp-meta"><b>未选择病例</b><br>上传 .obj / .stl / .ply 或从病例管理选择</div>
          <div class="vp-status"><span class="v5-badge b-muted">视口：待接入</span></div>
        </div>
      </div>
    </section>

    <!-- AI 助手列 -->
    <aside class="wb-chat">
      <div class="chat-head">
        <div class="chat-head-t">🤖 AI 助手</div>
        <span class="chat-online" id="chatOnline">● 连接检测中</span>
      </div>
      <div class="chat-body" id="chatBody">
        <div class="msg agent">您好！我是 RE.0 智能助手 🦷<br>可以通过自然语言交办任务，例如：<br>「这个病例的下颌牙齿分割并检查质量」</div>
      </div>
      <div class="chat-chips">
        <span class="chip" data-fill="这个病例的下颌牙齿分割并检查质量">分割+质检</span>
        <span class="chip" data-fill="查看病例信息">病例信息</span>
        <span class="chip" data-fill="判断上颌还是下颌">判颌</span>
        <span class="chip" data-fill="检查病例质量">质量检查</span>
      </div>
      <div class="chat-att-box" id="chatAttBox"></div>
      <div class="chat-input-row">
        <button class="chat-attach" id="chatAttach" title="选择文件（.obj / .stl / .ply）">📎</button>
        <input class="chat-input" id="chatInput" placeholder="输入目标，或拖入病例文件，交给 Agent 执行…" maxlength="4000">
        <button class="chat-send" id="chatSend" title="发送">➤</button>
        <input type="file" id="chatFileInput" multiple accept=".obj,.stl,.ply" hidden>
      </div>
      <div class="chat-drop-hint">📂 松开以添加病例文件（.obj / .stl / .ply）</div>
    </aside>
  </div>

  <!-- 底部三面板 -->
  <footer class="wb-bottom">
    <div class="wb-panel wb-flow">
      <div class="panel-title">工作流程 <span id="flowPlanTag" class="v5-badge b-muted">Plan 待生成</span></div>
      <div class="flow-steps" id="flowSteps">
        <div class="fstep"><i>1</i><span class="fl">导入影像</span><span class="ft">待执行</span></div>
        <div class="fstep"><i>2</i><span class="fl">智能分割</span><span class="ft">待执行</span></div>
        <div class="fstep"><i>3</i><span class="fl">质量检查</span><span class="ft">待执行</span></div>
        <div class="fstep"><i>4</i><span class="fl">分析报告</span><span class="ft">待执行</span></div>
        <div class="fstep"><i>5</i><span class="fl">导出结果</span><span class="ft">待执行</span></div>
      </div>
    </div>
    <div class="wb-panel wb-taskinfo">
      <div class="panel-title">任务信息 <span id="taskBadge" class="v5-badge b-muted">空闲</span></div>
      <div class="task-kv">
        <span class="k">任务 ID</span><span class="v" id="kvTaskId">—</span>
        <span class="k">Plan 版本</span><span class="v" id="kvPlanV">—</span>
        <span class="k">当前病例</span><span class="v" id="kvCase">未选择</span>
        <span class="k">步骤进度</span><span class="v" id="kvSteps">—</span>
      </div>
    </div>
    <div class="wb-panel wb-teethmap">
      <div class="panel-title">牙位图谱 <span class="v5-devtag">设计语义 · 阶段 3 接真实 QC</span></div>
      <div class="teeth-row" id="teethRow"></div>
      <div class="teeth-legend">
        <span><i style="background:#ccfbf1"></i>已分割</span>
        <span><i style="background:#fef3c7"></i>未检出/待复核</span>
        <span><i style="border:1.5px dashed #a78bfa"></i>不支持</span>
      </div>
    </div>
  </footer>
</div>

<div class="v5-mock-banner">V5 工作站 · 阶段 1 首屏 · 3D 视口与工具执行为开发状态（未冒充真实能力）</div>

<script type="module">
import { api, newClientMsgId, newSessionId } from '/v5/js/api_client.js';
import { store, subscribe, toast, startPolling } from '/v5/js/store.js';
import { taskState, stepState, FEATURE_FLAGS } from '/v5/js/states.js';

const $ = id => document.getElementById(id);
const chatBody = $('chatBody'), input = $('chatInput'), sendBtn = $('chatSend');

// ── 会话恢复（api_contract_final：sessions → messages → active tasks） ──
store.sessionId = sessionStorage.getItem('v5_session') || newSessionId();
sessionStorage.setItem('v5_session', store.sessionId);

async function restoreSession() {
  try {
    const d = await api.messages(store.sessionId);
    d.messages.forEach(m => appendMsg(m.role === 'user' ? 'user' : 'agent', m.content, m.message_type, m.metadata, false));
    chatBody.scrollTop = chatBody.scrollHeight;
  } catch { /* 新会话无历史 */ }
}

// ── 健康探测（六层分离；GPU not_monitored 如实展示） ──
async function checkHealth() {
  try {
    const d = await api.health();
    const core = d.layers.agent_core?.status === 'ok';
    $('sysDot').className = core ? '' : 'unknown';
    $('sysText').textContent = core ? '系统正常' : '部分功能降级';
    $('chatOnline').textContent = core ? '● 在线' : '● 降级';
    store.health = d;
  } catch {
    $('sysDot').className = 'unknown';
    $('sysText').textContent = '服务不可达';
    $('chatOnline').textContent = '● 离线';
  }
}

// ── Agent 对话（真实 /api/v5/chat；client_msg_id 幂等；支持文件附件） ──
let sending = false;
let pendingFiles = [];   // 待发送附件：{file, chip}
const ALLOWED_EXT = ['.obj', '.stl', '.ply'];

function addFiles(fileList) {
  const box = $('chatAttBox');
  for (const f of fileList) {
    const ext = '.' + (f.name.split('.').pop() || '').toLowerCase();
    if (!ALLOWED_EXT.includes(ext)) {
      toast(`不支持的文件格式：${f.name}（仅 .obj / .stl / .ply）`, true);
      continue;
    }
    if (pendingFiles.some(p => p.file === f)) continue;
    const chip = document.createElement('span');
    chip.className = 'att-chip';
    chip.innerHTML = `<span class="att-name">📎 ${f.name}</span><button class="att-x" title="移除">✕</button>`;
    chip.querySelector('.att-x').onclick = () => {
      pendingFiles = pendingFiles.filter(p => p.file !== f);
      chip.remove();
    };
    $('chatAttBox').appendChild(chip);
    pendingFiles.push({ file: f, chip });
  }
}

async function uploadPending() {
  // 批量上传 → file_ids；全部失败则抛错中止发送，部分失败以真实结果继续
  const toUpload = pendingFiles.filter(p => !p.fileId);
  if (!toUpload.length) return pendingFiles.map(p => p.fileId);
  toUpload.forEach(p => p.chip.classList.add('uploading'));
  try {
    const d = await api.uploadFiles(store.sessionId, toUpload.map(p => p.file));
    for (const p of toUpload) {
      const hit = (d.files || []).find(x => x.original_filename === p.file.name);
      if (hit) { p.fileId = hit.file_id; p.chip.classList.remove('uploading'); }
      else { p.chip.classList.remove('uploading'); p.chip.classList.add('failed'); }
    }
    const okIds = pendingFiles.filter(p => p.fileId).map(p => p.fileId);
    if (!okIds.length) throw { code: 'UPLOAD_FAILED', message: '文件上传失败，请重试' };
    return okIds;
  } catch (e) {
    toUpload.forEach(p => { p.chip.classList.remove('uploading'); p.chip.classList.add('failed'); });
    throw e.code ? e : { code: 'UPLOAD_FAILED', message: e.message || '文件上传失败' };
  }
}

async function sendMessage() {
  const text = input.value.trim();
  if ((!text && !pendingFiles.length) || sending) return;
  sending = true; sendBtn.disabled = true;
  const displayText = text || `📎 已上传 ${pendingFiles.length} 个病例文件，请检查并给出建议`;
  appendMsg('user', displayText + (pendingFiles.length
    ? '\n' + pendingFiles.map(p => `📎 ${p.file.name}`).join('\n') : ''));
  input.value = '';
  const cmid = newClientMsgId();
  try {
    let fileIds = [];
    if (pendingFiles.length) fileIds = await uploadPending();
    const d = await api.chat({ sessionId: store.sessionId, message: text, clientMsgId: cmid, fileIds });
    clearAttachments();
    handleAgentReply(d);
  } catch (e) {
    appendMsg('agent', e.message || '请求失败', 'error');
    toast(e.message || '请求失败', true);
  } finally {
    sending = false; sendBtn.disabled = false; input.focus();
  }
}

function clearAttachments() {
  pendingFiles.forEach(p => p.chip.remove());
  pendingFiles = [];
}

let pendingConfirmation = null;   // B005-R02：服务端下发的待确认凭据

function handleAgentReply(d) {
  if (!d.ok) { appendMsg('agent', d.error_message || '请求失败', 'error'); return; }
  // B005-R02：凭据随 waiting 响应下发；_map_answer 将 waiting_confirmation
  // 映射为契约 type 'plan'——两种类型都识别，凭据在 data.confirmation
  pendingConfirmation = (d.data?.confirmation &&
    (d.type === 'waiting_confirmation' || d.type === 'plan'))
    ? d.data.confirmation : null;
  appendMsg('agent', d.message?.text || '', d.type, d.plan);
  if (d.plan) {
    store.lastPlan = d.plan;
    store.lastTaskId = d.task_id || store.lastTaskId;
    renderPlan(d.plan, d.task_id, d.task_status);
  }
}

function appendMsg(role, text, type, meta = {}, scroll = true) {
  const el = document.createElement('div');
  el.className = 'msg ' + role + (type === 'error' ? ' err' : '');
  el.textContent = text;
  chatBody.appendChild(el);
  if (scroll) chatBody.scrollTop = chatBody.scrollHeight;
}

function renderPlan(plan, taskId, taskStatus) {
  // 任务信息卡
  $('kvTaskId').textContent = taskId || '—';
  $('kvPlanV').textContent = `v${plan.version || plan.plan_version || 1}`;
  $('kvCase').textContent = store.currentCase || '（随任务确定）';
  const steps = plan.steps || [];
  const done = steps.filter(s => s.status === 'succeeded').length;
  $('kvSteps').textContent = `${done}/${steps.length} 步`;
  const st = taskState(taskStatus);
  $('taskBadge').className = 'v5-badge ' + st.cls;
  $('taskBadge').textContent = st.label;
  // 工作流程 stepper
  $('flowPlanTag').className = 'v5-badge ' + st.cls;
  $('flowPlanTag').textContent = `Plan v${plan.version || plan.plan_version || 1} · ${steps.length} 步`;
  const flow = $('flowSteps');
  flow.querySelectorAll('.fstep').forEach((f, i) => {
    const s = steps[i];
    f.className = 'fstep' + (s ? (s.status === 'succeeded' ? ' done' : s.status === 'running' ? ' cur' : '') : '');
    f.querySelector('.ft').textContent = s ? stepState(s.status) : (steps.length ? '—' : '待执行');
  });
  // 确认门禁（WAITING_CONFIRMATION 才渲染；B005-R02：必须持有服务端凭据）
  const canConfirm = taskStatus === 'WAITING_CONFIRMATION';
  const waitStep = steps.find(s => s.status === 'needs_confirmation');
  const hasCredential = !!(pendingConfirmation && waitStep
    && pendingConfirmation.step_id === waitStep.step_id
    && (!pendingConfirmation.plan_id || pendingConfirmation.plan_id === store.lastPlan?.plan_id));
  document.querySelectorAll('.plan-confirm-row').forEach(e => e.remove());
  if (canConfirm && waitStep) {
    const row = document.createElement('div');
    row.className = 'plan-confirm-row';
    row.style.cssText = 'display:flex;gap:6px;margin-top:8px;';
    row.innerHTML = `<button class="v5-btn v5-btn-primary" data-step="${waitStep.step_id}" style="flex:1"${hasCredential ? '' : ' disabled title="等待确认凭据下发"'}>✓ 确认执行 ${waitStep.step_id}</button>
                     <button class="v5-btn v5-btn-danger" data-act="reject">✕ 拒绝</button>`;
    row.querySelector('[data-step]').onclick = e => confirmStep(e.target.dataset.step);
    row.querySelector('[data-act="reject"]').onclick = () => rejectPlan();
    chatBody.appendChild(row);
    chatBody.scrollTop = chatBody.scrollHeight;
  }
}

async function confirmStep(stepId) {
  try {
    // B005-R02：确认必须携带服务端签发的一次性凭据（waiting_confirmation
    // 响应 data.confirmation 中下发）；无凭据时按钮已被渲染层禁用
    const token = (pendingConfirmation && pendingConfirmation.step_id === stepId)
      ? pendingConfirmation.token : '';
    if (!token) { toast('确认凭据缺失，请等待新凭据下发后重试', true); return; }
    const d = await api.chat({ sessionId: store.sessionId, message: `确认步骤 ${stepId}`, action: 'confirm', confirmationToken: token, clientMsgId: newClientMsgId() });
    pendingConfirmation = null;
    handleAgentReply(d);
    if (d.task_id) pollTaskStatus(d.task_id);
  } catch (e) { toast(e.message, true); }
}
async function rejectPlan() {
  try {
    const d = await api.chat({ sessionId: store.sessionId, message: '拒绝该计划', action: 'reject', clientMsgId: newClientMsgId() });
    appendMsg('agent', d.message?.text || '已拒绝该计划');
    document.querySelectorAll('.plan-confirm-row').forEach(e => e.remove());
    $('taskBadge').className = 'v5-badge b-muted'; $('taskBadge').textContent = '空闲';
  } catch (e) { toast(e.message, true); }
}
function pollTaskStatus(taskId) {
  startPolling('task:' + taskId, async () => {
    const t = await api.task(taskId);
    const task = t.task || t;
    const st = taskState(task.status);
    $('taskBadge').className = 'v5-badge ' + st.cls;
    $('taskBadge').textContent = st.label;
    if (['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(task.status)) {
      import('/v5/js/store.js').then(m => m.stopPolling('task:' + taskId));
      appendMsg('agent', `任务 ${taskId} 状态：${st.label}`);
    }
  }, 2000);
}

// 牙位图谱（示意网格：FDI 11-17/21-27 上颌；31-37/41-47 下颌；38/48 虚线不支持）
function renderTeeth() {
  const up = [11,12,13,14,15,16,17,'',21,22,23,24,25,26,27,''];
  const row = $('teethRow');
  row.innerHTML = '';
  up.forEach(t => {
    const d = document.createElement('div');
    if (t === '') { d.className = 'tooth'; d.style.visibility = 'hidden'; }
    else if ([18,28,38,48].includes(t)) d.className = 'tooth t-unsupported';
    else d.className = 'tooth t-detected';
    d.textContent = t || '';
    d.title = t ? `FDI ${t}` : '';
    row.appendChild(d);
  });
}

// 事件绑定
sendBtn.onclick = sendMessage;
input.addEventListener('keydown', e => { if (e.key === 'Enter') sendMessage(); });
document.querySelectorAll('.chip').forEach(c => c.onclick = () => { input.value = c.dataset.fill; input.focus(); });

// 文件附件：选择按钮 + 整列拖拽（白名单 .obj/.stl/.ply）
const chatAside = document.querySelector('.wb-chat');
$('chatAttach').onclick = () => $('chatFileInput').click();
$('chatFileInput').addEventListener('change', e => {
  addFiles([...e.target.files]); e.target.value = '';
});
['dragenter', 'dragover'].forEach(ev => chatAside.addEventListener(ev, e => {
  e.preventDefault(); chatAside.classList.add('dragover');
}));
['dragleave', 'drop'].forEach(ev => chatAside.addEventListener(ev, e => {
  e.preventDefault();
  if (ev === 'dragleave' && chatAside.contains(e.relatedTarget)) return;
  chatAside.classList.remove('dragover');
  if (ev === 'drop' && e.dataTransfer?.files?.length) addFiles([...e.dataTransfer.files]);
}));
window.addEventListener('dragover', e => e.preventDefault());
window.addEventListener('drop', e => e.preventDefault());

// 启动
restoreSession();
checkHealth();
renderTeeth();
startPolling('health', checkHealth, 30000);
window.__v5_debug = { store, api }; // 控制台检查辅助
</script>

<!-- ── 全局 Character 组件（CHAR-AUTO-002.1；状态源 /api/v5/character） ── -->
<link rel="stylesheet" href="/v5/css/character.css">
<div class="char-widget" id="charWidget" style="display:none">
  <div class="char-widget-card">
    <button class="char-widget-hide" id="cwHide">✕</button>
    <div class="row"><span>状态</span><b id="gwState">—</b></div>
    <div class="row"><span>当前任务</span><b id="gwTask">—</b></div>
    <div class="row"><span>当前工具</span><b id="gwTool">—</b></div>
    <div class="row"><span>任务状态</span><b id="gwTaskStatus">—</b></div>
    <div class="row"><span>桌宠</span><b id="gwPet">—</b></div>
    <div class="msg" id="gwMsg">正在获取角色状态…</div>
    <a class="goto" href="/v5/pages/character.html">打开 Character 工作台 →</a>
  </div>
  <div class="char-widget-pill" id="cwPill">
    <div class="char-glyph" id="gwGlyphWrap"><span class="glyph-anim" id="gwGlyph">😊</span><span class="dot" id="gwDot" style="background:#8aa39a"></span></div>
    <div class="char-pill-text">
      <span class="char-pill-state" id="gwState2">空闲</span>
      <span class="char-pill-sub" id="gwSub">Agent 状态同步中…</span>
    </div>
  </div>
</div>
<script type="module" src="/v5/js/character_widget.js"></script>

</body>
</html>
>>>>>>> main
