# 阶段三报告：Skills 系统

日期：2026-11-04
任务书依据：《RE.0 4B 专业 AI 助手升级总任务书 V2.0》阶段三（建立 Skill 目录、开发核心/辅助 Skill、测试触发条件、测试工作流程）
本阶段状态：**已完成，等待用户批准进入阶段四**

---

## 1. 本阶段目标

把 RE.0 的专业工作流固化为可触发、可测试的 Skill 单元。每个 Skill 具备任务书第八节要求的七要素：触发条件、输入、操作步骤、工具依赖、输出、异常处理、验收标准。

## 2. 实际完成内容

### 2.1 阶段开始前调查（只读）

- 核实 `ToolRegistry` 真实接口：`register/call/names/specs`（`src/agent/tools/registry.py:68-103`），`ToolResult` envelope（`registry.py:38-44`），`confirmation_required` 语义（`registry.py:141-144`），`ToolExecutionError` 错误码（`registry.py:47-53`）。
- 核实 11 个工具的参数模型与权限（`src/agent/tools/project_tools.py:39-174`）：`detect_jaw(input_path)` READ；`run_segmentation(input_path, jaw, mode, output_dir, overwrite)` SAFE_ACTION + 需确认；`get_metrics/get_render_summary/get_sample_info/explain_fdi` READ。
- 核实阶段二检索 API 签名：`search_symbols → {path,name,symbol_kind,line,end_line,signature,evidence}`（`search.py:122-154`）、`search_code → {hits,skipped,scanned,truncated}`（`search.py:48`）、`read_lines → {path,total_lines,lines,truncated}`（`reader.py:14`）。
- 核实 `QCEvaluator.analyze_sample(sample_dir, ...)`（`evaluator.py:115`）。

### 2.2 新增 Skills 包（`src/agent/skills/`，10 个文件）

| 文件 | 内容 |
|---|---|
| `base.py` | `SkillSpec`（七要素声明）、`StepRecord`、`SkillResult`（status: completed/needs_confirmation/blocked/failed）、`SkillContext`、`Skill` 基类（`match()` 关键词触发 + `_call_tool()` 统一经 registry 调用）、`SkillRegistry`（注册/`match_query` 触发排序） |
| `segmentation_workflow.py` | P0。输入校验 → auto 时先 `detect_jaw`（失败降级 auto+警告）→ `run_segmentation`（未确认返回 needs_confirmation，不执行写操作）→ 产物核验（优先分割返回值，其次 `get_sample_info` 读真实 manifest） |
| `jaw_classification.py` | P0。文件/后缀校验 → `detect_jaw` → 置信度解读（<0.70 产生人工复核警告） |
| `segmentation_quality_check.py` | P0。`get_metrics` + `get_render_summary` 确定性 QC；注入 `QCEvaluator` 且样本目录存在时附加 `analyze_sample`；未跑 VLM 时明确标注 `vlm_qc_ran=False` |
| `debugging.py` | P0。提取异常类型 → `search_code` 定位抛出点 → 读 `docs/project_kb/05_limitations.md` 已知问题 → 可选读 manifest 警告 → 输出候选原因与检查清单（全部带 path:line 证据） |
| `codebase_exploration.py` | P0。query 提取标识符 → `search_symbols` → `search_code` → `read_lines` 抽取定义片段 |
| `dental_domain.py` | P1。`explain_fdi`（可选）+ `docs/project_kb/04_fdi.md` 双证据；FDI 越界拒绝；可从 query 提取 11-48 牙位 |
| `project_onboarding.py` | P1。`list_files` 顶层统计 + README 前 60 行 |
| `model_training.py` | P1。**只读预检**：`_voxel/_label/_curv` 配对检查、入口定位（`batch_preprocess`/`trainer.train`）；绝不启动训练 |
| `__init__.py` | `build_skill_registry()` 注册全部 8 个 Skill |

### 2.3 设计决策（值得记录）

1. **Skill 一律经 `ToolRegistry.call()` 调工具**，保留 READ/SAFE_ACTION/DANGEROUS 权限、确认与审计语义，不绕过 `registry.py` 的既有防线。
2. **无 registry 或缺输入 → blocked**；工具失败 → failed 并透传错误码。Skill 永不编造结果。
3. **SAFE_ACTION 未确认 → needs_confirmation**（而非失败），等待用户 `confirm=True` 后重跑，与 registry 的 `confirmation_required` 对齐。
4. `model-training` 刻意做成只读预检而非执行器：任务书第十一章禁止未经确认的重训，且训练属 DANGEROUS 级；预检（数据配对、入口核验）是训练前真实需要且无风险的部分。
5. **本层不接入聊天 Router（阶段五）、不建 MCP（阶段四）**，与阶段二检索层一样是独立可测单元。

