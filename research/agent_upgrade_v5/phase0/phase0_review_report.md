# RE.0 V5.0 阶段 0 — 审计报告二次复核与正式交付

| 项 | 内容 |
|---|---|
| 报告类型 | 第二轮：一致性复核 / 证据核验 / 问题修正 / 正式交付准备 |
| 时间 | 2026-11-05 20:46 GMT+8 |
| 复核对象 | 第一轮阶段 0 四份报告 + V4.3.1 真实代码 |
| V4 稳定基线 | `9eda6dc56bc031f99a80a33514e5631cd969228f` |
| 本轮性质 | **只读复核 + 报告修正；不是开发任务，不是阶段 1 启动指令** |
| 最终结论 | **`PHASE0_ACCEPTED_WITH_WARNINGS`**（见 §8） |

> 证据等级定义（本轮沿用并细化）：
> - `VERIFIED(代码)`：本轮逐行打开源码确认路径/行号/符号；
> - `VERIFIED(历史运行)`：V4.3.1 结项材料或 V3 评测材料中已有真实运行证据，**注明出处，不是本轮复测**；
> - `IMPLEMENTED`：代码存在但本轮未运行验证；
> - `BLOCKED`：受只读约束不执行；
> - `NOT_IMPLEMENTED`：仓库中不存在；
> - `UNVERIFIED：缺少足够证据，不能确认。`：证据不足以判定，不猜测。

---

## 1. 复核范围

### 1.1 被复核的四份报告（**全部逐份完整读取，非摘要**）

| # | 文件 | 复核前行数 | 复核后行数 |
|---|---|---:|---:|
| 1 | `v5_architecture_audit.md` | 216 | 233 |
| 2 | `v4_module_inventory.md` | 246 | 249 |
| 3 | `v5_migration_map.md` | 161 | 169 |
| 4 | `v5_technical_debt.md` | 107 | 128 |

### 1.2 本轮实际打开/核对的代码与材料范围

- **Agent 与路由**：`src/agent/router/router.py`(509)、`planner.py`(401)、`chat/agent.py`(875)、`chat/router.py`、`chat/memory.py`、`vlm/router.py`、`vlm/validators.py`、`vlm/prompts.py`、`vlm/client.py`、`vlm/http_client.py`、`vlm/qwen2vl.py`、`scripts/agent_pipeline.py`(359)。
- **工具与分割**：`src/agent/tools/registry.py`(201)、`tools/project_tools.py`(607)、`backends/segmentation.py`(259)、`schemas.py`(57)、`io/audit.py`(47)。
- **任务与存储**：`src/agent/context/store.py`(351)、`taskstore.py`(91)、`runtime/service.py`(428)、`runtime/executor.py`(58)。
- **QC / 能力 / 上下文**：`qc.py`(246)、`capabilities/registry.py`(151)、`features/registry.py`(175)、`context/upload.py`(121)。
- **服务与前端**：`src/server/app.py`(1333)、`src/ui/teeth_viewer_web.html`(4478)、`run.py`(186)、`README.md`。
- **测试与评测材料**：`tests/test_vlm_router.py`、`tests/test_task_store.py`、`evals/v3_audit/testset_v3.json`、`evals/baseline/testset.json`、`docs/notes/vlm_4b_validation_results.json`、`docs/notes/config_c2_results.json`、`docs/notes/v3_audit_new_items_results.json`、`research/agent_upgrade/model_capability_baseline.md`、`docs/agent/enhancement_round1_report.md`、`research/agent_upgrade_v431/{final_report,test_report,known_issues}.md`。
- **运行时文件（仅 ls / wc，未打开数据库）**：`output/agent/tasks.jsonl`、`output/agent/agent_context.db`、`output/_agent/audit.jsonl`。

### 1.3 检查方法

1. 三条指定 Git 只读命令 → 基线/工作区；
2. 四份报告逐份完整读取 → 内部计数、交叉引用、证据等级一致性；
3. 代码路径/行号/符号逐项回查（`grep -n`、`Read` 定点、全仓符号扫描）；
4. 路由全量枚举 + 重复/替代注册方式检查；
5. 两套任务存储、两条聊天管线的**全部调用点**追踪；
6. 已有 4B 模型评测材料的**只读解析**（stdlib `json`，不写文件）；
7. 报告修正 → 修改清单留痕 → 表格结构/计数二次扫描；
8. 收尾再次执行两条 Git 命令做零改动确认。

---

## 2. 基线与工作区

### 2.1 指定三条命令的原始输出（2026-11-05 20:46）

```
$ git rev-parse HEAD
9eda6dc56bc031f99a80a33514e5631cd969228f

$ git status --short --untracked-files=all
 M docs/notes/v43_flask.log
?? .workbuddy/memory/2026-11-05.md
?? docs/notes/v431_final_server.log
?? docs/notes/v431_final_server2.log
?? docs/notes/v431_final_test_run.log
?? docs/notes/v431_final_test_run2.log
?? docs/notes/v431_restart_server.log
?? docs/notes/v431_server.log
?? docs/notes/v431_server_8021.log
?? research/agent_upgrade_v5/phase0/v4_module_inventory.md
?? research/agent_upgrade_v5/phase0/v5_architecture_audit.md
?? research/agent_upgrade_v5/phase0/v5_migration_map.md
?? research/agent_upgrade_v5/phase0/v5_technical_debt.md

$ git log -1 --oneline
9eda6dc docs: V4.3.1 正式结项报告
```

补充只读证据：`git diff --stat` = `docs/notes/v43_flask.log | 94 ++++++++++++++++++++ 1 file changed, 94 insertions(+)`；`git status --short --untracked-files=all | wc -l` = **13**。

### 2.2 与第一轮记录的差异

| 检查项 | 结果 |
|---|---|
| HEAD 是否仍为 `9eda6dc...` | ✅ **是**，未变化，未产生新提交 |
| 既有修改 | ✅ `M docs/notes/v43_flask.log` 仍存在、未被覆盖/提交/清理 |
| 既有未跟踪文件 | ✅ 第一轮记录的全部 8 个仍在（7 个 `v431_*.log` + 1 个 memory 文件），未删除 |
| 新出现的代码修改 | ✅ **无**。`git status --short --untracked-files=no` 仍只有那 1 行 `M`；`git diff --stat` 仅该日志 |
| 新增文件 | 第一轮产出的 4 份报告（未跟踪）；本轮新增 `phase0_review_report.md` |
| 与第一轮记录不一致之处 | **有一处记录错误（非工作区变化）**：第一轮多处写「9 个未跟踪文件 / `wc -l`=10」，实际为 **8 个未跟踪、`wc -l`=9**（`wc -l` 会把 `M` 行一并计入）。已在四份报告中更正，见 §3.5 C-03 |

### 2.3 本轮主动停止的检查（因可能产生副作用）

按「如果发现某项检查可能产生副作用，立即停止该项检查」的要求，以下检查**故意未执行**：

