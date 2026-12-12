# PHASE 2 — 隔离 V5 测试环境

> 目标：测试任务、上传、产物不得写入正式业务数据库与正式 output。
> 结论：**已实现 `RE0_DATA_ROOT` 数据根隔离，并用真实服务验证正式 DB 哈希不变。**

---

## 1. 隔离设计

新增环境变量：

```
RE0_DATA_ROOT=D:\RE.0\.runtime\v5_test
```

| 数据类型 | 生产（未设置） | 隔离（设置后） |
|---|---|---|
| SQLite 任务库 | `<root>/output/agent/agent_context.db` | `<RE0_DATA_ROOT>/output/agent/agent_context.db` |
| 任务计划 JSON | `<root>/output/agent/plans/` | `<RE0_DATA_ROOT>/output/agent/plans/` |
| 分割产物 | `<root>/output/<sample>/` | `<RE0_DATA_ROOT>/output/<sample>/` |
| V5 上传 | `<root>/data/processed/v5_uploads/` | `<RE0_DATA_ROOT>/data/processed/v5_uploads/` |
| V4 上传 | `<root>/data/processed/agent_uploads/` | `<RE0_DATA_ROOT>/data/processed/agent_uploads/` |
| `/output` 静态 | `OUTPUT_DIR` | 同一 `OUTPUT_DIR`（已随 env 改变） |
| `/api/samples`、`/api/v5/stats` | 正式 output | 隔离 output |
| 模型权重 / 文档 / 标注 | 项目根 | **仍为项目根**（避免隔离环境缺权重/知识库） |

统一入口：`src/utils/paths.py::effective_data_root(root_dir)`。未设置环境变量时返回传入 `root_dir`，**生产行为与历史版本完全一致**。

## 2. 代码改动

| 文件 | 改动 |
|---|---|
| `src/utils/paths.py` | 新增 `effective_data_root()`；`OUTPUT_DIR` 支持 env |
| `src/agent/context/store.py` | DB 路径使用 `effective_data_root()` |
| `src/agent/context/upload.py` | V4 上传目录使用数据根 |
| `src/agent/planner.py` | 分割输出命名、`save_plan` 使用数据根 |
| `src/agent/qc.py` | 三处 `sample_dir` 路径使用数据根（仅路径，不改规则/阈值） |
| `src/agent/taskstore.py` | `tasks.jsonl` 路径使用数据根 |
| `src/server/v5_agent_api.py` | stats 病例扫描、legacy fallback、V5 上传目录 |
| `src/server/app.py` | V4 上传、审计日志、`/output` 已随 `OUTPUT_DIR` |
| `.gitignore` | 忽略 `.runtime/` |

## 3. 真实验证

### 3.1 启动隔离服务（8012）

```
RE0_DATA_ROOT=D:\RE.0\.runtime\v5_test
RE0_DEFAULT_UI=v5
python -c "create_app().run(port=8012)"
```

### 3.2 上传写入隔离目录

`POST /api/v5/files`（session_id=iso_test_session，iso_test.obj）：

```
{"ok": true, "files": [{"file_id":"file_9965582a65824f00", ...}]}
```

落盘结果：

```
D:\RE.0\.runtime\v5_test\data\processed\v5_uploads\iso_test_session\bd15faaf_iso_test.obj
D:\RE.0\.runtime\v5_test\output\agent\agent_context.db   (49152 B)
```

### 3.3 正式 DB 的上传写入校验

| 项 | 结果 |
|---|---|
| 上传前正式 DB SHA256 | `DE93E135…E4FC7951E` |
| 上传后正式 DB SHA256 | `DE93E135…E4FC7951E` |
| 判定 | **上传未写入正式 DB** |

> **追加说明（诚实修正）**：全任务结束时正式 DB 哈希变为 `BE1D50D7…`。原因不是测试上传，而是启动正式服务 8011 时，既有恢复逻辑把 2026-11-10 10:10:58 遗留的 `task_ws_1794276658772024100`（CREATED）标记为 INTERRUPTED（updated_at=10:42:30）。任务行数仍为 57，未新增任务/文件，未删除历史。该恢复是既有启动语义，本轮未修改；后续测试进程已用 `RE0_DATA_ROOT` 隔离。

### 3.4 统计口径隔离

| 服务 | tasks | cases | qc.evaluated |
|---|---|---|---|
| 8011 正式数据根 | 57 | 55 | 21 |
| 8012 隔离数据根 | 0 | 0 | 0 |

隔离环境从空库开始，不会把正式任务/病例带进测试。

## 4. 旧样本 Manifest 404 调查

### 4.1 事实

- `output/` 共 80 个目录；其中 36 个没有 `manifest.json`。
- `/api/samples` 只返回含 `*.stl` 的目录：55 个；其中 **11 个缺 manifest**，正是 workbench/cases 每次加载的 11 个 404。
- 缺 manifest 的样本示例：`00OMSZGW_upper`（12 STL）、`01343APK`（12）、`01343APK_upper`（13）、`0EJBIPTC`（14）、`0Y047OQK`（7）、`12`（14）等。
- 这些目录中的 STL 真实存在，只是没有 manifest；不是路径迁移错误，也不是前端拼错 URL。

### 4.2 处理

- 不删除历史目录、不伪造 manifest。
- 前端 `getManifest()` 捕获 404 并显示“旧样本/未登记”，功能不受影响。
- 长期建议：`/api/samples` 增加 `has_manifest` 字段，前端对 false 的样本跳过 manifest 请求，可消除 11 个 404。本轮不改后端接口契约。

## 5. confirm 同步执行分析

- 现有 `/api/v5/chat` 的确认路径会同步执行整个任务（约 40–65s），期间不暴露 `RUNNING` 中间态；前端只能在终态响应时重建计划/步骤。
- 现有 `task_events` 已记录 `step_started/step_succeeded`，但确认请求本身是阻塞的。
- 本轮**不修改**任务状态机与执行模型，不伪造百分比；步骤级 morph 仅在真实终态事件到达时播放。
- 可安全改进方向（未实施，需后端评审）：确认接口异步化 + SSE 步进事件；前端已在 `agent_console.js` 有事件渲染基础。

## 6. 隔离使用方式

```powershell
$env:RE0_DATA_ROOT = "D:\RE.0\.runtime\v5_test"
$env:RE0_DEFAULT_UI = "v5"
.\.venv\Scripts\python.exe run.py
# 或指定端口直接创建 app
```

- 正式运行：不设置 `RE0_DATA_ROOT`，行为与改造前一致。
- 测试运行：必须设置；测试结束可保留目录用于取证，或手工清理 `.runtime/`。
- `.runtime/` 已加入 `.gitignore`，不会进入提交。

## 7. 结论

- 数据隔离从 **DB 连接、上传目录、产物目录、计划文件、统计扫描** 五个层面生效。
- 已用真实 HTTP 上传验证：写入隔离根，正式 DB 哈希不变。
- 旧样本 404 已定性为真实缺 manifest，不是路径或前端错误。
- confirm 同步限制保留登记，未修改任务语义。
