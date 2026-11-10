// 全局 Character 组件（CHAR-AUTO-002.1 Phase 4）
// 与 Character 工作台共享同一状态来源（/api/v5/character，2s 轮询）。
// 可收纳（pill ⇄ 卡片）、可隐藏（localStorage 记忆）。
import { createCharacterPoller, characterState, mapEventToMessage } from './character_client.js';

const $ = (id) => document.getElementById(id);
const LS_HIDE = 'v5_char_widget_hidden';
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

const widget = $('charWidget');
if (localStorage.getItem(LS_HIDE) === '1') widget.classList.add('hidden');
$('cwPill').onclick = () => widget.classList.toggle('open');
$('cwHide').onclick = (e) => {
  e.stopPropagation();
  widget.classList.remove('open');
  widget.classList.add('hidden');
  localStorage.setItem(LS_HIDE, '1');
};

let lastMsgKey = '';

createCharacterPoller({
  intervalMs: 2000,
  onUpdate: (data) => {
    const snap = data.snapshot || {};
    // G2：规划期无事件词，后端经 phase_hint 显式给出；前端不自行推断
    const effState = (snap.state === 'THINKING' && data.phase_hint === 'planning')
      ? 'PLANNING' : (snap.state || '');
    const cs = characterState(effState);
    widget.style.display = '';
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
    }
    $('gwSub').textContent = snap.state === 'EXECUTING' && snap.tool
      ? `正在 ${snap.tool}` : cs.desc;
    $('gwGlyphWrap').classList.toggle('executing', snap.state === 'EXECUTING');
  },
  onError: (e) => {
    if (e) $('gwSub').textContent = `同步异常（${e.code || 'ERR'}）`;
  },
});
