# M3-E 阶段报告：医学工具接入 Agent（试点交付）

- 文档编号：`RE0-V5-M3E-PILOT-REPORT-001`
- 时间：2026-12-11（Asia/Shanghai）
- 分支 / 基线：`feature/v5-ui-morphicons-001` @ `abf0e4d`（工作区 201 项既有改动，本轮未提交）
- 前置文档：`M3E_AGENT_TOOLCHAIN_AUDIT.md`、`M3E_MEDICAL_TOOL_INTEGRATION_PLAN.md`
- 快照：`ai_iteration_dental/old_versions/round_r09_m3e_agent_tool/`（7 文件的 pre/post SHA-256 已记录）
- 门禁报告：`ai_iteration_dental/reports/agent_tool_gate_latest.json`、
  `ai_iteration_dental/reports/m3e_pytest_full2.log`、`ai_iteration_dental/reports/ui_gate_latest.json`

---

## 0. 一句话结论

**试点 PASS**：用户一句「检查病例 X 有没有缺牙」在默认生产路径（`RE0_AGENT_BRAIN=off`）
走完了 意图 → 能力解析 → 规划 → 统一执行器 → 真实算法 → 评估 → 中文结论 → 结果页深链，
全程只经既有 `ToolRegistry` / `ToolExecutor`，未新增执行入口、未触发确认票据、未产生副作用；
工具级审计与任务事件同时落库；真实浏览器渲染出同一份数据。

同时修掉 4 个真实缺陷（G4 导入失败、G5 工具审计缺失、G6 能力边界谎报、G9 颌位静默兜底）。

---

## 1. 交付物

| # | 交付 | 路径 |
|---|---|---|
| 1 | Agent 架构审计报告 | `docs/migration/v4_to_v5/M3E_AGENT_TOOLCHAIN_AUDIT.md` |
| 2 | Registry / Executor 调用链分析 | 同上 §2–§3（含 `file:line` 证据） |
| 3 | 医学工具接入清单 | `docs/migration/v4_to_v5/M3E_MEDICAL_TOOL_INTEGRATION_PLAN.md` §1 |
| 4 | 集成方案 | 同上 §3–§5 |
| 5 | 试点实现 | 本文 §2（代码变更清单） |
| 6 | 自动化测试 + 真实浏览器验证 | 本文 §3，`tests/test_m3e_dental_agent_integration.py`，`ai_iteration_dental/gates/eval_agent_tool_gate.py` |
| 7 | 修改前后差异与版本快照 | 本文 §2 / §4，`round_r09_m3e_agent_tool/manifest.json` |
| 8 | 未解决问题与下一阶段 | 本文 §6 |

---

## 2. 代码变更清单（试点）

| # | 文件 | 变更 | 语义影响 | 对应缺口 |
|---|---|---|---|---|
| C1 | `src/services/dental_chain.py` | 模块顶部把 `src/` 加入 `sys.path`（与 `src/config.py:24-26` 同一既有做法） | 工具在 pytest / CLI / Agent 直调进程可导入；算法零改动 | G4 |
| C2 | `src/agent/tools/chain_tools.py` | 颌位解析 fail-closed；参数与 manifest 冲突即拒；非法枚举报 `invalid_arguments`；结果新增 `jaw_source` | 不再把「不知道颌位」当「下颌」出结论 | G9 |
| C3 | `src/agent/v5/intent.py` | 新增 `DENTAL_ANALYSIS` 意图 + 高特异性正则 + `is_task` + 颌位解析 | 牙科分析措辞可达；既有 15 类意图逐条回归通过 | G1 |
| C4 | `src/agent/v5/capability_resolver.py` | 别名 `dental_analysis → dental_case_pipeline` | 规则规划器可解析出真实工具 | G2 |
| C5 | `src/agent/v5/planner_v5.py` | 新增 `DENTAL_ANALYSIS` 分支（只读、单步、无确认） | 生成真实 `PlanStep`，无样本时给出可操作错误 | — |
| C6 | `src/agent/v5/executor_v5.py` | `_evaluate` 新增 `dental_case_pipeline` 分支（校验 `sample_id`/`tooth_count>0`/`advisory_only`，带出七态计数/跨度/建议/深链） | 真实结论不再被降级为 `{"keys":[...]}` | G3 |
| C7 | `src/agent/v5/agent_core.py` | `_describe_dental` + `_summarize` 牙科分支；`RESTORATION` 直答改为当前真实边界 | 答复可读且不越界；不再谎报修复能力 | G6 |
| C8 | `src/agent/tools/registry.py` / `src/agent/tools/unified.py` | 注册表暴露 `audit_logger`；`UnifiedToolService` 默认复用该审计器 | V5 工具调用重新落 `output/_agent/audit.jsonl` | G5 |
| C9 | `tests/test_m3e_dental_agent_integration.py` | 新增 9 个 pytest 用例（合成夹具，零真实数据） | 可回归 | — |
| C10 | `ai_iteration_dental/gates/eval_agent_tool_gate.py` | 新增独立门禁（隔离端口 + 真实 HTTP + 无头 Chrome + node 守卫基线对比） | UI 集成可重复验证 | — |

