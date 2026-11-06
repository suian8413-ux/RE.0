// RE.0 V5 状态映射（A1U3_state_contract 层3 冻结；states.js 单一出口）
// 前端不推导任务状态：一切状态词来自后端响应，这里只做展示映射。

// V5 对外 12 态 → { 展示词, 徽标 class, 允许操作 }
export const TASK_STATES = {
  CREATED:               { label: '已创建',     cls: 'b-neutral', actions: ['cancel'] },
  PLANNING:              { label: '规划中',     cls: 'b-running', actions: [] },
  WAITING_USER:          { label: '等待补充',   cls: 'b-warning', actions: ['reply'] },
  WAITING_CONFIRMATION:  { label: '等待确认',   cls: 'b-warning', actions: ['confirm', 'reject'] },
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