## 3. 新增文件

| 文件 | 说明 |
|---|---|
| `src/agent/skills/base.py` | 基础设施 |
| `src/agent/skills/segmentation_workflow.py` | P0 |
| `src/agent/skills/jaw_classification.py` | P0 |
| `src/agent/skills/segmentation_quality_check.py` | P0 |
| `src/agent/skills/debugging.py` | P0 |
| `src/agent/skills/codebase_exploration.py` | P0 |
| `src/agent/skills/dental_domain.py` | P1 |
| `src/agent/skills/project_onboarding.py` | P1 |
| `src/agent/skills/model_training.py` | P1（只读预检） |
| `src/agent/skills/__init__.py` | 注册表工厂 |
| `tests/test_agent_skills.py` | 本阶段测试 |
| `docs/agent/phase3_stage_report.md` | 本报告 |

## 4. 修改文件

**0 个**。`git status` 确认既有业务文件零修改；工作区新增仅 `src/agent/retrieval/`（阶段二）、`src/agent/skills/`、两个测试文件与两份阶段报告。

## 5. 核心实现说明

- **触发**：`Skill.match(query)` 小写关键词包含匹配，返回 (命中数, 命中词)；`SkillRegistry.match_query()` 按命中数降序返回全部命中 Skill。8 个 Skill 的触发词见各自 `SkillSpec.triggers`。
- **执行**：`run(ctx)` 逐步骤执行并记录 `StepRecord(step, ok, detail, evidence)`；`SkillResult.data` 携带结构化输出，`evidence` 统一 `path:line` 格式，可回查复核。
- **确认语义**：`SkillContext.confirm` 透传 `registry.call(confirm=...)`；`run_segmentation` 未确认时 registry 返回 `confirmation_required`，Skill 转 `needs_confirmation` 并停止。
- **QC 的 VLM 注入**：`segmentation-quality-check` 不自己构造 QCEvaluator（避免隐式依赖 4B 服务），由调用方经 `ctx.params["evaluator"]` 注入；未注入时仅做确定性 QC 并在 warnings 里声明。

## 6. 测试与验证

### 6.1 测试方式

`tests/test_agent_skills.py`，直接 `python tests/test_agent_skills.py` 运行（与项目测试风格一致）。三类验证：

1. **声明完整性**：8 个 Skill 的七要素逐项非空、tier 合法。
2. **触发**：8 条代表性查询各命中预期 Skill 第一名；无关查询零命中。
3. **工作流**：真实 `ToolRegistry` + 桩 handler（pydantic 参数模型、`requires_confirmation=True`、`ToolExecutionError`）验证权限/确认语义；证据类 Skill（codebase-exploration / debugging / onboarding / model-training）对**真实项目**只读运行，验证 path:line 可回查。

### 6.2 测试结果

**阶段三 122 项全部通过；全量回归 22/22 测试文件通过**（阶段一 20 + 阶段二 1 + 本阶段 1）；全部新文件语法检查通过。

关键用例（真实断言，非"应通过"）：

- `UNet3D 在哪定义` → `src/train/model.py:72`，snippet 含 `class UNet3D(nn.Module):`；
- 分割流未确认 → `needs_confirmation` 且 data 无 teeth；确认后 → `completed`，teeth=14 来自 manifest 核验；
- `FileNotFoundError` 排查 → 命中 `src/agent/tools/jaw_classifier.py` 等真实抛出点 + 检查清单；
- model-training 预检（真实数据目录）→ voxel=600 / label=600 / curv=0，**发现 `label_v1_firstwin/` 旧版标注子目录**，预检不通过。

### 6.3 过程中修过的缺陷（如实记录）

