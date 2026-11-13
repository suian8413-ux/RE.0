<<<<<<< HEAD
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>RE.0 V5.0 · 医学影像 AI 智能工作站</title>
<link rel="stylesheet" href="/v5/css/tokens.css">
<link rel="stylesheet" href="/v5/css/components.css">
<style>
body { display: flex; align-items: center; justify-content: center; min-height: 100vh; }
.hero { text-align: center; max-width: 860px; padding: var(--sp-8) var(--sp-6); }
.hero-badge { display: inline-block; font-size: var(--fs-xs); font-weight: 700; color: var(--teal-dark); background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 999px; padding: 4px 14px; margin-bottom: var(--sp-4); }
.hero h1 { font-size: 40px; font-weight: 800; letter-spacing: 1px; }
.hero h1 span { background: linear-gradient(135deg, var(--teal), var(--cyan)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.hero p { color: var(--ink-2); font-size: var(--fs-md); margin: var(--sp-3) 0 var(--sp-6); }
.entry-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: var(--sp-4); text-align: left; }
.entry { background: var(--surface); border-radius: var(--r-xl); box-shadow: var(--shadow-card); padding: var(--sp-5); display: flex; gap: var(--sp-3); align-items: flex-start; transition: transform .15s, box-shadow .15s; }
.entry:hover { transform: translateY(-2px); box-shadow: var(--shadow-float); }
.entry .ico { width: 44px; height: 44px; border-radius: var(--r-md); background: linear-gradient(135deg, #ccfbf1, #cffafe); display: flex; align-items: center; justify-content: center; font-size: 22px; flex-shrink: 0; }
.entry .t { font-weight: 800; font-size: var(--fs-lg); margin-bottom: 4px; }
.entry .d { font-size: var(--fs-sm); color: var(--ink-2); line-height: 1.6; }
.entry .st { font-size: 11px; color: var(--ink-3); margin-top: 6px; display: flex; gap: 8px; flex-wrap: wrap; }
.foot { margin-top: var(--sp-6); font-size: var(--fs-xs); color: var(--ink-3); }
@media (max-width: 760px) { .entry-grid { grid-template-columns: 1fr; } .hero h1 { font-size: 30px; } }
</style>
</head>
<body>
<div class="hero">
  <span class="hero-badge">RE.0 V5.0 · 阶段 1 首屏</span>
  <h1>医学影像 <span>AI 智能工作站</span></h1>
  <p>Agent-first · 3D Medical Imaging · Professional Segmentation<br>一个工作站，两种工作模式，共享病例、任务、工具、产物与三维视口。</p>
  <div class="entry-grid">
    <a class="entry" href="/v5/pages/workbench.html">
      <div class="ico">🤖</div>
      <div><div class="t">智能工作台</div><div class="d">Agent 对话、任务规划、确认门禁、动态执行</div>
        <div class="st"><span class="v5-badge b-success">阶段 1 可用</span><span class="v5-badge b-neutral">对话真实接入</span></div></div>
    </a>
    <div class="entry" style="cursor:default">
      <div class="ico">🔬</div>
      <div><div class="t">快速分割</div><div class="d">专业分割工作流，不经过 Agent 直接执行</div>
        <div class="st"><span class="v5-badge b-warning">阶段 3 接入</span></div></div>
    </div>
    <a class="entry" href="/v5/pages/viewer.html">
      <div class="ico">🧊</div>
      <div><div class="t">三维影像工作区</div><div class="d">真实模型加载、旋转缩放平移、多对象选择与聚焦</div>
        <div class="st"><span class="v5-badge b-success">三维视口可用</span><span class="v5-badge b-neutral">影像数据待后端接入</span></div></div>
    </a>
    <a class="entry" href="/v5/pages/tasks.html">
      <div class="ico">📋</div>
      <div><div class="t">任务与产物中心</div><div class="d">任务、Plan、Step、事件时间线、QC 与产物</div>
        <div class="st"><span class="v5-badge b-neutral">阶段 2 逐步可用</span></div></div>
    </a>
  </div>
  <div class="foot">RE.0 v5.0 · 专业·智能·可信 · 旧版查看器保留入口：<a href="/viewer">/viewer</a></div>
</div>
</body>
</html>
=======
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>RE.0 V5.0 · 医学影像 AI 智能工作站</title>
<link rel="stylesheet" href="/v5/css/tokens.css">
<link rel="stylesheet" href="/v5/css/components.css">
<style>
body { display: flex; align-items: center; justify-content: center; min-height: 100vh; }
.hero { text-align: center; max-width: 860px; padding: var(--sp-8) var(--sp-6); }
.hero-badge { display: inline-block; font-size: var(--fs-xs); font-weight: 700; color: var(--teal-dark); background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 999px; padding: 4px 14px; margin-bottom: var(--sp-4); }
.hero h1 { font-size: 40px; font-weight: 800; letter-spacing: 1px; }
.hero h1 span { background: linear-gradient(135deg, var(--teal), var(--cyan)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.hero p { color: var(--ink-2); font-size: var(--fs-md); margin: var(--sp-3) 0 var(--sp-6); }
.entry-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: var(--sp-4); text-align: left; }
.entry { background: var(--surface); border-radius: var(--r-xl); box-shadow: var(--shadow-card); padding: var(--sp-5); display: flex; gap: var(--sp-3); align-items: flex-start; transition: transform .15s, box-shadow .15s; }
.entry:hover { transform: translateY(-2px); box-shadow: var(--shadow-float); }
.entry .ico { width: 44px; height: 44px; border-radius: var(--r-md); background: linear-gradient(135deg, #ccfbf1, #cffafe); display: flex; align-items: center; justify-content: center; font-size: 22px; flex-shrink: 0; }
.entry .t { font-weight: 800; font-size: var(--fs-lg); margin-bottom: 4px; }
.entry .d { font-size: var(--fs-sm); color: var(--ink-2); line-height: 1.6; }
.entry .st { font-size: 11px; color: var(--ink-3); margin-top: 6px; display: flex; gap: 8px; flex-wrap: wrap; }
.foot { margin-top: var(--sp-6); font-size: var(--fs-xs); color: var(--ink-3); }
@media (max-width: 760px) { .entry-grid { grid-template-columns: 1fr; } .hero h1 { font-size: 30px; } }
</style>
</head>
<body>
<div class="hero">
  <span class="hero-badge">RE.0 V5.0 · 阶段 1 首屏</span>
  <h1>医学影像 <span>AI 智能工作站</span></h1>
  <p>Agent-first · 3D Medical Imaging · Professional Segmentation<br>一个工作站，两种工作模式，共享病例、任务、工具、产物与三维视口。</p>
  <div class="entry-grid">
    <a class="entry" href="/v5/pages/workbench.html">
      <div class="ico">🤖</div>
      <div><div class="t">智能工作台</div><div class="d">Agent 对话、任务规划、确认门禁、动态执行</div>
        <div class="st"><span class="v5-badge b-success">阶段 1 可用</span><span class="v5-badge b-neutral">对话真实接入</span></div></div>
    </a>
    <div class="entry" style="cursor:default">
      <div class="ico">🔬</div>
      <div><div class="t">快速分割</div><div class="d">专业分割工作流，不经过 Agent 直接执行</div>
        <div class="st"><span class="v5-badge b-warning">阶段 3 接入</span></div></div>
    </div>
    <div class="entry" style="cursor:default">
      <div class="ico">🧊</div>
      <div><div class="t">三维影像工作区</div><div class="d">真实病例、模型交互、牙位查看</div>
        <div class="st"><span class="v5-badge b-warning">阶段 3 接入</span></div></div>
    </div>
    <a class="entry" href="/v5/pages/tasks.html">
      <div class="ico">📋</div>
      <div><div class="t">任务与产物中心</div><div class="d">任务、Plan、Step、事件时间线、QC 与产物</div>
        <div class="st"><span class="v5-badge b-neutral">阶段 2 逐步可用</span></div></div>
    </a>
    <a class="entry" href="/v5/pages/character.html">
      <div class="ico">🎭</div>
      <div><div class="t">Character 工作台</div><div class="d">Agent 状态、工具监控、事件时间线、桌宠联动与测试诊断</div>
        <div class="st"><span class="v5-badge b-success">2.1 可用</span><span class="v5-badge b-neutral">全局角色组件已就绪</span></div></div>
    </a>
  </div>
  <div class="foot">RE.0 v5.0 · 专业·智能·可信 · 旧版查看器保留入口：<a href="/viewer">/viewer</a></div>
</div>
</body>
</html>
>>>>>>> main
