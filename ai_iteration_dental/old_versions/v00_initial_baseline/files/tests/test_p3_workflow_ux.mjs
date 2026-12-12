#!/usr/bin/env node
// RE.0 P3 工作流 UX 修复回归测试（只读断言：不启动服务、不发请求、不改任何文件）
// 用法：node tests/test_p3_workflow_ux.mjs
// 覆盖：P1-1 上传逐文件状态真实性 / P1-2 幽灵气泡 / P2-1 麦克风生命周期 /
//       P2-2 失败文件名提示 / P2-3 ASR hint 死代码修复 / 配套 CSS
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = (p) => readFileSync(join(root, p), 'utf8');

const ac = read('src/ui/v5/js/agent_console.js');
const css = read('src/ui/v5/css/app.css');

let passed = 0, failed = 0;
const results = [];
function check(id, name, cond, detail = '') {
  if (cond) { passed++; results.push(`PASS  ${id} ${name}`); }
  else { failed++; results.push(`FAIL  ${id} ${name}${detail ? ' — ' + detail : ''}`); }
}

// ── W1 P1-1：uploadPending 逐文件状态真实性 ──
{
  check('W1a', '按服务端 errors 列表构建失败文件映射（逐文件判定）',
    /const failed = new Map\(\(d\.errors \|\| \[\]\)\.map/.test(ac));
  check('W1b', '失败文件记录 failReason（服务端原因或兜底文案）',
    /p\.failReason = failed\.get\(p\.file\.name\)/.test(ac)
      && /服务端未返回该文件的记录/.test(ac));
  check('W1c', '网络级失败同样标记失败原因（可重试）',
    /p\.failReason = String\(e\?\.message \|\| e\)\.slice\(0, 120\)/.test(ac));
}

// ── W2 P1-1：clearAttachments 只清成功项 ──
{
  const m = /function clearAttachments\(\)[\s\S]*?\n  \}/.exec(ac)?.[0] || '';
  check('W2a', 'clearAttachments 只移除有 fileId 的 chip（失败保留）',
    m.length > 0 && /p\.fileId\) p\.chip\.remove\(\)/.test(m),
    '未按 fileId 过滤');
  check('W2b', 'pendingFiles 状态同步保留失败项',
    /state\.pendingFiles = state\.pendingFiles\.filter\(p => !p\.fileId\)/.test(ac));
}

// ── W3 P1-1：send 先上传后上屏、口径=实际送达 ──
{
  const m = /async function send\(\)[\s\S]*?\n  \}/.exec(ac)?.[0] || '';
  const up = m.indexOf('await uploadPending()');
  const ap = m.indexOf('appendUser(');
  check('W3a', 'send 内 uploadPending 先于 appendUser（全部失败不上气泡）',
    up >= 0 && ap > up && /不上用户气泡/.test(m));
  check('W3b', '部分失败时气泡口径 X/Y + 失败文件名列表',
    /已上传 \$\{fileIds\.length\}\/\$\{total\} 个病例文件，失败：\$\{failedNames\.join\('、'\)\}/.test(m));
  check('W3c', '部分失败时 toast 列出失败文件名（P2-2）',
    /以下文件未上传成功，已保留附件栏可重试：\$\{failedNames\.join\('、'\)\}/.test(m));
}

// ── W4 P1-2：幽灵气泡标记 ──
{
  check('W4a', 'appendUser 返回气泡节点（供失败标记）',
    /function appendUser\(text\)[\s\S]*?return el;/.test(ac));
  check('W4b', 'markNotDelivered 灰化 + 尾注（幂等 dataset.bounced）',
    /function markNotDelivered\(el\)[\s\S]*?classList\.add\('bounced'\)/.test(ac)
      && /dataset\.bounced/.test(ac) && /bounce-note/.test(ac));
}

// ── W5 P1-2：runChat 失败回调 + TIMEOUT 边界 ──
{
  check('W5a', 'runChat 支持 onFail 回调参数',
    /async function runChat\(\{ text, action = null, token = null, fileIds = \[\], silentUser = false, onFail = null \}\)/.test(ac));
  check('W5b', 'TIMEOUT 不标未送达（请求可能已被后台受理）',
    /if \(onFail && e\?\.code !== 'TIMEOUT'\) onFail\(\)/.test(ac));
}

// ── W6 P2-1：dispose 清理麦克风会话 ──
{
  const m = /dispose\(\) \{\s*state\.disposed = true;[\s\S]*?\n    \},/.exec(ac)?.[0] || '';
  check('W6a', 'dispose 内清理 micSession（停止录制+释放轨道）',
    m.length > 0 && /if \(micSession\) \{/.test(m) && /micCleanup\(session\)/.test(m) && /micReset\(\)/.test(m),
    'dispose 缺麦克风清理');
}

// ── W7 P2-3：ASR hint 死代码修复 ──
{
  check('W7a', '死代码 `${d.hint ? \'\' : \'\'}` 已改为真实展示服务端 hint',
    /\$\{d\.hint \? `（\$\{d\.hint\}）` : ''\}/.test(ac));
  check('W7b', '旧死代码不再存在',
    !/d\.hint \? '' : ''/.test(ac));
}

// ── W8 配套 CSS ──
{
  check('W8a', 'att-chip.done 成功态样式存在',
    /\.att-chip\.done/.test(css));
  check('W8b', 'msg.user.bounced 未送达样式 + bounce-note 样式存在',
    /\.agent-console \.msg\.user\.bounced/.test(css)
      && /\.msg\.user\.bounced \.bounce-note/.test(css));
}

// ── W9 P1-2 调用点全覆盖 ──
{
  check('W9a', '恢复条 replan 调用点带 onFail',
    /data-resume-replan[\s\S]{0,500}onFail: \(\) => markNotDelivered\(userEl\)/.test(ac));
  check('W9b', '调整目标 replan 调用点带 onFail',
    /appendUser\(`调整目标：\$\{text\}`\)[\s\S]{0,200}markNotDelivered\(userEl\)/.test(ac));
}

for (const line of results) console.log(line);
console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
