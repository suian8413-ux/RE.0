# PHASE 4 — V5 默认入口正式接管

> 目标：`/` 真正进入 V5；V4 保留显式回退；版本可识别；可一键回退。
> 结论：**已接管**。`/` → 302 `/v5/pages/overview.html`；`/v4` 与 `/viewer` 均可回退；`RE0_DEFAULT_UI=v4` 可整体切换。

---

## 1. 实现

### 1.1 服务端路由（`src/server/app.py`）

| 路由 | 行为 |
|---|---|
| `GET /` | 默认 302 → `/v5/pages/overview.html`；`RE0_DEFAULT_UI=v4` 时 302 → `/v4` |
| `GET /health` | 保留原 `/` 的 JSON 健康信息，并附加 `ui` 版本对象 |
| `GET /v4` | V4 查看器（`src/ui/teeth_viewer_web.html`） |
| `GET /viewer` | 原 V4 路由保留，与 `/v4` 同一页面 |
| `GET /v5/`、`/v5/<path>` | V5 静态资源（不变） |
| `GET /api/v5/health` | 原有六层健康 + `ui` 版本对象 |

### 1.2 UI 版本判定（`src/server/ui_switch.py`）

```python
def default_ui():  # RE0_DEFAULT_UI=v4/legacy/old → v4，其余 → v5
def ui_info():     # default/version/v5_entry/v4_fallback/switch_env
```

- 判定在**每次请求时**读取环境变量，因此同一进程内可即时切换，无需重新部署。
- 生产默认不设置变量 → V5。

### 1.3 启动脚本（`run.py`）

- 默认打开地址改为 `http://localhost:8000/`（由服务端 302 到 V5）。
- 启动日志新增：

```
UI 默认版本: V5（入口 /v5/pages/overview.html）
V4 回退入口: /v4（或 /viewer）
回退开关  : RE0_DEFAULT_UI=v4
工作站地址: http://localhost:8000/
```

### 1.4 页面版本标识

- V5 侧栏：`v5.0 · 单机工作区`。
- 设置页“入口与兼容”列出：
  - `/ → V5 工作台总览`
  - `/v5/pages/overview.html`
  - `/v4 · /viewer`（V4 遗留）
  - `/health`（健康 JSON）
- `/health` 与 `/api/v5/health` 返回 `ui.default/version/v4_fallback`。

## 2. 实测

### 2.1 默认入口

| 服务 | 环境 | `/` 结果 |
|---|---|---|
| 8011 | 正式数据根、未设置 UI 变量 | `302 → /v5/pages/overview.html` |
| 8012 | 隔离数据根、v5 | `302 → /v5/pages/overview.html` |
| 8013 | 隔离数据根、`RE0_DEFAULT_UI=v4` | `302 → /v4` |

浏览器实际访问 8012 `/`：最终 URL `http://127.0.0.1:8012/v5/pages/overview.html`，标题“工作台总览 · RE.0”。

### 2.2 V4 回退

浏览器访问 8013 `/`：

```
URL   : http://127.0.0.1:8013/v4
Title : 牙齿 3D 可视化
V4→V5 切换按钮: 存在
JS error: 0
```

`/viewer` 与 `/v4` 均 200；V5 `/v5/` 在 v4 模式下仍可访问（便于对比/迁移）。

### 2.3 同进程回退演练（Flask test client）

| 设置 | `/` | 说明 |
|---|---|---|
| `RE0_DEFAULT_UI=v5` | `302 /v5/pages/overview.html` | V5 默认 |
| `RE0_DEFAULT_UI=v4` | `302 /v4` | 回退 |
| 移除变量 | `302 /v5/pages/overview.html` | 恢复默认 |

`/health` 的 `ui.version` 随之在 `5.0` / `4.x-legacy` 间切换。

### 2.4 资源隔离

- V5：仅引用 `/v5/css/*`、`/v5/js/*`、`/v5/vendor/three/*`。
- V4：`src/ui/teeth_viewer_web.html` 自带样式与 CDN three.js，引用 `/api/*`、`/output/*`。
- 无共享 CSS/JS；V4 页面内仅有一个指向 V5 的显式切换链接。
- 结论：**未发生 V4/V5 静态资源混用**。

## 3. 回滚设计

### 3.1 快速回退（推荐）

```powershell
$env:RE0_DEFAULT_UI = "v4"
# 重启 run.py；或当前进程下一次请求即生效（判定按请求读取）
python run.py
```

- `/` → `/v4`
- V5 仍可通过 `/v5/` 访问
- 恢复：`Remove-Item Env:RE0_DEFAULT_UI` 或设为 `v5`，重启

### 3.2 手动直达

- V4：`http://localhost:8000/v4`（或 `/viewer`）
- V5：`http://localhost:8000/v5/pages/overview.html`

### 3.3 代码回滚点

- `src/server/ui_switch.py`（新增）
- `src/server/app.py` 的 `/`、`/health`、`/v4` 路由
- `run.py` 默认 URL 与启动日志
- 以上均为小 diff，可按文件回退。

### 3.4 恢复步骤

1. 设置 `RE0_DEFAULT_UI=v4`；
2. 重启服务；
3. 验证 `/` 302 `/v4`、V4 标题“牙齿 3D 可视化”；
4. 排查 V5；
5. 移除变量或设 `v5`，重启恢复。

演练已完成：v5 → v4 → 默认 v5，均返回预期 302/200。

## 4. 未改动

- 后端业务 API 语义、任务状态机、授权内核。
- V4 HTML 与其 CDN 依赖（仅保留路由）。
- V5 页面与 Morphicons 实现。

## 5. 结论

V5 已成为服务层默认 UI，V4 有显式 `/v4` 与一键环境变量回退，版本可在启动日志与健康检查中确认，回滚演练通过。
