# RE.0 V5.0 Phase 1.0 — V4 回归保护清单

| 项 | 内容 |
|---|---|
| 子阶段 | Phase 1.0：启动前保护与现状冻结 |
| 核查时间 | 2026-11-05 21:23 ~ 21:26 GMT+8 |
| 性质 | **清单整理 + 只读取证；本轮未运行任何测试、未执行真实分割** |
| 状态 | `PHASE1_0_COMPLETED_WAITING_FOR_USER_REVIEW` |

**四类信息标记**：`[本轮实测]` / `[V4.3.1 历史记录]` / `[未检查 / 无法确认]` / `[后续阶段待核实]`。本清单中「通过 / PASS / 10 步 / 14/14」等字样**一律来自历史材料**，不代表本轮或 V5.0 已复测。

---

## 1. 历史验收基线（`[V4.3.1 历史记录]`，非本轮复测）

| 验收项 | V4.3.1 已有结果 | 出处 |
|---|---:|---|
| 单元/回归 | **312/312 PASS**（14 套件） | `research/agent_upgrade_v431/test_report.md:28-44` |
| HTTP 真实分割闭环 | **14/14 PASS** | `test_report.md:64-77`、`docs/notes/v431_http_e2e.json` |
| 浏览器真实闭环 | **10 步通过** | `browser_e2e_report.md`、`screenshots/01~10` |
| 重启恢复专项 | **PASS**（单进程） | `restart_recovery_report.md`、`tests/test_v431_recovery.py` |
| 并发专项 | **PASS** | `evals/v431_stage_e2e/concurrency_check.py`、`docs/notes/v431_concurrency.json` |
| 结项判定 | `final_report.md:26`「V4 正式结项」；`:220`「后续开发以 V5.0 Agent-first 总体架构方案为准」 | `final_report.md` |

`[本轮实测]` 上述材料文件均存在；`tests/test_*.py` 34 个、`evals/**/*.py` 13 个、`evals/v431_stage_e2e/` 3 个专项脚本均存在。**本轮未执行其中任何一个。**

> 计划书 §1.1 已明确：「这些数据属于 V4.3.1 历史验收结果，不代表 V5.0 已完成同样的测试。」

---

## 2. 必须保护的 10 项功能（计划书 §5.1）

`[本轮实测]` 列 = 本轮只读确认的文件存在性/mtime；**不代表功能已验证**。

| # | 功能 | 保护要求 | 主要代码 / 端点 | 本轮只读取证 |
|---|---|---|---|---|
| 1 | 真实牙齿分割 | 输入输出正确，不能退化 | `src/agent/backends/segmentation.py`、`src/inference/predictor.py::predict_single`、`project_tools.py:418-435`、`schemas.py` | 文件存在，mtime 均为 V4.3.1 期间；**未执行分割** |
| 2 | ToolRegistry | 权限、参数校验、超时有效 | `src/agent/tools/registry.py`（7056 B，mtime 08:40） | 文件存在，**未运行 `test_agent_tools`** |
| 3 | TaskService | 状态、事件、恢复有效 | `src/agent/runtime/service.py`（20486 B，mtime 13:28）、`context/store.py`（13618 B，mtime 13:27）、`runtime/executor.py` | 文件存在，**未运行 `test_v431_execution` / `test_v431_recovery`** |
| 4 | QC | 四态检查保持正确 | `src/agent/qc.py`（10256 B，mtime 08:51）、`app.py:567 /api/qc/<id>` | 文件存在，**未运行 `test_qc_module`** |
| 5 | VLM 工具选择 | 结构化输出与工具选择不能退化 | `src/agent/vlm/router.py`、`validators.py`、`prompts.py`、`scripts/vlm_service.py`、`app.py:179-233` | 文件存在；**未启动推理、未运行 `test_vlm_router`** |
| 6 | 旧聊天入口 | 兼容期行为保持 | `app.py:249 /agent/chat`、`chat/agent.py`、`chat/router.py` | 文件存在；**未做 HTTP 探活** |
| 7 | 3D 模型展示 | STL/GLB 加载正常 | `src/ui/teeth_viewer_web.html`（169243 B / 4478 行，mtime 13:14） | 文件存在且 mtime 未变；**Q8：整个 Phase 1 零改动** |
| 8 | 任务历史 | 刷新/重启后可查询 | `context/store.py::TaskStore`、`app.py:631 /api/tasks`、`output/agent/tasks.jsonl` | 文件与数据文件存在（元信息见 workspace_inventory §2）；**未打开 db/未读 JSONL** |
| 9 | 输出保护 | 不覆盖原始结果 | `planner.py:105-119 unique_output_dir()`、`backends/segmentation.py:150-165` 覆盖保护 | `[本轮实测]` `output/00OMSZGW/manifest.json` mtime 仍为 `2026-10-23 20:21`；20+ 个 `_v431_<timestamp>` 唯一目录存在 |
| 10 | 并发隔离 | 不同会话互不干扰 | `runtime/executor.py`（单 worker）、`app.py` 按会话锁 | 文件存在；**未运行并发专项** |

