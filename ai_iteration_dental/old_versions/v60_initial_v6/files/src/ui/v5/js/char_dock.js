// 工作台 Character 停靠条（RE0-FUSION-DESIGN-001 §3.1，§4.5 统一工作空间）
// wb-left 底部的角色联动条：状态词 + 当前工具 + 一句话动态 + 等待确认呼吸提示。
// 数据来源与全局 widget / Character 工作台同源（/api/v5/character，共享轮询）；
// 前端只消费快照与事件，不自行推断 Agent 业务状态（character_client §2.3 契约）。
import { subscribeCharacter, characterState, mapEventToMessage } from './character_client.js';

const LS_COLLAPSE = 'v5_char_dock_collapsed';

export function mountCharDock() {
  const dock = document.getElementById('charDock');
  if (!dock) return { destroy() {} };

  const $ = (id) => document.getElementById(id);
  const glyphEl = $('cdGlyph');
  const stateEl = $('cdState');
  const toolEl = $('cdTool');
  const msgEl = $('cdMsg');
  const toggleBtn = $('cdToggle');

  const collapsed = localStorage.getItem(LS_COLLAPSE) === '1';
  dock.classList.toggle('collapsed', collapsed);

  toggleBtn.addEventListener('click', () => {
    const next = !dock.classList.contains('collapsed');
    dock.classList.toggle('collapsed', next);
    localStorage.setItem(LS_COLLAPSE, next ? '1' : '0');
  });
  // 收起时点击头像展开；等待确认时点击聚焦右侧确认条
  glyphEl.addEventListener('click', () => {
    if (dock.classList.contains('collapsed')) {
      dock.classList.remove('collapsed');
      localStorage.setItem(LS_COLLAPSE, '0');
      return;
    }
    if (dock.classList.contains('waiting')) {
      document.querySelector('.ac-confirmbar button, .ac-confirm button, .ac-log')
        ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  });

  let lastMsgKey = '';

  const render = (data, err) => {
    if (err) {
      stateEl.textContent = '同步异常';
      msgEl.textContent = `无法获取角色状态（${err.code || 'ERR'}），Agent 功能不受影响`;
      dock.classList.remove('waiting');
      return;
    }
    const snap = data.snapshot || {};
    // G2：规划期无事件词，后端经 phase_hint 显式给出
    const effState = (snap.state === 'THINKING' && data.phase_hint === 'planning')
      ? 'PLANNING' : (snap.state || '');
    const cs = characterState(effState);

    if (glyphEl.textContent !== cs.glyph) {
      glyphEl.textContent = cs.glyph;
      glyphEl.classList.remove('pop');
      void glyphEl.offsetWidth;
      glyphEl.classList.add('pop');
    }
    stateEl.textContent = cs.label;
    stateEl.style.color = cs.dot;
    const showTool = snap.state === 'EXECUTING' && snap.tool;
    toolEl.hidden = !showTool;
    if (showTool) toolEl.textContent = snap.tool;

    const events = data.events || [];
    const last = events.length ? mapEventToMessage(events[events.length - 1]) : null;
    const key = last ? `${last.text}@${last.time}` : cs.desc;
    if (key !== lastMsgKey) {
      lastMsgKey = key;
      msgEl.textContent = last ? `${last.time} ${last.text}${last.tool ? `（${last.tool}）` : ''}` : cs.desc;
    }

    // 等待确认：呼吸提示 + 引导点击
    const waiting = effState === 'WAITING_CONFIRMATION';
    dock.classList.toggle('waiting', waiting);
    if (waiting) msgEl.textContent = '需要您在右侧确认后继续执行 →';
  };

  const unsubscribe = subscribeCharacter(render, (e) => render(null, e || {}));
  dock.hidden = false;
  return { destroy: unsubscribe };
}
