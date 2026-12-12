# M3-E 医学工具接入 Agent · 最终验收报告（接手轮 r11）

- 文档编号：`RE0-V5-M3E-FINAL-ACCEPTANCE-REPORT-001`
- 时间：2026-12-12（Asia/Shanghai）
- 分支 / 基线：`feature/v5-ui-morphicons-001` @ `abf0e4d`（工作区改动全程未提交）
- 前序文档：`M3E_AGENT_TOOLCHAIN_AUDIT.md`、`M3E_MEDICAL_TOOL_INTEGRATION_PLAN.md`、`M3E_PILOT_REPORT.md`
- 快照：`ai_iteration_dental/old_versions/round_r09_m3e_agent_tool/`（试点前）、
  `round_r10_m3e_full_integration/`（规模化前）、`round_r11_m3e_resume/`（本轮后）
- 探针：`ai_iteration_dental/tmp_probe/m3e_r11_probe.py`、`m3e_e7_chat_probe.py`
- 门禁：`ai_iteration_dental/reports/agent_tool_gate_latest.json`、`m3e_r10_baseline_pytest.log`

---

## 0. 一句话结论

**工程功能通过（ENGINEERING_PASS_WITH_WARNINGS）**：默认规则 Agent（`RE0_AGENT_BRAIN=off`）
现在能识别 6 类牙科意图、经 `V5Agent → V5Planner → V5Executor → UnifiedToolService →
ToolExecutor → handler` 真实执行 5 个牙科工具、把真实结论写入答复，写动作走服务端票据确认，
多工具组合按 `depends_on` 串联，任务事件落库，前端能显示中文意图并渲染真实结果。

**接手时存在一个阻断级缺陷**：上一位 AI 的会话中断在编辑中途，
`agent_core._summarize` 引用的 4 个 `_describe_*` 方法**从未被写入**，
导致缺牙分析/修复现状/修复记录/修复方案四条链路**执行成功后必崩**（`AttributeError`），
HTTP 会 500。本轮已修复并验证。

**医学正确性未验证**：本轮只做合成夹具与既有产物的只读复用，未引入任何临床金标准，
牙科结论仍为几何辅助分析（`advisory_only=True`，`dental_semantics=NOT_VERIFIED`）。

---

## 1. 接手时的工作区实际状态

| 项 | 实测 |
|---|---|
| 分支 / HEAD | `feature/v5-ui-morphicons-001` @ `abf0e4d` |
| 已修改未提交文件 | 79 项（整文件 diff 多为 CRLF/LF 噪音） |
| 未跟踪新增 | 页面（`pipeline.html`/`dental_visualization.html`/`result.html`…）、`src/services/`、`tests/test_m3e_dental_agent_integration.py`、`ai_iteration_dental/` 等 |
| 上一位 AI 已完成 | r09 试点（G1–G6、G9）+ r10 规模化（G7、G8、G10、G12、多工具接线）**代码已落盘** |
| 上一位 AI 未完成 | r10 **无报告、无新增测试、无前端接线**；会话在跑完基线 pytest（`m3e_r10_baseline_pytest.log`，1 failed / 430 passed）后中断 |
| 中断残留缺陷 | `agent_core.py` 缺少 4 个 `_describe_*` 方法（见 §3.1） |
| 运行中进程 | 无本项目的 Flask/pytest 残留（仅 WorkBuddy 自身 node 进程） |
| 历史失败 | `tests/test_char_full_chain.py::test_full_chain`（`NotADirectoryError`），修改前即存在 |

接手判定：**不重做 r09/r10 已完成的工作**，只补齐中断遗留缺口、验证其真实可用性、完成前端与回归。

---

## 2. G1–G9（及 G10–G12）最终状态

