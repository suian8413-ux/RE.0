// 生成 state-badges.html（研究用静态 Harness）
//
// 设计约束（R3-D03 = A 静态 Harness、R3-D04 = 不启 8032）：
//   1. 不启动任何 HTTP 服务 → 必须能 `file://` 直接打开；
//   2. `file://` 下 ES module 会被 CORS 拦（origin=null），所以不 import，
//      而是把**真实源码逐字节内联**进 <script type="module">；
//   3. 内联不靠手抄：本脚本 readFileSync 真实文件后原样嵌入，
//      并写入 sha256，测试 T17/T18 会逐字节比对，源码一改就必须重新生成。
//
// 运行：node research/agent_upgrade_v5/batch006/round4/harness/build_state_badges.mjs
// 产物：D:/RE.0_v5_impl/src/ui/v5/pages/state-badges.html

import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const IMPL = process.env.RE0_IMPL_ROOT || 'D:/RE.0_v5_impl';
const STATES_JS = path.join(IMPL, 'src/ui/v5/js/states.js');
const WORKBENCH = path.join(IMPL, 'src/ui/v5/pages/workbench.html');
const OUT = path.join(IMPL, 'src/ui/v5/pages/state-badges.html');

const statesSrc = fs.readFileSync(STATES_JS, 'utf8');
const workbenchSrc = fs.readFileSync(WORKBENCH, 'utf8');

const sha = (s) => crypto.createHash('sha256').update(s, 'utf8').digest('hex');

// 从真实 workbench.html 提取 canConfirm 表达式（与 Node 测试同一正则）
const m = workbenchSrc.match(/const\s+canConfirm\s*=\s*([^;]+);/);
if (!m) {
  console.error('FATAL: 无法从 workbench.html 提取 canConfirm 表达式');
  process.exit(1);
}
const canConfirmExpr = m[1].trim();

const statesSha = sha(statesSrc);
const exprSha = sha(canConfirmExpr);