| 停止项 | 原因 | 替代的只读做法 |
|---|---|---|
| 打开 `output/agent/agent_context.db`（即使 `mode=ro`） | SQLite WAL 模式下连接可能创建/修改 `-wal` / `-shm`；且 §2.4 发现 8000 端口已有服务在监听，可能持有该库 | 仅 `ls -la` 确认存在与大小（483328 字节，mtime 13:35），不连接、不查询 |
| 运行 pytest / `evals/` 脚本 / HTTP e2e / 浏览器 e2e | `tests/test_task_store.py` 会写临时 JSONL，`evals` 会写 `docs/notes/*_results.json` 与日志，均违反「不写入 output/、数据库或项目日志」 | 只读取既有测试源码与既有结果文件 |
| 启动/调用 4B 模型推理、加载权重、模型配置修改 | 违反「不启动后台服务 / 不修改模型调用逻辑」；会产生显存占用与缓存写入 | 只读解析已有评测 JSON 与审计报告 |
| 启动 Flask / VLM / 其他后台服务 | 明确禁止 | 只读 `netstat` / `ps` 观察 |
| `git clean` / `add` / `commit` / `reset` / `checkout` / 删除/覆盖任何文件 | 明确禁止；既有工作区状态须原样保留 | 仅 `rev-parse` / `log` / `status` / `diff --stat` / `ls-files` / `cat-file` |

允许并已使用的只读手段：文件读取、`grep -n`、`wc -l`、`ls -la`、`netstat -ano`、`ps -W`、`git` 只读子命令、Python stdlib `json` 解析既有结果文件（不写盘）。

### 2.4 后台进程只读观察（未做任何处置）

```
$ netstat -ano | grep LISTENING | grep -E ":8000|:8010|:8021|:8022"
  TCP    0.0.0.0:8000     LISTENING   12256
  TCP    127.0.0.1:8010   LISTENING   32072
```

- 8000（Flask）/ 8010（VLM 服务）**在审计开始前即已监听**，非本轮启动；`ps -W` 中可见对应 Python 进程及 IDE/工具链 Python 进程。
- 本轮**未启动、未连接、未交互、未停止**任何进程（约束 8/9）。因此「是否没有遗留后台进程」的准确回答是：**本轮没有遗留任何后台进程；工作区存在既有监听服务，属 V4.3.1 遗留状态，仅登记，不清理**。
- `output/agent/tasks.jsonl`、`output/_agent/audit.jsonl`、`output/agent/agent_context.db` 的 mtime 均为 `Nov 5 13:35`，早于两轮审计（20:28 / 20:46），可作为本轮未写运行时的旁证。

---

## 3. 四份报告复核结果

### 3.1 `v5_architecture_audit.md`（主报告）

| 项 | 结论 |
|---|---|
| 复核结论 | **基本准确，但存在 1 处影响核心判断的重大事实错误 + 4 处计数错误**，修正后可用 |
| 是否准确描述 V4 架构 | 修正后准确。原 §3.1 调用链图把 `/agent/chat` 标为「规则版」且断言「LLM 不参与」，遗漏了 `VLMRouter`；现已还原双管线 |
| 是否把已实现说成未实现 | **是**：把已有的 LLM 结构化工具选择/参数生成及真实模型评测说成「没有任何代码基础 / 未评估」；已更正 |
| 是否把未实现说成已实现 | 否。动态规划、Artifact、任务图、SSE 前端消费等仍标 `NOT_IMPLEMENTED` |
| 是否区分代码存在/静态验证/历史运行证据/本次实际验证 | 修正后区分。§5 新增行把 `IMPLEMENTED`（代码）与 `VERIFIED`（历史小规模实测）分开，并注明「非 V5 规模」；§1 明说本轮未跑测试 |
| 是否区分阶段 0 结论与阶段 1 建议 | 是（§9），且已把四项门槛决策前移为「需用户确认」 |
| 是否存在无代码证据的结论 | 修正后无。所有 `VERIFIED` 均附 `路径:行号` 或历史材料出处 |
| 已修正 | ✅ 是（14 处，见 §3.5） |
| 仍存在的不确定事项 | `UNVERIFIED：缺少足够证据，不能确认。` — 现有 4B 在 V5 式 `goal/constraints/多步计划` 输出上的准确率（门槛 D）；多进程/真实 900s 超时行为（V4 B 类未验证项，继承登记） |

### 3.2 `v4_module_inventory.md`（模块清单）

| 项 | 结论 |
|---|---|
| 复核结论 | 结构完整，计数与两处路径/职责描述需修正，修正后可用 |
| 模块数 | 实际 **M01~M25 = 25 个**（第一轮主报告误写 26）；本清单本身编号连续无缺号、无重复 |
| 真实路径/符号/行号 | 抽查 30+ 个关键符号全部命中，例：`RouteResult`:35、`AgentRouter`:92、`route()`:358、`build_plan`:131、`execute_plan`:256、`save_plan`:395、`ToolSpec`:90、`ToolRegistry`:101、`call()`:138、`SegmentationBackend`:68、`predict_single` 调用 :175、`FileStore`:120、`TaskStore`:221、`add_event`:311、`TaskService`:32、`_verify`:383、`QCReport`:33、`run_full_qc`:234、`available_actions`:102、`build_registry`:581 |
| 证据等级一致性 | 一致（`VERIFIED(代码)` / `VERIFIED(运行)` / `IMPLEMENTED` / `BLOCKED` / `NOT_IMPLEMENTED`） |
| 24 个 Flask 路由 | ✅ **完整且准确**。`grep -c "^@app.route"` = 24；全文件无 `@app.get` / `@app.post` / `add_url_rule`；24 条规则经 `sort` + `uniq -c` 检查**无重复**；清单表 19 行（5 组相邻路径合并）覆盖全部 24 条，无遗漏、无多列。**未为了维持 24 而忽略任何新增/删除/重复** |
| 遗漏/错误分类 | M17 原标「规则版」错误（实为规则/VLM 双模）；M18「LLM 只用于检索问答合成」未限定作用域；M20 漏列 `VLMRouter`/`validators`/`prompts`；§4 审计日志路径 `output/agent/audit.jsonl` 错误（真实为 `output/_agent/audit.jsonl`，`io/audit.py:1,15`，且 `output/agent/audit.jsonl` 不存在）；§6 计数错误 |
| 已修正 | ✅ 是（8 处，见 §3.5） |
| 仍存在的不确定事项 | `UNVERIFIED：缺少足够证据，不能确认。` — `output/agent/agent_context.db` 内的真实行数/状态分布（本轮按 §2.3 未打开数据库，仅确认文件存在与大小） |

### 3.3 `v5_migration_map.md`（迁移映射）

