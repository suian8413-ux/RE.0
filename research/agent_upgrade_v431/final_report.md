# V4.3.1 最终报告（核心业务执行链路）

- 版本：`V4.3.1 — Project-Aware Dynamic Execution Agent（核心执行链路阶段）`
- 日期：2026-11-05
- 基线：`main` / `b0e629b11ad2a8ba38a8bd2b96c4f7d89f122b1c`
- 核心代码提交：`b652b8b8b7a6fff4e2ea9eb124558eade0f99952`（`b652b8b`）

---

## 1. 最终结论

**核心业务执行链路已经打通，真实分割闭环成立：**

```
上传合法 OBJ → file_id/会话关联 → 生成分割计划 → 用户按 task_id 确认
→ 后台 run_segmentation 真实执行 → manifest 核验 → 四态 QC
→ 前端任务卡展示真实进度与结果 → 3D 查看器加载真实单牙结果
```

不是"看起来能回答"，而是有真实产物、真实 manifest、真实 QC 与真实浏览器截图。

本轮**没有**宣称完成的部分：动态任务编排、暂停/恢复/运行中改计划、SSE 前端消费、界面认知地图、完整项目知识系统。这些已明确列为未完成项。

---

## 2. 实际修改的文件

### 2.1 新增

| 文件 | 作用 |
|---|---|
| `src/agent/context/store.py` | FileStore（file_id/真实路径/conversation_id/校验/可用操作）+ TaskStore（task_id/状态/plan_version/事件） |
| `src/agent/context/upload.py` | 上传保存 + 真实网格校验 + 拒绝空壳/损坏文件 |
| `src/agent/features/registry.py` | 按真实工具/权重/校验结果生成可用操作；能力回答 |
| `src/agent/runtime/executor.py` | 重任务单 worker 隔离 + 取消标记 |
| `src/agent/runtime/service.py` | 任务编排、确认续跑、manifest 核验、事件、重启恢复 |
| `tests/test_v431_execution.py` | 超时/续跑/参数注入/能力不调度/唯一目录/事件（17 项） |
| `evals/v431_stage_e2e/http_e2e.py` | HTTP 真实分割闭环验收（12 项） |

### 2.2 修改

`run.py`、`requirements.txt`、`scripts/agent_pipeline.py`、`src/agent/planner.py`、`src/agent/router/router.py`、`src/agent/router/__init__.py`、`src/agent/tools/project_tools.py`、`src/agent/tools/registry.py`、`src/agent/tools/jaw_classifier.py`、`src/agent/backends/segmentation.py`、`src/agent/qc.py`、`src/server/app.py`、`src/ui/teeth_viewer_web.html`、`tests/test_task_planner.py`、`tests/test_agent_router.py`、`tests/test_intent_routing.py`（未改，仍通过）、`tests/test_qc_module.py`、`tests/test_assistant_identity.py`、`tests/test_v42_upload.py`。

> 未修改：模型权重、训练数据、`predict_single` 及分割核心算法。

---

## 3. 根因与修复（对应第一轮审计的 A–G）

| 问题 | 根因 | 本轮修复 |
|---|---|---|
| A 身份认知 | 正则白名单，同义问法漏到 RAG | 保留身份配置；新增能力同义问法识别；能力回答来自真实注册表 |
| B 界面认知 | 无界面地图 | **未实现**（本轮范围外）；已在未完成项列明 |
| C 能力询问误触发 | "分割"关键词直接命中 Skill，缺参返回 blocked | 能力问法先识别（带文件指代才视为执行）；缺文件返回 `needs_input` 的友好引导 |
| D 上传后执行分割 | `file_path` 只进 Planner，不进 Skill 参数；确认重发丢文件 | 统一 `params.input_path` 注入；按 task_id 确认续跑，不重发文本 |
| E 单独上传卡死 | 纯文件被当空查询走 RAG/4B；无超时；全局锁 | 纯文件直接返回文件卡 + 可用操作；不再触发 RAG；前端 180s 超时；移除全局锁 |
| F 文件+文字 | 跨请求无文件上下文 | FileStore + conversation 最近文件；仅"这个文件"等指代时复用；重复上传生成不同 file_id |
| G 任务动态调整 | 固定模板、无 task_id/版本/事件 | 本轮只做"任务化确认 + 续跑 + 取消 + 事件"；**动态改计划/暂停/恢复未实现** |

### 3.1 十个授权项的完成情况

| # | 授权项 | 状态 | 说明 |
|---|---|---|---|
| 1 | 统一文件上下文（file_id/真实路径/conversation_id） | 完成 | SQLite FileStore；真实保存路径；会话最近文件 |
| 2 | file_path 进入 Skill 参数 | 完成 | Router 统一注入 `params["input_path"]`；Skill 与计划共享 |
| 3 | 确认关联 task_id/file_id | 完成 | `/api/tasks/<id>/confirm`；计划/文件落库；不重发文本 |
| 4 | 复用规则版文件/确认/唯一目录语义 | 完成 | 唯一 `output_dir`、确认后执行、只走既有 `run_segmentation` |
| 5 | 纯文件不进入 RAG/4B | 完成 | `waiting_for_user` + 文件卡；HTTP/浏览器验证 |
| 6 | 修复全局锁跨会话阻塞 | 完成 | 专业版无全局锁；规则版按 session 锁；重任务单 worker |
| 7 | timeout_s 生效 + 前端超时/清理 | 完成 | 守护线程超时；前端 AbortController；finally 恢复状态 |
| 8 | 解释器/依赖自检 | 完成 | `run.py` 自检 flask/torch/pydantic/trimesh/mcp；mcp 写入 requirements；可选导入 |
| 9 | 真实分割闭环 | 完成 | HTTP 12/12；浏览器 8 步；14 颗牙 + manifest + QC + 3D |
| 10 | 上传后分割入口 | 完成 | 文件卡动态操作：牙齿分割/检查后分割/模型检查；不可用项给原因 |