| 编号 | 内容 | 状态 | 证据 |
|---|---|---|---|
| **G1** | 规则侧识别牙科分析意图 | **已闭合** | `intent.py:119-148,345-406` 新增 `dental_analysis` / `missing_analysis` / `restoration_status` / `restoration_record` / `restoration_plan` / `dental_workflow`；实测 5 条牙科措辞正确分类，5 条既有意图不被吞 |
| **G2** | `capability_resolver` 缺牙科别名 | **已闭合** | `capability_resolver.py:35-41` 5 条别名（`dental_analysis`/`missing_analysis`/`restoration_*`） |
| **G3** | `_evaluate` 未解析牙科结果 | **已闭合** | `executor_v5.py:419-570` 五个专属分支；伪造 `tooth_count=0` / 缺 `advisory_only` / 空 `findings` / 空 `plan_items` 均判失败 |
| **G4** | Pipeline 在非 Flask 进程导入失败 | **已闭合** | 干净 `sys.path` 子进程导入通过（测试用例 `test_import_without_src_on_sys_path`） |
| **G5** | V5 工具无工具级审计 | **已闭合** | `registry.audit_logger` + `unified.py:63-66` 复用；门禁 `tool_audit_written: true` |
| **G6** | RESTORATION 直答过期 | **已闭合** | `agent_core.py:165-188` 改为当前真实边界并给出可照做指令 |
| **G7** | 牙科工具未显式声明 status | **已闭合** | 5 个工具全部显式 `status=` + `status_reason`；`dental_restoration` 保持 `NOT_IMPLEMENTED` |
| **G8** | 需确认工具缺 `output_schema` | **已闭合** | `missing_tools.py:51-78,204`、`restoration_tools.py:69-114,210/226/241`；`registry.dental_contracts_complete()` 返回 `(True, [])` |
| **G9** | 缺 jaw 时静默按 lower | **已闭合** | `chain_tools.py:105-136` fail-closed：`jaw_unresolved` / `jaw_conflict` / `invalid_arguments` |
| G10 | 缺牙/修复工具无别名与规划分支 | **已闭合** | `planner_v5.py:246-249,371-470` `_build_dental_plan` |
| G11 | brain 通道牙科场景未复评 | **未验证** | 需 GPU/VLM 服务，本轮按纪律不启用 |
| G12 | `findings` 未进摘要 | **已闭合** | 组合计划 `include_findings=True`；`executor_v5.py:456-465` 带出 `findings` 与 `missing_fdi` |

---

## 3. 本轮修改文件与核心差异

### 3.1 `src/agent/v5/agent_core.py`（阻断缺陷修复）

- `_summarize` 在 5 处调用 4 个类方法，而类中**没有定义**；本轮补齐（L822–905）：
  - `_describe_missing_analysis`（L833）：七态计数只输出工具真实返回的状态键，带缺牙牙位与报告路径；
  - `_describe_restoration_status`（L859）：记录版本 + 人工记录条数 + 需求分组；
  - `_describe_restoration_record`（L881）：牙位/类型/需求状态/版本回执；
  - `_describe_restoration_plan`（L894）：待修复/待检查/已治疗条数 + 方案文件路径。
- 另加两张展示层标签表（`_RESTORATION_TYPE_CN`、`_NEED_STATUS_CN`），仅影响措辞，不参与任何判定。
- 四条文案均固定携带「不构成临床诊断」，不补任何工具未返回的默认值。

### 3.2 `src/ui/v5/js/agent_console.js`（前端意图口径）

- `INTENT_LABEL` 补齐 11 个缺失意图（含 6 个牙科意图），此前计划卡会直接显示后端英文 `kind`。

### 3.3 `src/ui/v5/js/character_page.js`（牙科可达入口）

- 对话工作台默认快捷指令新增一条牙科只读分析（有 `?sample=` 时带病例号），不改变布局。

### 3.4 `tests/test_m3e_dental_agent_integration.py`（验收覆盖）

- 由 9 个用例扩到 16 个，新增覆盖：七态缺牙分析确认流、修复现状/记录、方案需已确认记录、
  多工具组合 + `task_events`、失败即停 + 重规划恢复、牙科契约自检、评估器反例。
- 脚本入口实测：**81 项检查全部通过、0 失败**（原 37 项）。

> 未改动：授权内核 `authorization.py`、`ToolExecutor` 语义、任何医学算法、任何模型权重、
> `run.py`/`app.py` 入口、既有页面布局与 CSS。

---

## 4. Agent 实际调用链验证（真实进程，非静态检查）

探针 `m3e_r11_probe.py`（合成夹具 `output/synthetic_lower/`，12 颗牙，缺 36/46）：

