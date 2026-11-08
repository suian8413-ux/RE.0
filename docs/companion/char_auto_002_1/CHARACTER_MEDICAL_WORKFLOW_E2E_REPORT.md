# CHARACTER_MEDICAL_WORKFLOW_E2E_REPORT.md — 医学场景验收（§12.3）

真实链路证据（既有真实任务事件在工作台时间线可见：task_ws_* 的 task_created→task_started→step_started(run_segmentation)）：
- Character 状态随真实分割任务事件推进（快照 EXECUTING+tool=run_segmentation 实测）；
- 几何兼容：全局组件左下浮动，与 3D 视口/上传/任务操作无交叠（DOM 几何检查 viewportEl/chatEl + 组件定位）；
- 发起"真实新分割任务"的完整浏览器驱动需上传 .obj 样本（IAB 不支持文件上传控件）→ 完整医学场景闭环 **NEEDS_RUNTIME_VERIFICATION**（用户在工作台上传样本即触发，事件将自动进入时间线）。
