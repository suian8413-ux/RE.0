// RE.0 F-ASR-01 回归守卫：语音识别「填入输入框」必须兼容 modal() 的索引 resolve。
// 背景：ui.js modal() resolve Number(btn.dataset.idx)（0/1/...），
// agent_console.js 曾判 edited === 'ok'（string）→ 永不相等 → 填入永远不生效。
// 修复后判断为 (edited === 'ok' || edited === 1)。
// 运行：node tests/test_asr_modal_fill.mjs
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const agentConsole = readFileSync(
  join(root, "src/ui/v5/js/agent_console.js"), "utf-8");
const uijs = readFileSync(join(root, "src/ui/v5/js/ui.js"), "utf-8");

let passed = 0, failed = 0;
const check = (name, cond, detail = "") => {
  if (cond) { passed++; console.log(`[PASS] ${name}`); }
  else { failed++; console.log(`[FAIL] ${name}${detail ? " — " + detail : ""}`); }
};

// 1. modal resolve 的是索引（ui.js 契约不变）
check("M1 modal() 按钮点击 resolve Number(data-idx)",
  /close\(Number\(btn\.dataset\.idx\)\)/.test(uijs));

// 2. 填入判断必须接受索引 1（修复本体）
check("M2 填入判断包含 edited === 1",
  /edited === 'ok' \|\| edited === 1/.test(agentConsole));

// 3. 不允许退回仅判字符串的旧写法
check("M3 不存在孤立的 edited === 'ok' 判断",
  !/if \(edited === 'ok'\) \{/.test(agentConsole));

// 4. 填入分支仍写入 input 并派发 input 事件（行为不回退）
check("M4 填入后 input.value = finalText 且派发 input 事件",
  /input\.value = finalText/.test(agentConsole)
  && /dispatchEvent\(new Event\('input'/.test(agentConsole));

// 5. modal 动作定义仍是 [cancel, ok] 两按钮（索引 1 = 填入）
check("M5 ASR modal 动作含 取消 与 填入输入框",
  /label: '取消'/.test(agentConsole) && /label: '填入输入框'/.test(agentConsole));

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
