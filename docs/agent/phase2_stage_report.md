# 阶段二：项目检索系统

> 生成时间：2026-11-04
> 阶段性质：**只读检索能力建设**。本阶段只新增模块与测试，
> **未修改任何既有业务文件**（`git diff --name-only` 为空），未安装依赖，
> 未新增 MCP Server / Skills，未改 Agent Router、SFT 数据或模型权重。
> 证据口径：所有结论来自磁盘文件、命令输出与测试运行；未实现的能力在第 8 节明确标注。

---

## 1. 本阶段目标

按《RE.0 4B 专业 AI 助手升级总任务书 V2.0》第五节阶段二，建立：

1. 文件搜索；
2. 代码搜索；
3. 函数和类结构提取；
4. 按需读取；
5. 证据引用机制；
6. 代码变更后的索引更新；
7. 测试代码检索正确性。

约束（任务书第四、十一节）：以当前代码为准、优先简单索引与按需检索、
**不引入向量数据库**、优先只读、路径限制在授权范围、不读密钥/二进制、
不擅自修改稳定业务代码、工具失败如实返回。

---

## 2. 实际完成内容

### 2.1 阶段开始前汇报

已按第六节要求先向用户说明 9 项（阶段名称、目标、原因、任务、涉及文件、
依赖、代码修改、风险、完成标准），并明确边界：不做 MCP Server（阶段四）、
不改 Agent Router（阶段五）、不引入向量库。用户回复「进行阶段二把」后开始执行。

### 2.2 只读调查

| 命令 / 动作 | 结论 |
|---|---|
| `find src/agent/rag -name "*.py"` | 现有 RAG 仅 4 文件（ingest/index/retriever/__init__） |
| `ls src/agent/retrieval` | 不存在，确认需新建 |
| `.venv/Scripts/python.exe -V` | Python 3.11.3（`ast.end_lineno` 可用） |
| `find src scripts tests docs ... \| wc -l` | src 103 / scripts 38 / tests 34 / docs 20；configs、api、frontend 为空 |
| `ast.parse` 遍历 `src/**/*.py` | 解析失败 0 个，可安全做结构提取 |
| 阅读阶段一 `docs/agent/phase1_audit_report.md` | 确认 D1 索引失效思路可复用、现有 BM25 不覆盖代码行检索 |

### 2.3 实现与验证动作

- 新建 `src/agent/retrieval/` 包（8 个模块）与 `tests/test_project_retrieval.py`。
- 依次冒烟：`py_compile`、CLI `files` / `code` / `symbols` / `outline` / `read` / `index`。
- 编写并运行 7 组检索测试；跑全部 21 个 `tests/test_*.py` 回归。
- 修复 2 个实测发现的问题（见 6.3）。
- 重建本地索引（139 个授权文件），核对 `git status` 与 `.gitignore`。

### 2.4 未执行（如实声明）

- 未安装任何依赖（全部标准库 `ast / re / json / pathlib / fnmatch / dataclasses`）。
- 未启动服务、未加载模型、未训练、未改 SFT 数据。
- **未提交 git / 未 push**：本阶段新增文件仍在工作区未跟踪状态，等待用户决定。
- 未把检索能力接入 `search_docs`、`VLMRouter` 或任何 Agent 工具（属阶段五）。

---

## 3. 新增文件

| 文件 | 用途 |
|---|---|
| `src/agent/retrieval/__init__.py` | 对外 API 汇总导出 |
| `src/agent/retrieval/guard.py` | 只读路径安全边界（授权目录、后缀白名单、穿越/符号链接防护、大小上限） |
| `src/agent/retrieval/evidence.py` | 统一 `path:line` 证据对象与引用格式化 |
| `src/agent/retrieval/outline.py` | `ast` 提取函数/类/方法及行号、签名、docstring |
| `src/agent/retrieval/reader.py` | 带 1-based 行号的行范围流式读取 |
| `src/agent/retrieval/search.py` | 文件搜索、代码搜索（带上下文）、符号搜索 |
| `src/agent/retrieval/index.py` | 轻量文件+结构索引、mtime 失效与刷新 |
| `src/agent/retrieval/cli.py` | `files/code/symbols/outline/read/index` 六个子命令，JSON 输出 |
| `tests/test_project_retrieval.py` | 7 组测试（含安全边界与真实项目行号复核） |
| `docs/agent/phase2_stage_report.md` | 本报告 |

另追加一条助手内部工作日志 `D:\RE.0\.workbuddy\memory\2026-11-04.md`
（**非 RE.0 业务文件**，按工作惯例记录阶段完成事实）。

