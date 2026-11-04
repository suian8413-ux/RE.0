# 阶段一：RE.0 项目只读审计

> 生成时间：2026-11-04
> 阶段性质：**只读审计**。本阶段未修改、删除、覆盖任何业务文件，未安装依赖，
> 未新增 MCP / Skills，未改 SFT 数据，未启动模型训练或服务。
> 唯一新增文件为本报告（及其所在目录 `docs/agent/`）。
> 证据口径：凡带路径与行号者为磁盘静态阅读所得；实测数字来自只读命令；
> 文档记载与代码冲突时以代码为准，并在文中显式标注。

---

## 1. 本阶段目标

按《RE.0 4B 专业 AI 助手升级总任务书 V2.0》第十三节，完成阶段一「项目只读审计」：

1. 扫描项目目录；
2. 阅读关键代码；
3. 追踪真实数据流；
4. 检查上下颌分类器；
5. 检查牙齿分割模块；
6. 检查 Agent 现状；
7. 检查 4B 模型接入方式；
8. 检查 SFT 数据规范；
9. 生成项目审计报告；
10. 提出后续阶段计划。

产出一份**可追溯、不编造接口/路径/测试结果**的事实基线，供阶段二～八使用。

---

## 2. 实际完成内容

### 2.1 执行方式

| 项 | 实际执行 |
|---|---|
| 目录扫描 | `ls -1`、`find src/scripts/docs -name "*.py" / "*.md"`、`find ... \| wc -l` |
| 文件统计 | `stat`（RAG 索引 mtime/大小）、`grep -c`（工具数）、只读 `python -c` 统计索引关键词与数据产物数量 |
| 静态阅读 | Read / Grep 工具；并行 3 个只读审计子任务（训练推理链路 / Agent 工具层 / SFT 文档测试） |
| 关键结论复核 | 主 agent 逐条抽查 7 处（见 2.3） |
| Git 状态 | `git status --short`（只读，确认存在大量未提交历史改动） |
| **未执行** | 任何测试运行、依赖安装、服务启动、模型训练、索引重建、文档修订 |

> 说明：本对话此前（收到任务书之前）曾为 4B 升级任务运行过测试与服务，
> 那些属于**上一个任务**的产物，不是本阶段执行的内容；本报告不将其记为本阶段测试结果。

### 2.2 读取的关键文件（按审计点）

| 审计点 | 主要文件 |
|---|---|
| 训练/推理链路 | `src/preprocess/{mesh_loader,normalization,voxelizer,label_parser,curvature,synth_crown_only,batch_preprocess}.py`、`src/train/{model,dataset,trainer,predict}.py`、`src/inference/{predictor,postprocess,diagnose}.py` |
| 分类器 | `src/agent/tools/jaw_classifier.py`、`src/agent/backends/segmentation.py`、`scripts/train_jaw_classifier.py` |
| Agent | `src/agent/chat/{agent,router,preflight,memory,guardrails,persona}.py`、`src/agent/vlm/{router,prompts,validators,evaluator,responder,qwen2vl,http_client}.py`、`src/agent/tools/{registry,project_tools,render,metrics}.py`、`src/agent/rag/{ingest,index,retriever}.py` |
| 服务 | `src/server/app.py`、`run.py`、`scripts/vlm_service.py` |
| SFT | `data/llm_sft/{README.md,schema.json,seeds/seed_v1.jsonl,prompts/*.txt}`、`docs/training/{data_spec.md,review_round2.md}`、`scripts/{validate_sft_data,make_seed_sft,make_seed_sft_v2}.py` |
| 知识库/契约 | `docs/project_kb/01`～`07`、`docs/contracts/segmentation.md`、`docs/notes/day3`～`day9`、`docs/notes/vlm_8b_upgrade_assessment.md` |
| 权重/依赖 | `models/finetuned/*`、`models/agent/*`、`requirements.txt` |

### 2.3 主 agent 复核的 7 处关键结论（均确认属实）