| 场景 | 输入 | 结果 |
|---|---|---|
| 只读全链路 | 检查病例 synthetic_lower 有没有缺牙 | `task_result`，1/1 步成功，摘要含 12 颗牙 / 缺牙 0 / 未判定 2 / 跨度 2 / 建议 2 / 深链 |
| 七态缺牙分析 | 对病例 synthetic_lower 做缺牙分析 | `waiting_confirmation` → 票据确认 → `task_result`，`missing_analysis.json` 真实落盘 |
| 修复现状 | 查看病例 synthetic_lower 的修复现状 | 只读直接完成，空记录时如实说明「尚无人工记录」 |
| 修复记录 | 记录…牙位 36 已确认需要补牙，修复类型充填 | `waiting_confirmation` → 确认 → 写入成功，回执含牙位/类型/状态/版本 |
| 修复方案 | 生成病例 synthetic_lower 的修复方案记录单 | `waiting_confirmation` → 确认 → 方案记录单落盘（待修复 1 个牙位） |
| 多工具组合 | 做缺牙分析并查看修复现状 | 2 步计划（`missing → restoration_status`，第二步 `depends_on` 第一步）→ 2/2 成功 |

调用链证据：`plan.kind=dental_analysis`、`step.action=dental_case_pipeline`、
`report.status=completed`、步骤 `summary` 含 `state_counts`/`findings_count`/`plan_items` 等**实质字段**
（不是 `{"keys": [...]}`），答复文本含真实数字与免责声明。

---

## 5. 牙科工具执行结果与异常处理

| 异常类型 | 触发方式 | 实测行为 |
|---|---|---|
| 颌位缺失 | manifest 无 jaw + `jaw=auto` | `jaw_unresolved`，提示补颌位，**不默认下颌** |
| 颌位冲突 | 参数 upper vs manifest lower | `jaw_conflict`，拒绝执行 |
| 非法枚举 | `jaw=not_a_jaw` | `invalid_arguments` |
| 样本不存在 | 目录不存在 | `sample_not_found` |
| manifest 缺失 | 目录存在无 manifest | `manifest_missing` → 任务 `failed`，**失败即停**，后续步骤不执行 |
| 无已确认记录 | 生成方案但无 `CONFIRMED_NEED` | 工具失败 `no_confirmed_need`，不自动编造方案 |
| 结果不合约 | `tooth_count=0` / 缺 `advisory_only` / 空 `findings` / 空 `plan_items` | 评估器判步骤失败，不谎报成功 |
| 需确认未授权 | 直接执行写动作 | 回到 `waiting_confirmation` 并重签票据（不钉成永久失败） |

---

## 6. 前端接入与真实浏览器验证

| 项 | 结果 |
|---|---|
| 医学页面 API | `missing.html`/`restoration.html`/`pipeline.html`/`dental_visualization.html` 全部调用真实后端（`/api/missing/analyze`、`/api/restoration/samples/*`、`/api/dental/full-chain`），无 mock |
| 对话入口 | Character 工作台（`/v5/pages/character.html?view=chat`）经 `createAgentConsole` 真实调用 `/api/v5/chat` |
| 真实浏览器（无头 Chrome，`:8017`） | 点击牙科快捷指令后：答复出现「13 颗牙，下颌，颌位取自 manifest」与「不构成临床诊断」；计划卡显示中文意图（页面内**不存在**英文 `dental_analysis` 文本，说明新标签生效）；无错误面板 / `NaN` / `undefined` |
| 结果页渲染 | 门禁 `result_page_cards` / `gap_table` / `sample_shown` / `no_error_panel` / `no_nan` 全 true |
| 既有前端 node 守卫 | `node_new_failures = {}`（未新增失败） |
| 明确未做 | 未在**真实病例**上点「确认」执行写动作（避免向真实产物目录写入医学记录）；确认条组件为共享组件，其授权行为已由 API 级用例与既有分割链测试覆盖 |

---

## 7. 测试与回归

### 7.1 针对性

```
python tests/test_m3e_dental_agent_integration.py
→ == M3-E dental: 81 passed, 0 failed ==

python -m pytest tests/test_m3e_dental_agent_integration.py tests/test_dental_chain.py \
       tests/test_missing_span.py tests/test_restoration_geometry.py -q
→ 43 passed（后端未扩测前基线）/ 扩测后 16+34=50 项全通过
```

### 7.2 全量回归