---

## 4. 真实分割结果

### 4.1 HTTP 闭环

- 任务：`task_20261105_085800_c8fcf8b3`
- 文件：`file_04a6b4d64ad1434e`
- 样本：`00OMSZGW_v431_20261105_085804`
- 目录：`D:\RE.0\output\00OMSZGW_v431_20261105_085804`
- 牙数：14（FDI 31–37、41–47）
- manifest：`status=success`、`jaw=lower`、`mode=cut`
- QC：`WARNING`（result/task 全 PASS；output 仅 `agent/reports` 未导出，可选）
- 耗时：40.3s（含判颌、分割、manifest 核验、QC）
- 断言：12/12 PASS

### 4.2 浏览器闭环

- 任务：`task_20261105_123815_61ede371`
- 样本：`00OMSZGW_v431_20261105_123826`
- 目录：`D:\RE.0\output\00OMSZGW_v431_20261105_123826`
- 牙数：14；manifest success；lower/cut
- 3D 加载：true；QC 渲染：true
- 截图：`research/agent_upgrade_v431/screenshots/01~08*.png`
- 控制台：仅 favicon 404；无失败请求

### 4.3 未覆盖/失败的真实尝试（如实记录）

- 首次真实闭环（`output/000MSZGW_v431_20261105_084830`）在 `get_sample_info` 报"病例不存在"，原因是自定义 `output_dir` 与 `sample_id` 不一致；已修复并重跑。
- 开发中一次分割在 300s 被超时判失败（产物随后完成）；已将默认超时调整为 900s，并在报告中说明"线程无法安全强杀"的限制。
- 这些失败尝试**没有**被计入成功；最终成功样本为 085804 与 123826。

---

## 5. 测试结果

| 层级 | 结果 |
|---|---|
| 单元/回归（13 套件） | **294/294 PASS** |
| HTTP 真实闭环 | **12/12 PASS** |
| 浏览器真实闭环 | **通过**（任务完成 / 3D / QC） |
| 核心指标（任务书 §12.5） | 除动态调整（未实现）与多轮任务指代（部分）外，其余达标 |

详见 `test_report.md`、`test_results.json`、`browser_e2e_report.md`。

---

## 6. 未完成 / 遗留问题

1. **动态任务编排**：运行中改计划、暂停/恢复、`plan_version` 递增、依赖重算未实现；字段与接口已预留（`plan_version`、`task_events`、`should_cancel`、SSE 端点）。
2. **SSE 前端消费**：后端 `/api/tasks/<id>/events` 可用，前端仍用 900ms 轮询。
3. **任务指代**：支持"这个文件/该文件"，不支持"刚才那个任务/上一个结果"。
4. **界面认知/项目知识**：无 UI 地图、无项目结构索引、无完整功能注册表（本轮只做文件级可用操作）。
5. **并发压力**：未做多会话并发压测；设计为按会话锁 + 单 worker。
6. **CDN 依赖**：前端 Three.js 从 unpkg 加载，代理阻断时整个页面模块不执行；建议后续 vendored 到本地。
7. **QC WARNING**：新分割默认 `agent/reports` 未导出，整体为 WARNING 而非 PASS；这是诚实的可选产物状态，不是失败。
8. **超时语义**：超时只保证调用方不再等待，无法强杀正在执行的 Python 线程；极端情况下产物可能在任务标记失败后才写完。
9. **认证/权限**：仍为本机单用户模型，未引入登录与角色。

---

## 7. 验收标准对照（任务书 §16）

| 标准 | 本轮结论 |
|---|---|
| 第一：懂项目 | 部分：核心执行链路已理解并改造；完整项目索引/界面地图未做 |
| 第二：懂用户 | 能力询问 vs 执行请求已区分；任务修改/追问未做 |
| 第三：懂文件 | 完成：file_id、真实路径、会话关联、校验、参数传递 |
| 第四：会规划 | 部分：确定性分割/检查计划；动态调整未做 |
| 第五：会执行 | 完成：真实 `run_segmentation` + manifest + QC |
| 第六：会反馈 | 完成：任务事件 + 轮询步骤 + 结果卡；SSE 未接前端 |
| 第七：会协作 | 部分：可补充文件/追问；运行中改计划未做 |

**因此本轮不能宣称"V4.3.1 全部完成"；可以宣称"核心业务执行链路修复完成，真实分割闭环成立"。**

---

## 8. 提交信息

- 核心代码/测试/报告/截图提交：
  `b652b8b8b7a6fff4e2ea9eb124558eade0f99952`
- 提交信息：`V4.3.1：文件上下文+任务化确认+真实分割闭环`
- 工作区保留：`docs/notes/v43_flask.log`（用户运行服务追加，未覆盖）、`.workbuddy/` 记忆文件、测试服务日志（未提交）

---

*本报告基于真实执行结果；未测试项已标注，未把 blocked/超时/未执行标记为成功。*