| # | 结论 | 复核证据 |
|---|---|---|
| 1 | RAG 索引陈旧且含过时事实 | `data/processed/agent_rag/index.json` mtime `2026-10-23 21:31:11`、560,866 B；`Qwen3`=0、`4B`=0、`prepare_report`=0、`Qwen2`=13、`VLM 尚未接入`=2 |
| 2 | 训练产物缺凹度通道 | 实测 `_voxel.npy`=**600**、`_label.npy`=**601**、`_curv.npy`=**0** |
| 3 | 知识库写明"VLM 尚未接入" | `docs/project_kb/05_limitations.md:45,47` |
| 4 | 服务绕过牙冠域切割口径 | `src/server/app.py:373,483` 均传 `on_missing_anchor="pass"` |
| 5 | 旧 CLI 推理链路不可用 | `src/train/predict.py:79-83` 对 2 通道权重抛 `NotImplementedError` |
| 6 | 契约文档与实现相反 | `docs/contracts/segmentation.md:27,43` 称 `jaw=auto` 未实现 |
| 7 | 工具/分类器口径 | `project_tools.py` 实测注册 **11** 个工具；`jaw_classifier.py:32-34` 默认 `jaw_classifier.pth`（磁盘不存在，靠 `load()` 回退 `_latest.pth`） |

> 复核发现 1 处子任务统计偏差：子任务报告 `_label.npy` 为 600，实测为 **601**。
> 本报告采用实测值，并将"voxel 600 / label 601 不配对"列为新发现的遗留问题（见 8 节）。

---

## 3. 新增文件

| 文件 | 用途 |
|---|---|
| `docs/agent/phase1_audit_report.md` | 本报告（阶段一报告 + 项目审计报告） |
| `docs/agent/` | 上述文件所在目录（新建） |
| `D:\RE.0\.workbuddy\memory\2026-11-04.md` | 追加一条助手内部工作日志（**非 RE.0 业务文件**，按工作惯例记录阶段完成事实） |

> 除此之外无新增文件。**RE.0 的业务代码、配置、文档、SFT 数据、模型权重、RAG 索引均未被修改。**
> 执行过的写操作仅：`mkdir -p docs/agent`、写本报告、追加内部工作日志。

---

## 4. 修改文件

**无。** 本阶段未修改任何业务代码、配置、文档、SFT 数据或模型权重。

---

## 5. 核心实现说明（项目审计报告主体）

### 5.1 项目事实地图

| 项 | 实测值 |
|---|---|
| 规模 | `src/**/*.py` **53**、`tests/test_*.py` **20**、`docs/**/*.md` **18**、`output/` 一级目录 **45** |
| 顶层 | `src/{preprocess,train,inference,server,agent,utils}`、`scripts`(23 py)、`data`、`docs`、`models`、`output`、`frontend`、`api`、`configs`(空) |
| 核心分割权重 | `models/finetuned/{lower,upper}_unet_best.pth`，各 **22,656,223 B**，均为 136 张量 state_dict；实测 `encoders.0...weight=(16,2,3,3,3)` → 2 输入通道、`output.weight=(15,16,1,1,1)` → 15 类 |
| 判颌权重 | `models/agent/jaw_classifier_latest.pth` 1,162,167 B；`jaw_classifier_metrics.json` 372 B（TTA accuracy=1.0，best_epoch=23） |
| VLM 权重 | `D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct`（8.28 GB，ModelScope 下载）、`Qwen2-VL-2B-Instruct`（4.11 GB，回退用）；**不在项目仓库内** |
| 运行环境 | 主 venv `D:\RE.0\.venv`；VLM 独立 venv `D:\RE.0_vlm_spike\.venv`（torch 2.11.0+cu128、transformers 5.20.2、bitsandbytes 0.50.2、qwen-vl-utils 0.0.14） |

### 5.2 真实数据流（四条链路）

**A. 训练链路（离线）**

```
data/raw/train/{lower,upper}/*.obj + data/annotations/*.json
 → batch_preprocess()                     batch_preprocess.py:107
   load_mesh_as_arrays                    mesh_loader.py:11
   trim_crown_only（牙冠域切割）           synth_crown_only.py:90
   normalize_and_align（RANSAC+PCA）       normalization.py:68
   voxelize 128³                          voxelizer.py:35
   concavity_volume（凹度通道）            curvature.py:117
   parse_labels(rule="nearest")           label_parser.py:225/138
 → <id>_voxel.npy / _label.npy / _curv.npy
 → ToothDataset 拼 (2,128,128,128)        dataset.py:17,72-75
 → train() UNet3D(2,15,base=16)
   loss = 0.4*Focal + 0.6*Tversky         trainer.py:110,186
 → models/finetuned/{jaw}_unet_best.pth   trainer.py:154
```