const html = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>RESEARCH HARNESS — 状态徽标（非产品 UI）</title>
<link rel="stylesheet" href="../css/tokens.css">
<link rel="stylesheet" href="../css/components.css">
<style>
  body { padding: 20px 24px 40px; }
  .harness-banner {
    background: #fef3c7; color: #92400e; border: 2px dashed #f59e0b;
    border-radius: 8px; padding: 10px 14px; margin-bottom: 14px;
    font-size: 13px; font-weight: 700; line-height: 1.7;
  }
  .harness-banner code { font-size: 12px; background: #fff7e6; padding: 1px 5px; border-radius: 3px; }
  table { border-collapse: collapse; width: 100%; font-size: 13px; background: #fff; }
  th, td { border: 1px solid #e5e7eb; padding: 7px 9px; text-align: left; vertical-align: middle; }
  th { background: #f9fafb; font-weight: 700; color: #374151; }
  td.mono { font-family: ui-monospace, Consolas, monospace; font-size: 12px; color: #374151; }
  tr.row-hit td { background: #fffdf5; }
  .yes { color: #b45309; font-weight: 700; }
  .no  { color: #6b7280; }
  h1 { font-size: 17px; margin-bottom: 4px; }
  .sub { font-size: 12px; color: #6b7280; margin-bottom: 16px; }
  .note { font-size: 12px; color: #6b7280; margin-top: 14px; line-height: 1.8; }
</style>
</head>
<body>

<div class="harness-banner">
  RESEARCH HARNESS — NOT PRODUCT UI<br>
  本页仅用于验证 <code>src/ui/v5/js/states.js</code> 的状态映射与门禁表达式在真实浏览器中的呈现。<br>
  本页不是工作台，不进产品导航，<b>截图不得作为"真实工作台已集成或已验收"的证据</b>。
</div>

<h1>状态徽标渲染核对</h1>
<div class="sub">
  数据源：真实 <code>src/ui/v5/js/states.js</code>（内联，sha256 <code>${statesSha.slice(0, 16)}</code>）<br>
  门禁表达式：真实 <code>workbench.html</code> 的 <code>const canConfirm = …</code>（sha256 <code>${exprSha.slice(0, 16)}</code>）
</div>

<table>
  <thead>
    <tr>
      <th style="width:40px">#</th>
      <th style="width:210px">输入状态词</th>
      <th style="width:170px">徽标</th>
      <th style="width:120px">label</th>
      <th style="width:120px">cls</th>
      <th>actions（语义模型）</th>
      <th style="width:130px">会渲染确认行</th>
    </tr>
  </thead>
  <tbody id="rows"></tbody>
</table>

<div class="note">
  最后一列 = 真实门禁表达式求值结果（<code>canConfirm</code>）。当前 <code>FEATURE_FLAGS.confirm_actions</code>
  = <b id="gateValue">?</b>，故全部为「否」；状态标签与徽标颜色<b>不受门禁影响</b>。
</div>

<!-- ===== 以下为真实源码内联区（勿手工修改，由 build_state_badges.mjs 生成）===== -->
<script type="module">
/* __STATES_JS_BEGIN__ */
${statesSrc}
/* __STATES_JS_END__ */

// 研究用桥接：把真实导出挂到 window。
// 注意：不能解构同名标识符（const { taskState } = window.__states）—— 上面内联
// 源码已在本模块作用域声明同名标识符，重复声明会让整个模块 SyntaxError（表格空白）。
window.__states = { taskState, TASK_STATES, STATUS_ALIASES, FEATURE_FLAGS, STEP_STATES };

const CAN_CONFIRM_EXPR = ${JSON.stringify(canConfirmExpr)};

try {
  const S = window.__states;
  const canConfirmFn = new Function('taskState', 'taskStatus', 'FEATURE_FLAGS',
    'return (' + CAN_CONFIRM_EXPR + ');');

  // 12 个契约状态 + 后端真实词 + 预防别名 + 1 个未知态
  const ROWS = [
    ...Object.keys(S.TASK_STATES),
    'WAITING_FOR_CONFIRMATION',
    'READY',
    'WAITING_FOR_INPUT',
    'SOME_UNKNOWN_STATE',
  ];

  const tbody = document.getElementById('rows');
  document.getElementById('gateValue').textContent = String(S.FEATURE_FLAGS.confirm_actions);

  ROWS.forEach((key, i) => {
    const st = S.taskState(key);
    const target = S.STATUS_ALIASES[key];
    const willRender = canConfirmFn(S.taskState, key, S.FEATURE_FLAGS);
    const tr = document.createElement('tr');
    if (target) tr.className = 'row-hit';
    tr.innerHTML =
      '<td class="mono">' + (i + 1) + '</td>' +
      '<td class="mono">' + key + (target ? '  \u2192  ' + target : '') + '</td>' +
      '<td><span class="v5-badge ' + st.cls + '">' + st.label + '</span></td>' +
      '<td class="mono">' + st.label + '</td>' +
      '<td class="mono">' + st.cls + '</td>' +
      '<td class="mono">' + JSON.stringify(st.actions) + '</td>' +
      '<td class="' + (willRender ? 'yes' : 'no') + '">' + (willRender ? '\u662f' : '\u5426') + '</td>';
    tbody.appendChild(tr);
  });
} catch (err) {
  // 研究用自诊断：渲染失败必须可见，不能留一张空表被当成"验证通过"
  const box = document.createElement('div');
  box.style.cssText = 'background:#fee2e2;color:#991b1b;padding:10px;border-radius:6px;'
    + 'font:12px ui-monospace,monospace;white-space:pre-wrap;margin-bottom:12px';
  box.textContent = 'HARNESS SCRIPT ERROR: ' + err.name + ': ' + err.message;
  document.body.insertBefore(box, document.body.firstChild);
}
</script>
</body>
</html>
`;

fs.writeFileSync(OUT, html, 'utf8');
console.log('WROTE', OUT);
console.log('bytes', Buffer.byteLength(html, 'utf8'));
console.log('states.js sha256', statesSha);
console.log('canConfirm expr', JSON.stringify(canConfirmExpr));
console.log('expr sha256', exprSha);
