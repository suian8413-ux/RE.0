// RE.0 Morphicons Playground — 交互逻辑
// 依赖：本地 vendor 的 morphicons 2.0.2（element + adapters），零 CDN。
// 图标数据：js/icons.js（Lucide ISC 数据，svgToIcon 运行时转换）。

import { defineMorphIcon } from "./vendor/morphicons/element.js";
import { svgToIcon } from "./vendor/morphicons/adapters.js";
import { LUCIDE_SVG } from "./icons.js";

defineMorphIcon();

// svgToIcon 解析一次、复用引用（端点对 plan 依赖引用缓存）
const ICONS = {};
for (const [name, markup] of Object.entries(LUCIDE_SVG)) ICONS[name] = svgToIcon(markup);

// ---------------------------------------------------------------- 图标对注册

// 任务书 Phase 3 要求的五组核心 + Level 2/3 评估对
const PAIRS = {
  // Level 1（五组核心）
  navigation: { a: "menu", b: "x", la: "Menu", lb: "Close", level: 1, name: "导航" },
  panel: { a: "panel-left-open", b: "panel-left-close", la: "Expand", lb: "Collapse", level: 1, name: "面板" },
  visibility: { a: "eye", b: "eye-off", la: "Eye", lb: "Eye Off", level: 1, name: "可见性" },
  task: { a: "play", b: "pause", la: "Play", lb: "Pause", level: 1, name: "播放" },
  completion: { a: "plus", b: "check", la: "Plus", lb: "Check", level: 1, name: "完成" },
  // Level 2（工作流反馈）
  upload: { a: "upload", b: "check", la: "Upload", lb: "Done", level: 2, name: "上传完成" },
  refresh: { a: "refresh-cw", b: "check", la: "Refresh", lb: "Done", level: 2, name: "刷新完成" },
  lock: { a: "lock", b: "lock-open", la: "Lock", lb: "Unlock", level: 2, name: "锁定" },
  maximize: { a: "maximize-2", b: "minimize-2", la: "Max", lb: "Min", level: 2, name: "缩放" },
  arrow: { a: "arrow-left", b: "arrow-right", la: "Left", lb: "Right", level: 2, name: "方向" },
  // Level 3（Agent / 工作站，评估形态可行性；生产接入必须由真实业务事件驱动）
  agent: { a: "bot", b: "loader-circle", la: "Idle", lb: "Processing", level: 3, name: "Agent 状态" },
  chevron: { a: "chevron-down", b: "chevron-up", la: "Down", lb: "Up", level: 3, name: "展开" },
  // 描边↔填充混合评估（依赖 region 惰性 chunk 的场景）
  fillmix: { a: "bot", b: "settings", la: "Bot", lb: "Cog", level: 3, name: "描边/填充" },
};

const stateMap = new Map(); // morph-icon element -> 'a' | 'b'

/** 创建一对可切换图标（morph-icon 版）。 */
function createPairCell(key, pair, { spring = "snappy", size = 24 } = {}) {
  const cell = document.createElement("div");
  cell.className = "pair-cell";

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "m-btn";
  btn.setAttribute("aria-pressed", "false");
  btn.setAttribute("aria-label", `${pair.name}：当前 ${pair.la}，点击切换为 ${pair.lb}`);

  const el = document.createElement("morph-icon");
  el.setAttribute("size", String(size));
  el.reducedMotion = "user"; // 生产规范默认：跟随 OS
  el.icon = ICONS[pair.a]; // 属性传 IconNode（多元素图标必需）
  if (spring) el.spring = spring;
  stateMap.set(el, "a");

  const nameEl = document.createElement("span");
  nameEl.className = "pair-name";
  nameEl.textContent = `${pair.name} · ${key}`;

  const stateEl = document.createElement("span");
  stateEl.className = "pair-state";
  stateEl.textContent = pair.la;

  btn.append(el);
  cell.append(btn, nameEl, stateEl);

  btn.addEventListener("click", () => {
    const next = stateMap.get(el) === "a" ? "b" : "a";
    stateMap.set(el, next);
    el.morphTo(ICONS[pair[next]]);
    stateEl.textContent = pair[next];
    btn.setAttribute("aria-pressed", String(next === "b"));
    btn.setAttribute("aria-label", `${pair.name}：当前 ${pair[next]}，点击切换为 ${pair[next === "a" ? "b" : "a"]}`);
  });

  return { cell, el, btn, stateEl, pair };
}

// ------------------------------------------------------------ ① 五组核心