**B. 推理主链路（线上，被服务真实调用）**

```
OBJ/STL/PLY
 → predict_single() / predict_single_enhanced()   predictor.py:1679 / 1832
   prepare_crown_input（需同名标注 JSON 作切面锚点）predictor.py:230
   build_model_input（占据 + 凹度）                 curvature.py:142
   load_model → run_inference                      predictor.py:95 / 358
   postprocess_pipeline                            postprocess.py:371
   顶点概率三线性传播 → vertex_labels              predictor.py:1166,1776
   fill_label_holes / filter / seam refine         predictor.py:1574,1453,1227
   export_teeth_split → split_mesh_by_vertex_labels predictor.py:944 / 871
 → tooth_<FDI>.stl + .glb（几何来自原始顶点，非重建网格）
```
服务入口：`/segment` → `predict_single`（`app.py:323,367`）、`/segment-enhanced` → `predict_single_enhanced`（`app.py:432,477`）。
`predict_single_enhanced` 不落盘，返回 vertices/faces/labels 供 `/viewer` 顶点染色。

**C. Agent 工具链路**

```
用户"分割 xxx.obj"
 → route_rule() / VLMRouter.route()               chat/router.py:100 / vlm/router.py:40
 → ChatAgent._dispatch → 确认门禁 → ToolRegistry.call
 → ProjectToolbox._run_segmentation               project_tools.py:367
 → SegmentationBackend.run                        backends/segmentation.py:72
     jaw=auto → resolve_auto_jaw（判颌分类器）     jaw_classifier.py:269
     模式决策 → predict_single() → 扫盘校验 → manifest.json
 → 成功后自动 _prepare_report()                   project_tools.py:387-402
     → python -m src.agent.tools.render
     → agent/{metrics.json,render_summary.json,three_view.png}
 → /agent/chat 返回 sample_name + 图片 URL
```
另有 `export_report` 打包 zip（`project_tools.py:492-527`）。
**重要**：UI 手动模式（`/segment`）与 Agent 工具链是**两套独立入口**，口径不同：
UI 缺标注时 `on_missing_anchor="pass"` 放行并警告（`app.py:373`），
Agent 的 `mode=cut` 缺标注直接报错（`segmentation.py:122-125`）。

**D. VLM 链路**

```
run.py:start_vlm_service()  在 spike venv 拉起 scripts/vlm_service.py:8010
 → Qwen2VLClient（类名沿用，实为 Qwen2/Qwen3 通用）
   默认 Qwen3-VL-4B-Instruct + NF4（auto，阈值 6 GiB）   qwen2vl.py:36,46,98-115
   → Qwen3VLForConditionalGeneration / CUDA / bfloat16
 → HttpVLMClient（主服务，显式禁用系统代理）              http_client.py
 → /generate /health /model
 → VLMRouter（工具意图 JSON）/ QCEvaluator（看图质检）/ VLMResponder（话术改写）
```

### 5.3 八个审计点逐项结论

**① 项目目录结构**：见 5.1。注意 `configs/` 为空、`api/` 与 `frontend/` 存在但未在本次审计范围内深读（标为未确认）。

**② 关键代码 / 数据流**：见 5.2，训练与推理主链路在代码中完整自洽（128³、2 通道、15 类、STL+GLB）。