---

## 3. 七条冻结接口契约（`[阶段 0 历史记录]`，迁移期间不得随意变更）

来源：`research/agent_upgrade_v5/phase0/v5_migration_map.md` §3（二次复核逐行核对为 7 条，未增删）。

| # | 契约 | 定义位置 | 主要消费方 | 冻结要求 |
|---:|---|---|---|---|
| 1 | `ToolResult` envelope + `specs()` 输出 | `tools/registry.py:40-46`、`:124-136` | `planner.execute_plan`、`router._route_sample`、`pipeline._format_skill`、**`ChatAgent._call()`（`chat/agent.py:450`）**、**`app.py:225 → VLMRouter → router_messages()`** | 字段不删不改类型；`specs()` 现有字段集兼容，新增字段不得改变 `arguments_schema` 语义 |
| 2 | `AgentRouter.route()` | `router/router.py:358-361` | `scripts/agent_pipeline.py:115`、`tests/test_agent_router.py` | 签名与 `RouteResult.status` 取值不变 |
| 3 | `TaskPlan.to_dict()/from_dict()` | `planner.py:67-83` | `TaskService`、`save_plan()`、前端计划渲染 | 已有字段不删；新增字段须可缺省 |
| 4 | `TaskService.start/confirm/cancel/payload` | `runtime/service.py:137/158/171/256` | `app.py:421`、前端任务卡 | 响应字段保持兼容 |
| 5 | `manifest.json` | `schemas.py:33-45`、`backends/segmentation.py:216-247` | `get_sample_info`、`_verify()`、`qc.py`、前端 3D | `schema_version="1.0"` 向后兼容 |
| 6 | HTTP 路由路径与响应体 | `src/server/app.py`（24 个 `@app.route`） | `src/ui/teeth_viewer_web.html`（硬编码 URL） | 路径不变；新增字段可加 |
| 7 | `PermissionLevel` | `tools/registry.py:29-32` | 14 个 ToolSpec、能力注册表 | 保留 READ/SAFE_ACTION/DANGEROUS 三级；V5 L0/L1/L2 做映射而非替换 |

### 3.1 双链路消费者矩阵（`[阶段 0 历史记录]` TD-31，Phase 1.2 必查）

`ToolRegistry` 被两条链路共用，Phase 1.2 改动时**不能只回归专业版主链路**：

| 消费者 | 位置 | 依赖的契约 | 必须复跑的用例 |
|---|---|---|---|
| `planner.execute_plan()` | `planner.py:256-392` | `registry.call()`、`registry.get()`、`ToolResult.ok` | `test_task_planner`、`test_v431_execution` |
| `TaskService` | `runtime/service.py:_run_inner` | 同上 + 事件回调 | `test_v431_execution`、`test_v431_recovery` |
| `AgentRouter._route_sample()` | `router/router.py:136-158` | `registry.call()` | `test_agent_router` |
| `AssistantPipeline._format_skill` | `scripts/agent_pipeline.py:184-295` | `ToolResult` 字段 | `test_agent_router`、`test_intent_routing` |
| **`ChatAgent._call()`** | `chat/agent.py:448-450` | `registry.call()`、`ToolResult.ok/.data/.error` | `test_agent_chat`（rule + vlm 两种模式） |
| **`ChatAgent._requires_confirmation()`** | `chat/agent.py:442-446` | `registry.get(tool).requires_confirmation` | `test_agent_chat` |
| **`VLMRouter` 工具清单** | `app.py:224-225` → `vlm/router.py:28-38` → `vlm/prompts.py:9-24` | `registry.specs()` 输出的 `name/description/arguments_schema` | `test_vlm_router`、4B 路由评测复核 |
| `ProjectToolbox.build_registry()` | `project_tools.py:581` | 14 个 `ToolSpec` 定义 | `test_agent_tools`、`test_qc_module`（14 工具） |

