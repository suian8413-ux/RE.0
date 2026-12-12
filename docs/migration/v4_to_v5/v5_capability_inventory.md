# V5.0 现有医学影像能力清单

**项目编号**：RE0-V5-MIGRATION-MASTER-001 / Phase M0
**文档编号**：M0-D02
**编制日期**：2026-11-08
**审计对象 A（正式基线）**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**审计对象 B（并行分支，单列不并入）**：`feature/v5-r3-impl@6732625`
**核查环境**：隔离 worktree `D:/RE.0_imaging_migration`
**核查性质**：只读。零服务启动、零数据库连接、零测试运行、零源码修改

---

## 0. 状态定义（严格区分，不自动升级）

| 状态 | 定义 |
|---|---|
| `IMPLEMENTED` | 有代码，但未证明进入真实调用链 |
| `UNIT_TESTED` | 通过对应单元/自执行测试（本轮未复验） |
| `INTEGRATED` | 已进入 V5 实际调用链 |
| `ACCEPTED` | 通过真实功能验收 |
| `PARTIAL` | 只有部分链路，或有接口无呈现 |
| `STATIC_UI` | **只有静态占位 / 装饰，无真实数据** |
| `INTERFACE_ONLY` | 只有接口定义 / 封装，无实现或无调用方 |
| `NOT_IMPLEMENTED` | 尚未实现 |
| `DEFECT` | 已实现但存在已知缺陷 |

> 计划书 §5.2-B 明确要求「不能将一个占位页面标记为功能已迁移」。本清单对每一处视觉占位单独标注，并给出源码行号。

---

## 1. 架构落地实况（计划书 §3.1 七层架构对照）

**本轮实测目录**：`api/`、`frontend/`、`configs/` 三个顶层目录**均为空**；`src/` 下仍是 V4 的 `agent / inference / preprocess / server / train / ui / utils` 结构。

| 计划书层 | V5 实际载体 | 落地状态 |
|---|---|---|
| 1 用户交互层 | `src/ui/v5/`（10 文件 911 行） | `PARTIAL`（对话真实、视口占位） |
| 2 Agent 核心层 | `src/agent/v5/`（7 文件 954 行） | `INTEGRATED` |
| 3 工具调度层 | `src/agent/tools/{registry,unified,protocol,project_tools}.py` | `INTEGRATED` |
| 4 AI 算法工具层 | `src/inference/predictor.py` + `models/finetuned/*.pth` | `INTEGRATED`（**保护范围**） |
| 5 工程工具层 | `src/agent/qc.py`、`context/`、`runtime/` | `PARTIAL` |
| 6 项目知识与数据层 | `src/agent/rag/`、`retrieval/`、`mcp_server/` | `INTEGRATED`（V4 复用） |
| 7 任务与产物管理层 | `src/agent/context/store.py`（5 表）+ `output/` 文件系统 | `PARTIAL`（**无 Artifact 实体，见 §5**） |

**准确表述**：V5 目前是「V4 Flask 单体（24 路由全保留） + 独立 V5 Blueprint（8 端点） + V5 Agent 子包 + V5 前端子目录」，并非按七层拆分的独立服务集合。迁移应**在现有骨架上适配**，不得为对齐架构名称机械搬迁文件（计划书 §3.3 末段）。

---

## 2. 后端 HTTP 端点（8 逻辑端点 / 10 装饰器）

来源 `src/server/v5_agent_api.py`（`v5_agent` Blueprint），本轮 `grep -c` 复核 = **10** 个装饰器。

| # | 路由 | 方法 | 行号 | 功能 | 状态 | 副作用 |
|---|---|---|---|---|---|---|
| V01 | `/api/v5/chat` | POST | 94 | 对话主入口（`action=confirm/reject/replan`） | `INTEGRATED` | **可触发工具执行** |
| V02 | `/api/v5/files` | POST | 220 | 文件上传（`.obj/.stl/.ply`） | `IMPLEMENTED` / `DEFECT` | 写 `data/processed/v5_uploads/` |
| V03 | `/api/v5/sessions` | GET | 275 | 会话列表 | `INTEGRATED` | 无 |
| V04 | `/api/v5/sessions/<sid>/messages` | GET | 280 | 会话消息分页 | `INTEGRATED` | 无 |
| V05 | `/api/v5/plans/<plan_id>` | GET | 292 | 按 plan_id 反查任务（遍历 200 条任务） | `IMPLEMENTED` | 无 |
| V06 | `/api/v5/capabilities` | GET | 304 | 能力清单 | `INTEGRATED` / **`DEFECT`** | 无 |
| V07 | `/api/v5/health` | GET | 311 | 分层健康检查 | `IMPLEMENTED` | **构造 TaskService（建表+恢复）** |
| V08 | `/v5/`、`/v5`、`/v5/<path:filename>` | GET | 333/334/338 | 新工作台首页 + 静态资源 | `INTEGRATED` | 无 |

