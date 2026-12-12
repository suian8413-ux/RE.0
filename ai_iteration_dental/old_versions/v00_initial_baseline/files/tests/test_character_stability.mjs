#!/usr/bin/env node
// RE.0 P0 Character 全系统显示稳定性 — 静态回归测试（Phase 7）
// 只读断言：不启动服务、不发请求、不改任何文件。
// 用法：node tests/test_character_stability.mjs
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = (p) => readFileSync(join(root, p), 'utf8');

const shell = read('src/ui/v5/js/shell.js');
const widget = read('src/ui/v5/js/character_widget.js');
const router = read('src/ui/v5/js/router.js');
const css = read('src/ui/v5/css/character.css');

let passed = 0, failed = 0;
const results = [];
function check(id, name, cond, detail = '') {
  if (cond) { passed++; results.push(`PASS  ${id} ${name}`); }
  else { failed++; results.push(`FAIL  ${id} ${name}${detail ? ' — ' + detail : ''}`); }
}

// ── R1 Character Host 单例幂等：先查 existing 再决定是否创建 ──
{
  const m = /function ensureCharWidget\([\s\S]*?\n\}/.exec(shell)?.[0] || '';
  const idempotent = m.length > 0
    && /document\.getElementById\('charWidget'\)/.test(m)      // 先读现有实例
    && /if\s*\(!widget\)/.test(m)                              // 命中则复用，未命中才创建
    && m.indexOf("getElementById('charWidget')") < m.indexOf('appendChild');
  check('R1', 'Host ensureCharWidget 存在且幂等（先 getElementById 再创建）', idempotent,
    'ensureCharWidget 缺失或未做单例检查');
}

// ── R2 mountShell 与 setShellRoute 都经由唯一 Host 入口 ──
{
  const inMount = /function mountShell\([\s\S]*?\n\}/.exec(shell)?.[0] || '';
  const inRoute = /function setShellRoute\([\s\S]*?\n\}/.exec(shell)?.[0] || '';
  check('R2a', 'mountShell 调用 ensureCharWidget',
    /ensureCharWidget\(/.test(inMount), 'mountShell 未走 Host');
  check('R2b', 'setShellRoute 调用 ensureCharWidget（undefined=维持现状）',
    /if\s*\(\s*showWidget\s*!==\s*undefined\s*\)\s*ensureCharWidget\(showWidget\)/.test(inRoute),
    'setShellRoute 未走 Host 或破坏了 undefined 语义');
  // 显隐不得再有绕过 Host 的内联直写（唯一写者原则）
  const rogue = [...shell.matchAll(/charWidget[^\n]*\.style\.display\s*=/g)].length;
  check('R2c', 'shell.js 无绕过 Host 的 #charWidget display 直写', rogue === 0,
    `发现 ${rogue} 处直写`);
}

// ── R3 轮询回调不得绑架显隐（M-1/M-3 根因） ──
// 注意：ghost 同步行 `ghost.style.display = widget.style.display === 'none' ? ...`
// 是「读 widget 的 display 来同步 ghost」，属于合法读取，不算写入。
// 精确断言：回调内不得出现对 widget.display 的赋值（`widget.style.display =` 且不是 `===`）。
{
  const cb = /subscribeCharacter\(\(data,\s*err\)\s*=>\s*\{[\s\S]*?\n\}\);/.exec(widget)?.[0] || '';
  const writeStmts = [...cb.matchAll(/widget\.style\.display\s*(?!==)(?!=)==?[^=]/g)].length;
  check('R3', '轮询回调内无 widget.style.display 写入',
    cb.length > 0 && writeStmts === 0,
    `发现 ${writeStmts} 处疑似写入（M-1 复发）`);
}

// ── R4 组件模块 null 防御（M-6：DOM 缺失不整模块抛错死亡） ──
{
  check('R4', 'character_widget.js 顶部 null 防御',
    /const widget = \$\('charWidget'\);[\s\S]*if\s*\(!widget\)\s*\{[\s\S]*console\.warn/.test(widget),
    '缺少 null 防御');
}

// ── R5 ghost 恢复入口（M-4：隐藏 ≠ 单向门） ──
{
  check('R5a', '隐藏时挂载 ghost 按钮',
    /mountGhost\(\)/.test(widget) && /cwGhost/.test(widget), 'mountGhost 缺失');
  check('R5b', 'ghost 点击恢复（移除 LS_HIDE + 移除 hidden 类）',
    /localStorage\.removeItem\(LS_HIDE\)[\s\S]{0,120}classList\.remove\('hidden'\)/.test(widget),
    '恢复逻辑不完整');
  check('R5c', 'ghost 页面策略同步（页面策略隐藏的页面不显示 ghost）',
    /cwGhost[\s\S]{0,40}display\s*=\s*widget\.style\.display\s*===\s*'none'\s*\?\s*'none'\s*:\s*''/.test(widget),
    'ghost 未跟随页面策略');
  check('R5d', 'CSS 已定义 .char-widget-ghost', css.includes('.char-widget-ghost'),
    '样式缺失');
}

// ── R6 router 仍从路由内容中剥离 #charWidget（Host 归属 shell 全局层） ──
{
  check('R6', 'router.js extract 剥离 #charWidget',
    /#charWidget/.test(router), '剥离逻辑丢失');
}

// ── R7 localStorage 键契约不变（老用户位置/隐藏态必须延续） ──
{
  const KEYS = ['v5_char_widget_hidden', 'v5_char_widget_pos', 'v5_char_expanded',
    'v5_char_expanded_pos', 'v5_char_expanded_pinned'];
  const all = shell + widget;
  for (const k of KEYS) check('R7', `LS 键保留 ${k}`, all.includes(k), '键被改名/删除');
}

// ── R8（附加）展开探活 + 只读诊断 API 存在 ──
{
  check('R8a', '展开时桥接探活 probeBridgeHealth（M-5 消除静默空白）',
    /probeBridgeHealth/.test(shell) && /__bridge\/hello/.test(shell), '探活缺失');
  check('R8b', '只读诊断 __charDiag 挂载', /window\.__charDiag\s*=\s*charDiagSnapshot/.test(shell),
    '诊断 API 缺失');
}

// ── R9 M-9 同源加固：window 级 pointermove 兜底（捕获失效时拖拽不得退化成误点击） ──
{
  const m = widget.match(/const\s+onPointerMove\s*=/);
  check('R9a', 'pointermove 抽成 onPointerMove 具名处理函数', !!m, '处理函数未抽出');
  check('R9b', 'widget 级 move 监听仍存在',
    /widget\.addEventListener\('pointermove',\s*onPointerMove\)/.test(widget), 'widget 级监听丢失');
  check('R9c', 'window 级 move 兜底挂载（对称 pointerup 兜底）',
    /window\.addEventListener\('pointermove',\s*onPointerMove\)/.test(widget), 'window 级兜底缺失');
  check('R9d', '兜底带 press 空值/pointerId 防护（幂等早退）',
    /if\s*\(!press\s*\|\|/.test(widget) && /e\.pointerId !== press\.id/.test(widget), '防护缺失');
}

console.log(results.join('\n'));
console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