**③ 上下颌分类器**：
- `src/agent/tools/jaw_classifier.py` 的 `JawNet3D`（`:134-162`），32³ 占据栅格、8 变换 TTA（`:106-116`），`CLASS_MAP={"lower":0,"upper":1}`（`:29`）。
- 输出 `{"jaw","confidence","probabilities","tta":8}`（`:231-258`），判据 `prob_upper>=0.5`。
- 置信度阈值 **0.70**（`backends/segmentation.py:90`），低于阈值抛 `AutoLowConfidence`；权重缺失抛 `AutoNotImplemented`。
- 三条调用链：附件预检（`chat/preflight.py:62-63`）、聊天 `jaw=auto`（`segmentation.py:85-101`）、`detect_jaw` 工具（`project_tools.py:318-325`）。
- VLM 侧**刻意排除** `detect_jaw`（`vlm/router.py:36`、`vlm/prompts.py:12-13`），理由：分割内部已判颌。
- 默认权重名 `jaw_classifier.pth`（`:32-34`）**磁盘不存在**，仅 `jaw_classifier_latest.pth`；靠 `load()`（`:188-192`）回退才可用。

**④ 牙齿分割模块**：见 5.2-B/C。注册表实测 **11 个工具**（`project_tools.py:123-173`）：
`list_samples`、`get_sample_info`、`get_metrics`、`get_render_summary`、`detect_jaw`、`explain_fdi`、`search_docs`、`run_segmentation`、`render_sample`、`prepare_report`、`export_report`。
权限分 READ / SAFE_ACTION / DANGEROUS（`registry.py:27-30`），DANGEROUS 默认拒绝注册；`run_segmentation`、`render_sample` 需确认。

**⑤ Agent 现状**：
- 混合路由：规则路由 `chat/router.py:100-264` 为兜底，VLM 路由 `vlm/router.py:40-69` 为增强；由 `chat/agent.py:114-149` 决定谁先跑。
- 确定性抢占：带附件、`analyze_sample`/`sample_report`/`render_sample`/`export_report`、带网格路径的分割请求一律走规则（模型拿不到 `current_sample`/`current_file`）。
- `confidence` **只做诊断字段，不参与路由决策**（`vlm/router.py:1-5`）。
- 六层失败回退（`run.py:56-100` → `app.py:137-159` → `http_client.py:33-53` → `vlm_service.py` → `vlm/router.py:54-68` → `chat/agent.py:139-148`）。
- 已实现：规则/VLM 路由、VLMResponder、QCEvaluator（样本级看图分析已接入聊天 `chat/agent.py:278-320`）、11 工具、判颌、SegmentationBackend+manifest、BM25 RAG、提示注入拦截、记忆、审计日志。
- **计划中未实现**：`run_qc` 工具化、embedding RAG（当前 BM25）、LoRA 微调、语音/虚拟形象、浏览器流式输出。

**⑥ 4B 模型接入方式**（任务书特别要求不假设原生 Function Calling）：
- 默认 `Qwen3-VL-4B-Instruct`（`qwen2vl.py:36`），2B 为回退（`:37-43`）；`auto` 量化阈值 6 GiB（`:46`），8.27 GB → 自动 NF4；2B 4.11 GB → 自动不量化。
- NF4 配置：4bit、`nf4`、双重量化、compute dtype bf16、跳过视觉塔/`lm_head`（`:204-223`）。
- 模型类按 `config.json` 的 `model_type` 映射，兜底 `AutoModelForImageTextToText`（`:225-233`）；`sdpa` attention。
- 独立 HTTP 服务 8010：`/generate`（messages/max_new_tokens/json_mode/do_sample/temperature/top_p/max_pixels）、`/health`、`/model`；参数错 400、模型异常 500、未加载 503。
- **工具调用方式：JSON-in-content，不是原生 Function Calling**。证据：`vlm/prompts.py:27-87` 要求"只输出一个 JSON 对象"、`vlm/validators.py:53-102` 用 `extract_json` + `validate_router_payload`、`docs/training/data_spec.md:393` 明确记载 2B chat template 无原生 tool token。4B 是否原生支持 function calling **未验证**，当前实现完全不依赖它。
- 实测（本对话上一任务）：加载 18.9 s、显存 2.71 GB、100% GPU 无 offload；A/B 中 Router 正确率 2B 7/8 → 4B 8/8，QC validator 驳回 1.4 → 0。