**关键缺口**

| # | 缺口 | 证据（`[VERIFY]`） |
|---|---|---|
| G-1 | **V5 蓝图无 SSE 端点**；全仓唯一 SSE 是 V4 `app.py:539`，且 `grep -ric EventSource src/ui/v5/` = **0** | 本轮实测 |
| G-2 | `api_client.js:4` `DEFAULT_TIMEOUT = 15000`，而 V4 真实分割 25.2s → **必超时**；`chat()` 30s、`uploadFiles()` 120s | 本轮实测 |
| G-3 | V02 上传 `v5_agent_api.py:261` 写死 `validation_status="not_validated"`，**跳过 V4 的网格校验** | 本轮实测 |
| G-4 | 会话归属校验 `record.conversation_id not in ("", session_id)` → 403，但**空串放行所有会话** | `[AUDIT]` `v5_agent_api.py:111-127` |
| G-5 | 服务监听 `0.0.0.0:8000`；`grep before_request/Authorization/login_required` 零命中 | `[AUDIT]` `run.py:200`、`app.py:1339` |

---

## 3. Agent 核心层（真实调用链）

```
POST /api/v5/chat
  └─ v5_agent_api.v5_chat()                    :94
       ├─ files_store.get() 归属校验            :111-127
       ├─ ChatStore.add_message(user)           :135
       ├─ context.attach_file(path)             :143-145
       └─ _get_agent().handle(text, context)    :177
            └─ V5Agent.handle()                 agent_core.py:56
                 ├─ classify()                  intent.py
                 ├─ planner.build_plan()        planner_v5.py:177（固定模板，非 LLM 生成）
                 ├─ _ensure_task()              agent_core.py:169 → TaskService 落库
                 ├─ executor.execute()          executor_v5.py → registry.invoke() → 14 工具
                 └─ _persist_task_state()       agent_core.py:206 → 写 tasks.plan
```

| # | 环节 | 实现 | 状态 |
|---|---|---|---|
| 3.1 | Intent & Goal Understanding | `intent.py` 分类（IDENTITY/CHITCHAT/CAPABILITY/KNOWLEDGE/任务类） | `IMPLEMENTED` |
| 3.2 | Context Manager | `context.py`；`context.last_instruction` **仅存不用** | `PARTIAL`（无多轮指代） |
| 3.3 | Capability Resolver | `capability_resolver.py` `describe()` | `DEFECT`（内容失真，见 §4.3） |
| 3.4 | Planner | `planner_v5.py:177` 固定模板 | `IMPLEMENTED` |
| 3.5 | Executor | `executor_v5.py` 逐 step 调 registry | `[AUDIT]` `UNIT_TESTED` |
| 3.6 | Evaluator & Replanner | `replan_and_execute` / `confirm_and_continue` | `IMPLEMENTED` |
| 3.7 | 任务落库 | `_ensure_task` → TaskService | `IMPLEMENTED` |
| 3.8 | 事件发射 | `_task_event_emitter`（`agent_core.py:190`） | `IMPLEMENTED`，**前端零消费** |
| 3.9 | 执行模型 | **分割在请求线程内同步阻塞**，无后台任务队列 | `DEFECT`（架构限制） |

> **V5 医学影像工具现状**：`src/agent/tools/project_tools.py:134-200` 注册 **14 个工具，与 V4 完全同一套**（8 READ + 6 SAFE_ACTION），V5 **未新增任何医学影像工具**。`run_segmentation`（`SAFE_ACTION`，需确认，900s，写 `output/`）由 `planner_v5` 调用，后端链路通到 `predict_single`，但前端无法呈现结果。

---

## 4. 前端能力（911 行 / 10 文件，逐区判定）

### 4.1 页面真实度

