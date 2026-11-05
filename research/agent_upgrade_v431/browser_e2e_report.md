# V4.3.1 真实浏览器验收报告（最终）

- 验收日期：2026-11-05 13:29（本地时间）
- 浏览器：系统 Chrome（Playwright `channel=chrome`，headless，1440×1000）
- 服务：`http://127.0.0.1:8021`（`D:/RE.0/.venv`，`RE0_VLM_AUTOSTART=0`）
- 测试数据：`00OMSZGW_lower.obj`（19.69 MB / 180,225 顶点 / 359,917 面片）
- 最终代码：`fafad56f7b4ca9fe8b90bf67ff088d002f8ade7b`
- 截图目录：`research/agent_upgrade_v431/screenshots/`
- 机器可读结果：`research/agent_upgrade_v431/screenshots/browser_e2e.json`

---

## 1. 结论

| 核心断言 | 结果 |
|---|---|
| 专业版打开/切换 | PASS |
| 上传后文件卡与真实操作入口 | PASS |
| 牙齿分割 → 4 步计划 → 等待确认 | PASS |
| 确认执行 → 后台执行 | PASS |
| 任务完成（4/4） | PASS |
| 14 颗牙结果 | PASS |
| 3D 查看器加载真实结果 | PASS |
| QC 面板真实四态 | PASS |
| 刷新后任务历史 | PASS |
| 任务详情（样本/QC 按钮） | PASS |
| 控制台/Network | 仅 favicon 404；无失败业务请求 |

任务与产物：

```
task_id   = task_20261105_132920_5d9f3dfc
sample_id = 00OMSZGW_v431_20261105_132922
output    = D:\RE.0\output\00OMSZGW_v431_20261105_132922
jaw/mode  = lower / cut
manifest  = success
teeth     = 14（31-37, 41-47）
QC        = WARNING（agent/reports 未导出，可选）
```

---

## 2. 操作序列与截图

| 步骤 | 操作 | 截图 | 观察 |
|---|---|---|---|
| 1 | 打开 `/viewer?mode=auto` | `01_viewer.png` | 自动模式，3D 视口就绪 |
| 2 | 点击"专业版" | `02_professional_mode.png` | 专业版欢迎、身份/能力概况 |
| 3 | 选择 OBJ | `03_file_card.png` | 文件卡：19.69 MB / 180,225 顶点 / 359,917 面片；按钮：牙齿分割、检查后分割、模型检查、在 3D 中查看；QC 项显示"需要先完成一次分割" |
| 4 | 点击"牙齿分割" | `04_plan_waiting_confirmation.png` | 4 步计划；"等待你确认后执行"；确认/取消 |
| 5 | 点击"确认执行" | `05_running.png` | 任务"执行中"，步骤来自后端轮询 |
| 6 | 等待完成 | `06_completed.png` | 4/4；14 颗牙；manifest=success；QC WARNING；输出目录 |
| 7 | 点击"在 3D 查看器加载" | `07_3d_viewer.png` | 右侧加载彩色单牙网格（真实 GLB） |
| 8 | 点击"查看 QC 报告" | `08_qc_report.png` | 整体 WARNING；result PASS；output 仅 reports WARNING；task PASS |
| 9 | 刷新页面 → 手动 → 任务历史 | `09_task_history.png` | 历史完整展开，含 succeeded / interrupted / needs_review |
| 10 | 点击当前任务"详情" | `10_task_detail.png` | 目标、4 步状态、样本 ID、QC 按钮 |

截图均为真实浏览器渲染，未拼接/模拟。

---

## 3. 刷新后任务历史

- 页面刷新后，聊天卡片不恢复（属当前设计）；
- 手动模式 → 历史任务 → 刷新，能查到刚才的任务；
- 任务列表包含本次 `succeeded`，也包含重启专项的 `interrupted` 记录；
- 点击任务行可展开详情，显示 `样本：00OMSZGW_v431_...` 与 QC 入口。

这验证了"任务状态持久化 + 前端可追溯"，而不是只依赖聊天窗口。

---

## 4. 网络与控制台

```json
{
  "console_errors": [
    "console: Failed to load resource: the server responded with a status of 404 (NOT FOUND)"
  ],
  "failed_requests": []
}
```

- 404 为 `favicon.ico`；
- 无未捕获 `pageerror`；
- `/api/files`、`/agent/v3/chat`、`/api/tasks/*`、`/api/qc/*` 均成功；
- 无无限 loading，任务终态可达。

---

## 5. 环境限制与风险

1. **CDN 依赖**：Three.js 从 unpkg 加载；代理阻断时页面模块不执行。本次用 `--no-proxy-server` 绕过，产品侧建议 V5 本地化。
2. **Headless**：系统 Chrome headless；未做有头手工点验与 Edge/Firefox。
3. **单样本**：仅 `00OMSZGW_lower.obj`；未在浏览器覆盖上颌、损坏文件、无标注分支（后两者由 HTTP/单元覆盖）。
4. **刷新恢复范围**：任务历史可恢复；聊天卡片不恢复（V5 需求）。

---

## 6. 复现方式

```bash
# 1) 启动服务（正确解释器）
D:/RE.0/.venv/Scripts/python.exe -c "import sys; sys.path.insert(0,'D:/RE.0'); sys.path.insert(0,'D:/RE.0/src'); from server.app import create_app; create_app().run(host='127.0.0.1', port=8021, threaded=True)"

# 2) 浏览器验收（Playwright harness，不进入仓库）
cd <playwright-harness>
RE0_BASE=http://127.0.0.1:8021 node browser_e2e.js
```

截图与 `browser_e2e.json` 为本轮证据；harness 脚本位于临时目录，不提交。