**⑦ SFT 数据规范**：
- `data/llm_sft/schema.json`（draft 2020-12）：顶层 `id/category/prompt_id/messages/meta`；5 类 `dental_qa/project_knowledge/diagnosis/tool_call/error_handling`；`meta` 必含 `source_refs/verification/human_reviewed/split_group/difficulty`。
- 实际 `seeds/seed_v1.jsonl` **50 条**：15/10/10/10/5，`prompt_id` 为 `project_qa_v1` 35 / `router_v1` 11 / `tool_result_v1` 4；`verification` 为 `code_review` 34 / `doc_review` 16；`difficulty` easy 42 / medium 8。
- **50 条全部 `human_reviewed=false`**，`data_spec.md:111` 与 `data/llm_sft/README.md:65` 明确禁止进入正式训练；目标 500 条（`data_spec.md:72`），当前仅 50 条；`review_round2.md:44-53` 尚有 8 项待人工确认。
- 校验器 `scripts/validate_sft_data.py` **未加载 `schema.json`**、未用 jsonschema，枚举在 `:24-38` 手写重复；改 schema 不影响校验行为。
- 生成器风险：`make_seed_sft.py:191-197` 会覆盖写 50 条数据（README 明令不要运行）；`make_seed_sft_v2.py` 在已是 50 条时短路，但数据回退到 15 条会丢第二轮 9 条修订。
- 规范文档 `docs/training/data_spec.md:1,13,393` 仍写 Qwen2-VL-2B，且 `:360,370-377` 的校验记录仍是"15 条"，与当前 50 条不符（文档自述漂移）。

**⑧ 项目知识检索现状**：
- `src/agent/rag/{ingest,index,retriever}.py`：BM25（`k1=1.5,b=0.75`，中文字符 bigram，整句命中 +5），索引 `data/processed/agent_rag/index.json`。
- 覆盖 `README.md`、`docs/**/*.md`（**排除 path 含 `notes` 的全部文档**）、`src/**/*.py` 的 docstring；运行时数据由工具实时读。
- 索引实测 mtime **2026-10-23 21:31**、560,866 B、`document_count=230`；`Qwen3`/`4B`/`prepare_report` 均 0 次，`Qwen2`/`2B` 各 13 次、`VLM 尚未接入` 2 次。
- `search_docs` 仅在索引不存在或 `rebuild=True` 时重建（`project_tools.py:360`），**没有基于 mtime 的失效机制**。
- 后果：唯一准确记录 4B 落地的 `docs/notes/vlm_8b_upgrade_assessment.md` 因在 `notes/` 下被排除在索引外；而 `docs/project_kb/05_limitations.md:45-47` 的"VLM 尚未接入"会被检索并当作当前事实回答给用户。

### 5.4 已实现 vs 计划中（证据摘要）

| 已实现（有代码） | 计划中 / 未实现（文档提及但代码无） |
|---|---|
| 128³ 双通道 15 类 U-Net 训练 + 推理 + STL/GLB 切分导出 | `run_qc` 注册为聊天工具（`day8_vlm.md:105,112`） |
| 判颌分类器 + 0.70 阈值 + TTA | embedding RAG（`day5_tool_layer.md:36,101`），当前 BM25 |
| 11 个工具 + 权限/确认/审计 | LoRA/微调（`day8_vlm.md:106,114`），`src/agent/vlm/` 无训练代码 |
| 规则 + VLM 混合路由、六层回退 | 语音 / 虚拟形象 / 浏览器流式输出 |
| 默认 4B-NF4 + 独立 HTTP 服务 + 原图输入 | `docs/agent/project_map/` 知识地图（任务书第七节建议） |
| BM25 RAG、QCEvaluator 看图分析、提示注入拦截 | 视觉 SFT 样本（现有 50 条纯文本） |

### 5.5 缺陷清单（按严重度，均带证据）