| 文件 | 行数 | 判定 | 证据 |
|---|---|---|---|
| `index.html` | 57 | `IMPLEMENTED`（iframe 外壳） | 全文 |
| `pages/workbench.html` | 502 | `PARTIAL`（对话/上传/计划卡/轮询真实，其余占位） | §4.2 |
| `pages/viewer.html` | 11 | **`STATIC_UI`** | 本轮实测：只有「视口容器已就绪」+ 开发状态标注 |
| `pages/tasks.html` | 12 | **`STATIC_UI`** | 页面自述「阶段 2 接入」 |
| `pages/settings.html` | 28 | **`STATIC_UI`** | 全文 |
| `js/{api_client,states,store}.js`、`css/{tokens,components}.css` | — | `IMPLEMENTED` | 真实 JS/CSS |

### 4.2 workbench.html 逐区拆解（本轮 `sed -n` 实测）

| # | 区域 | 判定 | 源码证据 |
|---|---|---|---|
| 4.2.1 | Agent 对话 | ✅ 真实 | `api.chat()` ×3，发消息/确认/拒绝 |
| 4.2.2 | 文件上传 | ✅ 真实 | `api.uploadFiles()`，白名单 + 拖拽 |
| 4.2.3 | 计划卡渲染 | ✅ 真实 | 按 `plan.steps` 渲染 + `taskState()` 徽标 |
| 4.2.4 | 任务状态 | ✅ 真实 | 2000ms 轮询 `api.task()` |
| 4.2.5 | 健康检查 | ✅ 真实 | 每 30s `api.health()` |
| 4.2.6 | **三维视口** | ❌ **`STATIC_UI`** | `workbench.html:183-196`：CSS 渐变 + SVG 立方体 + emoji 工具栏，6+5 图标零事件绑定；角标「视口：待接入」 |
| 4.2.7 | **牙位图谱** | ❌ **`DEFECT`（误导性显示）** | `workbench.html:456-469` `renderTeeth()`：除 18/28/38/48 外**无条件** `d.className='tooth t-detected'`，页面加载即执行（`:497`）。与真实病例完全无关 |
| 4.2.8 | 缩略图 ×3 | ❌ `STATIC_UI` | 三个空 `<div class="thumb-view">`（`:179-181`） |
| 4.2.9 | 视口工具栏 11 图标 | ❌ `STATIC_UI` | `<span>/<div>` 无事件绑定 |
| 4.2.10 | single tooth 展示 / 产物列表 / QC 展示 | ❌ `NOT_IMPLEMENTED` | 无对应 DOM 与 API 调用 |

> **关于「是否伪装」的精确表述**：视口与 viewer.html **已显式标注「开发状态 · Three.js 视口阶段 3 接入」**，属于诚实的占位，**不构成伪装**。真正的问题项是 `renderTeeth()` —— 注释写「示意网格」，但 UI 上把 12 颗牙渲染成青绿 `t-detected`（已检出）且无显著标注，用户会误以为系统已识别其病例。这违反计划书 §3.4 原则 4 与 §5.4「没有将未实现能力伪装成已实现」，**M1 前必须改为空态或加显著说明**。

### 4.3 能力清单失真（`DEFECT`）

本轮实测：

```bash
$ grep -n "status: ToolStatus" src/agent/tools/registry.py
55:    status: ToolStatus = ToolStatus.AVAILABLE
$ grep -rn "status=ToolStatus" src/ --include=*.py | wc -l
0
```

14 个工具**无一显式设置 status**，全部取默认值 `AVAILABLE`。`/api/v5/capabilities`（`:304`）直接返回 `registry.capability_report()`。**模型文件损坏、依赖缺失、GPU 不可用时仍报「可用」，零运行时探测**。这直接违反 `capability_resolver.py` 自身 docstring「不把理论上能做的事情宣传为已具备的能力」。

### 4.4 three.js 依赖的真实状态

```bash
$ grep -rin "three\.js\|THREE\." src/ui/v5/
src/ui/v5/pages/viewer.html:10        （开发状态文字标注）
src/ui/v5/pages/workbench.html:191    （开发状态文字标注）
```

**2 处命中全部是「开发状态」说明文字，没有任何 `<script>` 引入、没有 `THREE.*` 调用。** 即：V5 前端**零三维运行时依赖**。V4 用的是 three.js 0.160.0 + `TrackballControls`，走 unpkg CDN（离线风险）。M1 需建立本地化交付方案，见 `dependency_compatibility_report.md`。

