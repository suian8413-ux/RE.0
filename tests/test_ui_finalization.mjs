// RE.0 V5 UI 收尾静态守卫（RE0-V5-UI-FINALIZATION-002）
// 运行：node tests/test_ui_finalization.mjs
// 目的：锁定本轮收尾的结构性约束，防止死文件、双 Toast、断链与响应式回退。
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const read = (p) => readFileSync(join(root, p), "utf-8");
const pagesDir = join(root, "src/ui/v5/pages");
const pageFiles = readdirSync(pagesDir).filter(f => f.endsWith(".html")).sort();
const pages = pageFiles.map(f => [f, read(`src/ui/v5/pages/${f}`)]);
const index = read("src/ui/v5/index.html");
const shell = read("src/ui/v5/js/shell.js");
const ui = read("src/ui/v5/js/ui.js");
const store = read("src/ui/v5/js/store.js");
const characterPage = read("src/ui/v5/js/character_page.js");
const components = read("src/ui/v5/css/components.css");
const appCss = read("src/ui/v5/css/app.css");

let passed = 0, failed = 0;
function check(name, cond, detail = "") {
  if (cond) { passed++; console.log(`[PASS] ${name}`); }
  else { failed++; console.log(`[FAIL] ${name}${detail ? " — " + detail : ""}`); }
}

// 1. 页面清单（12 个业务页 + delivery/resources 两个工作空间页 + 中央智能工作区页
//    tasks/qc/artifacts + avatar 渲染管理页 = 17；页面由后续开发线合法扩充，
//    断言跟随实际清单而非冻结旧数字）
check("P1 19 个业务页面齐全（17 旧页 + results 结果包列表 + result 结果包详情）", pageFiles.length === 19, `实际 ${pageFiles.length}`);
check("P2 入口页存在且使用 app-bg", /<body class="app-bg">/.test(index));

// 2. 页面外壳与样式链
const shellPages = pages.filter(([, c]) => /<aside class="rail" id="rail">/.test(c) && /<header class="topbar" id="topbar">/.test(c));
check("P3 19 页均使用统一外壳 rail/topbar", shellPages.length === 19, `实际 ${shellPages.length}`);
const fourCss = pages.filter(([, c]) => ["tokens.css", "components.css", "app.css", "character.css"].every(x => c.includes(`/v5/css/${x}`)));
check("P4 19 页均引用四段样式链", fourCss.length === 19, `实际 ${fourCss.length}`);

// 3. 导航覆盖
const navHrefs = [...shell.matchAll(/href: '\/v5\/pages\/([a-z]+)\.html/g)].map(m => m[1]);
const pageIds = pageFiles.map(f => f.replace(".html", ""));
// agent.html 经路由别名归并进 character（SPA ALIASES），不再出现在导航；
// knowledge.html 经系统设置内嵌承载；avatar.html 为直链独立渲染管理页；
// result.html 为结果包详情（由 results 列表点击进入）；
// cases/tasks/qc/artifacts/delivery 已收敛进结果包，文件与 URL 保留兼容但无导航项。
const navExempt = ["agent", "knowledge", "avatar", "result", "cases", "tasks", "qc", "artifacts", "delivery"];
check("P5 导航覆盖全部业务页（归并/结果包收敛的兼容页除外）",
  pageIds.filter(id => !navExempt.includes(id)).every(id => navHrefs.includes(id)), `导航 ${navHrefs.join(",")}`);

// 4. 内部链接无断链（静态扫描）
const allHrefs = new Set();
for (const [, c] of [...pages, ["index.html", index]]) {
  for (const m of c.matchAll(/href="(\/v5\/pages\/[a-z]+\.html)"/g)) allHrefs.add(m[1]);
}
const broken = [...allHrefs].filter(h => !existsSync(join(root, "src/ui/v5", h.replace("/v5/", ""))));
check("P6 页面内部链接文件均存在", broken.length === 0, broken.join(","));

// 5. 死 CSS / 双 Toast
check("P7 viewer.css 已删除且无引用",
  !existsSync(join(root, "src/ui/v5/css/viewer.css")) &&
  !/viewer\.css/.test([...pages.map(([, c]) => c), index, shell, ui, components, appCss].join("\n")));
check("P8 store.js 不再导出 Toast", !/export function toast/.test(store));
check("P9 character 页统一使用 ui.js Toast", /import \{[^}]*toast[^}]*\} from '(\.\/|\/v5\/js\/)ui\.js(\?v=[a-z0-9]+)?'/.test(characterPage) && !/v5-toast/.test(components));
check("P10 全站 Toast 仅一套样式", (components.match(/\.toast(?:\s|\{|\.)/g) || []).length > 0 && !/\.v5-toast/.test(components));

// 6. 响应式与图标
check("P11 375px 加固块存在", /375px 窄屏加固/.test(appCss) && /\.charts-row \{ grid-template-columns: minmax\(0, 1fr\)/.test(appCss));
check("P12 功能性字符 ✕ 不再用于弹窗关闭", !/modal-x[^>]*>✕</.test(ui) && /modal-x[\s\S]{0,80}icon\('close'/.test(ui));

// 7. Morphicons 生产接线
check("P13 vendor 关键文件存在", existsSync(join(root, "src/ui/v5/js/vendor/morphicons/element.js")) && existsSync(join(root, "src/ui/v5/js/vendor/morphicons/adapters.js")));
check("P14 morphicon.js 仍动态加载 vendor", /import\('\.\/vendor\/morphicons\/element\.js(\?v=[a-z0-9]+)?'\)/.test(read("src/ui/v5/js/morphicon.js")));
check("P15 viewer/segment 仍使用 morph 槽位", /morphMarkup/.test(read("src/ui/v5/pages/viewer.html")) && /morphMarkup/.test(read("src/ui/v5/pages/segment.html")));

console.log("============================================================");
console.log(`passed: ${passed}  failed: ${failed}  total: ${passed + failed}`);
console.log("============================================================");
process.exit(failed ? 1 : 0);