新增文件未改动任何既有测试断言、未删除历史测试、未降低标准。

### 2.1 校验和（可回滚锚点）

| 文件 | pre SHA-256 | post SHA-256 |
|---|---|---|
| `src/services/dental_chain.py` | `376142c418b1…` | `c48d8581e8c6…` |
| `src/agent/tools/chain_tools.py` | `bfbc5a2b3b5e…` | `35068870f71b…` |
| `src/agent/v5/intent.py` | `8d67f6f3efb5…` | `47e583250d23…` |
| `src/agent/v5/capability_resolver.py` | `8af12db3dd93…` | `c5e56947ba8c…` |
| `src/agent/v5/planner_v5.py` | `c9d0b6073d26…` | `cb651094175d…` |
| `src/agent/v5/executor_v5.py` | `f22756827f94…` | `78d6b2e8b016…` |
| `src/agent/v5/agent_core.py` | `e207183cd398…` | `23863ab442a9…` |

完整 64 位哈希见 `ai_iteration_dental/old_versions/round_r09_m3e_agent_tool/manifest.json`。

---

## 3. 测试与验证证据

### 3.1 试点自动化（离线、合成夹具）

```
python tests/test_m3e_dental_agent_integration.py
→ == M3-E pilot: 37 passed, 0 failed ==

python -m pytest tests/test_m3e_dental_agent_integration.py -q
→ 9 passed
```

覆盖：干净 `sys.path` 子进程导入（G4）｜5 条牙科措辞命中新意图 + 5 条既有意图不被吞｜
颌位解析｜规划单步且无需确认｜端到端 `handle`（真实执行 + 真实计数 + 不含「分割出」）｜
`tooth_count=0` 与缺 `advisory_only` 一律判失败｜`jaw_unresolved` / `jaw_conflict` /
`invalid_arguments`｜票据账本零变化｜工具级审计落盘。

### 3.2 全量回归

```
python -m pytest tests -q --tb=no -o addopts=""
→ 1 failed, 430 passed in 103.36s（431 项）
```

| 项 | 修改前基线（`v6_baseline_pytest.xml`，2026-12-10） | 本轮 |
|---|---|---|
| 用例总数 | 422 | 431（+9 试点用例） |
| 失败数 | 1 | 1（同一个用例） |
| 失败用例 | `tests/test_char_full_chain.py::test_full_chain`（`NotADirectoryError`，Windows 临时目录清理 flaky） | 同上，**非本轮引入** |
| 新增失败 | — | **0** |

> 该失败在修改前的基线 XML 里已带同一 `NotADirectoryError`；本轮未改角色/桌宠链路，
> 属既有 Windows flaky，按纪律**保留失败、不修不改标准**。

### 3.3 既有 UI gate 复跑（页面回归）

```
python ai_iteration_dental/gates/eval_ui_gate.py --port 8012
→ status: PASS（16 项页面检查全 true，node_new_failures: {}）
```

与修改前保存的 `ui_gate_latest.json` 逐项一致：`IA-13 / DI-2 / P1-P3-P5` 历史失败仍被
基线白名单包容，未新增失败。

### 3.4 新门禁：Agent 调用链 + 真实浏览器

```
python ai_iteration_dental/gates/eval_agent_tool_gate.py --port 8014
→ status: PASS（21 项检查全 true）
```

| 检查组 | 结果 |
|---|---|
| 真实 HTTP 问答 `POST /api/v5/chat`（brain=off） | `type=task_result`，计划步骤 = `dental_case_pipeline`，`report.status=completed` |
| 答复内容 | 含真实牙数、「不构成临床诊断」、无 `NaN`/`undefined`、含结果页深链 |
| 工具级审计 | 本次调用在 `output/_agent/audit.jsonl` 新增记录 |
| 真实浏览器（答复里的 `ui_link`） | `故障卡`无、`pf-card`/`pf-gap-row` 有、病例名出现、无 `NaN`/`undefined` |
| Agent 页面外壳 | `agent.html` 渲染出 `rail` / `topbar` |
| 既有 node 前端守卫 | `node_new_failures = {}` |