| 项 | 结论 |
|---|---|
| 复核结论 | 方向与阶段依赖合理，符合「不推倒重来」；补正若干事实与一处**阶段 1 回归保护遗漏**后可用 |
| A01~A32 | ✅ **32 项全部存在、编号连续、每项均有处置标注**（保留 7 / 扩展 17 / 拆分 5 / 新增 1 / 废弃 2） |
| V4 代码依据 | 每项「V4 模块」列均给真实路径；抽查 A05/A09/A12/A13/A15/A24/A26/A31 全部命中 |
| 不必要的重写 | **未发现**。A05/A06/A14/A15/A16/A17/A24/A27 均为「扩展/拆分 + 保留接口」，A09 明确「**不修改**」`SegmentationBackend` 与 `predict_single`；§5 红线 1/2/8 明确禁止重写与直接删除旧入口 |
| 是否破坏 V4.3.1 调用链 | 原 §3 冻结契约**消费方列不全**（漏 `ChatAgent._call()` 与 `VLMRouter.specs()`），构成阶段 1 的隐性破坏风险 → 已补入，并新增 TD-31 |
| 七条冻结接口契约 | ✅ **仍为 7 条**（逐行核对未增删）：`ToolResult`/`specs()`、`AgentRouter.route()`、`TaskPlan.to_dict()/from_dict()`、`TaskService.start/confirm/cancel/payload`、`manifest.json`、HTTP 路由与响应体、`PermissionLevel` |
| 阶段依赖 | 清晰：A05→A06→A07/A08（阶段1）；A22/A21→A32/A14/A15（阶段2）；A12/A11/A13/A16/A26（阶段3）；A32 新增工具（阶段4/5）；A28（阶段6） |
| 已修正 | ✅ 是（10 处，见 §3.5） |
| 仍存在的不确定事项 | `UNVERIFIED：缺少足够证据，不能确认。` — 拆分为 Blueprint 后 24 条路由是否全部保持响应体逐字段兼容（需阶段 3/6 真实 HTTP 回归，本轮不执行） |

### 3.4 `v5_technical_debt.md`（技术债）

| 项 | 结论 |
|---|---|
| 复核结论 | 证据扎实，但存在 1 处基于错误前提的条目、严重度分级不合理、1 项阶段 1 遗漏 |
| 条目数 | 修正后 **TD-01~TD-31 = 31 项**（原 30 项；新增 TD-31） |
| 真实证据 | 逐项回查通过；更正 TD-01（双写表述）、TD-04（重大事实错误）、TD-16（补充证据）、TD-23（计数）、TD-06/TD-30（严重度） |
| 严重度是否合理 | **原不合理**：4 项 S0 中 TD-04（阶段 2 问题）、TD-06（阶段 3 问题）被标为「阻断阶段 1」；且图例定义了 S3 却无条目使用。已重分配为 S0=2 / S1=17 / S2=11 / S3=1（合计 31，已用脚本逐行核对） |
| 是否说明影响与建议阶段 | 是，31 项均有「对 V5 的影响」与「建议阶段」 |
| 与主报告/迁移映射一致性 | 修正后一致（模块数 25、路由 24、技术债 31、双事实源表述、LLM 结论） |
| 是否重复登记 | **否**。§4（B 类 10 项）/§5（C 类 12 项）是 V4.3.1 `known_issues.md` 的继承索引，不是新增 TD 编号；已补「重复登记检查」注明 9 组交叉引用。无同一问题重复编号 |
| 是否遗漏阻碍阶段 1 的问题 | **是，已补**：新增 **TD-31**（冻结契约未列全 `ToolRegistry` 消费方；阶段 1 改 `ToolSpec`/`specs()` 会静默影响 `/agent/chat` 双模与 VLM 提示词）。已同步修正迁移映射 §3 与 A05/A23 |
| 已修正 | ✅ 是（11 处，见 §3.5） |
| 仍存在的不确定事项 | `UNVERIFIED：缺少足够证据，不能确认。` — V4 B 类 10 项（多会话并发压力、真实 900s 超时/迟到产物、多进程部署等）按 V4 结项原样继承，本轮不重跑 |

### 3.5 修改清单（逐项留痕；**未删除任何问题，仅更正与补充**）

| ID | 文件 / 位置 | 原表述（摘要） | 修正后（摘要） | 原因与代码证据 |
|---|---|---|---|---|
| C-01 | 主报告 §3.1/§3.2/§5/§6/§9；清单 M17/M18/M20；映射 A21/A22/A23/§2；技术债 TD-04 | 「LLM 未进入 Agent 控制回路」「4B 只用于 RAG 文本合成」「没有任何代码基础」「结构化输出与工具调用准确率未评估」「阶段 2 从零建立」 | 区分**专业版主链路**（确实不用 LLM 规划）与**`/agent/chat` vlm 模式**（已有 LLM 工具选择）；改为「复用并扩展已有结构化输出基础」，并登记已有真实模型评测 | `app.py:196-233`、`chat/agent.py:136-148,151-169,306-309`、`vlm/router.py:40-69,82-161`、`vlm/validators.py:53,69-102`、`vlm/prompts.py:27-40`、`docs/notes/vlm_4b_validation_results.json`、`config_c2_results.json`、`model_capability_baseline.md:39` |
| C-02 | 主报告 §1/§7；清单头部 | 「26 个模块」 | **25 个模块（M01~M25）** | `grep -c` 实计 25；清单编号连续 |
| C-03 | 主报告 §2；清单 §6；技术债 TD-23/§6 | 「9 个未跟踪 / `wc -l`=10」 | **8 个未跟踪（7 日志 + 1 memory）/ `wc -l`=9**；并说明 `M` 行被计入 | `git status --short --untracked-files=all` 逐行点数；`wc -l` = 9（第一轮）、13（第二轮，含 4 报告） |
| C-04 | 主报告 §6/§8 | 「技术债 28 项」 | **31 项**（TD-01~TD-31） | 原文件实为 TD-01~TD-30 = 30；本轮新增 TD-31 |
| C-05 | 映射 A24 | 「30 路由」 | **24 个 `@app.route`** | `grep -c "^@app.route"` = 24（第一轮已修正主报告，此处漏改） |
| C-06 | 清单 §4 ToolCall 行 | `output/agent/audit.jsonl` | `output/_agent/audit.jsonl` | `io/audit.py:1,15`；`ls` 确认前者不存在、后者存在（213578 字节） |
| C-07 | 技术债 TD-01；主报告 §6 第 2 条 | 「同时记录任务 / 双写」 | **按执行路径分流写入，非同一任务双写**；真正问题在读取侧不一致 | `router.py:423-424,443-444`、`taskstore.py:30-32`（只收 SAFE_ACTION 计划）、`service.py` 无 JSONL 引用、`app.py:633-686`、`project_tools.py:354-355`、`tasks.jsonl` 66 行 |
| C-08 | 技术债 TD-16；映射 A23/§5；清单 M17 | 双聊天管线描述偏简 | 补充：`/agent/chat` 是规则/VLM 双模、含独立分割确认流且**不经过 TaskService**；禁止直接删除旧入口 | `chat/agent.py:448-450,845-852`、`app.py:179-233`、`project_tools.py:418-435`、前端 `:3027`/`:3078` |
| C-09 | 技术债 TD-06/TD-30/TD-04 严重度 + §7 | 4×S0、S3 未使用、无分布说明 | S0=2 / S1=17 / S2=11 / S3=1；新增 §7 分级说明 | 用户要求区分「阻断阶段 1 / 阻断后续 / 可延后 / 仅记录」；逐行脚本核对 |
| C-10 | 技术债 TD-31（新增）+ 映射 §3/A05 | 冻结契约消费方只列 3 个 | 补 `ChatAgent._call()`（`chat/agent.py:450`）、`registry.get()`（:444）、`app.py:225 → VLMRouter → router_messages()`；新增双链路回归要求与 TD-31 | 两条链路共用同一 `ToolRegistry`；`vlm/prompts.py:9 _compact_specs()` 消费 `specs()` |
| C-11 | 主报告 §5 能力矩阵 | 「目标理解 NOT_IMPLEMENTED」无细分 | 细分：V5 式结构化目标 `NOT_IMPLEMENTED`，意图分类/会话记忆 `IMPLEMENTED`；新增「LLM 结构化工具选择」行标 `IMPLEMENTED + VERIFIED(历史小规模实测)` | 见 C-01 证据 |
| C-12 | 四份报告头部 | 无修订记录 | 各加「第二轮复核修订」说明；主报告 §8 修改文件清单更新为两轮合计 5 个报告文件 | 用户要求「记录修改位置和修改原因」 |
| C-13 | 清单 §3；映射 §3 注；技术债 §4 注 | 无复核说明 | 补：路由无重复/无替代注册方式、冻结契约仍为 7 条、§4/§5 非重复登记（9 组交叉引用） | 本轮只读核验结果 |

