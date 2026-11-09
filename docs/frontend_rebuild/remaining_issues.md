# RE.0 遗留问题与风险清单

> 只列真实存在、需要后续处理的事项；按影响排序。

## P0 — 需要后端修复（本轮未改核心语义）

### 1. 分割成功被主仓执行器误判为 FAILED
- 现象：`run_segmentation` 实际生成 manifest（`status=success`）、13 个 STL/GLB，但任务终态为 `FAILED`，错误“分割完成但未检出牙齿”。
- 证据：`task_20261109_195608_a54b662f` / `output/fe747fd4_72a55394_00OMSZGW_v431_20261109_195608`。
- 已知原因（历史记录）：主仓执行器只认 `teeth/tooth_count`，缺 `fdi_ids` 字段。
- 前端已做：`sampleFromTask()` 从 `plan.args.output_dir` 救援，展示“产物存在，需人工复核”与三维/QC/产物入口。
- 仍需：后端修复判定逻辑与状态语义；修复前任务中心会继续显示 FAILED。

### 2. 无认证 / 无权限 / `/output` 无鉴权
- 全站无登录、无角色权限；`/output/<path>` 可直接访问。
- 同时存在 `/api/download-to-desktop*`（复制到服务器桌面）遗留端点。
- 前端未使用桌面下载端点，也未宣称多用户能力。
- 部署到非本机环境前必须加认证、收敛静态产物访问、移除或限制桌面端点。

## P1 — 功能缺口（后端不存在或受限）

### 3. 没有文件列表/源文件下载端点
- 只有 `POST /api/v5/files` 上传与会话消息里的附件元信息；`/api/files/list` 404。
- 文件与产物页只展示会话附件元信息，明确标注不可下载。

### 4. 知识库没有独立 HTTP 搜索端点
- 只能经 Agent 的知识意图调用 `search_docs`；知识库页为此设计，不伪造 API。

### 5. 病例没有患者主数据/CRUD/分页
- 病例 = `output/` 样本目录；`/api/samples` 全量扫描，只返回 name/tooth_count。
- 前端最多读取 80 个样本并客户端过滤；样本继续增长时需分页或索引。

### 6. QC 没有逐牙四态接口
- `/api/qc/<sample>` 返回 result/output/task 三类报告与 check 列表。
- 牙位图谱的逐牙“警告/非流形”来自 `agent/metrics.json` 的 summary，不是正式逐牙 QC 结论；页面已如实说明。

### 7. 任务队列串行、推理分钟级
- 执行器 `max_workers=1`；前端展示计划步骤与进度，但没有排队位置/预计时间。
- 长任务依赖轮询/SSE；SSE 服务端上限 600s。

## P2 — 前端已知限制

### 8. WebGL 上下文丢失未做恢复
- 多标签页同时打开多个三维视口可能触发浏览器 WebGL context 限制；当前只显示加载失败/空白，未实现 context-lost 恢复按钮。
- 建议：监听 `webglcontextlost`，提示刷新或重建 renderer。

### 9. 浏览器内整颌成功链路未直接验证
- 已通过 HTTP 完成整颌真实链路；浏览器 UI 只验证了“小文件上传 → 授权 → 执行 → 结果”。
- 原因：浏览器自动化无法直接提供 20MB 本地文件路径；不影响 API 与 UI 组件的真实性，但建议人工用整颌文件走一次 UI。

### 10. 移动端未做真机验收
- 已实现 1440/1240/1040/900/720 断点与窄屏折叠导航；未在 375px 真机逐页验收。

### 11. Character 浮层轮询
- 全局 Character 组件每 2s 轮询 `/api/v5/character`；长时间多标签页会增加请求量。
- 已提供隐藏记忆（localStorage），但不是按页面暂停。

## P3 — 工程与工作区风险

### 12. 并行 AI 产物未合并
- 工作区中残留未跟踪文件 `src/ui/v5/css/viewer.css`，疑似其他开发线/并行会话生成；本轮页面未引用，保持原样、未删除、未纳入提交。
- 本轮开发期间还出现过 `js/pages/*.js`、`js/data.js` 等并行文件，后续已被并行会话移除；未影响本轮页面（本轮页面只引用 `js/ui.js / shell.js / api_client.js / agent_console.js / viewport.js / fdi.js / data/cases.js`）。

### 13. 其他未提交/未跟踪内容
- `docs/notes/*.log`、`research/agent_upgrade_v5/**`、`.workbuddy/memory/*.md`、`output/agent/**` 等为既有开发产物，本轮不纳入提交。
- 本轮提交只包含 `src/ui/v5/**` 与 `docs/frontend_rebuild/**`（以及审计文档，如纳入）。

### 14. 确认凭据倒计时依赖客户端时钟
- 前端用 `expires_in_s` + 本地 `issuedAt` 计算倒计时；真正有效性由服务端校验。客户端时钟偏差只影响显示，不影响授权安全。

### 15. 并行文件可能继续变化
- 若其他开发线仍在写同一 `src/ui/v5` 目录，可能出现覆盖。本轮结束时已确认相关文件在最后修改后稳定；建议后续以 Git 提交为基线协作。