const coreHost = document.getElementById("core-pairs");
for (const [key, pair] of Object.entries(PAIRS)) {
  if (pair.level !== 1) continue;
  coreHost.append(createPairCell(key, pair, { size: 26 }).cell);
}

// ------------------------------------------------------- ② Level 2/3 评估

const flowHost = document.getElementById("flow-pairs");
for (const [key, pair] of Object.entries(PAIRS)) {
  if (pair.level === 1) continue;
  flowHost.append(createPairCell(key, pair, { size: 24 }).cell);
}

// ------------------------------------------------------------ ③ 参数调节

const paramIcon = document.getElementById("param-icon");
const paramToggle = document.getElementById("param-toggle");
const readout = document.getElementById("param-readout");
stateMap.set(paramIcon, "a");
paramIcon.icon = ICONS.eye;

const ZETA = { snappy: "0.73", smooth: "1.00", bouncy: "0.40" };
let paramSpring = { mode: "preset", value: "snappy" };

function currentSpringArg() {
  return paramSpring.mode === "preset" ? paramSpring.value : paramSpring.value;
}
function updateReadout() {
  if (paramSpring.mode === "preset") {
    const p = paramSpring.value;
    readout.textContent =
      p === "snappy" ? "snappy · k=420 c=30 · ζ=0.73"
      : p === "smooth" ? "smooth · k=170 c=26 · ζ=1.00"
      : "bouncy · k=300 c=14 · ζ=0.40";
  } else {
    const { stiffness: k, damping: c } = paramSpring.value;
    const zeta = (c / (2 * Math.sqrt(k))).toFixed(2);
    readout.textContent = `custom · k=${k} c=${c} · ζ=${zeta}`;
  }
}

paramToggle.addEventListener("click", () => {
  const next = stateMap.get(paramIcon) === "a" ? "b" : "a";
  stateMap.set(paramIcon, next);
  paramIcon.morphTo(ICONS[next === "a" ? "eye" : "eye-off"], currentSpringArg());
  paramToggle.setAttribute("aria-pressed", String(next === "b"));
});

document.querySelectorAll('input[name="spring"]').forEach((radio) => {
  radio.addEventListener("change", () => {
    const v = radio.value;
    document.getElementById("custom-box").classList.toggle("disabled-box", v !== "custom");
    if (v === "custom") {
      paramSpring = {
        mode: "custom",
        value: {
          stiffness: Number(document.getElementById("k-slider").value),
          damping: Number(document.getElementById("c-slider").value),
        },
      };
    } else {
      paramSpring = { mode: "preset", value: v };
    }
    updateReadout();
  });
});

document.getElementById("k-slider").addEventListener("input", (e) => {
  document.getElementById("k-val").textContent = e.target.value;
  paramSpring = { mode: "custom", value: { stiffness: Number(e.target.value), damping: Number(document.getElementById("c-slider").value) } };
  updateReadout();
});
document.getElementById("c-slider").addEventListener("input", (e) => {
  document.getElementById("c-val").textContent = e.target.value;
  paramSpring = { mode: "custom", value: { stiffness: Number(document.getElementById("k-slider").value), damping: Number(e.target.value) } };
  updateReadout();
});

document.getElementById("size-slider").addEventListener("input", (e) => {
  document.getElementById("size-val").textContent = e.target.value;
  paramIcon.setAttribute("size", e.target.value);
});
document.getElementById("sw-slider").addEventListener("input", (e) => {
  document.getElementById("sw-val").textContent = e.target.value;
  paramIcon.setAttribute("stroke-width", e.target.value);
});

// ------------------------------------------------------------ ④ 对比区

const cmpEls = ["snappy", "smooth", "bouncy"].map((p) => {
  const el = document.getElementById(`cmp-${p}`);
  el.icon = ICONS.eye;
  stateMap.set(el, "a");
  el.addEventListener("click", () => compareToggle());
  return el;
});
function compareToggle() {
  const next = stateMap.get(cmpEls[0]) === "a" ? "b" : "a";
  cmpEls.forEach((el) => {
    stateMap.set(el, next);
    el.morphTo(ICONS[next === "a" ? "eye" : "eye-off"]); // 各自 spring 属性生效
  });
}
document.getElementById("compare-toggle").addEventListener("click", compareToggle);

// ------------------------------------------------------- ⑤ reduced-motion

const rmIcon = document.getElementById("rm-icon");
const rmToggle = document.getElementById("rm-toggle");
const rmState = document.getElementById("rm-state");
rmIcon.icon = ICONS.eye;
stateMap.set(rmIcon, "a");