**保留未改的正确结论**（复核确认）：24 个路由、14 个注册工具、8 个 Skills、A01~A32 全部存在、7 条冻结契约、V4.3.1 回归基线数字、ToolRegistry/TaskService/QC/SegmentationBackend 的能力描述、Artifact 体系缺失、plan_version 不递增、SSE 前端轮询、missing_teeth 为产物完整性检查、空目录事实。

---

## 4. 关键事实复核（九项 + 三项补充）

| # | 待核事实 | 代码路径:行号（本轮回查） | 证据等级 | 第一轮结论 | **复核结论** |
|---|---|---|---|---|---|
| F1 | LLM 是否真正进入 Agent 控制回路 | `app.py:196-233`（装配 `VLMRouter`）、`chat/agent.py:136-148`（`vlm_router.route`）、`vlm/router.py:40-69,82-161`、`vlm/validators.py:53,69-102`、`vlm/prompts.py:27-40`；主链路 `scripts/agent_pipeline.py:115-117,297-326` | `VERIFIED(代码)` | ❌「未进入 / 无代码基础」 | **部分进入**：`/agent/chat` 的 `vlm` 模式有 LLM 工具选择/参数生成/澄清/异常兜底；专业版主链路 `/agent/v3/chat → AgentRouter` 不用 LLM 规划。**原结论错误，已更正** |
| F2 | ToolRegistry 是否具备统一注册/参数校验/权限/超时/审计 | `tools/registry.py:29-32`（三级权限）、`:101-136`（`register`/`get`/`names`/`specs`）、`:138-201`（Pydantic :169-172、确认 :174-177、超时 :180-187、异常包装 :188-200、`ToolResult` :158-160）、`:141,147-157`（`audit_id`）、`io/audit.py:12-36` | `VERIFIED(代码)` + `VERIFIED(历史运行)` | ✅ 具备 | **确认具备**，无修正。缺的是 `tool_id/version/status/output_schema/side_effects/dependencies` 与结果验证/产物登记钩子 |
| F3 | TaskService 是否具备任务状态/事件流/manifest 核验/重启恢复 | `runtime/service.py:20-29`（状态映射）、`:32`、`:46-86`（`_recover_stale`）、`:88-133`（`_artifact_state`）、`:137-184`（start/confirm/cancel）、`:210-218`（`_on_event`）、`:229-245`（核验联动）、`:383-428`（`_verify` 6 项）、`context/store.py:65-74`（`task_events`） | `VERIFIED(代码)` + `VERIFIED(历史运行)` | ✅ 具备 | **确认具备**，无修正 |
| F4 | Artifact 来源链是否确实缺失 | `src` 全仓 `grep artifact_id / source_artifact / producing_tool / ArtifactStore` **0 命中**；`context/store.py:23-38` 只有上传文件字段；`output/` 有 678 STL / 677 GLB / 1300 PNG / 312 JSON | `VERIFIED(代码)` | ✅ 缺失 | **确认缺失**，无修正 |
| F5 | SQLite 与 JSONL 是否双事实源 | `context/store.py:48-61`、`taskstore.py:26-27,30-66`；写入点 `router.py:423-424,443-444`；`service.py` 无 JSONL；`app.py:633-686`（优先 SQLite、无映射行才回退）、`project_tools.py:354-355`（只读 JSONL）；`tasks.jsonl` 66 行、`agent_context.db` 483328 字节 | `VERIFIED(代码)` | ✅「双写/同时记录」 | **修正为「两套事实源按执行路径分流，非同一任务双写」**；不一致主要在读取侧 |
| F6 | `/agent/chat` 与 `/agent/v3/chat` 是否双聊天管线 | `app.py:249` vs `:421`；`app.py:179-233`；`chat/agent.py:46,448-450,845-852`；`router/router.py:92`；前端 `:3027`（`requestMode==='router'`）vs `:3078`；`project_tools.py:418-435` 共用分割工具 | `VERIFIED(代码)` | ✅ 双管线 | **确认，并补充**：`/agent/chat` 为规则/VLM 双模，且其分割确认流不经过 `TaskService` |
| F7 | SSE 是否只有后端接口而前端仍轮询 | `app.py:534-564`（`time.sleep(0.8)` 轮询 DB）、`:536` docstring「前端当前用轮询」；`teeth_viewer_web.html:2795 setInterval(tick, 900)`；全文件 `grep -c EventSource` = **0** | `VERIFIED(代码)` | ✅ 是 | **确认**，无修正 |
| F8 | `plan_version` 是否无动态递增 | 全 `src` `grep -rn plan_version` = 14 处，均为定义/序列化/写入/展示；`planner.py:65` 默认 1、`:82` 读回、`:269-270` 仅兜底设 1；`service.py:146` 固定传 1；**无 `+1` 或版本递增逻辑** | `VERIFIED(代码)` | ✅ 无递增 | **确认**，无修正 |
| F9 | `missing_teeth` 是否只是产物完整性检查 | `qc.py:124-139`：`fdi_expected = manifest.fdi_ids`，`actual` 来自 `tooth_*.stl` 文件名，`missing = expected - actual`；:10 铁律「PASS ≠ 医学正确」 | `VERIFIED(代码)` | ✅ 是 | **确认**，无修正；阶段 4 不得复用为临床缺牙识别 |
| F10 | 路由数量是否仍为 24、无重复/遗漏 | `grep -c "^@app.route"` = 24；24 条规则 `uniq -c` 全为 1；无 `@app.get/@app.post/add_url_rule`；清单表 19 行覆盖 24 条 | `VERIFIED(代码)` | 24 | **确认 24**，并修正映射 A24 残留的「30」 |
| F11 | 现有 4B 模型是否已有结构化输出真实评测 | `docs/notes/vlm_4b_validation_results.json`（4B-NF4：8 题路由，`router_json_rate=1.0`、`router_correct_rate=1.0`、`router_p50_s=4.15`；含 `clarify`/`unsupported`/`answer`；2B-bf16 = 0.875）、`config_c2_results.json`（tools n=20 `mean_score=1.0`、`format_ok_rate=1.0`）、`model_capability_baseline.md:31-41`、`enhancement_round1_report.md:57`（LoRA v1~v4 全系不上生产）、`README.md:92`（JSON-in-content，非原生 FC） | `VERIFIED(历史运行)` | ❌「未评估」 | **有真实评测但规模有限**；不足以证明适合 V5 目标/多步规划输出 → 门槛 D = `UNVERIFIED` |
| F12 | `test_vlm_router.py` 是否为真实模型评测 | `tests/test_vlm_router.py:1`「FakeVLM，不加载真实模型」、`:45-55 FakeVLMClient`、`:208-217` 非法工具用例 | `VERIFIED(代码)` | 未区分 | **是契约测试，不是模型能力测量**；不可当作模型已通过验证的证据 |

