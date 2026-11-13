# V5.0 当前能力事实清单（只读审计）

- **审计对象 A（主仓）**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
- **审计对象 B（实施分支）**：`feature/v5-r3-impl@6732625`（**独立标注，不自动视为已合并能力**）
- **审计日期**：2026-11-07
- **审计方式**：只读 `git` / `grep` / `wc` / 文件读取；零 checkout、零服务、零数据库连接

> 关键区分：`IMPLEMENTED`（有代码）/ `UNIT_TESTED`（单测通过）/ `INTEGRATED`（进入真实调用链）/ `ACCEPTED`（通过真实验收）。
> 本清单**不升级任何状态**，只记录证据。

---

## 0. 基线事实

| # | 事实 | 证据 |
|---|---|---|
| 0.1 | V5 后端为**独立 Blueprint 文件 343 行**，8 个端点 | `src/server/v5_agent_api.py:83-343` |
| 0.2 | `app.py` 相对 V4.3.1 **仅 +5 行**（注册 blueprint），V4 的 25 条路由**全部保留** | `git diff 9eda6dc5 HEAD -- src/server/app.py` |
| 0.3 | V5 Agent 核心 **954 行**（7 文件） | `wc -l src/agent/v5/*.py` |
| 0.4 | V5 前端 **911 行**（10 文件），其中 `workbench.html` 502 行占 55% | `wc -l src/ui/v5/**` |
| 0.5 | V5 主仓**无** `src/character/` 目录 | `ls src/` 无 character |
| 0.6 | V5 相关测试 **2 个文件 786 行**（自执行脚本，非 pytest） | `tests/test_v5_agent_core.py`(367) + `tests/test_tool_executor_v5.py`(419) |

---

## 1. V5 HTTP 端点（8 个 / 9 条规则）

来源：`src/server/v5_agent_api.py`，全部注册在 `v5_agent` Blueprint。

| # | 路由 | 方法 | 行号 | 功能 | 副作用 |
|---|---|---|---|---|---|
| V01 | `/api/v5/chat` | POST | 94 | 对话主入口（含 `action=confirm/reject/replan`） | **可触发工具执行** |
| V02 | `/api/v5/files` | POST | 220 | 文件上传（`.obj/.stl/.ply`） | **写 `data/processed/v5_uploads/`** |
| V03 | `/api/v5/sessions` | GET | 275 | 会话列表 | 无 |
| V04 | `/api/v5/sessions/<sid>/messages` | GET | 280 | 会话消息分页 | 无 |
| V05 | `/api/v5/plans/<plan_id>` | GET | 292 | 按 plan_id 反查任务（**遍历 200 条任务**） | 无 |
| V06 | `/api/v5/capabilities` | GET | 304 | 能力清单 | 无 |
| V07 | `/api/v5/health` | GET | 311 | 分层健康检查 | **构造 TaskService（建表+恢复）** |
| V08 | `/v5/`、`/v5` | GET | 333 | 新工作台首页 | 无 |
| V09 | `/v5/<path:filename>` | GET | 338 | 新前端静态资源 | 无 |

**关键缺口：V5 蓝图里没有 SSE 端点。** 全仓唯一 SSE 是 V4 的 `/api/tasks/<task_id>/events`（`app.py:534`）。V5 前端取任务状态靠 **2000ms 轮询** `api.task()`（`workbench.html:441-453`）。

---

## 2. V5 Agent 调用链（真实）

```
POST /api/v5/chat
  └─ v5_agent_api.v5_chat()                    :94
       ├─ files_store.get() 归属校验            :111-127
       ├─ ChatStore.add_message(user)           :135
       ├─ context.attach_file(path)             :143-145
       └─ _get_agent().handle(text, context)    :177
            └─ V5Agent.handle()                 agent_core.py:56
                 ├─ classify()                  intent.py
                 ├─ planner.build_plan()        planner_v5.py
                 ├─ _ensure_task()              agent_core.py:169  → TaskService 落库
                 ├─ executor.execute()          executor_v5.py
                 │    └─ registry.invoke()      → ProjectToolbox 14 工具
                 └─ _persist_task_state()       agent_core.py:206  → 写 tasks.plan
```