运行时生成 `data/processed/project_retrieval/index.json`（初建 139 文件，
加入本报告后最终 140 文件），
经 `git check-ignore -v` 确认被 `.gitignore:4 data/processed/` 排除，**不入库**。

---

## 4. 修改文件

**无。** 本阶段未修改任何既有业务代码、文档、配置、SFT 数据或权重。

---

## 5. 核心实现说明

### 5.1 路径安全（`guard.py`）

- 授权目录：`src / scripts / tests / docs / configs / api / frontend / data/llm_sft / data/splits`；
  根级单文件白名单 `README.md / requirements.txt / run.py`。
- 明确拒绝：`.git / .venv / __pycache__ / .workbuddy / raw / annotations / processed / output / outputs / models` 等目录名。
- 后缀白名单只含文本类型；`.pth/.npy/.obj/.stl/.glb/.png` 等二进制自动拒绝。
- `normalize_relative` 先统一 `\`→`/`、`os.path.normpath`，再拒绝绝对路径、盘符、`~`、`UNC`、
  `..` 越界；`resolve()` 用 `realpath` + `relative_to(PROJECT_ROOT)` 防符号链接逃逸。
- 单文件读取上限 512 KiB、单行截断 4000 字符；超限抛 `FileTooLarge` 而不是静默截断。
- 所有拒绝抛 `PathDenied`，CLI 返回 `{"ok":false,"error":...}` 且退出码 1（实测）。

### 5.2 六项能力

| 能力 | API | 输出要点 |
|---|---|---|
| 文件搜索 | `list_files(pattern, scope, limit)` | `path / size / suffix`，仅授权文本 |
| 代码搜索 | `search_code(query, scope, regex, context, limit)` | `path / line / column / text / before / after / evidence`；返回 `scanned_files`、`skipped`、`truncated` |
| 结构提取 | `extract_outline(relative)` | `module_doc` + `symbols[{name, kind, parent, lineno, end_lineno, signature, doc}]`；语法错误写 `error` 不抛 |
| 按需读取 | `read_lines(relative, start, end, max_lines)` | 带行号 `lines[{no,text}]`、`total_lines`、`truncated` |
| 证据引用 | `Evidence` / `from_hit` / `format_citations` | `src/train/model.py:72-128` 形式，可 `read_lines` 回查 |
| 索引更新 | `ProjectIndex.build / is_stale / refresh / outlines / get_outline` | 文件清单 + outline 缓存；任一授权源文件 mtime 新于索引即重建 |

设计取舍：索引**只缓存路径、大小、mtime 与符号结构**，不缓存正文；
内容检索始终按需读当前文件，保证证据永远对应磁盘现状（复用阶段一 D1 的 mtime 思路）。

### 5.3 与现有 BM25 RAG 的关系（互补，不替换）

| | 现有 `src/agent/rag/` | 本阶段 `src/agent/retrieval/` |
|---|---|---|
| 用途 | 用户问答知识库（BM25、语义相近） | 代码事实检索（字面/正则、行号） |
| 覆盖 | README、`docs/**/*.md`（排除 notes/agent）、py docstring | 授权目录内所有文本源文件，**含 `docs/notes/`** |
| 结果 | `path/heading/lines/text/score` | `path/line/column/上下文/evidence` |
| 失效 | 阶段一 D1 已加 mtime 自动重建 | 本阶段 `is_stale()` 同样按 mtime |

两者并存：`search_docs` 保持不变，本层通过 CLI / Python API 供阶段三～五调用。
`docs/notes/` 是否纳入本层是可调策略，已列为第 8 节待确认项。

---

## 6. 测试与验证

### 6.1 执行的命令

```bash
.venv/Scripts/python.exe -m py_compile src/agent/retrieval/*.py tests/test_project_retrieval.py
.venv/Scripts/python.exe tests/test_project_retrieval.py
for f in tests/test_*.py; do .venv/Scripts/python.exe "$f"; done
.venv/Scripts/python.exe -m src.agent.retrieval.cli files --pattern "*.py" --scope src/agent/retrieval
.venv/Scripts/python.exe -m src.agent.retrieval.cli code --query "def predict_single" --scope src --limit 5
.venv/Scripts/python.exe -m src.agent.retrieval.cli symbols --name UNet3D --kind class
.venv/Scripts/python.exe -m src.agent.retrieval.cli outline --path src/agent/retrieval/guard.py
.venv/Scripts/python.exe -m src.agent.retrieval.cli read --path src/train/model.py --start 72 --end 74
.venv/Scripts/python.exe -m src.agent.retrieval.cli index --rebuild
.venv/Scripts/python.exe -m src.agent.retrieval.cli read --path ../secret.py            # 期望拒绝
.venv/Scripts/python.exe -m src.agent.retrieval.cli read --path .workbuddy/memory/...  # 期望拒绝
git status --short / git diff --name-only / git check-ignore -v ...
```

### 6.2 测试覆盖（`tests/test_project_retrieval.py`）

| 组 | 覆盖 |
|---|---|
| `test_path_guard` | 允许 3 类路径；拒绝 13 种越界/绝对/盘符/UNC/敏感目录/二进制；`must_exist` |
| `test_file_search` | glob、scope、二进制不出现在结果 |
| `test_code_search_and_line_numbers` | 精确行号 6 / 列 5、上下文行、跨文件命中、正则、非法正则报错 |
| `test_outline_and_read_lines` | class/method/function 行号 3/6/9、签名、docstring、`read_lines` 行内容、截断、非 py 文件报错 |
| `test_evidence_citations` | `cite()` 格式、`from_hit`、引用回查、非法行号拒绝 |
| `test_index_stale_refresh_and_symbol_search` | 缺索引→重建→不 stale→mtime 调回→stale→refresh；符号搜索；索引不含被拒文件 |
| `test_real_project_evidence` | 真实 `class UNet3D` 命中 `src/train/model.py:72`，且 `read_lines(72,72)` 能还原 |

### 6.3 过程中发现并修复的问题（如实记录）

1. **`read_lines.total_lines` 错误**：初版在 `end` 处 `break`，只读到 8 行却把 8 当总行数
   （实际 10 行）。测试 `test_outline_and_read_lines` 首次运行失败（6/7）。
   已改为继续遍历计数但不收集范围外行，复测 7/7 通过。
2. **检索自污染**：`cli.py` 文档示例里含 `--query "def predict_single"`，
   导致代码搜索第一个命中是 CLI 自己的文档串。已把示例改成 `YOUR_QUERY`；
   复检后 `def predict_single` 仅命中 `src/inference/predictor.py`（真实定义处）。

---

## 7. 测试结果

| 项目 | 结果 |
|---|---|
| 阶段二专项测试 | **7/7 passed** |
| 全量回归 | **21/21 测试文件通过**（阶段一 20 个 + 本阶段 1 个），0 失败 |
| 语法检查 | 全部新增文件通过 |
| CLI `index --rebuild` | `ok=true`、`file_count=140`（含本报告）、`stale=false` |
| CLI `symbols --name UNet3D` | `src/train/model.py:72-128`，`symbol_kind=class` |
| CLI `read 72-74` | `total_lines=147`，第 72 行 `class UNet3D(nn.Module):` |
| 越界拒绝 | `PathDenied: 路径越出项目根：../secret.py`，exit 1 |
| 敏感目录拒绝 | `PathDenied: 路径不在授权范围内：.workbuddy/memory/2026-11-04.md`，exit 1 |
| 既有业务文件改动 | **0**（`git diff --name-only` 为空） |
| 索引入库 | 否（`.gitignore:4 data/processed/`） |

---

## 8. 遗留问题

1. **调用关系追踪未实现**：任务书第四节列出该能力，但阶段二任务清单未列；
   当前只有结构提取与字面/正则搜索，没有 AST 调用图。建议在阶段三
   `codebase-exploration` Skill 明确需求后再补，避免提前引入复杂度。
2. **配置检索无独立实现**：`configs/` 当前为空；可通过 `scope="configs"` +
   `list_files` + `read_lines` 覆盖，未写专门函数。
3. **`docs/notes/` 与 `docs/agent/` 覆盖策略待确认**：本层纳入两者
   （可检索到评估报告、历史日志与阶段审计），现有 BM25 两者都排除。
   两套口径不同是刻意设计：本层面向阶段三 Skill 做「项目事实/历史追溯」，
   BM25 面向用户问答只给当前事实。但阶段报告含大量"缺陷/未实现"描述，
   若阶段三 Skill 需要"只查当前实现"，需在 Skill 层限定 scope 或统一排除策略。
4. **符号链接逃逸未做真实链接测试**：`resolve()` 有 `realpath + relative_to` 逻辑，
   但 Windows 下创建 symlink 需管理员权限，单测未实际创建；标注为**未实测**。
5. **符号覆盖有限**：`ast` 只提顶层函数/类/类方法，不含嵌套函数、装饰器、
   模块级常量与属性赋值；如需更细粒度需扩展 `outline.py`。
6. **大文件处理**：`search_code` 对 >512 KiB 文件跳过并在 `skipped` 如实返回；
   `read_lines` 是流式读取仍可读，但两者口径不同。
7. **本阶段新增文件尚未提交 git / push**，等待用户决定（上一轮已把阶段一与修复包推送到 `main`）。
8. 阶段一遗留项仍在：D3（`on_missing_anchor` 口径）、`_curv.npy` 缺失原因、
   4B 原生 Function Calling 未验证、`docs/contracts/segmentation.md` Markdown 转义污染。

---

## 9. 风险与注意事项

- **白名单是硬编码**：项目新增顶层目录时需同步 `guard.ALLOWED_DIRS`，
  否则检索会静默漏掉；建议在阶段三/四加一条"检索文件数骤降"的 sanity check。
- **路径安全依赖 `realpath`**：若未来允许符号链接目录，需重新评估逃逸风险。
- **索引 mtime 精度**：与阶段一 D1 相同，文件系统时间精度不足或时钟回拨可能导致
  误判；当前策略是「宁可重建」而非「返回旧事实」，方向安全。
- **本层不改变现有 `search_docs`**：用户问答知识库仍走 BM25；两套检索结果可能
  对同一问题给出不同出处，阶段五 Router 需明确何时用哪一套。
- 所有失败都抛异常并由 CLI 返回结构化错误，未做静默降级，符合任务书第十一节。

---

## 10. 与下一阶段的关系

阶段三「Skills 系统」可直接复用本层 API：

| Skill（任务书第八节优先级） | 依赖的阶段二能力 |
|---|---|
| `codebase-exploration`（一优先级） | `list_files`、`search_code`、`extract_outline`、`read_lines`、`Evidence` |
| `debugging`（一优先级） | `search_code` 上下文行 + `Evidence.cite()` 生成带行号诊断 |
| `segmentation-workflow`（一优先级） | 检索 `src/inference/predictor.py:1679/1832` 等真实入口 |
| `jaw-classification`（一优先级） | 检索 `jaw_classifier.py` / `segmentation.py` 的 `resolve_auto_jaw` |
| `segmentation-quality-check`（一优先级） | 检索 `metrics.py` / `validators.py` 的口径定义 |

阶段四 MCP 的 8 个只读工具中，`list_project_files`、`search_project_code`、
`read_project_file`、`get_file_outline` 四个可由本层直接包装（CLI 已具备 JSON 输出）。
本阶段**没有**提前创建 MCP Server，保持阶段边界。

---

## 11. 下一阶段计划（供决策，不执行）

**阶段三：Skills 系统** —— 建立 Skill 目录与元数据规范，按第一优先级开发
`segmentation-workflow`、`jaw-classification`、`segmentation-quality-check`、
`debugging`、`codebase-exploration` 五个 Skill，每个包含触发条件、输入、操作步骤、
工具依赖、输出、异常处理、验收标准；测试触发条件与工作流程。

后续：阶段四只读 MCP Server（安全测试后再考虑受限执行）→ 阶段五 Agent Router
→ 阶段六原始 4B 基线评测 → 阶段七 SFT/LoRA → 阶段八整合测试与部署。
统一评测 A～E 五组仍按任务书第十节执行。

进入阶段三前建议先明确三件事（**不擅自执行**）：
1. 是否提交并推送本阶段新增文件；
2. 是否需要在阶段三前补「调用关系追踪」；
3. `docs/notes/` 在检索层与 BM25 中的覆盖口径是否统一。

---

## 12. 是否建议进入下一阶段

**建议进入阶段三，理由与前置条件如下：**

1. 阶段二 7 项任务（含测试）全部完成，六项能力可用且经真实项目行号复核；
   全量 21/21 回归通过，既有业务文件零修改，符合阶段完成标准。
2. 能力边界已如实标注（调用关系追踪、配置检索独立实现、symlink 实测），
   没有把计划项说成已完成。
3. 阶段三的五个一优先级 Skill 都能直接落在本层 API 上，无阻塞依赖。
4. 前置决策（第 11 节三项）建议在开始阶段三前给出，尤其第 1 项涉及 git 提交，
   属外部动作，未获确认前不会执行。
5. 按任务书资源分配原则，阶段三应继续以 P0（分割/分类/诊断/项目理解）为主，
   不因本阶段建成检索层就扩张到 P2 通用能力。

---

**本阶段已经汇报完成。是否批准进入下一阶段？我将在得到你的明确确认后继续。**