| # | 严重度 | 问题 | 证据 |
|---|---|---|---|
| D1 | **高** | RAG 索引停在 2026-10-23 且不会自动失效；含"VLM 尚未接入" 2 次，检索会把 2B 时代结论当当前事实 | `index.json` 实测；`project_tools.py:360`；`ingest.py:111-115`；`05_limitations.md:45-47` |
| D2 | **高** | `docs/project_kb/05_limitations.md:45-47` 事实性错误（写"VLM 尚未接入"），且该库在 RAG 索引范围内 | 同上；`data_spec.md:396` 已点名此漂移 |
| D3 | **高** | 线上服务强制 `on_missing_anchor="pass"`，绕过训练时的牙冠域切割口径；README 未记载"推理需同名标注 JSON" | `app.py:373,483`；`predictor.py:230-245,265-270`；`README.md:3` |
| D4 | 中 | `VLMRouter.allowed_tools` 含 `prepare_report`（只排除了 `detect_jaw`），但 `_to_route` 只映射 9 个工具、无 `prepare_report` 分支 → 命中即 `VLMError` 并回退规则版 | `vlm/router.py:36-37,97-153`；`vlm/prompts.py:12-13` |
| D5 | 中 | `_chat_vlm_failed` 一旦置 True 无复位路径，瞬时失败后整个进程生命周期永久退回规则版 | `app.py:58,138,154` |
| D6 | 中 | `src/train/predict.py` 旧 CLI 与当前 2 通道权重不兼容（首步即抛 `NotImplementedError`），且 `full_predict/patch_predict` 引用不存在的 `UNet3D` 属性（死代码） | `predict.py:79-83,170-196`；`model.py:90-111` |
| D7 | 中 | `data/processed/train/` 实测 `_voxel` 600 / `_label` 601 / `_curv` **0**；`ToothDataset` 默认 `use_curv=True`，缺 curv 会跳过样本 → 按 README 直接重训可能得到空数据集 | 实测；`dataset.py:19,40-47`；`README.md:39` |
| D8 | 中 | `docs/contracts/segmentation.md:27,43,161` 称 `jaw=auto` 未实现，与 `tests/test_auto_jaw_backend.py`、`02_pipeline.md:34-42` 冲突；且全文 Markdown 被反斜杠转义污染 | 文件实测 |
| D9 | 中 | SFT 50 条全部 `human_reviewed=false`、规范目标 500 条；`schema.json` 是"孤儿规范"（校验器不加载它） | `seed_v1.jsonl`；`data_spec.md:72,111`；`validate_sft_data.py:24-52` |
| D10 | 低 | 知识库/日志多处仍写 2B 或"未来 VLM"：`01_architecture.md:16,49`、`07_changelog.md:59,65,81`、`data_spec.md:1,13,393`、`day8_vlm.md:1,7,17-21` | 文件实测；`day8_vlm.md:56,71-74` 还描述了代码中不存在的"低置信度回退"与"clarify 规则复核" |
| D11 | 低 | 工具清单口径不一：`07_changelog.md:34`、`06_faq.md:44`、`01_architecture.md:52-56` 写 10 个 / 漏 `prepare_report`，实际 11 个 | 实测 `grep -c ToolSpec(`=11 |
| D12 | 低 | 分类器默认权重名 `jaw_classifier.pth` 不存在，靠 `load()` 回退；metrics 的 `checkpoint` 也指向不存在文件 | `jaw_classifier.py:32-34,188-192`；`jaw_classifier_metrics.json:2` |
| D13 | 低 | `README.md:1,3` 称 "CBCT 体素分割"，实现处理的是表面三角网格；`README.md:31` 路径漏 `data/` 前缀；未记载 `_curv.npy`、双通道、切割锚点 | `mesh_loader.py:24`；`voxelizer.py:42-43`；`paths.py:34` |
| D14 | 低 | `requirements.txt` 未列 `pydantic`/`jsonschema`/`transformers`/`bitsandbytes`/`pyvista`/`vtk`；`trimesh>=3.20` 无上限而 `05_limitations.md:36` 记录 5.1 行为变更 | 文件实测 |
| D15 | 低 | `src/inference/__init__.py` 空包；`model.py:73,77-79,128-129` docstring/自测（9 类/256³/单通道）与真实训练（15 类/128³/双通道）矛盾 | 文件实测 |

---

## 6. 测试与验证

