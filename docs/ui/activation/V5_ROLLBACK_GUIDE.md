# V5 回退指南（V4 保留方案）

> 适用：`feature/v5-ui-morphicons-001`，代码 HEAD `0fd9dda`
> 原则：V5 默认、V4 可回退；回退不删除数据、不改医学算法、不需要数据库迁移。

---

## 1. 当前入口

| 入口 | 地址 | 说明 |
|---|---|---|
| V5 默认 | `/` → `/v5/pages/overview.html` | 正常启动进入 |
| V5 门户 | `/v5/` | 8 入口卡 |
| V4 回退 | `/v4` | 与 `/viewer` 同一 V4 HTML |
| 旧路由 | `/viewer` | 兼容保留 |
| 健康 | `/health`、`/api/v5/health` | 含 `ui.default` |

## 2. 最快回退（推荐，1 分钟）

### 2.1 停止当前服务

在运行 `run.py` 的终端按 `Ctrl+C`。

### 2.2 设置回退开关并重启

```powershell
cd D:\RE.0
$env:RE0_DEFAULT_UI = "v4"
.\.venv\Scripts\python.exe run.py
```

预期：

- 启动日志：`UI 默认版本: V4`
- 浏览器 `/` → `/v4`
- `http://localhost:8000/v4` 显示“牙齿 3D 可视化”
- `http://localhost:8000/v5/` 仍可访问（便于排查）

### 2.3 验证

```powershell
curl.exe -s -o NUL -w "%{http_code} %{redirect_url}`n" http://localhost:8000/
# 期望 302 .../v4
```

## 3. 临时直达（不改配置）

- V4：`http://localhost:8000/v4`
- V4 旧路由：`http://localhost:8000/viewer`
- V5：`http://localhost:8000/v5/pages/overview.html`

## 4. 恢复 V5

```powershell
Remove-Item Env:RE0_DEFAULT_UI -ErrorAction SilentlyContinue
# 或 $env:RE0_DEFAULT_UI = "v5"
.\.venv\Scripts\python.exe run.py
```

验证：

```powershell
curl.exe -s -o NUL -w "%{http_code} %{redirect_url}`n" http://localhost:8000/
# 期望 302 .../v5/pages/overview.html
```

## 5. 健康检查确认

```powershell
Invoke-RestMethod http://localhost:8000/health | ConvertTo-Json -Depth 4
# ui.default = v5 / v4
# ui.version = 5.0 / 4.x-legacy
```

## 6. 代码级回退（仅在需要撤销默认接管时）

```powershell
# 查看提交
git log --oneline -5

# 撤销“默认入口接管 + 数据隔离”整个提交（保留 V5 UI 收尾提交）
git revert 5ddeb98
```

注意：

- 该提交同时包含 `RE0_DATA_ROOT` 隔离与 `/v4`、`/health`。撤销后 `/` 回到 JSON 健康响应，V4 仍可用 `/viewer`。
- 不建议回退 `9ae6369`（UI 收尾）与 `5bd865d`（并行总览基础），否则 V5 页面会缺文件/样式。
- 回退前建议 `git status` 确认工作区无未提交的他人成果；不要使用 `git reset --hard` / `git clean`。

## 7. 数据安全

- V4 与 V5 共用同一后端 API 与数据目录，回退不涉及 DB 迁移。
- 不删除 `output/`、`data/processed/`、`output/agent/agent_context.db`。
- 测试隔离使用 `RE0_DATA_ROOT`；正式运行不要设置该变量。
- `.runtime/` 可保留用于取证，或手工删除（已被 `.gitignore` 忽略）。

## 8. 已演练结果

| 步骤 | 结果 |
|---|---|
| V5 默认 `/` | 302 `/v5/pages/overview.html` |
| `RE0_DEFAULT_UI=v4` → `/` | 302 `/v4` |
| `/v4` 打开 | 200，标题“牙齿 3D 可视化” |
| v4 模式下 `/v5/` | 200 |
| 移除变量 → `/` | 302 V5 overview |
| 同进程切换 | v5→v4→v5 全部正确 |

## 9. 故障排查

| 现象 | 检查 |
|---|---|
| `/` 仍进入 V5 | 环境变量是否设置；是否重启了旧进程 |
| `/v4` 404 | 是否在旧提交；`src/ui/teeth_viewer_web.html` 是否存在 |
| V4 页面 3D 空白 | V4 使用 CDN three.js，需外网；V5 使用本地 vendor |
| V5 页面样式缺失 | 确认 `app.css`/`overview.html` 已随 `5bd865d`、`9ae6369` 提交/存在 |
| 测试写入正式 DB | 确认启动前设置 `RE0_DATA_ROOT` |