---

## 5. 统一业务对象核查（计划书 §3.4）—— **本轮重点新发现**

本轮实测 `src/agent/context/store.py` 只有 **5 张表**：

| # | 表名 | 行号 | 用途 |
|---|---|---|---|
| 1 | `files` | :23 | 上传文件卡 |
| 2 | `conversations` | :42 | 会话 |
| 3 | `tasks` | :48 | 任务（含 `plan_json` 内嵌） |
| 4 | `task_events` | :65 | 事件 |
| 5 | `chat_messages` | :361 | 会话消息 |

`grep -rln "class Artifact\|class QCReport\|artifact_id" src/ --include=*.py` → 仅命中 `src/agent/qc.py`、`project_tools.py`、`vlm/evaluator.py`，**均无实体类定义**（是函数内局部变量/字典键）。

| 计划书 §3.4 对象 | V5 实际 | 判定 |
|---|---|---|
| `Conversation` | `conversations` 表 | ✅ 存在 |
| `Task` | `tasks` 表 | ✅ 存在 |
| `Plan` | **内嵌在 `tasks.plan_json`，无独立表** | ⚠️ 非独立实体 |
| `Step` | **内嵌在 `plan_json`，无独立 `steps` 表** | ⚠️ 非独立实体 |
| `Event` | `task_events` 表 | ✅ 存在 |
| `ToolCall` | **无独立实体 / 无表** | ❌ 不存在 |
| `Artifact` | **无实体、无表**；产物靠 `output/<sample>/` 目录 + `manifest.json` | ❌ 不存在 |
| `QCReport` | **无实体、无表**；`src/agent/qc.py` 返回 dict | ❌ 不存在 |

**这是 M2/M3 的实质性落差，不是命名问题。** 计划书 §3.4 六条原则中，以下三条当前**无法被现有模型满足**：

- 原则 5「不允许产物存在但没有相应业务记录」→ 现无 `Artifact` 记录，产物仅以文件形式存在。
- 原则 6「不允许业务记录指向不存在的文件」→ 无强约束校验链。
- 原则 3「不允许为迁移功能建立另一套互不兼容的事实源」→ 当前 `context.current_plan`（内存）与 `tasks.plan`（DB）已构成双事实源（风险 R-07）。

**处置建议（记录，不在 M0 实施）**：M2 阶段以**最小必要适配**补齐 Artifact 登记，优先复用现有 `output/<sample>/manifest.json` 作为事实来源，新增 `artifacts` 表只存元数据与校验信息；不新建与 `tasks` 平行的一套任务体系。具体设计见 `migration_execution_plan.md` M2 门禁项。

---

## 6. ToolSpec 契约符合性（计划书 §8.2 的 11 项）

本轮实测 `src/agent/tools/registry.py:43-58`：

| 计划书字段 | V5 实际字段 | 判定 |
|---|---|---|
| `tool_id` | **无**（以 `name` 作唯一键，`register()` 查重） | ❌ 缺失 |
| `name` | `name: str` | ✅ |
| `description` | `description: str` | ✅ |
| `version` | `version: str = "1.0.0"` | ✅ |
| `status` | `status: ToolStatus = AVAILABLE` | ✅（但默认值失真，见 §4.3） |
| `input_schema` | `arguments_model: type[BaseModel]`（pydantic，可导出 JSON Schema） | ⚠️ 语义等价，非同名字段 |
| `output_schema` | **无** | ❌ 缺失 |
| `permissions` | `permission: PermissionLevel`（单数）+ `requires_confirmation: bool` | ⚠️ 语义等价 |
| `timeout_s` | `timeout_s: float \| None` | ✅ |
| `side_effects` | `side_effects: list[str]` | ✅ |
| `dependencies` | `dependencies: list[str]` | ✅ |
| （额外） | `handler`、`tags`、`status_reason`、`audit_logger`、`allow_dangerous` | V5 自有 |

**结论：11 项中 7 项直接对应、2 项语义等价、2 项缺失（`tool_id` / `output_schema`）。** M3 注册医学影像工具时不得声称「已遵守 11 项契约」；需在 M3 门禁决定是补字段（改 `registry.py`，属 §12.3 保护范围，需单独评估）还是按现有契约登记并在文档声明偏离。

---

## 7. 逐能力状态总表（对照计划书 M1–M4 目标）