本质检样本：`000MSZGW_v431_20261105_084830`（真实已分割病例，只读复用，未跑模型）。

### 3.5 人工可复现的 Agent 答案样例（真实病例，只读）

```
用户：检查病例 01346914_v431_20261117_123012 有没有缺牙
答复：任务完成（计划 … v1）：1/1 步成功。
　　　牙科全链路（12 颗牙，下颌，颌位取自 manifest）：缺牙 2、疑似缺失 0、
　　　未判定 0、扫描外 0；可用跨度 2 处；修复几何建议 2 条；
　　　结果页 /v5/pages/pipeline.html?sample=01346914_v431_20261117_123012&auto=1&jaw=lower
　　　… 以上为几何辅助分析，不构成临床诊断。
```

---

## 4. 修改前后差异（评审须知）

1. **真实语义改动**：见 §2 的 C1–C8，合计约 60 行新增、10 行改写；
   `agent_core.py` 的 `git diff` 显示整文件变更（1632 行），是**既有 CRLF/LF 差异**
   造成的噪音（HEAD 为 LF、工作区为 CRLF，本轮之前即如此）。用
   `git diff --ignore-all-space -- src/agent/v5/agent_core.py` 可看到真实 hunk。
   **本轮未做换行符规范化**（那会触碰全部行，属无关变更）。
2. **未提交**：本轮所有改动与新增文件均留在工作区，未 commit、未 push、未动主仓
   与其他 worktree；既有 201 项改动原样保留。
3. **未触碰**：授权内核（`authorization.py`）、票据消费、`ConfirmGate` 语义、V4 前端、
   `src/ui/**`、`run.py`、`app.py`。

---

## 5. 回滚

```bat
python ai_iteration_dental/tools/snapshot.py rollback --round r09_m3e_agent_tool
```

- 只恢复「当前 SHA-256 == 本轮 post SHA-256」的文件；
- 外部任何改动 → `ROLLBACK_CONFLICT` 并停止，绝不覆盖；
- 新增文件（C9/C10 与三份文档）不在回滚清单内，需要时手工删除即可。

---

## 6. 未解决问题与下一阶段

### 6.1 本轮已闭合

`G1`（牙科意图缺失）、`G2`（试点工具无别名）、`G3`（评估器降级）、`G4`（导入失败）、
`G5`（工具级审计缺失）、`G6`（修复能力表述过期）、`G9`（颌位静默兜底）。

### 6.2 仍未解决（登记在案，不假定通过）

| 编号 | 问题 | 影响 | 建议阶段 |
|---|---|---|---|
| G7 | 牙科工具 `status` 依赖默认 AVAILABLE、未显式声明 | 契约不符，假 AVAILABLE 难发现 | M3-E2 |
| G8 | `restoration_record/plan` 需确认但无 `output_schema`；`contracts_complete()` 只强制 `medical_imaging` 域 | 输出契约不完备 | M3-E2 |
| G10 | `missing_tooth_analysis`、`restoration_status/record/plan` 仍无动作别名/规划分支 | 规则侧仍不可达 | M3-E2/E3 |
| G11 | brain 通道（4B）牙科场景未复评 | 模型侧选择未验证 | M3-E5（需 GPU 服务） |
| G12 | `dental_case_pipeline` 输出的 `findings` 未进摘要（`include_findings=False`） | 无法逐牙位解释 | M3-E4 |
| — | 既有 8 项 P0 安全风险 | 独立清单跟踪，本轮**未复验、未假定解决** | 安全专项 |
| — | 真实患者数据的医学正确性 | 无评价标准 | 不在自动化断言范围 |

### 6.3 下一阶段（建议顺序）

1. **M3-E2 契约卫生**：显式 `status`（G7）→ 输出契约（G8）→ `contracts_complete` 覆盖
   `dental_chain/missing/restoration` 三域，并让自检成为门禁的一部分。
2. **M3-E3 需确认工具**：接入 `missing_tooth_analysis`（写报告）——这是第一次让牙科
   **写动作**走票据链，必须验证：暂停 → 票据签发 → 一次性消费 → 工作流整体授权 →
   重规划撤销 → 跨实例拒绝；全部在隔离目录内。
3. **M3-E4 多工具链**：缺牙 → 修复方案记录单 → 导出；验证 `depends_on`、失败即停、
   `_backfill_sample_id` 同类回填。
4. **M3-E5 brain 复评**：真实 4B 服务下对同一批牙科场景做 A/B（规则 vs 模型），
   只在模型不劣于规则时启用。
5. **提交计划**：建议把本轮与既有 201 项拆成独立提交序列（先规范化换行符噪音或
   使用 `.gitattributes` 规避），避免评审被整文件 diff 淹没。
