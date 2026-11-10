# RE0-AUDIT-BACKEND-DEPS-001 后端与依赖审计报告（§3 瘦身输入）

> 审计执行：只读子代理（2026-11-10，分支 feature/v5-ui-morphicons-001）；报告归档：feature/re0-governance-001。
> data/（20G）、output/（725M）、.runtime/、models/ 仅目录级观察。

---

## 1. 服务结构

### 1.1 src/server/ 模块树（仅 4 个文件）

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/server/__init__.py` | 0 | 空 |
| `src/server/app.py` | 1521 | Flask 主应用 + 33 个路由（直接 `@app.route`，无 Blueprint）+ 全局单例（模型缓存/聊天会话/V3 管道/FileStore/TaskService/Character 运行时） |
| `src/server/ui_switch.py` | 27 | UI 版本开关（`RE0_DEFAULT_UI`，v5 默认 / v4 回退） |
| `src/server/v5_agent_api.py` | 589 | V5 Agent Blueprint（12 个路由），在 app.py:274-275 于**模块导入期**注册 |

`create_app()`（app.py:1498-1501）只做 `os.makedirs(OUTPUT_DIR)`，全部路由挂载在模块级 `app` 单例上（app.py:51）——半工厂半单例混合形态。

### 1.2 run.py 启动逻辑

- 默认端口 **8000**（run.py:74），`host=0.0.0.0`（run.py:204）。
- 启动顺序：`_check_runtime()`（缺依赖时 `os.execv` 自动切 `.venv`）→ 预加载上下颌模型（run.py:178-191）→ 拉起 VLM 子进程 → `create_app()` → 后台线程 1.5s 开浏览器。
- VLM 服务：默认解释器 `D:\RE.0_vlm_spike\.venv`（run.py:81-83），端口 **8010**，脚本 `scripts/vlm_service.py`；120s 探活失败回退规则版；`RE0_VLM_AUTOSTART=0` 可关。
- 入口：`/` → 302 `/v5/pages/overview.html`；`RE0_DEFAULT_UI=v4` 回退。

### 1.3 路由全量清单（45 个）

app.py 直接注册 33 个（`/api/v5/character`、`/agent/chat`、`/api/identity`、`/api/files`、`/agent/v3/chat`、`/api/tasks/*`×5、`/api/qc/<id>`、`/api/mcp/status`、`/agent/vlm/status`、`/`、`/health`、`/viewer`、`/v4`、`/segment`、`/segment-enhanced`、`/api/samples`、`/api/teeth/<name>`、`/preprocess-view`、`/cut-preview`、`/output/<path>`、`/api/download-*-to-desktop` 等）；v5_agent_api.py Blueprint 12 个（`/api/v5/chat|files|sessions|sessions/<id>/messages|plans/<id>|capabilities|health|stats`、`/v5/*` 静态）。

## 2. 重复服务线索

### 2.1 三代 Chat API 并存（同端口同进程）

| 代际 | 端点 | 后端 | 证据 |
|---|---|---|---|
| V1 | POST /agent/chat | src/agent/chat/agent.py ChatAgent（规则路由+VLM） | app.py:414 |
| V3/V4.3.1 | POST /agent/v3/chat | scripts/agent_pipeline.py AssistantPipeline | app.py:587（**server 反向依赖 scripts/**，app.py:91） |
| V5 | POST /api/v5/chat | src/agent/v5/agent_core.py V5Agent | v5_agent_api.py:301 |

### 2.2 同职责多版本模块对（V3/V4 → V5 平行演进）

| 职责 | 旧版 | V5 新版 | 备注 |
|---|---|---|---|
| 规划器 | src/agent/planner.py | src/agent/v5/planner_v5.py | planner.py 仍被 runtime/service.py、router.py、agent_core.py 引用，非死代码 |
| 意图路由 | chat/router.py + router/router.py（门面） | v5/intent.py | 同进程三个 "router" 文件（chat/router、router/router、vlm/router） |
| 执行器 | runtime/executor.py | v5/executor_v5.py | 另有 tools/executor.py，共 3 个 executor |
| 检索 | agent/rag/（BM25） | agent/retrieval/（代码索引+证据） | 职责有差异但命名高度易混 |
| 注册表 | tools/registry.py | capabilities/registry.py + features/registry.py | 三套 registry 并存 |
| 任务存储 | agent/taskstore.py（JSONL） | agent/context/store.py（SQLite FileStore+ChatStore） | docstring 互指 |

### 2.3 VLM 客户端三实现

`vlm/qwen2vl.py`（进程内，transformers 懒导入）、`vlm/http_client.py`（HTTP 调 8010，主服务实际路径）、`scripts/vlm_service.py`（独立进程服务端）；另有 vlm/router.py、vlm/responder.py、vlm/evaluator.py。

### 2.4 docs/notes 的多套启动日志

未跟踪 10 个（v431_*×7 端口 8020/8021/8022、v5_*×2 端口 8000/8931）+ 已跟踪 49 个旧日志/JSON——4 个版本 × 多临时端口的 Flask stdout 全堆在 docs/notes；`v431_final_test_run.log` 与 `...2.log` 内容几乎相同。另有 `scripts/dev_server.py`（8124，E2E 专用）。

## 3. requirements.txt 逐项核对

环境实测：.venv Python 3.11.3，torch 2.11.0+cu128，numpy 2.4.6，Flask 3.1.3，mcp 2.3.0，**transformers 5.20.2（已装进主 venv，隔离声明失效）**，trimesh 5.1.0。

| 依赖 | 判定 |
|---|---|
| numpy/torch/trimesh/scipy/scikit-image/flask/pydantic | 在用 |
| **torchvision** | **确证未使用**（全仓库零 import，仅 requirements.txt:8 出现；.venv 装了 0.26.0+cu128） |
| mcp | 在用但仅 src/agent/mcp_server/server.py |
| tqdm | 仅 src/train/trainer.py（训练专用） |
| pillow | 仅 agent/tools/render.py 用，而该工具属 `D:\RE.0_agent\.venv` 隔离环境，主 venv 疑似多余 |
| transformers/accelerate/qwen-vl-utils/bitsandbytes | 注释声明隔离于 D:\RE.0_vlm_spike\.venv，**与现实不符**（主 venv 实装 transformers 5.20.2） |

**版本管理问题**：requirements 只有下界无上界；trimesh 5.1 破坏性变更已是既成案例（is_self_intersecting 移除，tools/metrics.py:232 占位处理）。`.venv-1/` 是空壳 venv（仅 pip+setuptools），全仓库零引用。

## 4. 数据与运行时布局

- data/（20G）：annotations/raw/processed 忽略；splits（3 文件）/sft（3）/llm_sft（5）跟踪。
- output/（725M，忽略）：100+ 运行产物目录（按样本/实验/版本），`output/agent/` 是**运行时库**（agent_context.db 720KB + tasks.jsonl 52KB + plans/）。
- .runtime/（忽略）：Playwright 探针 + 9 个外部 UI 参考仓库克隆 + v4_test/v5_test 隔离数据根 + shots/。
- models/：finetuned×2（各 22.7MB）+ jaw_classifier（1.1MB）跟踪入库（用户 2026-10-17 决策）；sft/lora_v1..v4 忽略。
- **被跟踪的 db**：`research/agent_upgrade_v5/phase1_1/snapshots/agent_context_snapshot_p11a_20261106_0952.db`（违背 context/store.py:12 "运行库不进版本库"自我约束）。

## 5. 脚本资产

**被引用（活）**：vlm_service.py、agent_pipeline.py（app.py:91！）、train_jaw_classifier.py、make_seed_sft*.py、validate_sft_data.py、bench_pet_channel.py、calibrate_*.py×3、dev_server.py（docs 引用）。

**孤立（全仓库 0 引用，15 个）**：`_bench_distfilter.py`、`_gen_report_docx.py`(26KB)、`_patch_stage.py`、`_prof_cloud_slow.py`、`check_upper_trim.py`、`compare_label_rules.py`、`compare_tooth_holes.py`、`diagnose_domain_gap.py`、`make_floor_voxel.py`、`measure_vertex_density.py`、`probe_miss_stages.py`、`probe_new_model_domain.py`、`probe_phantom_class.py`、`probe_propagation_modes.py`、`smoke_fill_check.py`；另有 2 个报告 txt 混进 scripts/。

## 6. 根目录散落物

tempCodeRunnerFile.py×3（根/src/preprocess/src/train，Code Runner 残骸，已 ignore 未跟踪）；分割进展汇报.doc + 组会报告×2（**未跟踪、未 ignore**，与代码无关）；空目录 api/、configs/、frontend/（outputs/ 已 ignore，其余三个连 ignore 都没有）；.venv-1/ 空壳。

## 7. evals/ 与 tests/

- evals/：按版本组织的评估脚本（baseline/v3_audit/v3_stage2-8/v4_stage9/v42_stage6/v431_stage_e2e）+ gen_sft_v3.py、train_sft.py；AST 检查 0 失效 import。
- tests/：51 pytest 文件 + 4 .mjs；静态检查 0 失效 import；覆盖 test_v5_agent_core→agent/v5、test_character_*→src/character、test_ui_*.mjs→v5 静态守卫。

## 8. 瘦身候选清单

### A. 确证冗余（可直接动）
1. torchvision（零 import）及其 .venv 安装
2. .venv-1/ 空壳
3. tempCodeRunnerFile.py×3
4. 空目录 api/、configs/、frontend/（+ outputs/ 本地残留）
5. scripts/ 15 个孤立脚本 + 2 个 txt 报告
6. docs/notes 运行日志（tracked 49 + untracked 10，4 个版本混存）
7. 根目录 3 个汇报文档（移出仓库）

### B. 较强疑似（确认后动）
1. 主 .venv 的 transformers（恢复隔离 or 承认并写入 requirements）
2. research/agent_upgrade_v5/（379 文件）与 research/ui_morphicons/（334 文件）过程资产；**morphicons-upstream 是 gitlink（mode 160000）且无 .gitmodules——克隆者永远拿不到该目录**
3. 被跟踪的 .db 快照
4. V1 聊天链路（/agent/chat + chat/* + vlm/{router,responder}）——删除需先评估 v3 端点去留
5. rag/ vs retrieval/ 两套检索栈
6. models/ 权重 46.5MB（用户决策入库，可转 LFS）
7. docs/ui、ui_ux 大截图/录屏（1-2.3MB/张）
8. pillow（主 venv）

### C. 待确认（影响面不明）
1. V4 前端与 /segment、/segment-enhanced、/preprocess-view、/cut-preview、/viewer、/v4（RE0_DEFAULT_UI=v4 回退承诺 vs app.py 近半是 V4 API）
2. agent/cli.py、agent/backends/segmentation.py（独立 CLI 入口）
3. mcp_server stdio 模式外部调用方
4. scripts/dev_server.py E2E 流程是否还在跑
5. output/ 725M 与 data/ 20G 归档策略
6. research/agent_upgrade_v431/ 是否已被 docs/project_kb 取代

## 9. 架构问题清单

1. **sys.path 补丁焊死模块边界**：app.py:26-31、run.py:22-24、utils/paths.py:81-82 各自 sys.path.insert；同一模块可有 `src.server.app`/`server.app` 两种身份；无 pyproject/setup.py。
2. **server 反向依赖 scripts/**：app.py:91 import scripts.agent_pipeline——scripts/ 无法安全瘦身。
3. **三代聊天 API 同进程并存**：各自一套 router/executor/planner 抽象与全局单例（app.py:55-73 六组全局 + _chat_locks）。
4. **半成品工厂**：create_app() 名不副实；V5 Blueprint import 期注册（app.py:274-275）；测试只能靠 RE0_DATA_ROOT 隔离。
5. **依赖声明与三环境漂移**：transformers 隔离失效、无版本锁定、VLM 判活靠硬编码路径。
6. **命名冲突型耦合**：三 registry、两 store、两 index 语义相近；v5_agent_api.py 兜底自建 TaskService 可能与 app.py 注入实例双实例（v5_agent_api.py:44-53 注释自认）。
7. **证据/日志作为一等内容入库**：docs/notes 59 日志、大截图、research/ 800+ 文件、tracked .db——docs 混承担实验记录职责。

---

**关键证据命令**：`git ls-tree HEAD research/ui_morphicons/vendor/`（mode 160000 gitlink）；`.venv pip list`（transformers 5.20.2/torchvision 0.26.0）；`grep -rn torchvision --include=*.py`（0 命中）；`git ls-files | grep -iE "\.(db|sqlite3?)$"`（1 命中）。