---

## 5. 阶段 1 四项准入门槛

> 判定口径：`PASS` = 证据充分；`BLOCKED` = 存在未解决阻断问题；`UNVERIFIED` = 证据不足。门槛状态衡量的是**阶段 1 是否可以启动**；§8 的最终结论衡量的是**阶段 0 审计是否可靠**，两者维度不同。

### 门槛 A：工作区保护 — **PASS**

- 基线：`9eda6dc...` 未变；`git log -1 --oneline` = `9eda6dc docs: V4.3.1 正式结项报告`。
- 既有修改：`M docs/notes/v43_flask.log`（94 insertions）原样保留；7 个 `v431_*.log` + 1 个 memory 文件共 8 个未跟踪文件原样保留；第一轮 4 份报告原样保留（仅做事实修正）。
- 未出现新的代码修改：`git status --short --untracked-files=no` 仍只有那 1 行 `M`。
- **保护方案（不执行，仅建议）**：① `research/agent_upgrade_v431/` 全部为受版本控制且干净的文件，天然受 HEAD 保护，禁止改写；② 阶段 1 开工前由用户决定 `v43_flask.log` 与 8 个未跟踪文件的处置（保留 / 单独提交 / 加入 `.gitignore`），**禁止 `git clean` 或由开发 Agent 擅自提交**；③ 建议以 `9eda6dc` 打 tag（如 `v4.3.1-baseline`）后另开分支；④ 每阶段提交物清单记录 commit hash（§13.3）。
- 判定：**证据充分 → PASS**。

### 门槛 B：统一任务事实源 — **BLOCKED**

| # | 问题 | 复核答案（附证据） |
|---|---|---|
| 1 | 两者分别保存哪些数据 | **SQLite**：`tasks` 表 = `task_id/conversation_id/file_id/goal/kind/status/plan_version/plan_json/error/worker_id/created_at/updated_at`；`task_events` 表 = 逐步事件流（`context/store.py:48-74`）。由 `TaskService.start/confirm/cancel` 写入，覆盖任务化的分割/渲染计划。**JSONL**：每行 = `task_id(=plan_id)/task_type/goal/sample_ids/status/created_at/recorded_at/steps[]/error_message/output_paths`（`taskstore.py:42-61`），由 `record_task()` 在 `router.py:423-424,443-444` 写入，且 `plan_worth_recording()` 只收含 `run_segmentation/render_sample/prepare_report/export_report` 的计划（`taskstore.py:19-23,30-32`）。实测 `output/agent/tasks.jsonl` = 66 行、`agent_context.db` = 483328 字节 |
| 2 | 是否存在双写 | **同一任务双写：否**。`runtime/service.py` 全文无 JSONL 引用；Web 主链路 `defer_plan=True` 时，需任务化的计划走 `TaskService`（SQLite）并在 `router.py:434-436` 提前返回，其余同步计划走 `record_task()`（JSONL）。CLI/REPL（无 `task_service`）则只写 JSONL。**但两套事实源并存：是** |
| 3 | 状态不一致可能 | **有，且在读取侧已发生**：状态词汇不同（`COMPLETED/FAILED/CANCELLED/INTERRUPTED/RUNNING/…` vs `succeeded/failed/needs_review/pending`）；`/api/tasks`（`app.py:633-686`）优先 SQLite，**只要 SQLite 有任何映射行就整体不回退**，66 条 JSONL 历史被隐藏；`query_task_history` 工具（`project_tools.py:354-355`）只读 JSONL，**真实分割任务在该视图不可见**。同一「历史任务」问题两个入口答案不同 |
| 4 | 哪个更适合唯一权威 | **SQLite `TaskStore`**。理由：有 `task_id` 稳定身份、`conversation_id`/`file_id` 关联、`task_events` 事件流、`plan_json` 完整快照、`worker_id` 重启恢复、`_retry_write` 写重试、WAL 并发；JSONL 为纯追加、无更新语义、无事件、无恢复能力，且 `task_id` 实为 `plan_id`（`taskstore.py:43`） |
| 5 | 另一个如何迁移/兼容/退出 | 建议**三步**：① 阶段 1 只做**决策与只读兼容**：`query_task_history` 增加「优先 SQLite、可显式 `source=legacy` 查 JSONL」，不改写入；② 阶段 3 一次性把 66 条 JSONL 以 `source=legacy_jsonl` 导入 SQLite（保留原始 `task_id`/状态映射表/原行原文），随后停止 `record_task()` 写入（`router.py:423-424,443-444` 两处改为调用统一 TaskStore）；③ 保留 `query_tasks()` 一个版本作为只读归档接口，之后标记 deprecated。**禁止直接删除 `tasks.jsonl`** |
| 6 | 迁移时如何保护已有任务历史 | 迁移前先对 `output/agent/tasks.jsonl` 做只读备份并核 `sha256`；导入采用「只追加、不覆盖」，冲突 `task_id` 加 `legacy_` 前缀；导入后跑「66 行 → 66 条」条数校验与逐条字段抽样；旧文件保留不删；迁移脚本单独提交、单独验收，附前后条数与 hash 证据 |