---

## 4. 测试分层与每子阶段应复跑的用例（计划书 §5.2；**本轮全部未运行**）

| 层级 | 内容 | Phase 1.0 本轮状态 |
|---|---|---|
| 1 静态检查 | 语法/导入/符号/行号核对 | `[本轮实测]` 仅做了只读文件元信息与 Git 核查，**未做代码静态检查** |
| 2 单元测试 | 34 个 `tests/test_*.py`（V4 基线 312/312 属历史） | **未运行** |
| 3 接口测试 | `/api/files`、`/api/tasks/*`、`/api/qc/*`、`/agent/chat`、`/agent/v3/chat` 等 | **未运行**（未做 HTTP 探活） |
| 4 兼容性测试 | 两条聊天链路、14 工具、双事实源查询 | **未运行** |
| 5 回归测试 | 312/312 + HTTP 14/14 + 浏览器 10 步 + 重启/并发专项 | **未运行** |
| 6 真实业务闭环 | 唯一测试目录的真实分割 | **未授权、未执行**（Q5 需 Phase 1.3 单独批准） |

### 4.1 各子阶段建议的回归门禁（`[后续阶段待核实]`，具体方案须单独批准）

| 子阶段 | 必须复跑（建议） | 额外要求 |
|---|---|---|
| Phase 1.1 | `test_task_store`、`test_v431_execution`、`test_v431_recovery`、`test_agent_router`、HTTP 任务列表/详情/确认/取消 | 迁移前后任务条数与校验信息核对；幂等重跑不产生重复；重启恢复不退化 |
| Phase 1.2 | `test_agent_tools`、`test_qc_module`(14 工具)、`test_agent_router`、`test_vlm_router`、`test_agent_chat`(rule+vlm)、`test_intent_routing` | 全部消费者兼容矩阵逐项签字；`specs()` 字段快照；能力状态四态来自运行时探测 |
| Phase 1.3 | 上述 + HTTP 14/14 分割闭环 + `test_qc_module` + 浏览器 3D 加载 | **真实分割须用独立测试目录**（Q5）；产物来源链可查询；文件存在性 + checksum；不覆盖历史产物 |
| Phase 1.4 | 上述 + 身份 18/18 + 意图路由 17/17 + 4B 路由评测对比 | 固定样本集、原始输出、显存/时延记录（Q6）；不得复用/停止 8010 服务 |

**真实分割测试必须使用唯一测试目录，不得覆盖历史产物**（计划书 §5.2）。

---

## 5. 回归失败处理规则（计划书 §5.3）

出现 V4 功能退化时：

1. **立即停止向后推进**；
2. 定位具体修改（保留 commit hash 与 diff）；
3. **保留失败日志**（不得删除或清理）；
4. 评估影响范围（列出受影响的功能/接口/消费者）；
5. 修复后重新执行**相关**回归；
6. 未恢复之前**不得宣布子阶段完成**。

**绝对禁止**：删除失败测试、降低测试标准、伪造测试数据或把 `[未检查 / 无法确认]` 写成 `VERIFIED` 来获取 PASS。计划书第十章亦要求「不以代码数量和页面数量代替真实验收」。

---

## 6. 阶段 1 硬约束清单（本轮授权 + Q1~Q8 决定）

