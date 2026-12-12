# PHASE 1 — 启动链路与默认入口事实报告

> 方法：真实启动当前工作区服务（`127.0.0.1:8011`）+ HTTP 探测 + 源码追踪
> 结论：**V5 页面与静态资源已具备，但 Flask 根路径 `/` 尚未接管为 UI；V4 仅 `/viewer` 可达，缺少显式 `/v4` 回退入口与 `/health`。**

---

## 1. 实际启动链路

```
run.py
 ├─ _check_runtime()：依赖检查，必要时 exec 到 .venv
 ├─ from server.app import create_app, get_model
 ├─ 预加载上下颌模型（run.py）
 ├─ start_vlm_service()（可选，失败降级）
 ├─ create_app()（src/server/app.py）
 └─ app.run(host=0.0.0.0, port=8000)
      ├─ Flask app（static_folder=None）
      ├─ GET /                  → JSON {"status":"ok", ...}
      ├─ GET /viewer            → src/ui/teeth_viewer_web.html（V4）
      ├─ GET /v5/、/v5/<path>   → send_from_directory(src/ui/v5)
      ├─ GET /api/v5/*          → v5_agent_api Blueprint
      ├─ GET /output/<path>     → OUTPUT_DIR
      └─ GET /api/samples、/api/qc、/api/tasks 等 → 旧/新业务接口
```

关键源码：

- `run.py:74-79`：默认 `RE0_ENTRY_URL = http://localhost:8000/v5/pages/overview.html`（未提交改动）。
- `src/server/app.py:902-905`：`GET /` 返回 JSON，不是 UI。
- `src/server/app.py:908-914`：`GET /viewer` 返回 V4 HTML。
- `src/server/v5_agent_api.py:575-583`：`/v5/` 与 `/v5/<path>` 静态伺服。
- `src/server/app.py:1130-1151`：`/api/samples` 扫描 `OUTPUT_DIR`。
- `src/server/app.py:1391-1394`：`/output/<path>` 静态产物。
- `src/agent/context/store.py:82-85`：任务 DB 固定为 `<root>/output/agent/agent_context.db`。
- `src/utils/paths.py:62`：`OUTPUT_DIR = ROOT_DIR/output`。

## 2. 真实探测结果（8011，当前工作区）

| 路径 | 状态 | 结果 |
|---|---|---|
| `/` | 200 | JSON `{"status":"ok","message":"Teeth Segmentation Server"}`（54 B） |
| `/health` | 404 | 无独立健康端点 |
| `/v5/` | 200 | V5 入口门户 |
| `/v5/pages/overview.html` | 200 | V5 默认工作台总览 |
| `/viewer` | 200 | V4 查看器（156 KB HTML） |
| `/v4` | 404 | 无显式 V4 回退入口 |
| `/api/v5/health` | 200 | 六层健康 JSON |
| `/api/v5/stats` | 200 | 真实统计 |
| `/api/samples` | 200 | 真实病例 |
| `/api/tasks?limit=1` | 200 | 真实任务 |

## 3. 五个关键问题的答案

1. **主仓启动后实际进入什么 UI？**
   `run.py` 会在 1.5s 后打开 `http://localhost:8000/v5/pages/overview.html`，即 **V5 overview**。但 Flask 根 `/` 仍是 JSON，用户手工访问 `http://localhost:8000` 看不到 UI。

2. **集成工作树启动后实际进入什么 UI？**
   `D:\RE.0_v5_integration` 的 `run.py`（HEAD `5d4fa76`）仍指向 `/v5/pages/workbench.html`；该工作树不是主仓最新 UI，本任务不作为权威入口。

3. **默认入口是否仍指向 V4？**
   不是。`run.py` 已指向 V5 overview；但 `/` 未接管，V4 无显式别名，回退语义不清晰。

4. **V5 是否独立存在但未接管默认入口？**
   是。V5 通过 `/v5/` 完整可用，但 `/` 没有重定向到 V5；默认接管只发生在 `run.py` 打开浏览器的 URL 上，不是服务层默认入口。

5. **是否存在 V4/V5 资源混用？**
   未发现。V5 只引用 `/v5/**` 自有资源与本地 `vendor/three`；V4 使用自己的 HTML + CDN three.js + `/api/*`。V4 HTML 内有一个指向 `/v5/pages/workbench.html` 的切换按钮，但无共享 CSS/JS。

6. **实际用户启动方式？**
   `python run.py`（自动切到项目 `.venv`）→ `http://localhost:8000/v5/pages/overview.html`；也可手工访问 `/v5/`、`/viewer`。

## 4. 结论与接管方案

必须补齐三件事，才能称为“默认入口真正接管”：

1. `GET /` → 302 到 V5 overview（默认），并支持 `RE0_DEFAULT_UI=v4` 回退；
2. 新增 `GET /v4` → 与 `/viewer` 相同的 V4 HTML，形成显式回退入口；
3. 新增 `GET /health` → 保留原 `/` 的 JSON 健康信息，并附加 `ui_version / default_entry / v4_fallback`；
4. `run.py` 默认 URL 改为 `http://localhost:8000/`，启动日志打印 UI 版本；
5. V5 设置页入口说明更新为 `/`（V5）与 `/v4`（V4）。

同时，Phase 2 必须先解决测试数据隔离，避免在验收中继续向正式 `output/agent/agent_context.db` 写入任务。