- **风险**：状态词汇映射错会污染历史；`plan_id` 与 `task_id` 命名空间混用可能产生冲突；迁移若与阶段 3 新增 `artifacts/steps/tool_calls` 表同时进行，会一次性引入第三个事实源；SQLite 库本轮未打开（§2.3），真实行数/状态分布 `UNVERIFIED：缺少足够证据，不能确认。`
- 判定：**事实源尚未统一，且 `/api/tasks` 回退逻辑会隐藏历史 → BLOCKED**（阶段 1 启动前需用户批准推荐方案）。

### 门槛 C：统一聊天入口 — **BLOCKED**

| # | 问题 | 复核答案（附证据） |
|---|---|---|
| 1 | 两条管线分别调用什么组件 | **`/agent/chat`**（`app.py:249`）→ `_get_chat_agent()`（`:179-233`）→ `ChatAgent`（`chat/agent.py:46`）；`agent_mode="rule"` 走 `route_rule()`（`chat/router.py:100`），`agent_mode="vlm"` 走 `VLMRouter.route()`（`vlm/router.py:40`）+ `VLMResponder`（`chat/agent.py:151-169`）+ `QCEvaluator`（`:306-309`）；工具调用经 `ChatAgent._call()`（`:448-450`）→ `ToolRegistry.call()`；自带 `ChatMemory`、独立确认流 `pending_action`（`:98-112,845-852`）、`_unique_chat_output_dir`（`:656-678`）。前端 `teeth_viewer_web.html:3078`，条件为 `requestMode !== 'router'`。**`/agent/v3/chat`**（`app.py:421`）→ `_get_v3_pipeline()` → `AssistantPipeline`（`scripts/agent_pipeline.py:37`）→ `AgentRouter` + `TaskService` + RAG + 4B（仅 `_answer_with_rag()`）；前端 `:3027`，条件 `requestMode === 'router'` |
| 2 | 是否存在功能重叠 | **是，且重叠到真实分割**：两者都能触发 `run_segmentation`（最终都到 `project_tools.py:418-435 → SegmentationBackend`），也都能做身份/寒暄/病例查询/文档检索。差异：前者有 LLM 工具选择但**无 task_id/事件/重启恢复/manifest 核验**，后者有任务化确认与核验但**无 LLM 规划**；确认语义也不同（`pending_action` 会话内确认 vs `task_id` HTTP 确认，另见 TD-24） |
| 3 | 哪条应成为 V5 正式入口 | **`/agent/v3/chat`**。理由：它是 V4.3.1 结项验收的主链路（HTTP 14/14、浏览器 10 步、重启恢复、并发专项均基于此），已具备文件上下文、`task_id` 确认、事件流与 manifest 核验；V5 的 Goal/Context/Planner 应接在这条链路上 |
| 4 | 旧入口如何兼容 | 阶段 2 起：① 保留路由与两种 `agent_mode`，响应体字段不变；② 在响应头/文档标记 deprecated 并在前端默认切到 `router` 模式；③ 把 `VLMRouter`/`validators`/`prompts` 的结构化输出能力**迁移复用**到新链路，而不是随旧入口一起废弃；④ 明确一个弃用窗口与观测期，期间保留 `test_agent_chat`/`test_vlm_router` 回归 |
| 5 | 直接删除旧接口的风险 | **高**。会同时破坏：V4.3.1 已可回归的第二条真实分割链、唯一的 LLM 结构化工具选择实现、规则版（无 VLM 服务时）的降级能力、前端 `requestMode` 非 router 的全部交互；且 `app.py` 全局单例 `_chat_agents/_chat_vlm_router` 与 `/agent/vlm/status` 等端点存在耦合，删除易引发 500 |

- 判定：**唯一入口尚未确定、旧入口不可直接删除 → BLOCKED**（需用户批准「以 `/agent/v3/chat` 为正式入口 + 兼容窗口」方案）。

### 门槛 D：验证现有 4B 模型能力 — **UNVERIFIED**

**已有真实证据（不得说「没有证据」，也不得说「已通过 V5 验证」）**：

| 来源 | 内容 | 等级 |
|---|---|---|
| `docs/notes/vlm_4b_validation_results.json`（2026-11-04） | Qwen3-VL-4B-Instruct NF4：**8 题路由**，`router_json_rate=1.0`、`router_correct_rate=1.0`、`router_p50_s=4.15`；覆盖 `call_tool`/`answer`/`clarify`/`unsupported`；对照 2B-bf16 `router_correct_rate=0.875`（在「帮我跑一个分割」上误调工具而非澄清） | `VERIFIED(历史运行)` |
| `docs/notes/config_c2_results.json` | 50 题金标中 tools n=20 `mean_score=1.0`、`format_ok_rate=1.0`；facts n=20 `0.9`；evidence n=10 `1.0` | `VERIFIED(历史运行)` |
| `research/agent_upgrade/model_capability_baseline.md:31-41` | 50 题六配置 + 16 题新维度实测；**任务规划 T01~T02 = 0 通过 / 2 部分（无多步计划生成）**；参数/工具 A01~A04 = 3 通过 / 1 不通过 | `VERIFIED(历史运行)` |
| `tests/test_vlm_router.py:1` | `FakeVLMClient`，**不加载真实模型**；覆盖非法工具(:208)、缺 sample_id(:197-205)、JSON 失败恢复(:124)、占位符(:139)、clarify/unsupported(:156) | `VERIFIED(代码)`：契约测试，**非模型能力测量** |
| `docs/agent/enhancement_round1_report.md:57` | LoRA v1~v4 全系不上生产；生产为裸 4B + NF4 + 增强 RAG | `VERIFIED(历史运行)` |
| `README.md:92` | 工具调用为 prompt 约束的 **JSON-in-content**，不依赖原生 Function Calling | `VERIFIED(代码)` |

**逐项覆盖度评估（V5 §8.2 关切）**：

| 关切 | 现有证据 | V5 缺口 |
|---|---|---|
| JSON 格式稳定性 | 8 题 `router_json_rate=1.0` + 20 题 `format_ok_rate=1.0` | 样本量小；未测长上下文/多轮/长工具清单下的格式漂移；无失败重试率统计 |
| 意图分类 | 8 题覆盖 4 类 action | 固定工具集分类，非 V5 `goal/constraints/target_artifacts` 结构化目标 |
| 工具选择 | 8 题 `router_correct_rate=1.0`、20 题 `1.0` | 工具数从 11 增到 V5 规模后未测；未测相似工具混淆 |
| 工具参数生成 | `vlm/router.py:82-161` 有映射与缺参 `VLMError` | **无参数值准确率测量**（如 `input_path`/`jaw`/`output_dir` 的字段级正确率） |
| 参数缺失处理 | 8 题中「帮我跑一个分割」4B 正确输出 `clarify`；`validators`/`ChatAgent` 有多层兜底 | 仅 1 例；未测多参数部分缺失、需向用户追问哪个参数的场景 |
| 无效工具调用 | `validate_router_payload`(:69-102) 白名单 + `test_invalid_tool_raises`(:208) | 仅契约测试；未测模型实际产生幻觉工具名的频率 |
| 模型输出异常 | `VLMRouter._rescue_answer`(:71-80)、`VLMUnavailable`/`VLMError` 回退 | 未测服务不可用、超时、半截 JSON 的真实分布 |
| 需要向用户澄清 | `clarify` action 存在且 4B 1/1 正确 | 未测「何时该问 vs 何时该查真实上下文」的边界（V5 Context Manager 职责） |

