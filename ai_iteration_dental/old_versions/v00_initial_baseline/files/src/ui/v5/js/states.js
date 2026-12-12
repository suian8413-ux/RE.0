// RE.0 V5 状态映射（A1U3_state_contract 层3 冻结；states.js 单一出口）
// 前端不推导任务状态：一切状态词来自后端响应，这里只做展示映射。

// V5 对外 12 态 → { 展示词, 徽标 class, 允许操作 }
export const TASK_STATES = {
  CREATED:               { label: '已创建',     cls: 'b-neutral', actions: ['cancel'] },
  PLANNING:              { label: '规划中',     cls: 'b-running', actions: [] },
  WAITING_USER:          { label: '等待补充',   cls: 'b-warning', actions: ['reply'] },
  WAITING_CONFIRMATION:  { label: '等待确认',   cls: 'b-warning', actions: ['confirm', 'reject'] },
  // B006-R01/G-P5-01：任务库（payload/status 列）使用长形状态词，
  // 与 chat 响应的短形并存——展示映射必须两形齐备，否则 12 条历史
  // 挂起任务在 v5 前端无状态无按钮。
  WAITING_FOR_CONFIRMATION: { label: '等待确认', cls: 'b-warning', actions: ['confirm', 'reject'] },
  QUEUED:                { label: '排队中',     cls: 'b-neutral', actions: ['cancel'] },
  RUNNING:               { label: '运行中',     cls: 'b-running', actions: ['cancel'] },
  PAUSED:                { label: '已暂停',     cls: 'b-review',  actions: ['resume', 'cancel'] },
  COMPLETED:             { label: '已完成',     cls: 'b-success', actions: [] },
  FAILED:                { label: '失败',       cls: 'b-danger',  actions: ['replan'] },
  CANCELLED:             { label: '已取消',     cls: 'b-muted',   actions: ['replan'] },
  INTERRUPTED:           { label: '已中断',     cls: 'b-muted',   actions: ['replan'] },
  NEEDS_REVIEW:          { label: '待人工复核', cls: 'b-review',  actions: ['review'] },
};

// 未实现能力开关（state_contract §5/§7：实现合并前前端不得渲染对应交互）
export const FEATURE_FLAGS = {
  pause_resume: false,   // NOT_IMPLEMENTED
  gpu_monitor: false,    // not_monitored
  artifact_acceptance: false, // 验收字段规划中
};

// Step 内部词 → 展示词（state_contract 层3 附表）
export const STEP_STATES = {
  pending: '待执行', planning: '规划中', running: '执行中',
  needs_confirmation: '等待确认', succeeded: '已完成', failed: '失败',
  cancelled: '已取消', interrupted: '已中断', paused: '已暂停',
};

export function taskState(name) {
  return TASK_STATES[name] || { label: name || '未知', cls: 'b-muted', actions: [] };
}
export function stepState(name) {
  return STEP_STATES[name] || name || '未知';
}

// V4 旧展示词（仅 /api/tasks 旧任务兼容显示）
export const LEGACY_STATES = {
  succeeded: { label: '已完成', cls: 'b-success' },
  failed: { label: '失败', cls: 'b-danger' },
  cancelled: { label: '已取消', cls: 'b-muted' },
  interrupted: { label: '已中断', cls: 'b-muted' },
  needs_review: { label: '等待确认', cls: 'b-warning' },
  running: { label: '运行中', cls: 'b-running' },
  pending: { label: '已创建', cls: 'b-neutral' },
  needs_input: { label: '等待补充', cls: 'b-warning' },
};

// ── Character 10 态（CHAR-AUTO-002.1；状态词来自 /api/v5/character 快照） ──
export const CHARACTER_STATES = {
  IDLE:                { label: '空闲',     cls: 'b-neutral',  dot: '#8aa39a', glyph: '😊', desc: '当前没有活动任务' },
  LISTENING:           { label: '聆听',     cls: 'b-running',  dot: '#3b82f6', glyph: '👂', desc: '正在接收输入' },
  THINKING:            { label: '思考中',   cls: 'b-running',  dot: '#3b82f6', glyph: '💭', desc: '正在理解与规划' },
  PLANNING:            { label: '规划中',   cls: 'b-running',  dot: '#3b82f6', glyph: '🗺️', desc: '正在生成计划' },
  EXECUTING:           { label: '执行中',   cls: 'b-running',  dot: '#14b8a6', glyph: '⚙️', desc: '正在调用工具执行' },
  WAITING_CONFIRMATION:{ label: '等待确认', cls: 'b-warning',  dot: '#f59e0b', glyph: '✋', desc: '需要您到工作台确认' },
  COMPLETED:           { label: '已完成',   cls: 'b-success',  dot: '#10b981', glyph: '🎉', desc: '本轮任务成功结束' },
  WARNING:             { label: '注意',     cls: 'b-warning',  dot: '#f59e0b', glyph: '⚠️', desc: '取消/中断/恢复，需要关注' },
  ERROR:               { label: '异常',     cls: 'b-danger',   dot: '#ef4444', glyph: '🛑', desc: '执行出现错误' },
  OFFLINE:             { label: '离线',     cls: 'b-muted',    dot: '#8aa39a', glyph: '🌙', desc: 'Character 运行时不可用' },
};
export function characterState(name) {
  return CHARACTER_STATES[name] || { label: name || '未知', cls: 'b-muted', dot: '#8aa39a', glyph: '❔', desc: '' };
}
