// UI 凭据流静态守卫（CHAR-AUTO-002 §9.3）
// 运行：node tests/test_ui_credential_flow.mjs
// 目的：防止确认凭据链路在 UI/API 层被回归删除（服务端权威已立，
// 本守卫保证"合法用户路径"不断裂——B005 对抗审查 P1×2 的回归防线）。
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const apiClient = readFileSync(join(root, "src/ui/v5/js/api_client.js"), "utf-8");
const agentConsole = readFileSync(join(root, "src/ui/v5/js/agent_console.js"), "utf-8");
const apiServer = readFileSync(join(root, "src/server/v5_agent_api.py"), "utf-8");
const agentCore = readFileSync(join(root, "src/agent/v5/agent_core.py"), "utf-8");

let passed = 0, failed = 0;
function check(name, cond, detail = "") {
  if (cond) { passed++; console.log(`[PASS] ${name}`); }
  else { failed++; console.log(`[FAIL] ${name}${detail ? " — " + detail : ""}`); }
}

// C1 API 客户端把 confirmationToken 放进请求体（B005 P1-1 回归防线）
check("C1 api_client.chat 请求体含 confirmation_token",
  /confirmation_token:\s*confirmationToken/.test(apiClient));
check("C2 api_client.chat 签名含 confirmationToken 参数",
  /confirmationToken/.test(apiClient));
// C3–C6 凭据流的真实宿主是 agent_console.js：workbench.html 只是
// createAgentConsole 的容器（旧守卫误指向 workbench，属既有失效断言）。
check("C3 plan 型响应保留凭据、其余响应清空",
  /type !== 'plan'/.test(agentConsole));
check("C4 从 data.confirmation 读取凭据",
  /d\.data\?\.confirmation/.test(agentConsole));
check("C5 confirm 回传 confirmationToken（而非 confirm_step 自报）",
  /confirmationToken: c\.token/.test(agentConsole) &&
  !/confirm_step:/.test(agentConsole));
check("C6 无凭据或授权中时不发送确认（fail closed UX）",
  /if \(!c \|\| state\.authorizing\) return/.test(agentConsole));
// C7 服务端读取 confirmation_token（自报 step 通道已废除）
check("C7 服务端仅读 confirmation_token",
  /data\.get\("confirmation_token"\)/.test(apiServer) &&
  !/data\.get\("confirm_step"\)/.test(apiServer));
// C8 无效凭据响应以 error 型暴露（不再伪装 chat）
check("C8 confirmation_invalid → error 型", /"confirmation_invalid": "error"/.test(apiServer));
// C9 服务端账本仍是唯一权威（executor 逐步骤判定）
check("C9 executor confirmed_steps 授权（客户端 confirm_step 通道已废除）",
  /confirmed_steps/.test(agentCore) &&
  !/confirm_step\s*[=:]|confirm_step: str/.test(agentCore));
check("C10 executor 无 confirm=True 硬编码（D1 不回归）",
  !/confirm=True\)\)/.test(readFileSync(join(root, "src/agent/v5/executor_v5.py"), "utf-8")));

// ── C11–C16：一次性票据防重（V5-AGENT-EXEC-TRUTH-001 热修） ───────────
const authSrc = agentConsole.slice(
  agentConsole.indexOf("async function authorize()"),
  agentConsole.indexOf("async function rejectPlan"));
check("C11 state 含 authorizing in-flight 锁", /authorizing:\s*false/.test(agentConsole));
check("C12 倒计时重绘由 state 驱动禁用态", /const busy = !!state\.authorizing/.test(agentConsole));
check("C13 authorize 在发出请求前置锁",
  authSrc.indexOf("state.authorizing = true") > -1 &&
  authSrc.indexOf("state.authorizing = true") < authSrc.indexOf("api.chat("));
check("C14 finally 复位 in-flight 锁",
  /finally \{[\s\S]{0,200}state\.authorizing = false/.test(authSrc));
check("C15 authorize 已移除仅靠 DOM 的禁用（旧实现）",
  !/btn\.disabled = true/.test(authSrc));

// 行为级：模拟分割同步执行数十秒期间的第二次点击，只应发出一次 confirm
const fnMatch = agentConsole.match(/async function authorize\(\) \{[\s\S]*?\n  \}/);
let behaviorOk = false, behaviorDetail = "未提取到 authorize()";
if (fnMatch) {
  // authorize() 后续引入了发送按钮锁、root busy 标记与任务轮询；
  // 行为级夹具需补齐这些依赖，否则会在执行期抛 ReferenceError。
  const makeAuthorize = new Function(
    "state", "api", "newClientMsgId", "setConfirmation", "renderConfirmBar",
    "handleReply", "toast", "errorMessage",
    "sendBtn", "root", "startPolling", "CONFIRM_TIMEOUT",
    fnMatch[0] + "\nreturn authorize;");
  let resolveChat;
  const pending = new Promise(r => { resolveChat = r; });
  const payloads = [];
  let cleared = 0;
  const state = {
    sessionId: "s_hotfix",
    confirmation: { token: "T_once", step_id: "segment" },
    authorizing: false,
  };
  const api = { chat: (p) => { payloads.push(p); return pending; } };
  const authorize = makeAuthorize(
    state, api, () => "cm_1", () => { cleared++; }, () => {}, () => {},
    () => {}, e => String(e),
    { disabled: false }, { dataset: {} }, () => {}, 120000);
  const first = authorize();
  const second = authorize();
  const singleCall = payloads.length === 1;
  resolveChat({ ok: true, type: "task_result" });
  await Promise.all([first, second]);
  behaviorOk = singleCall && state.authorizing === false && cleared === 1;
  behaviorDetail = `calls=${payloads.length} cleared=${cleared} authorizing=${state.authorizing}`;
}
check("C16 同步执行期间重复点击只发出一次 confirm", behaviorOk, behaviorDetail);

console.log("=".repeat(60));
console.log(`passed: ${passed}  failed: ${failed}  total: ${passed + failed}`);
console.log("=".repeat(60));
process.exit(failed === 0 ? 0 : 1);