| 项 | 本阶段是否执行 | 说明 |
|---|---|---|
| 运行任何单元测试 | **否** | 阶段一为只读审计；运行测试可能产生 `__pycache__` / 临时产物，故未执行 |
| 安装依赖 | **否** | 未执行 |
| 启动服务 / 加载模型 / 训练 | **否** | 未执行 |
| 重建 RAG 索引 / 修订文档 | **否** | 属后续阶段，未擅自执行 |
| 静态验证 | **是** | 目录扫描、文件存在性、行数定位、权重目录与 venv 存在性、索引关键词计数、数据产物计数、git 状态只读查看 |
| 结论复核 | **是** | 主 agent 对 7 处关键结论二次抽查（见 2.3），并修正 1 处统计偏差 |

**遇到的错误**：本阶段执行过程无报错。2.3 中记录的是"子任务统计与实测不一致"，已按实测更正，不是执行失败。
**关于历史测试结果的引用**：本报告中出现的 `38/38`、`10/10`、`9/9`、4B A/B 数字等，均来自 `docs/notes/vlm_8b_upgrade_assessment.md` 的既有记录（上一任务产物），**不属于本阶段执行的测试**，不作为本阶段测试结果。

---

## 7. 测试结果

本阶段**未运行测试**，因此无本阶段测试结果。

只读验证结果（可复现）：

| 检查 | 结果 |
|---|---|
| 4B 权重目录 / 独立 venv | 均存在 |
| RAG 索引 mtime 与关键词 | 2026-10-23、560,866 B；`Qwen3`/`4B`/`prepare_report`=0，`VLM 尚未接入`=2 |
| 训练产物 | `_voxel` 600 / `_label` 601 / `_curv` 0 |
| 注册工具数 | 11 |
| 项目规模 | src 53 py / tests 20 / docs 18 md / output 45 目录 |
| 业务文件改动 | 0（仅新增本报告） |

---

## 8. 遗留问题

1. **D1/D2 知识库漂移**未修复（本阶段禁止修改文件）——这是进入阶段二前最需要决策的事项。
2. **D3 服务与训练口径不一致**未处理，需确认是有意设计还是缺陷。
3. **D7 `_curv.npy` 缺失原因未确认**：权重为 2 通道说明训练时曾用过凹度数据，但当前工作副本 0 个；是否另有数据源、是否曾以 `use_curv=False` 训练，**未确认，不作推测**。
4. **600 voxel vs 601 label 不配对**：多出的 1 个 `_label.npy` 来源与影响未确认。
5. **两个 U-Net 权重的训练轮次/数据集/指标未确认**；`predictor.py:49` 注释"上颌预留，当前未启用训练"与存在独立 `upper_unet_best.pth` 冲突，注释是否过时未确认。
6. **4B 是否原生支持 Function Calling 未验证**；当前实现完全走 JSON-in-content，不依赖原生能力。
7. `api/`、`frontend/`、`src/ui/`、`configs/` 未深读，标为未审计范围。
8. `README.md:49-54` 所列测试是否全部通过，本阶段未复验。
9. 任务书第七节建议的 `docs/agent/project_map/` 8 篇知识地图尚未建立。
10. 工作树存在大量未提交历史改动（`git status --short`），审计结论以磁盘现状为准；未做提交或回滚。

---

## 9. 风险与注意事项

- **最大风险是"证据链污染"**：D1/D2 叠加会让 `search_docs` 把"VLM 尚未接入 / 2B"作为当前事实输出，而任务书 P0 要求证据约束回答。若阶段二在未修复索引失效机制前就建检索系统，会放大错误而非改善。
- **不要假设原生 Function Calling**：4B 当前走 prompt + JSON 解析，阶段二/五设计时应沿用这一事实，除非先做能力验证。
- **不要按 README 直接重训**：D7 会导致空数据集；阶段七 LoRA 前必须先确认凹度数据来源。
- **口径分歧需先定论**：UI `/segment` 与 Agent `SegmentationBackend` 对"缺标注"的处理不同（D3），阶段五设计 MCP 工具时必须明确采用哪一套。
- 所有路径必须限制在授权范围；本阶段未读取任何密钥/敏感信息，未删除或覆盖文件。
- 本项目大量结论来自**代码**而非文档；文档漂移已被 `data_spec.md:396` 自认，后续阶段应建立"代码优先"的索引更新机制。

---

## 10. 与下一阶段的关系

阶段二「项目检索系统」直接依赖本阶段的以下结论：

