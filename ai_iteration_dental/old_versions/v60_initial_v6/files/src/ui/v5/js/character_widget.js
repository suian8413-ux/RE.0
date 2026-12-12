// 全局 Character 组件（CHAR-AUTO-002.1 Phase 4）
// 与 Character 工作台共享同一状态来源（/api/v5/character，2s 轮询）。
// 可收纳（pill ⇄ 卡片）、可隐藏（localStorage 记忆）。
// RE.0-P2 P1-C：圆形头像补齐**拖动 + 位置恢复**（原实现完全没有拖动）；
// 严格不新增任何点击互动（点击仍只做原有 pill 展开/收起）。
import { subscribeCharacter, characterState, mapEventToMessage } from './character_client.js';

const $ = (id) => document.getElementById(id);
const LS_HIDE = 'v5_char_widget_hidden';
const LS_POS = 'v5_char_widget_pos';
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

// P0：模块级 null 防御——DOM 缺失时静默退出（Host 未注入/模板变更场景），
// 不再整模块抛错死亡且被 shell.js 吞掉（取证 M-6）。
const widget = $('charWidget');
if (!widget) {
  console.warn('[char-widget] #charWidget 不存在，组件未激活（Host 未注入或 id 变更）');
} else {
  initCharacterWidget();
}