| # | 环节 | 实现 | 状态 |
|---|---|---|---|
| 2.1 | 意图分类 | `intent.py`（IDENTITY/CHITCHAT/CAPABILITY/KNOWLEDGE/任务类） | IMPLEMENTED |
| 2.2 | 计划生成 | `planner_v5.py:177`，固定模板（非 LLM 生成） | IMPLEMENTED |
| 2.3 | 任务落库 | `_ensure_task` → `TaskService`（复用 V4 TaskStore） | IMPLEMENTED |
| 2.4 | 执行器 | `executor_v5.py`，逐 step 调用 registry | UNIT_TESTED |
| 2.5 | 确认续跑 | `confirm_and_continue`（`agent_core.py:146`） | IMPLEMENTED（**安全缺口，见 M0 风险 R-01**） |
| 2.6 | 事件发射 | `_task_event_emitter`（`agent_core.py:190`） | IMPLEMENTED（**前端零消费**） |
| 2.7 | 同步执行 | 分割在**请求线程内阻塞**，无后台任务队列 | **架构限制** |
| 2.8 | 多轮指代 | 无（`context.last_instruction` 仅存不用） | 不存在 |

---

## 3. V5 前端能力（911 行）

### 3.1 页面真实度

| 文件 | 行数 | 真实度 | 证据 |
|---|---|---|---|
| `index.html` | 57 | 外壳（iframe 容器） | 全文 |
| `workbench.html` | 502 | **真实交互**（对话/上传/计划卡/轮询） | §3.2 |
| `viewer.html` | 11 | **纯占位** | 全文 11 行 |
| `tasks.html` | 12 | **纯占位**（页面自述"阶段 2 接入"） | 全文 12 行 |
| `settings.html` | 28 | **纯占位** | 全文 28 行 |

### 3.2 workbench.html 真实能力 vs 视觉占位

| # | 区域 | 真实 | 占位/硬编码 |
|---|---|---|---|
| 3.2.1 | Agent 对话 | ✅ `api.chat()` ×3 处，发消息/确认/拒绝 | — |
| 3.2.2 | 文件上传 | ✅ `api.uploadFiles()`，`.obj/.stl/.ply` 白名单 + 拖拽 | — |
| 3.2.3 | 计划卡渲染 | ✅ 按 `plan.steps` 真实渲染 + `taskState()` 徽标 | — |
| 3.2.4 | 任务状态 | ✅ 2000ms 轮询 `api.task()` | — |
| 3.2.5 | 健康检查 | ✅ `api.health()` 每 30s | — |
| 3.2.6 | **三维视口** | ❌ | **纯 CSS 渐变 + SVG 立方体 + emoji 工具栏**，自标"Three.js 视口阶段 3 接入"（`:189-194`） |
| 3.2.7 | **牙位图谱** | ❌ | **硬编码 16 格，全部 `t-detected`**（`:456-469`）——即使无任何病例也全绿 |
| 3.2.8 | 缩略图 ×3 | ❌ | 三个空 `<div class="thumb-view">`（`:179-181`） |
| 3.2.9 | 视口工具栏 6+5 图标 | ❌ | `<span>` / `<div>` 无事件绑定，**纯装饰** |
| 3.2.10 | 视口角标 | ❌ | 静态 `视口：待接入` |

> **3.2.7 是误导性显示**：`renderTeeth()` 无条件把所有非智齿位标为 `t-detected`（青绿底），只有 18/28/38/48 标 `t-unsupported`。这与真实病例无关，属于"假数据伪装成真实状态"。计划书第七章 3.3 明确禁止此类做法——**必须在 M2 前修掉或加显著标注**。

### 3.3 前端通信参数（与长任务不匹配）

| 参数 | 值 | 位置 | 冲突 |
|---|---|---|---|
| `DEFAULT_TIMEOUT` | **15000 ms** | `api_client.js` | 分割实测 25.2s → **必超时** |
| `chat()` 超时 | 30000 ms | `api_client.js:44` | 分割 25.2s 勉强过，900s 上限时必挂 |
| `uploadFiles()` 超时 | 120000 ms | `api_client.js:51` | 上传后不等待推理，尚可 |
| 任务轮询 | 2000 ms | `workbench.html:452` | 与 SSE 方案并存会造成双通道 |
| 健康轮询 | 30000 ms | `workbench.html:499` | — |
| **SSE 消费** | **零** | `grep EventSource` 无命中 | V4 与 V5 前端均未消费 SSE |

