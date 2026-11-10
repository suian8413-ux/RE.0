# PHASE 0 — 现场保护与执行基线

> 任务：RE0-V5-FULL-AUTONOMOUS-ACTIVATION-001
> 日期：2026-11-10
> 原则：先保护、再接管；不改医学算法、QC 规则、授权内核与任务状态机。

---

## 1. Git 现场

| 项 | 值 |
|---|---|
| 主仓 | `D:\RE.0` |
| 分支 | `feature/v5-ui-morphicons-001` |
| HEAD | `8a37d9cf5443ce17dda0d5343fa2cca37bb433ff` |
| `474b780` | 存在（并行现场快照，491 文件） |
| `8a37d9c` | 存在（Morphicons 生产集成） |
| main | `ccbb13e`，未合并 |
| V5 集成工作树 | `D:\RE.0_v5_integration` @ `5d4fa76`（`feature/v5-integration`，另有测试产物未提交；本任务不触碰） |
| 当前监听服务 | 仅 `127.0.0.1:8765`（Morphicons Playground）；8000 无服务 |

## 2. 未提交现场归属

### 2.1 并行 Agent（高彩批次）

`app.css`（总览/悬浮 Agent 卡样式）、`charts.js`（零值不画柱）、`v5_agent_api.py`（stats.failed）、`run.py`（默认入口 overview）、`overview.html`（新总览页）、`ui_design_spec.md`、`page_completion.md`、高彩截图、`stress.html`、`v43_flask.log`。

### 2.2 前序 UI 收尾（本线，未提交）

`index.html`、`agent_console.js`、`shell.js`、`artifacts/settings/cases/segment/tasks/workbench.html`、`app.css` 末尾 375px 块、`character.css`、`components.css`、`ui.js`、`store.js`、`character_page.js`、`viewer/qc` 下拉宽度、`overview.html` 增量、`viewer.css` 删除、`tests/test_ui_finalization.mjs`、`docs/ui/**`。

### 2.3 只读/历史产物

`.workbuddy/`、`.zcode/`、`docs/notes/*.log`、`docs/ui/morphicons/**`、`docs/ui/V5_UI_*.md`。

## 3. 关键文件哈希基线

| 文件 | SHA256 | 大小 |
|---|---|---|
| `run.py` | `1C99AC7C…8DC039A0` | 7902 |
| `src/server/app.py` | `3AA4DCD4…EA5B51D` | 65349 |
| `src/server/v5_agent_api.py` | `F5790832…BB538BED` | 26606 |
| `src/utils/paths.py` | `A82B504C…E12317A` | 4474 |
| `src/agent/context/store.py` | `7EA01379…6590842` | 23989 |
| `src/agent/context/upload.py` | `30D78EA7…A3B1319` | 4605 |
| `src/agent/planner.py` | `8C0CB486…C13E4EB7` | 17921 |
| `src/agent/qc.py` | `675E59E0…84F95C732` | 10256 |
| `src/agent/taskstore.py` | `F8DD253D…46CB8A60` | 3880 |
| `src/agent/runtime/service.py` | `70E371DA…37FF5F` | 22775 |
| `src/ui/v5/index.html` | `45ADDD55…AF70A95A` | 7433 |
| `src/ui/v5/pages/overview.html` | `5C3C5AC1…510519CE5` | 14328 |
| `src/ui/v5/js/shell.js` | `AD666264…9570C53079` | 7624 |
| `src/ui/v5/pages/settings.html` | `550561FA…42EF32FA` | 14284 |
| `output/agent/agent_context.db` | `DE93E135…E4FC7951E` | 675840 |

## 4. 数据现场

| 项 | 值 |
|---|---|
| 任务 DB | `output/agent/agent_context.db` |
| 任务状态 | COMPLETED 26 / WAITING_FOR_CONFIRMATION 13 / FAILED 10 / INTERRUPTED 7 / CREATED 1（合计 57） |
| output 病例目录 | 80 |
| `data/processed` 目录 | 9 |
| `data/processed/agent_uploads` | 25 |
| `data/processed/v5_uploads` | 11 |
| 上传路径（V5） | `<root>/data/processed/v5_uploads/...` |
| 产物路径 | `<root>/output/<sample_id>` |
| 计划文件 | `<root>/output/agent/plans/*.json` |

## 5. 当前启动链路（初勘）

```
run.py
 └─ URL = http://localhost:8000/v5/pages/overview.html（未提交改动）
 └─ from server.app import create_app, get_model
 └─ app.run(0.0.0.0:8000)
      └─ Flask app（static_folder=None）
           ├─ GET /                → JSON 健康（当前）
           ├─ GET /viewer          → src/ui/teeth_viewer_web.html（V4）
           ├─ /api/v5/*            → v5_agent_api Blueprint
           ├─ /v5/, /v5/<path>     → send_from_directory(src/ui/v5)
           └─ /output/<path>       → OUTPUT_DIR 静态
```

**初判**：默认启动实际打开 V5 overview，但 Flask 根路径 `/` 仍返回 JSON，不是 UI；V5 尚未在服务层接管默认入口。本任务将实现 `/` → V5，并保留 `/v4`。

## 6. 本任务允许修改范围

| 范围 | 允许 |
|---|---|
| `run.py` | 默认 URL、启动日志、版本标识 |
| `src/server/app.py` | `/` 默认入口、`/health`、`/v4` 回退、数据根/上传路径 |
| `src/server/v5_agent_api.py` | 健康检查 UI 信息、stats 数据根、V5 上传路径 |
| `src/utils/paths.py` | `RE0_DATA_ROOT` 数据根覆盖 |
| `src/agent/context/store.py`、`upload.py`、`planner.py`、`taskstore.py`、`qc.py`（仅路径解析） | 数据根隔离 |
| `src/ui/v5/**` | 版本标识、入口链接、非阻塞 UI 修复 |
| `tests/**` | 新增激活/隔离/回退测试 |
| `docs/ui/activation/**` | 本任务交付物 |

**禁止**：医学算法、QC 阈值、授权内核、任务状态机、删除 V4、删除历史数据、push/部署/合并 main。

## 7. 执行计划（不等待确认）

1. Phase 1：完成启动链路与入口事实报告。
2. Phase 2：加入 `RE0_DATA_ROOT` 测试隔离，验证不写正式 DB。
3. Phase 3：隔离环境启动 V5，13 页浏览器验收。
4. Phase 4：实现 `/` → V5、`/v4` 回退、版本与健康标识；演练回滚。
5. Phase 5：全量回归。
6. Phase 6：精确提交（混合文件按 hunk 处理，无法拆分的保留）。
7. Phase 7：最终交付文档与裁定。