rmToggle.addEventListener("click", () => {
  const next = stateMap.get(rmIcon) === "a" ? "b" : "a";
  stateMap.set(rmIcon, next);
  rmIcon.morphTo(ICONS[next === "a" ? "eye" : "eye-off"]);
  rmToggle.setAttribute("aria-pressed", String(next === "b"));
  rmState.textContent = `当前策略：${rmIcon.reducedMotion}`;
});

document.querySelectorAll('input[name="rm"]').forEach((radio) => {
  radio.addEventListener("change", () => {
    rmIcon.reducedMotion = radio.value;
    rmState.textContent = `当前策略：${radio.value}`;
  });
});

const media = matchMedia("(prefers-reduced-motion: reduce)");
const rmMediaEl = document.getElementById("rm-media");
function renderMedia() {
  rmMediaEl.textContent = media.matches ? "开启（reduce）" : "未开启";
}
renderMedia();
media.addEventListener?.("change", renderMedia);

// -------------------------------------------------- ⑥ 连续点击 / 中断测试

const itIcon = document.getElementById("it-icon");
const itToggle = document.getElementById("it-toggle");
const itCount = document.getElementById("it-count");
const itState = document.getElementById("it-state");
const itLog = document.getElementById("it-log");
itIcon.icon = ICONS.eye;
stateMap.set(itIcon, "a");
let itCalls = 0;
const t0 = performance.now();

function logIt(msg) {
  const li = document.createElement("li");
  const t = document.createElement("span");
  t.className = "t";
  t.textContent = `[+${Math.round(performance.now() - t0)}ms] `;
  li.append(t, document.createTextNode(msg));
  itLog.append(li);
  itLog.scrollTop = itLog.scrollHeight;
  while (itLog.children.length > 40) itLog.firstChild.remove();
}

function itFire(source) {
  const next = stateMap.get(itIcon) === "a" ? "b" : "a";
  stateMap.set(itIcon, next);
  itIcon.morphTo(ICONS[next === "a" ? "eye" : "eye-off"]);
  itCalls++;
  itCount.textContent = String(itCalls);
  itState.textContent = next === "a" ? "Eye" : "Eye Off";
  itToggle.setAttribute("aria-pressed", String(next === "b"));
  logIt(`${source} → morphTo(${next === "a" ? "eye" : "eye-off"})  #${itCalls}`);
}

itToggle.addEventListener("click", () => itFire("手动点击"));

function autoFire(n, gap, label) {
  let i = 0;
  logIt(`— 自动连点开始：${label} —`);
  const timer = setInterval(() => {
    itFire("自动");
    if (++i >= n) clearInterval(timer);
  }, gap);
}
document.getElementById("it-auto").addEventListener("click", () => autoFire(10, 80, "10次/80ms"));
document.getElementById("it-fast").addEventListener("click", () => autoFire(20, 30, "20次/30ms"));
document.getElementById("it-clear").addEventListener("click", () => (itLog.textContent = ""));

// ------------------------------------------------------ ⑦ 静态降级测试

function staticIconSvg(name, size = 26) {
  // 静态回退：从同一图标数据渲染纯 SVG（与 icon() 字符串方案同构）
  const markup = LUCIDE_SVG[name]
    .replace(/^<svg[^>]*>/, "")
    .replace(/<\/svg>\s*$/, "");
  return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${markup}</svg>`;
}

document.getElementById("fb-fail").addEventListener("click", async () => {
  const status = document.getElementById("fb-status");
  status.textContent = "正在尝试动态 import 不存在的模块…";
  status.className = "fb-status";
  try {
    await import("./vendor/morphicons/this-module-does-not-exist.js");
    status.textContent = "意外成功？模块居然存在。";
    status.className = "fb-status err";
  } catch (err) {
    status.textContent = `加载失败（已捕获）→ 图标回退为静态 SVG，按钮功能正常 ✅`;
    status.className = "fb-status ok";
    const host = document.getElementById("fallback-pairs");
    host.hidden = false;
    host.textContent = "";
    for (const name of ["eye", "check", "refresh-cw"]) {
      const cell = document.createElement("div");
      cell.className = "pair-cell";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "m-btn";
      btn.innerHTML = staticIconSvg(name);
      btn.setAttribute("aria-label", `静态图标 ${name}（降级模式）`);
      const cap = document.createElement("span");
      cap.className = "pair-state";
      cap.textContent = `${name} · 静态`;
      let n = 0;
      btn.addEventListener("click", () => {
        cap.textContent = `${name} · 静态（点击 ${++n} 次）`;
      });
      cell.append(btn, cap);
      host.append(cell);
    }
  }
});