---

## 4. 工具注册中心（14 工具，与 V4 同一套）

`src/agent/tools/project_tools.py:134-200`，V5 **未新增任何工具**，直接复用 `ProjectToolbox(registry)`。

| 事实 | 证据 |
|---|---|
| 工具总数 14（8 READ + 6 SAFE_ACTION） | 见 `v4_feature_inventory.md §4` |
| 全部 `status` **默认 `AVAILABLE`** | `registry.py` `ToolSpec` 默认值；`grep "status=ToolStatus"` → **零命中** |
| 模型文件真实存在 | `models/finetuned/` 上下颌各 22 MB |

> **`capability_report()` 的 `AVAILABLE` 是常量，不是检测结果。** 14 个工具无一显式设 status，因此 `/api/v5/capabilities` 与 `CapabilityResolver.describe()` 对用户输出的"可用"清单，**没有一次真实探测**。这是"理论能力被宣传为已具备能力"，直接违反 `capability_resolver.py` 自己的文档字符串承诺。

---

## 5. V5 功能清单（对照计划书第四章分类）

### A. 文件与病例管理

| ID | 功能 | V5 实现 | 状态 |
|---|---|---|---|
| V-A01 | 文件上传 | `/api/v5/files` → `FileStore.add` | IMPLEMENTED |
| V-A02 | 格式白名单 | `.obj/.stl/.ply`（`:230`） | IMPLEMENTED |
| V-A03 | 会话归属校验 | `record.conversation_id not in ("", session_id)` → 403 | IMPLEMENTED（**弱**：`""` 放行所有会话） |
| V-A04 | 文件列表页 | 无（`tasks.html` 占位，`api.files()` 标注"阶段3接入"） | 不存在 |
| V-A05 | 病例实体 | **无**（仍沿用 V4 的 `output/<dir>` 目录即病例） | 不存在 |
| V-A06 | 文件预览 | 无 | 不存在 |

### B. 三维模型展示

| ID | 功能 | V5 | 状态 |
|---|---|---|---|
| V-B01~B10 | 加载/旋转/缩放/线框/重置/截图/分色/单牙/体素/图例 | **全部无** | 不存在（视口为 CSS 占位） |
| V-B11 | three.js 依赖 | 前端**零 three.js 引用** | 不存在 |

### C. 牙齿分割

| ID | 功能 | V5 | 状态 |
|---|---|---|---|
| V-C01 | 触发分割 | `planner_v5.py` → `run_segmentation` 工具 | IMPLEMENTED（后端链路通，前端无法看结果） |
| V-C02 | 输入路径来源 | `context.files[0]`（上传真实路径） | IMPLEMENTED |
| V-C03 | 结果展示 | **无**（无 3D 视口、无产物卡片） | 不存在 |
| V-C04 | 进度可见 | 只有 step 状态轮询，无百分比/日志 | 部分 |

### D. 分割结果管理

| ID | 功能 | V5 | 状态 |
|---|---|---|---|
| V-D01 | 产物列表 | 无 | 不存在 |
| V-D02 | 单牙查看 | 无 | 不存在 |
| V-D03 | 产物下载 | 无（V4 桌面下载端点仍在，V5 前端未接） | 不存在 |

### E. 质量检查

| ID | 功能 | V5 | 状态 |
|---|---|---|---|
| V-E01 | QC 工具 | `run_quality_control`（复用 V4） | IMPLEMENTED |
| V-E02 | QC 结果展示 | 无（`thumb-card` 写着"QC 概览"但为空 div） | 不存在 |

### F. 手动精修

| V5 | 状态 |
|---|---|
| 无任何实现 | 不存在（V4 亦不存在，见 `v4_feature_inventory.md §5.F`） |

### G. 任务 / 确认 / 事件