| 阶段二任务 | 依赖本阶段的结论 |
|---|---|
| 文件/代码/函数搜索 | 5.1 目录地图、5.2 链路、5.5 中 `ingest.py:117-122` 现有 docstring 切块 |
| 按需读取与证据引用 | `src/agent/rag/retriever.py:24-69` 已返回 `path/heading/lines`，可直接复用而非重建 |
| 索引更新机制 | **D1**：现有 `project_tools.py:360` 只在文件缺失/`rebuild=True` 时重建，必须补 mtime 失效 |
| 覆盖决策 | **D1/D2**：是否把 `docs/notes/` 纳入索引、是否先修订 `05_limitations.md`，需用户决策 |

**重要建议**：阶段二开工前应先处理 D1/D2（文档漂移 + 索引失效），否则检索系统会持续输出过时事实。但这属于修改文件，需用户明确批准后才可执行。

按任务书资源分配原则（P0 优先、不引入不必要框架）：现有 BM25 已满足"简单代码索引 + 按需检索"，阶段二**不建议**引入向量数据库。

---

## 11. 下一阶段计划（阶段二～八概览，供决策，不执行）

| 阶段 | 目标 | 关键依赖/前置 |
|---|---|---|
| 二 项目检索系统 | 文件/代码/函数搜索、按需读取、证据引用、索引更新 | 先决策 D1/D2；复用现有 BM25，不引入向量库 |
| 三 Skills 系统 | 优先 `segmentation-workflow`、`jaw-classification`、`segmentation-quality-check`、`debugging`、`codebase-exploration` | 依赖 5.2 真实链路与 11 个工具清单 |
| 四 MCP Server | 第一阶段只读工具 8 个；安全测试后再考虑受限执行工具 | 路径白名单、禁止任意 Shell、只读优先 |
| 五 Agent Router | 任务分类、Skill/检索/MCP 调度、参数校验、失败恢复 | 需先解决 D4（`prepare_report` 未映射）、D5（`_chat_vlm_failed` 不复位）、D3 口径分歧 |
| 六 原始 4B 基线评测 | 建立专业测试集，测项目理解/工具调用/知识/诊断/多模态 | 沿用 5.3-⑥ 的 JSON-in-content 事实；不假设原生 Function Calling |
| 七 SFT 与 LoRA | 审核 50 条、补真实样本至约 500 条、建证据约束与工具调用样本、训练 | **D9**：50 条全 `human_reviewed=false`；**D7**：凹度数据来源未确认；训练前须汇报数据/参数/风险并等确认 |
| 八 整合测试与部署 | A～E 五组对比、完整 Agent 工作流、上下颌/分割/结果检查/错误处理、部署与回退文档 | 全阶段 |

统一评测 A～E 五组（原始 4B / +Skills / +检索 / +MCP / +LoRA）按任务书第十节执行，重点区分「工具执行成功」与「模型回答正确」。

---

## 12. 是否建议进入下一阶段

**建议进入阶段二，但附带一个必须先行决策的前置条件：**

1. 阶段一的 8 个审计点已全部完成，结论可追溯到文件与行号，未修改任何业务文件，符合阶段一的完成标准。
2. 建议在阶段二**动手前**先明确是否授权处理 D1/D2：
   - 修订 `docs/project_kb/05_limitations.md:45-47` 等事实性错误（涉及修改文档）；
   - 为 `search_docs` 增加基于 mtime 的索引失效检查、决定是否把 `docs/notes/` 纳入索引。
   这两项若不先做，阶段二建成的检索系统会继续把 2B 时代结论当作当前事实回答给用户，直接违反 P0「证据约束回答」。
3. 阶段二本身仍应坚持只读优先、复用现有 BM25、不引入向量数据库。
4. D3/D4/D5/D7 等缺陷建议在阶段五（Router）与阶段七（LoRA）开工前分别处理，本阶段不作任何修改。
5. 是否调整任务书第八节的 Skill 优先级，需结合阶段二后的检索实测结果再定；本阶段未发现需要调整顺序的充分证据。

---

**本阶段已经汇报完成。是否批准进入下一阶段？我将在得到你的明确确认后继续。**
