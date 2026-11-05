# V4.3.1 真实浏览器验收报告

- 验收日期：2026-11-05 12:38（本地时间）
- 浏览器：系统 Chrome（Playwright `channel=chrome`，headless，1440×1000）
- 服务：`http://127.0.0.1:8021`（`D:/RE.0/.venv`，`RE0_VLM_AUTOSTART=0`）
- 测试数据：`00OMSZGW_lower.obj`（19.69 MB / 180,225 顶点 / 359,917 面片）
- 截图目录：`research/agent_upgrade_v431/screenshots/`
- 机器可读结果：`research/agent_upgrade_v431/screenshots/browser_e2e.json`

---

## 1. 验收结论

| 核心断言 | 结果 |
|---|---|
| 专业版可打开、可切换 | PASS |
| 上传后出现文件卡与真实操作入口 | PASS |
| 点击"牙齿分割"生成 4 步计划并等待确认 | PASS |
| 点击"确认执行"进入后台执行 | PASS |
| 任务完成（4/4 步 succeeded） | PASS |
| 3D 查看器加载真实分割结果 | PASS |
| QC 面板显示真实四态与检查项 | PASS |
| 页面无未捕获 JS 异常 | PASS（仅 favicon 404） |

任务与产物：

```
task_id   = task_20261105_123815_61ede371
sample_id = 00OMSZGW_v431_20261105_123826
output    = D:\RE.0\output\00OMSZGW_v431_20261105_123826
jaw/mode  = lower / cut
manifest  = success
teeth     = 14（31–37, 41–47）
QC        = WARNING（agent/reports 未导出，属可选产物）
```

---

## 2. 操作序列与截图

| 步骤 | 操作 | 截图 | 观察 |
|---|---|---|---|
| 1 | 打开 `/viewer?mode=auto` | `01_viewer.png` | 自动模式，聊天可见，3D 视口就绪 |
| 2 | 点击"专业版" | `02_professional_mode.png` | 专业版欢迎语、身份与能力概况 |
| 3 | 选择 `00OMSZGW_lower.obj` | `03_file_card.png` | 文件卡：19.69 MB / 180,225 顶点 / 359,917 面片 / 校验 valid；按钮：牙齿分割、检查后分割、模型检查、在 3D 中查看；QC 按钮显示"需要先完成一次分割" |
| 4 | 点击"牙齿分割" | `04_plan_waiting_confirmation.png` | 任务卡"等待确认"；4 步：判颌 / 分割 / manifest 核验 / QC；"等待你确认后执行"；确认/取消按钮 |
| 5 | 点击"确认执行" | `05_running.png` | 任务卡切换为"执行中"，进度来自后端轮询 |
| 6 | 等待任务 | `06_completed.png` | "已完成"，4/4；结果：14 颗牙、lower、cut、manifest=success、QC WARNING；输出目录完整可见 |
| 7 | 点击"在 3D 查看器加载" | `07_3d_viewer.png` | 右侧 3D 视口加载彩色单牙网格（真实 GLB） |
| 8 | 点击"查看 QC 报告" | `08_qc_report.png` | 切到手动模式并展开 QC：整体 WARNING；result 全 PASS；output 含 `agent/reports` WARNING；task 全 PASS |

截图均为真实浏览器渲染，未做后期拼接。

---

## 3. 网络与控制台

```json
{
  "console_errors": [
    "console: Failed to load resource: the server responded with a status of 404 (NOT FOUND)"
  ],
  "failed_requests": []
}
```

- 唯一的 404 是浏览器请求 `favicon.ico`，不影响功能。
- 无未捕获 `pageerror`。
- 无失败的业务请求（`/api/files`、`/agent/v3/chat`、`/api/tasks/*`、`/api/qc/*` 均成功）。

---

## 4. 验收中发现并已修复的显示问题

| 问题 | 现象 | 修复 |
|---|---|---|
| 任务卡结果被输入框遮挡 | 完成卡底部按钮不可见 | 卡片更新后等布局完成再滚动到底部（RAF + 120ms 二次） |
| QC 面板只显示第一行 | 折叠容器高度在异步数据前计算 | 数据渲染后重算 `maxHeight` 并滚动到面板 |
| 确认步骤显示内部报错 | 曾显示"请设置 confirm=True" | 改为"等待你确认后执行"，琥珀色而非错误红 |
| 欢迎语长期"加载中" | 异步回调改错元素 | 捕获 welcome 元素单独更新，失败时降级提示 |

---

## 5. 环境限制与遗留风险

1. **CDN 依赖**：前端通过 unpkg 加载 Three.js/TrackballControls。若浏览器代理阻断 unpkg，模块不会执行，聊天与 3D 都不可用。本次验收使用 `--no-proxy-server` 绕过本机代理；产品侧建议后续把 Three.js vendored 到本地静态目录（本轮未做，避免扩大改动面）。
2. **无头浏览器**：使用系统 Chrome headless；WebGL 由 ANGLE/D3D11 提供。本轮未在真实有头浏览器手工点验，但页面渲染与交互均为真实浏览器执行。
3. **单次样本**：仅用 `00OMSZGW_lower.obj` 做闭环；未覆盖上颌、无标注、损坏文件在浏览器中的完整分支（损坏文件已由 HTTP/单元测试覆盖）。
4. **并发/刷新恢复**：未做多标签页并发与刷新后任务卡恢复；任务数据已落库，可通过 `/api/tasks` 查询。

---

## 6. 复现方式

```bash
# 1) 启动测试服务（正确解释器，不自动拉起 4B）
D:/RE.0/.venv/Scripts/python.exe -c "import sys; sys.path.insert(0,'D:/RE.0'); sys.path.insert(0,'D:/RE.0/src'); from server.app import create_app; create_app().run(host='127.0.0.1', port=8021, threaded=True)"

# 2) 运行浏览器验收（Playwright + 系统 Chrome）
cd <playwright-harness>
RE0_BASE=http://127.0.0.1:8021 node browser_e2e.js
```

> 浏览器脚本位于临时验收环境（不进入仓库）；仓库内保留截图与 `browser_e2e.json` 作为证据。