**判定：`UNVERIFIED：缺少足够证据，不能确认。`** — 现有证据可证明「JSON-in-content 工具选择链路已实现且在小样本上表现良好」，**不足以证明现有 4B 适合承担 V5 的结构化目标输出与多步规划**；尤其 `model_capability_baseline.md:39` 已明确记录「无多步计划生成」。

**后续独立测试方案（本轮不执行，需用户批准）**：单独建 `evals/v5_agent_capability/`，不改动生产模型配置、不训练、不微调；用固定随机种子与固定工具清单，覆盖 ① JSON 合法率/重试率（≥100 题）② 目标结构字段完整率 ③ 工具选择与参数字段级准确率 ④ 缺参澄清命中率 ⑤ 幻觉工具/越权调用拦截率 ⑥ 异常输出恢复率 ⑦ 多轮上下文指代 ⑧ 延迟与显存；产出逐题原始输出 + 汇总 JSON + 明确的 `VERIFIED/UNVERIFIED` 判定，作为 §8.2 是否需要 SFT/LoRA 的依据。

---

## 6. V4.3.1 回归保护方案

### 6.1 历史验收结果（**不是本轮复测结果**）

| 验收项目 | V4.3.1 已有结果 | 出处 |
|---|---:|---|
| 单元/回归测试 | 312/312 PASS（14 套件） | `research/agent_upgrade_v431/test_report.md:28-44` |
| HTTP 真实闭环 | 14/14 PASS | `test_report.md:64-77`、`docs/notes/v431_http_e2e.json` |
| 浏览器真实闭环 | 10 步通过 | `browser_e2e_report.md`、`screenshots/01~10` |
| 重启恢复专项 | PASS（单进程） | `restart_recovery_report.md`、`tests/test_v431_recovery.py` |
| 并发专项 | PASS | `evals/v431_stage_e2e/concurrency_check.py`、`docs/notes/v431_concurrency.json` |

本轮**未重新运行任何测试**（§2.3），不得把上表当作本轮产生的证据。

### 6.2 必须保留的核心能力

1. 真实牙齿分割闭环：`前端 → Agent → Planner → ToolRegistry → SegmentationBackend → predict_single → STL/GLB/manifest.json`；
2. `predict_single` 底层能力与 `SegmentationBackend`（`backends/segmentation.py:175`，**不修改**）；
3. 文件上传 + `file_id` 真实路径 + 网格真实解析校验（`context/upload.py`、`context/store.py::FileStore`）；
4. `ToolRegistry` 三级权限 / Pydantic 校验 / 确认 / 超时 / 审计 / `ToolResult` 统一 envelope；
5. `TaskService` 任务状态、`task_events` 事件流、`_verify()` manifest 核验、`_recover_stale()` 重启恢复；
6. `qc.py` 四态质检与「PASS ≠ 医学正确」铁律；
7. Three.js 3D 真实网格加载与单牙显隐/配色；
8. 身份与能力认知（身份 18/18、意图路由 17/17）；
9. 唯一输出目录保护（`planner.py:105-119`）与覆盖保护（`backends/segmentation.py:150-165`）；
10. `/agent/chat` 的 rule/vlm 双模与 `VLMRouter` 结构化工具选择能力（第二轮补充，**不得随旧入口一起删除**）。

### 6.3 不能随意变更的接口（7 条冻结契约，见 `v5_migration_map.md` §3）

`ToolResult`+`specs()`、`AgentRouter.route()`、`TaskPlan.to_dict()/from_dict()`、`TaskService.start/confirm/cancel/payload`、`manifest.json`（`schema_version="1.0"`）、24 条 HTTP 路由路径与响应体、`PermissionLevel` 三级。**补充（TD-31）**：`ToolRegistry` 有两条消费链，阶段 1 改动必须同时回归 `planner/TaskService` 与 `ChatAgent/VLMRouter`。

### 6.4 必须建立/保留的回归测试

- 现有 14 套件 312 项全部保留，阶段 1 起纳入 CI（TD-28）；
- 新增工具层：14 个工具脱离聊天独立调用、非法参数拒绝、失败不返回 `success=true`、`specs()` 字段快照；
- 新增双链路：`test_agent_chat`（rule + vlm 两种模式）、`test_vlm_router`、`test_agent_router` 同时复跑；
- 新增任务层：`test_v431_execution`、`test_v431_recovery`、`test_task_store`，并加状态机非法跳转用例；
- 保留 HTTP 14/14、浏览器 10 步、重启恢复、并发专项脚本，作为每阶段验收的可执行基线；
- 保留负向用例：「你是谁」→ 身份回答；「你有哪些能力」→ 查真实注册表；普通知识问题不被误判为工具调用。

### 6.5 阶段 1 修改后如何证明没有破坏 V4

1. 动工前记录 `git rev-parse HEAD` 与 312/312 基线日志路径；
2. 每次提交附「修改文件清单 + 架构变化 + 实现报告 + 测试报告 + 真实运行证据 + 未完成问题 + commit hash」（§13.3）；
3. 至少复跑：312/312 单测 + 14/14 HTTP 闭环 + 两条聊天链路的分割场景 + 身份/能力负向用例；
4. 对比 `manifest.json` 结构、14 STL=14 GLB=14 FDI、QC 四态、唯一输出目录不覆盖旧结果；
5. 若 `specs()` 或 `ToolResult` 有任何字段变化，必须附 `test_vlm_router` 与 4B 路由评测复核结果；
6. 任何一项失败即停止进入下一阶段，禁止用 `IMPLEMENTED` 代替 `VERIFIED`。

---

## 7. 最终零改动确认（复核结束后）

见 §9 收尾命令输出（在本报告写入后执行；若与本报告记录不一致，以 §9 为准并立即报告）。

核对项：