function initCharacterWidget() {
  // P0：恢复用户隐藏态（.hidden 类级显隐，与 Host 的内联 display 正交不互覆）。
  // 刷新后隐藏态也要有恢复入口（ghost），否则隐藏=单向门（M-4）。
  if (localStorage.getItem(LS_HIDE) === '1') {
    widget.classList.add('hidden');
    mountGhost();
  }

  // P0 M-4：隐藏后的恢复入口（ghost 小圆钮，原实现隐藏=单向门）。只在隐藏期间存在；
  // 可见性跟随页面策略（renderWidgetState 内同步：页面策略隐藏的页面不显示 ghost）。
  function mountGhost() {
    if (document.getElementById('cwGhost')) return;
    const g = document.createElement('button');
    g.id = 'cwGhost';
    g.className = 'char-widget-ghost';
    g.type = 'button';
    g.title = '恢复角色浮层';
    g.setAttribute('aria-label', '恢复角色浮层');
    g.textContent = '😊';
    g.addEventListener('click', (e) => {
      e.stopPropagation();
      localStorage.removeItem(LS_HIDE);
      widget.classList.remove('hidden');
      g.remove();
    });
    document.body.appendChild(g);
    g.style.display = widget.style.display === 'none' ? 'none' : '';
  }
  const unmountGhost = () => { document.getElementById('cwGhost')?.remove(); };

  $('cwHide').onclick = (e) => {
    e.stopPropagation();
    widget.classList.remove('open');
    widget.classList.add('hidden');
    localStorage.setItem(LS_HIDE, '1');
    mountGhost();
  };

// ── P0 交互状态机（P2 收尾后重构）：明确 IDLE/PRESSED/DRAGGING/CLICK_PENDING ──
// 规则（任务 §四）：
//   pointerdown(pill 区域) → PRESSED（建立捕获，记录起点）
//   移动 ≥6px → DRAGGING（头像实时跟随，任意方向自由拖动）
//   pointerup：DRAGGING → 保存位置，抑制误点击；PRESSED → CLICK_PENDING → 切换全身形象
//   pointercancel → IDLE（清理，不触发点击）
//   拖动与点击互斥；卡片区域点击不触发展开。
// 「单击头像展开全身形象」为用户指定的基础交互（原「呼出」语义）；
// pill 内 FAB 按钮保留为显式展开入口，cwCollapse 收起、cwHide 隐藏均不变。
(() => {
  if (!widget) return;
  const THRESHOLD = 6;
  let state = 'IDLE';        // IDLE | PRESSED | DRAGGING
  let press = null;          // { dx, dy, x0, y0, id }
  let dragGuard = false;     // DRAGGING 结束后抑制紧随而来的 click
  let clickTimer = 0;

  document.addEventListener('click', (e) => {
    if (!dragGuard) return;
    e.stopPropagation();
    e.preventDefault();
  }, true);

  const clamp = (x, y) => ({
    x: Math.min(Math.max(0, x), Math.max(0, innerWidth - widget.offsetWidth)),
    y: Math.min(Math.max(0, y), Math.max(0, innerHeight - widget.offsetHeight)),
  });
  const place = (x, y) => {
    const p = clamp(x, y);
    widget.style.left = `${Math.round(p.x)}px`;
    widget.style.top = `${Math.round(p.y)}px`;
    widget.style.right = 'auto';
    widget.style.bottom = 'auto';
  };
  // 位置恢复（历史位置可能落在外接屏/灵动岛下方：夹回视口）
  try {
    const saved = JSON.parse(localStorage.getItem(LS_POS) || 'null');
    if (saved && Number.isFinite(saved.x) && Number.isFinite(saved.y)) {
      place(saved.x, saved.y);
    }
  } catch { /* 位置损坏用默认停靠点 */ }

  const toggleFullBody = () => {
    // 用户指定：单击头像 = 展开/收起全身形象。__charExpand 由 shell.js
    // 全身层控制器提供；缺失时降级为原卡片 toggle（不丢失状态入口）。
    if (window.__charExpand && typeof window.__charExpand.toggle === 'function') {
      window.__charExpand.toggle();
    } else {
      widget.classList.toggle('open');
    }
  };

  widget.addEventListener('pointerdown', (e) => {
    if (e.target.closest('button')) return;          // 隐藏/展开按钮不进入状态机
    if (!e.target.closest('#cwPill')) return;        // 卡片区域点击不触发展开/拖动
    if (e.button !== undefined && e.button !== 0) return;
    const r = widget.getBoundingClientRect();
    press = { dx: e.clientX - r.left, dy: e.clientY - r.top,
              x0: e.clientX, y0: e.clientY, id: e.pointerId };
    state = 'PRESSED';
    // pointerdown 即捕获：拖出 widget 后 pointermove 才能持续送达。
    // 捕获会把 click 重定向到 widget 根元素 → pill 的 onclick 收不到，
    // 因此点击语义由 PRESSED→pointerup 手动执行（见 endPress）。
    try { widget.setPointerCapture(e.pointerId); } catch { /* 拖动是增强能力 */ }
  });
  const onPointerMove = (e) => {
    if (!press || (state !== 'PRESSED' && state !== 'DRAGGING')) return;
    if (e.pointerId !== undefined && press.id !== undefined && e.pointerId !== press.id) return;
    if (state === 'PRESSED') {
      if (Math.hypot(e.clientX - press.x0, e.clientY - press.y0) < THRESHOLD) return;
      state = 'DRAGGING';
      dragGuard = true;
      widget.classList.add('dragging');
    }
    place(e.clientX - press.dx, e.clientY - press.dy);
  };
  widget.addEventListener('pointermove', onPointerMove);
  // P0 M-9 同源加固：setPointerCapture 在个别环境（CDP 注入、系统打断、命中测试
  // 未按预期重定向）下不会把 widget 边界外的 pointermove 送达捕获元素，导致
  // 「按下后首帧即离开 widget」的拖动手势退化成误点击展开。window 级兜底与
  // pointerup 兜底对称：同一处理函数幂等，正常路径仅多一次 IDLE 早退判断。
  window.addEventListener('pointermove', onPointerMove);
  const endPress = (e) => {
    if (state !== 'PRESSED' && state !== 'DRAGGING') return;
    const wasDragging = state === 'DRAGGING';
    state = 'IDLE';
    widget.classList.remove('dragging');
    try { widget.releasePointerCapture(e.pointerId); } catch { /* 已释放则忽略 */ }
    if (!wasDragging) {
      // PRESSED → CLICK_PENDING：单击头像 = 展开/收起全身形象。
      state = 'CLICK_PENDING';
      clearTimeout(clickTimer);
      toggleFullBody();
      clickTimer = setTimeout(() => { state = 'IDLE'; }, 120);
      return;
    }
    const r = widget.getBoundingClientRect();
    localStorage.setItem(LS_POS, JSON.stringify({ x: Math.round(r.left), y: Math.round(r.top) }));
    // 复位抑制标记：等 click 事件走完（捕获段消费后）
    setTimeout(() => { dragGuard = false; }, 0);
  };
  widget.addEventListener('pointerup', endPress);
  widget.addEventListener('pointercancel', (e) => {
    // CANCELLED：清理状态，不触发点击、不保存位置
    if (state === 'IDLE') return;
    state = 'IDLE';
    widget.classList.remove('dragging');
    try { widget.releasePointerCapture(e.pointerId); } catch { /* 已释放则忽略 */ }
  });
  // P0 M-9：pointerup 丢失自愈。capture 被系统打断（窗口切换/alt-tab/触摸取消）
  // 时 pointerup 可能不达 widget，状态永久卡 DRAGGING（实测复现：dragging 类
  // 不除、后续 pointermove 直接位移）。window 级兜底：endPress 有状态检查，
  // 正常路径已在 widget 上消费过一次，此处第二次调用是幂等空转。
  window.addEventListener('pointerup', endPress);
  window.addEventListener('blur', () => {
    if (state === 'IDLE') return;
    state = 'IDLE';
    widget.classList.remove('dragging');
    dragGuard = false;
  });
})();

let lastMsgKey = '';

subscribeCharacter((data, err) => {
  // P0 M-1/M-3：轮询回调只更新内容，**不再写 widget.style.display** ——
  // 显隐唯一写者是 shell.js Character Host（页面策略 showWidget）。
  // 后端离线时头像保持页面策略状态（内容降级为同步异常），不再绑架显示链。
  const ghost = document.getElementById('cwGhost');
  if (ghost) ghost.style.display = widget.style.display === 'none' ? 'none' : '';
  const sub = $('gwSub');
  if (err) {
    if (sub) sub.textContent = `同步异常（${err.code || 'ERR'}）`;
    return;
  }
  const snap = data.snapshot || {};
  // G2：规划期无事件词，后端经 phase_hint 显式给出；前端不自行推断
  const effState = (snap.state === 'THINKING' && data.phase_hint === 'planning')
    ? 'PLANNING' : (snap.state || '');
  const cs = characterState(effState);
  const glyphEl = $('gwGlyph');
  if (glyphEl.textContent !== cs.glyph) {
    glyphEl.textContent = cs.glyph;
    glyphEl.classList.remove('pop');
    void glyphEl.offsetWidth;
    glyphEl.classList.add('pop');
  }
  $('gwDot').style.background = cs.dot;
  $('gwState2').textContent = cs.label;
  $('gwState').textContent = `${cs.label}${snap.is_degraded ? '（曾降级）' : ''}`;
  $('gwTask').textContent = snap.task_id || '—';
  $('gwTool').textContent = (snap.state === 'EXECUTING' && snap.tool) ? snap.tool : '—';
  $('gwTaskStatus').textContent = snap.task_status || '—';
  const pet = (data.adapters || []).find(a => a.type === 'pet_jsonl') || {};
  $('gwPet').textContent = pet.started ? '已连接' : '未启用/离线';
  // 最近一条重要消息（从事件映射；无事件时显示状态描述）
  const events = data.events || [];
  const last = events.length ? mapEventToMessage(events[events.length - 1]) : null;
  const key = last ? `${last.text}@${last.time}` : cs.desc;
  if (key !== lastMsgKey) {
    lastMsgKey = key;
    $('gwMsg').textContent = last ? `${last.time} ${last.text}${last.tool ? `（${last.tool}）` : ''}` : cs.desc;
    // P1-C C3：真实 Agent 事件 → 全身层气泡（仅全身层可见时显示；
    // 文案来自真实事件映射，绝不编造状态；与灵动岛不冲突——灵动岛管任务面板）
    if (last) showEventBubble(last.text);
  }
  sub.textContent = snap.state === 'EXECUTING' && snap.tool
    ? `正在 ${snap.tool}` : cs.desc;
  $('gwGlyphWrap').classList.toggle('executing', snap.state === 'EXECUTING');
});

// ── P1-C C3：全身层真实事件气泡（服务端真实事件驱动；静默失败不影响主站） ──
let bubbleTimer = 0;
function showEventBubble(text) {
  try {
    const layer = $('cwExpanded');
    if (!layer || layer.hidden) return;               // 全身层未展开：不打扰
    // 点击互动气泡展示期内让位（shell.js say() 设置的窗口），不覆盖用户刚触发的反馈
    if (typeof window.__cwSayUntil === 'number' && Date.now() < window.__cwSayUntil) return;
    const bubble = $('cwBubble');
    if (!bubble) return;
    bubble.textContent = String(text || '').slice(0, 80);
    bubble.hidden = false;
    bubble.classList.add('show');
    // 隐藏定时器与 shell.js 点击气泡共用同一槽位（window.__cwBubbleTimer），
    // 避免先前气泡的 pending 定时器把新气泡中途藏掉
    clearTimeout(bubbleTimer);
    clearTimeout(window.__cwBubbleTimer);
    bubbleTimer = setTimeout(() => {
      bubble.classList.remove('show');
      bubble.hidden = true;
    }, 4200);
    window.__cwBubbleTimer = bubbleTimer;
  } catch { /* 气泡是装饰能力 */ }
}
}
