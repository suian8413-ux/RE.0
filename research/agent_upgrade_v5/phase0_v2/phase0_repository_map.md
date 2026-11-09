# 操作 0-2｜目录结构检查

**批次**：`V5-BATCH-20261106-001`　**性质**：只读

## 排除范围

按手册要求排除：`.git/`、`.venv/`、`.venv-1/`、`__pycache__/`、模型权重 `models/`、`data/raw|processed|splits` 大体量数据、`output/` 运行产物、`outputs/`、临时文件、`D:\RE.0_vlm_spike/` 与 `D:\RE.0_agent/` 等隔离 venv、node_modules（不存在）。

## 顶层结构

```
D:\RE.0\
  api/            (空目录)
  configs/        (空目录)
  data/           annotations, processed, raw, sft, splits, llm_sft, logs
  docs/           notes（运行日志/结果 JSON）、历史报告
  evals/          V4.x 各阶段端到端评测脚本（v4_stage9 / v42_stage6 / v431_stage_e2e ...）
  frontend/       (空目录)
  models/         模型权重（排除）
  output/         ★生产运行时目录（.gitignore:6 忽略）：agent/、<sample>/、cut_preview/、_agent/
  outputs/        (忽略)
  research/       agent_upgrade_v5/（V5 全部工程文档）、agent_upgrade_v431/
  scripts/        agent_pipeline.py、vlm_service.py 等
  src/            主代码
  tests/          36 个脚本式测试文件
  run.py          ★后端启动入口（214 行）
  requirements.txt
  README.md
  分割进展汇报.doc / 组会报告_牙齿分割进展_*.docx  ★用户资料，禁改
```

## 十二类目录用途对照

| 类别 | 真实位置 | 说明 |
|---|---|---|
| 后端入口 | `run.py:74,155,193,200` | `from server.app import create_app, get_model`；端口 8000；`app.run(use_reloader=False)` |
| API | `src/server/app.py`（1338 行，24 条 `@app.route`）、`src/server/v5_agent_api.py`（343 行，10 条规则 / 9 handler） | 全仓唯一 Flask 实例 `app.py:49`；唯一 Blueprint `v5_agent_api.py:91`，注册于 `app.py:114-115`，**无 url_prefix** |
| Agent | `src/agent/` | `v5/`（六模块 V5 Agent）、`runtime/service.py`（TaskService）、`context/store.py`（FileStore/TaskStore/ChatStore）、`planner.py`、`router/`、`chat/`、`tools/`、`backends/`、`capabilities/`、`qc.py`、`mcp_server/` |
| 工具 | `src/agent/tools/` | `protocol.py`、`registry.py`、`executor.py`、`unified.py`、`project_tools.py` |
| 推理 | `src/inference/predictor.py`（★受保护） | `predict_single:1679`、`predict_single_enhanced:1832`、`export_tooth:511` |
| 3D Viewer | `src/ui/teeth_viewer_web.html`（★受保护，4503 行） | Three.js r160 via unpkg importmap（`:1786-1793`）；主 module `:1795-4500` |
| 前端 | `src/ui/v5/` | `index.html` + `pages/`(4) + `js/`(3) + `css/`(2)；九页面仅 5 个 HTML，见 `phase0_frontend_interaction_inventory.md` |
| 数据 | `data/`、`output/agent/` | `data/processed/agent_uploads|v5_uploads/` 上传落盘；`output/agent/agent_context.db` 生产库 |
| 测试 | `tests/`（36 文件）、`evals/` | 无 pytest 配置；脚本式 `main()` + `check()`；详见 `phase0_test_baseline.md` |
| 文档 | `research/agent_upgrade_v5/`、`docs/` | 本批次新增 `phase0_v2/`（8 报告 + G0 + 任务板 + 批次记录）、`progress/`（8 台账） |
| 产物 | `output/<sample>/`、`output/cut_preview/` | `tooth_<fdi>.stl/.glb` + `manifest.json`；经 `/output/<path>` (`app.py:1233`) 伺服 |
| 配置 | `requirements.txt`、`.gitignore`、`run.py` 环境变量 | `RE0_ENTRY_URL`、`RE0_VLM_PORT/PYTHON/URL/AUTOSTART`、`RE0_OUTPUT_DIR` (`src/agent/io/audit.py:47`) |

## `src/agent/` 子目录（全量）

```
backends/ capabilities/ chat/ config/ context/ features/ io/ mcp_server/
rag/ retrieval/ router/ runtime/ skills/ tools/ v5/ vlm/
```

## 关键文件规模（本批次实测/代理精读）

| 文件 | 行数 | 备注 |
|---|---|---|
| `src/ui/teeth_viewer_web.html` | 4503 | 历史文档记 4478，+25 行为用户授权的 V5 按钮（`:1347-1370`） |
| `src/server/app.py` | 1338 | 历史文档记 1333，+5 行为 V5 蓝图注册（`:113-115`） |
| `src/server/v5_agent_api.py` | 343 | V5 蓝图 |
| `src/agent/runtime/service.py` | 471 | 历史记 428，+43 行为 V5 包装方法（`:434-471`） |
| `src/agent/context/store.py` | 483 | 含 `_CHAT_SCHEMA`（`:360-379`） |
| `src/agent/v5/agent_core.py` | 280 | V5Agent |
| `src/ui/v5/pages/workbench.html` | 502 | 主工作台 |
| `run.py` | 214 | 启动入口 |

## 文档基线漂移提示

历史 `phase0/`、`u0/`、`a1u3/` 报告均以 V4.3.1 快照（`main@9eda6dc`，TVW 4478 行 / app.py 1333 行 / service.py 428 行）为基线，其行号需分别 **+25 / +5 / +43** 才能对应当前代码。本批次报告全部使用**当前真实行号**，不沿用旧行号。

## 未知项

1. `output/` 真实产物数量（历史记 1300 PNG / 678 STL / 677 GLB / 312 JSON，合计 2994）本次未重新盘点 → UNKNOWN
2. `api/`、`configs/`、`frontend/` 三个空目录是否有历史用途 → UNKNOWN
3. `research/agent_upgrade_v431/` 内容未纳入本次审计 → UNKNOWN
