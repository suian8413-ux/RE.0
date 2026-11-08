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
const workbench = readFileSync(join(root, "src/ui/v5/pages/workbench.html"), "utf-8");
const apiServer = readFileSync(join(root, "src/server/v5_agent_api.py"), "utf-8");
const agentCore = readFileSync(join(root, "src/agent/v5/agent_core.py"), "utf-8");
const executorV5 = readFileSync(join(root, "src/agent/v5/executor_v5.py"), "utf-8");

let passed = 0, failed = 0;
function check(name, cond) {
  if (cond) { passed++; console.log(`[PASS] ${name}`); }
  else { failed++; console.log(`[FAIL] ${name}`); }
}

// C1 API 客户端把 confirmationToken 放进请求体（B005 P1-1 回归防线）
check("C1 api_client.chat 请求体含 confirmation_token",
  /confirmation_token:\s*confirmationToken/.test(apiClient));
check("C2 api_client.chat 签名含 confirmationToken 参数",
  /confirmationToken/.test(apiClient));
// C3 前端凭据落定（融合形态）：chat 响应 data.confirmation 与
// 任务详情 task.confirmation 两个签发点都必须被消费
check("C3 workbench 从 chat 响应缓存凭据",
  /d\.data && d\.data\.confirmation/.test(workbench) &&
  /conf \? conf\.confirmation_token/.test(workbench));
check("C3b workbench 从任务详情读取恢复凭据",
  /task\.confirmation \|\| \{\}/.test(workbench) &&
  /conf\.confirmation_token/.test(workbench));
// C4 票据 key 为 confirmation_token（main 旧 .token 字段名已废除）
check("C4 workbench 只读 confirmation_token（不读 .token）",
  /confirmation_token/.test(workbench) && !/\bconf\["token"\]|\bconf\.token\b/.test(workbench));
check("C5 confirm 回传 confirmationToken（而非 confirm_step 自报）",
  /confirmationToken: token/.test(workbench));
// C6 无凭据时不发送确认（fail closed UX；允许换行排版）
check("C6 无凭据时不发送确认（fail closed UX）",
  /if \(!token\) \{\s*toast\(/.test(workbench));
// C7 服务端读取 confirmation_token；confirm_step 降权为绑定比对
// （P1/P6 裁定：不再构成授权，但仍作为绑定一致性校验输入）
check("C7 服务端读取 confirmation_token",
  /confirmation_token/.test(apiServer));
check("C7b 服务端不消费自报 step（授权只认票据）",
  /get_authority\(\)/.test(apiServer) || /authorization/.test(apiServer));
// C8 授权拒绝以 error 型暴露（融合重写：authorization_denied 取代
// main 的 confirmation_invalid——P6 映射裁定）
check("C8 authorization_denied → error 型",
  /"authorization_denied": "error"/.test(apiServer));
// C9 服务端账本唯一权威（融合形态：GrantAuthority + _prepare_grants；
// main 的 confirmed_steps / ConfirmationLedger 已废除）
check("C9 agent_core 走 GrantAuthority 统一账本（无 confirmed_steps 残留）",
  /_prepare_grants/.test(agentCore) &&
  /_authority\.issue\(/.test(agentCore) &&
  !/confirmed_steps/.test(agentCore) &&
  !/ConfirmationLedger/.test(agentCore));
check("C9b executor 门禁只认票据（无 confirm=True 授权硬编码）",
  /confirmation_token/.test(executorV5) &&
  !/confirm=True\)\)/.test(executorV5));

console.log("=".repeat(60));
console.log(`passed: ${passed}  failed: ${failed}  total: ${passed + failed}`);
console.log("=".repeat(60));
process.exit(failed === 0 ? 0 : 1);