| ID | 功能 | V5 | 状态 |
|---|---|---|---|
| V-G01 | 任务列表页 | `tasks.html` 12 行占位 | 不存在 |
| V-G02 | 任务详情 | `api.task()` 已封装，前端仅用于轮询徽标 | 部分 |
| V-G03 | 确认 | `action=confirm` → `confirm_and_continue` | IMPLEMENTED（**R2-D01 已隐藏按钮，功能仍在后端**） |
| V-G04 | 拒绝 | `action=reject` → 记 `task_rejected` 事件 | IMPLEMENTED（前端按钮已隐藏） |
| V-G05 | 重规划 | `action=replan` → `replan_and_execute` | IMPLEMENTED |
| V-G06 | SSE 消费 | **零** | 不存在 |
| V-G07 | 暂停/恢复 | 无（`FEATURE_FLAGS.pause_resume=false`） | 不存在 |
| V-G08 | 取消 | `api.cancelTask()` 已封装，前端无入口 | 部分 |

### H. 对话 / Agent

| ID | 功能 | V5 | 状态 |
|---|---|---|---|
| V-H01 | 对话主链路 | `/api/v5/chat` 全链 | INTEGRATED |
| V-H02 | 会话持久化 | `ChatStore`（`chat_messages`） | INTEGRATED |
| V-H03 | 会话恢复 | `restoreSession()` + `api.messages()` | INTEGRATED |
| V-H04 | 能力直答 | `CapabilityResolver.describe()` | IMPLEMENTED（**内容失真，见 §4**） |
| V-H05 | 澄清追问 | `_clarify()` + `pending_question` | IMPLEMENTED |
| V-H06 | 知识检索 | `_knowledge()` → `search_docs` | IMPLEMENTED |

### I. Character System

| 位置 | 内容 | 状态 |
|---|---|---|
| `main` | **无 `src/character/`** | 不存在 |
| `feature/v5-r3-impl@6732625` | 9 文件 890 行 + 4 测试 1218 行 | **IMPLEMENTED + UNIT_TESTED（分支）** |
| 前端集成 | `workbench.html` **零 `character` 命中** | 不存在 |

> 分支上 265 项测试通过是事实，但**未进入 main、未进入任何真实调用链**，因此**不得标 INTEGRATED**。

---

## 6. 实施分支增量（`83c28979..6732625`）

| 类别 | 文件 | 行数 |
|---|---|---|
| B006-R01 | `states.js`、`workbench.html` | +14 −3 |
| R2-D01 | `states.js`、`workbench.html` | +11 −3 |
| Character | `src/character/**`（9 新文件） | +890 |
| Harness | `state-badges.html`（研究用） | +~200 |
| 测试 | 4 文件（1 `.mjs` + 3 `.py`） | +1218 |
| **合计** | **15 文件** | **+2145 −4** |

---

## 7. 本清单边界（未核实项）

| 项 | 原因 | 标记 |
|---|---|---|
| `tests/test_v5_agent_core.py` 当前是否全通过 | M0 禁止运行测试 | NEEDS_REVIEW |
| V5 前端在真实浏览器中的表现 | M0 禁止启动服务 | NEEDS_REVIEW |
| `planner_v5.py` 对复杂意图的覆盖度 | 只有固定模板，未见穷举测试 | NEEDS_REVIEW |
| 上传文件 → 分割的真实端到端 | 需真实样本 + 服务启动 | BLOCKED（M0 范围外） |
| Character 分支合并后的行为 | 未合并 | DEFERRED |

---

## 8. 三条必须写入风险的结论

1. **V5 前端有"视觉完成度"但没有"能力完成度"。** 502 行 workbench 里，三维视口、牙位图谱、缩略图、工具栏 4 个区域是**装饰**，占视觉面积约 60%。用户看到的工作站比实际能用的多得多。
2. **能力清单会说谎。** 14 个工具全部硬编码 `AVAILABLE`，`/api/v5/capabilities` 对用户承诺的能力**没有任何运行时探测支撑**。
3. **V5 没有 SSE，只有轮询；V4 有 SSE，但零消费。** 两套状态通道并存，且都不满足 900s 分割任务的时间尺度。