| ID | 约束 | 本轮遵守 |
|---|---|---|
| C-01 | 不修改 V4 既有业务代码 / 配置 / 现有文件 | ✅ |
| C-02 | 不创建分支、worktree；不执行 stash/commit/reset/checkout/clean | ✅ 仍为 `main`，tag/stash 为空 |
| C-03 | 1 个 `M` 与 8 个既有未跟踪文件**原样保留** | ✅ 逐文件 sha256 登记 |
| C-04 | 8000/8010 既有服务只检查，不停止/重启/修改；Phase 1.0 不启动新服务 | ✅ |
| C-05 | 不打开数据库、不执行 SQL、不创建备份、不修改 WAL/SHM | ✅ WAL/SHM 不存在且未产生 |
| C-06 | 不执行真实分割（Q5 需 Phase 1.3 单独批准，且禁止覆盖历史结果/原始输入） | ✅ |
| C-07 | 不启动 4B 推理（Q6 需 Phase 1.4 单独批准；合成/脱敏样本、独立进程） | ✅ |
| C-08 | **整个 Phase 1 对 `src/ui/teeth_viewer_web.html` 零改动**（HTML/CSS/JS/deprecated 标记/布局/交互/重构） | ✅ mtime 13:14 未变 |
| C-09 | 每个子阶段开工前单独提交方案并等待明确批准（Q7）；前一阶段通过不自动授权下一阶段 | ✅ 本轮止于 1.0 |
| C-10 | 运行时资产不受 Git 保护 → Phase 1.1 前必须有 WAL 一致性备份（Q3 SQLite Backup API） | ⚠️ 风险已登记，留待 1.1 |
| C-11 | 医学数据安全：不写患者身份信息进训练样本、不未经授权上传影像、日志不暴露身份、区分模型输出与工具执行结果、AI 推测不等于临床确诊（§6.3） | ✅ 本轮未产生任何数据 |

---

## 7. 阶段 1 门禁表（Q7 决定）

| 子阶段 | 开工前置 | 完成后 |
|---|---|---|
| **Phase 1.0**（本轮） | 用户批准（已获） | 三份报告 → **暂停，等待用户检查** |
| Phase 1.1 | 提交任务事实源统一方案 → **用户批准** | 实施 → 报告 → 用户验收 |
| Phase 1.2 | 提交工具系统统一方案 → **用户批准** | 实施 → 报告 → 用户验收 |
| Phase 1.3 | 提交 Artifact 实施方案 → **用户批准** | 实施 → 真实闭环测试 → 用户验收 |
| Phase 1.4 | 提交聊天入口兼容 + 模型评测方案 → **用户批准** | 实施 → 报告 → 用户验收 |
| 阶段 1 总体验收 | 五子阶段全部验收 | 用户决定是否进入阶段 2 |

禁止跳过子阶段验收；禁止多个高风险数据库迁移、工具系统重构和产物系统开发同时进行；重大架构问题先提交决策报告等待批准。

---

## 8. 本轮只读取证结论与未覆盖项

**`[本轮实测]` 已确认**：10 项被保护功能对应的源文件/端点文件均存在且 mtime 未变；历史样本 manifest 未被覆盖；24 个路由所在文件、QC/TaskService/ToolRegistry 文件均在位；34 个测试脚本与 3 个 V4.3.1 专项脚本存在；前端文件未被改动。

**`[未检查 / 无法确认]`（不得以历史记录代替）**：
- 312/312、14/14、10 步、重启恢复、并发专项在 V5.0 当前工作区是否仍然通过；
- 8000/8010 服务的实际健康状态与响应内容；
- 数据库内部状态、JSONL 有效任务数与冲突；
- 权重可加载性、产物完整性、3D 实际加载；
- 两条聊天链路的当前行为一致性。

**`[后续阶段待核实]`**：每子阶段按 §4.1 复跑对应回归，并把结果写入该子阶段报告，逐项标注 `VERIFIED / IMPLEMENTED / BLOCKED / NOT_IMPLEMENTED`。

---

**状态：`PHASE1_0_COMPLETED_WAITING_FOR_USER_REVIEW`。本轮未运行任何测试、未进入 Phase 1.1。**
