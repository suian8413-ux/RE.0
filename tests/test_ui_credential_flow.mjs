// UI 凭据流静态守卫（CHAR-AUTO-002 §9.3）
// 运行：node tests/test_ui_credential_flow.mjs
// 目的：防止确认凭据链路在 UI/API 层被回归删除（服务端权威已立，
// 本守卫保证"合法用户路径"不断裂——B005 对抗审查 P1×2 的回归防线）。
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const apiClient = readFileSync(join(root, "src/ui/v5/js/api_client.js"), "utf-8");
const workbench = readFileSync(join(root, "src/ui/v5/pages/workbench.html"), "utf-8");
const apiServer = readFileSync(join(root, "src/server/v5_agent_api.py"), "utf-8");
const agentCore = readFileSync(join(root, "src/agent/v5/agent_core.py"), "utf-8");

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
// C3 前端凭据落定：waiting_confirmation 或 plan 型响应均可（_map_answer 映射）
check("C3 workbench 识别 waiting_confirmation/plan 型凭据响应",
  /d\.type === 'waiting_confirmation' \|\| d\.type === 'plan'/.test(workbench));
check("C4 workbench 从 data.confirmation 读取凭据",
  /d\.data\?\.confirmation/.test(workbench));
check("C5 confirm 回传 confirmationToken（而非 confirm_step 自报）",
  /confirmationToken: token/.test(workbench));
check("C6 无凭据时不发送确认（fail closed UX）",
  /if \(!token\) \{ toast\(/.test(workbench));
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

console.log("=".repeat(60));
console.log(`passed: ${passed}  failed: ${failed}  total: ${passed + failed}`);
console.log("=".repeat(60));
process.exit(failed === 0 ? 0 : 1);
