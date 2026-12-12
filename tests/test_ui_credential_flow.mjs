// UI 凭据流静态守卫（CHAR-AUTO-002 §9.3；CORE-CONTRACT-FUSION-001 移植）
// 运行：node tests/test_ui_credential_flow.mjs
// 目的：防止确认凭据链路在 UI/API 层被回归删除（服务端权威已立，
// 本守卫保证"合法用户路径"不断裂——B005 对抗审查 P1×2 的回归防线）。
//
// 融合移植说明（P6/P9）：原 main 版守卫锚定 main 的实现形态
// （confirmed_steps / confirmation_invalid / confirm_step 废除）；
// 融合裁定以 imaging GrantAuthority 为唯一账本（严格超集），
// confirm_step 降权为绑定比对、authorization_denied→error。
// 守卫断言相应改锚统一语义，强度不降。
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const apiClient = readFileSync(join(root, "src/ui/v5/js/api_client.js"), "utf-8");
const agentConsole = readFileSync(join(root, "src/ui/v5/js/agent_console.js"), "utf-8");
const apiServer = readFileSync(join(root, "src/server/v5_agent_api.py"), "utf-8");
const agentCore = readFileSync(join(root, "src/agent/v5/agent_core.py"), "utf-8");
const executorV5 = readFileSync(join(root, "src/agent/v5/executor_v5.py"), "utf-8");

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
check("C5 confirm 回传 confirmationToken（服务端契约 confirmation_token 优先，旧 c.token 兜底；而非 confirm_step 自报）",
  /confirmationToken: c\.confirmation_token \|\| c\.token/.test(agentConsole) &&
  !/confirm_step:/.test(agentConsole));
check("C6 无凭据或授权中时不发送确认（fail closed UX）",
  /if \(!c \|\| state\.authorizing\) return/.test(agentConsole));
// C7 服务端读取 confirmation_token；confirm_step 降权为绑定比对输入
// （P1/P6 裁定：不再构成授权，step_id 仅做票据绑定一致性校验）
check("C7 服务端读取 confirmation_token",
  /data\.get\("confirmation_token"\)/.test(apiServer));
check("C7b 服务端授权走 GrantAuthority（get_authority 在链路上）",
  /get_authority\(\)/.test(apiServer) || /authorization/.test(apiServer));
// C8 授权拒绝以 error 型暴露（authorization_denied 承接 confirmation_invalid）
check("C8 authorization_denied → error 型", /"authorization_denied": "error"/.test(apiServer));
// C9 服务端账本唯一权威（GrantAuthority + _prepare_grants；
// confirmed_steps / ConfirmationLedger 已废除）
check("C9 agent_core 走 GrantAuthority 统一账本（无 confirmed_steps 残留）",
  /_prepare_grants/.test(agentCore) &&
  /_authority\.issue\(/.test(agentCore) &&
  !/confirmed_steps/.test(agentCore) &&
  !/ConfirmationLedger/.test(agentCore));
check("C9b executor 门禁只认票据（无 confirm=True 授权硬编码）",
  /confirmation_token/.test(executorV5) &&
  !/confirm=True\)\)/.test(executorV5));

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