| 项 | 结论 |
|---|---|
| HEAD 是否变化 | 否 |
| 所有既有修改是否保留 | 是（`M docs/notes/v43_flask.log` 及 8 个未跟踪遗留文件） |
| 是否修改 V4 既有业务代码/核心模块/数据库结构/模型配置/前端 | **否**（`git diff --stat` 仍仅那 1 行日志） |
| 是否只新增/修正阶段 0 报告 | 是：修正 4 份 + 新增 `phase0_review_report.md` |
| 是否新增数据库、模型缓存、测试产物、分割结果 | 否；`output/` 下三个运行时文件 mtime 仍为 13:35 |
| 是否遗留后台进程 | **本轮未启动任何后台进程**；既有 8000/8010 监听服务为审计前状态，未交互、未清理（§2.4） |
| 是否执行 commit/reset/checkout/clean | 否 |

---

## 8. 最终结论与未解决问题

### 8.1 最终结论

**`PHASE0_ACCEPTED_WITH_WARNINGS`**

理由：

1. 阶段 0 的四份审计报告在**第二轮复核中发现 1 处影响核心判断的重大事实错误（C-01：LLM 控制回路）与 8 类计数/路径/分级错误**，均已按「先核对真实代码 → 确认 → 修正 → 留痕」处理，并保留全部原有正确结论；修正后四份报告与真实代码一致，表格结构、计数、交叉引用经脚本复核无异常。
2. 九项关键事实逐项回查，7 项确认无误、2 项修正（F1、F5），并补充 F10~F12；无「无代码证据支撑的结论」残留。
3. 门槛 B/C 为 `BLOCKED`、门槛 D 为 `UNVERIFIED`，但这些是**阶段 1 的启动条件与 V5 规模的证据缺口**，属于已明确登记的非阻断事项，**不影响阶段 0 审计的可靠性**；它们对应的分析、推荐方案与风险已在本报告 §5 完整给出。
4. 全程只读，V4 代码零改动，既有工作区状态原样保留。

**即使得到 `PHASE0_ACCEPTED_WITH_WARNINGS`，也不意味着可以自行进入阶段 1。阶段 1 必须等待用户明确批准，且应先就门槛 B/C/D 做出决策。**

### 8.2 尚未解决的问题及其影响

| # | 问题 | 影响 | 归属 |
|---|---|---|---|
| W-01 | 门槛 B `BLOCKED`：两套任务事实源未统一，`/api/tasks` 回退逻辑隐藏 66 条 JSONL 历史 | 阶段 3 新增 Artifact/Step/Event 会出现第三个事实源；历史任务在不同入口答案不一致 | 阶段 1 决策 / 阶段 3 收敛 |
| W-02 | 门槛 C `BLOCKED`：唯一聊天入口未确定，旧入口不可直接删除 | 阶段 2 若直接删 `/agent/chat`，会破坏 V4.3.1 可回归的第二条分割链与唯一 LLM 结构化工具选择实现 | 阶段 2 |
| W-03 | 门槛 D `UNVERIFIED`：现有 4B 在 V5 式结构化目标/多步规划上的能力证据不足 | 阶段 2 若直接假定模型可用，可能导致规划错误；需先批准独立评测方案 | 阶段 2 前 |
| W-04 | `UNVERIFIED：缺少足够证据，不能确认。` — SQLite 库内真实行数/状态分布 | 门槛 B 的迁移条数校验需以真实库为准；本轮按只读约束未打开数据库 | 阶段 1 开工后只读盘点 |
| W-05 | V4 B 类 10 项未充分验证（多会话并发压力、真实 900s 超时/迟到产物、多进程、断网清理、可中断分割、SQLite readonly 根因、CDN 离线、跨浏览器、报告导出等） | 阶段 3 执行器改造与阶段 6 前端改造的验收基线尚不完整 | 继承 V4 `known_issues.md` |
| W-06 | 既有工作区 1 个修改 + 8 个未跟踪文件、既有 8000/8010 监听服务 | 阶段 1 commit hash 不干净；服务可能与后续测试争用资源 | 需用户确认处置，本轮不清理 |
| W-07 | `UNVERIFIED：缺少足够证据，不能确认。` — Blueprint 拆分后 24 条路由响应体逐字段兼容性 | 阶段 3/6 前端硬编码 URL 回归风险 | 阶段 3/6 真实 HTTP 回归 |

---

## 9. 收尾只读命令（写入本报告后执行）

```
$ git rev-parse HEAD
9eda6dc56bc031f99a80a33514e5631cd969228f

$ git status --short --untracked-files=all
 M docs/notes/v43_flask.log
?? .workbuddy/memory/2026-11-05.md
?? docs/notes/v431_final_server.log
?? docs/notes/v431_final_server2.log
?? docs/notes/v431_final_test_run.log
?? docs/notes/v431_final_test_run2.log
?? docs/notes/v431_restart_server.log
?? docs/notes/v431_server.log
?? docs/notes/v431_server_8021.log
?? research/agent_upgrade_v5/phase0/phase0_review_report.md
?? research/agent_upgrade_v5/phase0/v4_module_inventory.md
?? research/agent_upgrade_v5/phase0/v5_architecture_audit.md
?? research/agent_upgrade_v5/phase0/v5_migration_map.md
?? research/agent_upgrade_v5/phase0/v5_technical_debt.md

$ git diff --stat
 docs/notes/v43_flask.log | 94 ++++++++++++++++++++++++++++++++++++++++++++++++
 1 file changed, 94 insertions(+)
```

**核对结果**：HEAD 未变；`M` 与 8 个既有未跟踪文件全部保留；未产生新的已跟踪文件改动；只多了 5 个阶段 0 报告文件（4 份修正 + 1 份新增）。`output/agent/tasks.jsonl`(48167)、`output/_agent/audit.jsonl`(213578)、`output/agent/agent_context.db`(483328) 的 mtime 仍为 `Nov 5 13:35`，未新增数据库/模型缓存/测试产物/分割结果。**未发现任何意外改动**，无需恢复或删除操作。

---

## 10. 绝对禁止事项遵守情况（第二轮逐条）

| 禁止项 | 是否发生 |
|---|---|
| 开始统一任务存储 | 否（仅 §5-B 分析） |
| 修改 Flask 路由 | 否（仅 §5-C 方案） |
| 新增 ArtifactStore / Agent Planner | 否 |
| 修改 ToolRegistry / TaskService / 前端 / 数据库结构 / 模型调用逻辑 | 否 |
| 开始动态规划 / 暂停恢复 / SSE 前端改造 / 任何 V5 功能开发 | 否 |
| 不修改 V4 既有业务代码 / 不启动阶段 1 / 不安装依赖 / 不启动服务 / 不执行真实分割 / 不运行写盘测试 / 不删除覆盖清理 / 不擅动 Git 历史 / 不编造证据 | 全部遵守；编造风险已通过 C-01 更正消除 |

> **最终执行原则复核**：本轮只证明「我们是否真正了解 V4」以及「V5 应当如何安全迁移」。结论是：**V4 的了解程度在第一轮存在一处系统性误判，现已修正；V5 应复用 V4 已验证的确定性执行骨架 + 已有的 LLM 结构化输出基础，不推倒重来。** 完成后停止，等待用户审阅和批准。