1. **search_symbols 返回键名映射错误（2 处）**：`codebase_exploration.py` 与 `model_training.py` 初版用 `item["kind"]/["lineno"]`，实际键为 `symbol_kind/line`（`search.py:138-151`）。首次运行即暴露，已修正。
2. **StepRecord 导入遗漏**：`codebase_exploration.py` 初版未导入，NameError 暴露，已修正。
3. **无 registry 语义不一致**：初版 jaw 工作流对"无 registry"返回 failed；按 spec 应为 blocked。改为三个依赖工具的 Skill 在入口做前置预检。
4. **project-onboarding 的 required_inputs 留空**：声明完整性测试要求显式声明，改为"（无：只读导览，不依赖输入）"。
5. **测试桩两处问题**：`_ctx()` 把 registry 塞进 params 而非 SkillContext 字段；分割桩参数模型缺 `jaw` 字段导致 `AttributeError`。均为测试侧问题，已修正。
6. **`model_training.py` 用 str 根目录时 `/` 运算崩溃**：`SkillContext.root_dir` 约定为 Path；测试侧已按约定传 Path（skill 内部对 data_dir 做了防御）。

### 6.4 顺带的真实发现（非测试问题）

阶段一审计记录"_label.npy 601 个"与本阶段预检"600 个"的差异**定位到根因**：`data/processed/train/label_v1_firstwin/0EJBIPTC_lower_label.npy` 是子目录里的旧版标注副本。递归计数 601、顶层扫描（与 `ToothDataset` 语义一致）600。该子目录属数据卫生问题，建议阶段七数据审核时决定去留，本阶段未动。

## 7. 测试结果汇总

| 项 | 结果 |
|---|---|
| 阶段三测试 | **122/122 通过** |
| 全量回归 | **22/22 测试文件通过** |
| 语法检查 | 全部通过 |
| 业务文件修改 | 0 |

## 8. 遗留问题

1. **触发匹配是关键词包含**，无同义词/语义层；`SkillSpec.triggers` 存在跨 Skill 重叠（如"训练失败"同时命中 model-training 与 debugging），Router 阶段需要歧义消解（可用 tier 权重或追问）。
2. **8 个 Skill 未接入任何调度器**：只能显式 `build_skill_registry().get(name).run(ctx)`；接入聊天链路是阶段五。
3. `specs()` 返回 `vars(spec)` 浅拷贝，调用方改列表成员会影响原 spec（当前无此用法）。
4. `segmentation-quality-check` 的 VLM 路径未做真实 4B 端到端（需要起服务；本阶段以注入桩验证了契约）。
5. `docs/notes/` / `docs/agent/` 两套检索口径问题从阶段二延续（本阶段 Skills 不走 BM25，暂不受影响）。

## 9. 风险与注意事项

- Skill 输出中的 `hints`（debugging）来自人工维护的映射 `_HINTS`，基于阶段一审计的真实代码事实；代码演变后需同步，否则会误导排查。
- `model-training` 预检依赖文件命名约定（`*_voxel.npy` 等），命名规范变化会静默失效（当前与 `dataset.py` 一致）。
- 关键词触发在中文/英文混输下覆盖有限，正式 Router 应改为 LLM 意图判断 + Skill 匹配兜底。

## 10. 与下一阶段的关系

阶段四（MCP Server）的只读工具可直接包装本阶段与阶段二的 API：
- `list_project_files` → `retrieval.search.list_files`
- `search_project_code` → `retrieval.search.search_code`
- `read_project_file` → `retrieval.reader.read_lines`
- `get_file_outline` → `retrieval.outline`
- 可选：Skill 执行入口作为受限 SAFE_ACTION 工具（如 run_segmentation）暴露给 MCP 第二阶段。

无阻塞依赖，阶段四可独立开工。

## 11. 下一阶段计划（阶段四：MCP Server）

1. 只读 MCP 工具集（上表 4-5 个）+ 参数校验 + 异常返回；
2. 路径安全沿用 `retrieval.guard`（授权范围白名单）；
3. 安全测试（越界、敏感目录、非授权后缀）通过后再评估第二阶段受限执行工具；
4. 是否引入 MCP Python SDK（新依赖）需先确认——备选方案是不用 SDK、直接以现有 CLI JSON 输出对接。

## 12. 是否建议进入下一阶段

**建议进入**。本阶段交付的 8 个 Skill 与触发注册表均为独立可测单元，22/22 回归无退化；阶段四无阻塞依赖。建议同时决策三件事（未确认前不执行）：
1. 阶段二+三的新增文件是否提交并 push（当前工作区有 6 组未提交文件，远端 HEAD 仍为 `b7a28b3`）；
2. 阶段四是否允许安装 MCP 官方 SDK 依赖，还是零依赖对接；
3. `label_v1_firstwin/` 旧版标注子目录去留（可留到阶段七）。

---

**本阶段已经汇报完成。是否批准进入下一阶段？我将在得到你的明确确认后继续。**