| 能力 | V5 状态 | 证据 |
|---|---|---|
| 三维模型加载 / 旋转 / 缩放 / 平移 / 重置 | `NOT_IMPLEMENTED` | 视口为 `STATIC_UI`，零 three.js 运行时依赖 |
| 多对象显示、牙齿独立展示、显隐、拾取 | `NOT_IMPLEMENTED` | 无 DOM、无 API |
| 模型颜色 / 材质 / 选中反馈 | `NOT_IMPLEMENTED` | — |
| 加载失败异常反馈 | `NOT_IMPLEMENTED` | 无加载逻辑 |
| 大模型性能 / 资源释放 | `NOT_IMPLEMENTED` | — |
| 文件上传 | `IMPLEMENTED` | V02 |
| 格式识别 | `IMPLEMENTED` | `.obj/.stl/.ply` 白名单 |
| **网格校验 / 预处理** | `DEFECT` | `not_validated`（G-3） |
| 牙齿分割（后端链） | `INTEGRATED` | `planner_v5` → `run_segmentation` → `predict_single` |
| 牙齿分割（前端可感知） | `NOT_IMPLEMENTED` | 无结果呈现 |
| 单牙产物查询 / 展示 / 下载 | `NOT_IMPLEMENTED` | V5 前端无入口；V4 下载端点仍在但**含 P0 穿越缺陷** |
| QC 工具 | `IMPLEMENTED` | `run_quality_control`（复用 V4） |
| QC 结果展示 | `NOT_IMPLEMENTED` | `thumb-card`「QC 概览」为空 div |
| Task 生命周期 | `INTEGRATED` | TaskService + 轮询徽标 |
| Task 列表页 / 详情 / 取消入口 | `STATIC_UI` / `INTERFACE_ONLY` | `tasks.html` 12 行；`api.cancelTask()` 已封装无入口 |
| Artifact 登记 / 查询 / 下载 | `NOT_IMPLEMENTED` | 无实体（§5） |
| Agent 自然语言理解与调度 | `INTEGRATED` | 全链真实 |
| Agent 读取产物 / 解释 QC | `NOT_IMPLEMENTED` | 无对应工具与呈现 |
| 刷新后恢复任务与产物 | `PARTIAL` | 会话/消息可恢复；任务与产物无 V5 接口 |

---

## 8. 并行分支（`feature/v5-r3-impl@6732625`，单列不计入）

| 类别 | 内容 | 状态 |
|---|---|---|
| B006-R01 / R2-D01 | `states.js`、`workbench.html` 小幅修订（+25 −6） | `UNIT_TESTED`（分支） |
| Character System | `src/character/**` 9 文件 890 行 + 4 测试 1218 行 | `UNIT_TESTED`（分支） |
| 合计 | 15 文件，+2145 −4 | 分支上 265 项测试通过 |

**判定**：main 无 `src/character/`、`workbench.html` 零 `character` 引用，**一律不得标 `INTEGRATED`**。且 Character System 属计划书 §2.3 明确排除范围，本迁移不予纳入。

---

## 9. 本清单边界（`NOT_VERIFIED` / `BLOCKED`）

| 项 | 原因 |
|---|---|
| `tests/test_v5_agent_core.py`(367) / `test_tool_executor_v5.py`(419) 当前是否全通过 | M0 禁止运行测试；且为自执行脚本非 pytest |
| V5 前端真实浏览器表现 | M0 禁止启动服务 |
| `planner_v5.py` 复杂意图覆盖度 | 固定模板，未见穷举测试 |
| 上传 → 分割的真实端到端 | 需独立测试样本 + 隔离服务，M2 范围 |
| 现有 47 份审计文档的运行时结论 | **`RUNTIME_CONFIRMED = 0`**（见 `m1_2_final_report.md §4.1`），全部为静态源码推导 |

---

**结论**：V5 的真实能力集中在「Agent 对话 + 任务落库 + 工具调度 + 后端分割链」，**医学影像的展示、产物、QC 呈现、导出四条用户可见链路全部缺失**。前端存在明确标注的占位（诚实）与一处未标注的误导性牙位图谱（需修）。统一业务对象缺 `Artifact` / `QCReport` / `ToolCall` 三个实体，ToolSpec 契约缺 2 项字段 —— 这两项是 M2/M3 必须先解决的设计前置，不能靠「照名字建文件」绕过。