```
python -m pytest tests -q --tb=no -o addopts=""
→ 1 failed, 437 passed in 139.20s
```

### 7.3 门禁

```
python ai_iteration_dental/gates/eval_agent_tool_gate.py --port 8018
→ status: PASS（21/21 检查 true，node_new_failures = {}）
```

---

## 8. 历史失败与新增失败对比

| 项 | 修改前基线（`v6_baseline_pytest.xml` 2026-12-10 / r10 2026-12-11） | 本轮 |
|---|---|---|
| 用例总数 | 431 | 438（+7） |
| 通过 | 430 | 437 |
| 失败 | 1 | **1（同一个）** |
| 失败用例 | `tests/test_char_full_chain.py::test_full_chain`（`NotADirectoryError`，Windows 临时目录句柄竞态） | 同上，**非本轮引入，未修改、未放宽标准** |
| 新增失败 | — | **0** |

---

## 9. 快照与恢复

| 快照 | 内容 | 用途 |
|---|---|---|
| `old_versions/round_r09_m3e_agent_tool/` | 试点前 7 文件的 pre/post SHA-256 | 回退试点接线 |
| `old_versions/round_r10_m3e_full_integration/` | 规模化前 13 文件的 pre SHA-256 | 回退规模化接线 |
| `old_versions/round_r11_m3e_resume/` | 本轮 4 文件（`agent_core.py`、`agent_console.js`、`character_page.js`、测试文件） | 回到本轮完成态 |

```bat
python ai_iteration_dental/tools/snapshot.py rollback --round r11_m3e_resume
```

- 只恢复「当前 SHA-256 == 快照 post 值」的文件，任何外部改动一律 `ROLLBACK_CONFLICT` 并停止；
- **诚实说明**：r11 快照是在修复之后建立的（本轮首个动作是修缺陷、其后才建快照），
  因此它记录的是**修复后状态**。要回到「修复前」需手工删除 `agent_core.py` L822–905 的新增块
  与两处前端标签/快捷指令改动（差异见 §3，均为纯新增/替换，可精确逆操作）。
  后续轮次请遵循「先快照、再修改」。

全程未执行 `git reset --hard` / `git clean` / `git checkout -- .`，未提交、未 push，
未覆盖工作区既有 79 项改动。

---

## 10. 尚未解决的风险与限制

| 编号 | 项 | 影响 | 建议 |
|---|---|---|---|
| R1 | brain 通道（4B）牙科场景未复评（G11） | 模型侧选工具能力未知 | 需 GPU/VLM 服务，做 A/B（规则 vs 模型），不劣于规则才启用 |
| R2 | 医学正确性无金标准 | 缺牙 F1 0.8837（派生真值），不可宣称临床准确率 | 引入独立临床标注/CBCT 骨证据后重标定 |
| R3 | 真实病例上的写动作未做浏览器级确认演练 | 确认条 UI 与票据在牙科写动作上的组合未在浏览器端实测 | 在隔离副本病例目录中演练（需明确授权） |
| R4 | `restoration_*` 与 `missing_tooth_analysis` 语义邻近 | 措辞可能互相误分类（已用高特异性正则 + 回归用例约束） | 持续用真实语料回归 |
| R5 | 既有 8 项 P0 安全风险 | 独立清单跟踪 | 本轮**未复验、未假定已解决** |
| R6 | 工作区 79 项改动仍未提交、diff 噪音大 | 评审困难 | 建议单独一轮做 `.gitattributes`/换行归一 + 分主题提交 |

---

## 11. 工程通过与医学验证的明确切分

**工程功能（本轮已证实通过）**：意图识别、能力解析、规划、统一执行、评估、汇总、审计、
票据确认、多工具依赖、失败即停与重规划恢复、任务事件落库、前端展示与浏览器渲染。

**医学正确性（未验证，且不会被自动断言伪装）**：
- 所有牙科结论均标记 `advisory_only=True` 并随答复输出「不构成临床诊断」；
- 缺牙结论受口扫无骨内信息限制，证据不足如实返回 `UNDETERMINED`；
- 修复方案是**人工确认记录的汇编**，不是 CAD 指令；充填体自动检测器 `NOT_IMPLEMENTED`；
- `dental_semantics` 恒为 `NOT_VERIFIED`——本报告不对任何临床准确性做承诺。
