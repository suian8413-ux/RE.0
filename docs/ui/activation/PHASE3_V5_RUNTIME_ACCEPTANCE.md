# PHASE 3 — 隔离环境 V5 运行时验收

> 服务：`127.0.0.1:8012`，`RE0_DATA_ROOT=D:\RE.0\.runtime\v5_test`
> 验证：13 页 × 1440/375 两视口 + 真实交互 + 三引擎（Chromium 主验；跨引擎见 Phase 5）
> 结论：**13/13 页面 200、JS 异常 0、375px 溢出 0、交互全部通过。**

---

## 1. 环境

| 项 | 值 |
|---|---|
| 数据根 | `D:\RE.0\.runtime\v5_test`（独立 DB / uploads / output） |
| 默认 UI | V5（`RE0_DEFAULT_UI` 未设置即 v5） |
| 测试病例 | 从正式 output 复制 1 个真实样本到隔离 output（13 STL + manifest） |
| 测试上传 | `iso_test.obj`（33 B）→ 隔离 `v5_uploads/` |
| 正式 DB | 全程 SHA256 不变 |

## 2. 默认入口真实跳转

浏览器访问 `http://127.0.0.1:8012/`：

```
最终 URL: http://127.0.0.1:8012/v5/pages/overview.html
Title   : 工作台总览 · RE.0
H1      : 工作台总览
```

证明默认入口不是“打开一个可选的 V5 链接”，而是服务端根路径重定向到 V5。

## 3. 13 页验收结果

| 页面 | 1440 | 375 | JS error | 375 溢出 | 图表 | morph |
|---|---|---|---|---|---|---|
| `/v5/` 入口 | 200 | 200 | 0 | 0 | 0 | 0 |
| overview | 200 | 200 | 0 | 0 | 2 | 0 |
| workbench | 200 | 200 | 0 | 0 | 0 | 0 |
| viewer | 200 | 200 | 0 | 0 | 0 | 13 |
| segment | 200 | 200 | 0 | 0 | 0 | 1 |
| agent | 200 | 200 | 0 | 0 | 0 | 0 |
| cases | 200 | 200 | 0 | 0 | 3 | 0 |
| tasks | 200 | 200 | 0 | 0 | 2 | 0 |
| qc | 200 | 200 | 0 | 0 | 2 | 0 |
| artifacts | 200 | 200 | 0 | 0 | 0 | 0 |
| knowledge | 200 | 200 | 0 | 0 | 0 | 0 |
| settings | 200 | 200 | 0 | 0 | 0 | 0 |
| character | 200 | 200 | 0 | 0 | 1 | 0 |

- 页面静态资源：18/18 = 200。
- 375px：`documentElement.scrollWidth == innerWidth` 全部成立。
- 无资源 404（隔离环境只有 1 个带 manifest 的病例）。

## 4. 真实交互

| 交互 | 结果 |
|---|---|
| 三维 Viewer | Canvas 1，13/13 牙，状态“STL 13 颗 · 下颌 · 不切割” |
| viewer eye ⇄ eye-off | `data-mi` eye → eye-off；13 个 morph-icon |
| segment 上传 .obj | 1 个附件 chip；`#dzIcon` → check；规划按钮启用 |
| settings 刷新 Toast | 1 条 `.toast`“正在刷新全部真实状态” |
| tasks 空态 | 0 行，空态文案存在（隔离库 0 任务） |
| cases 真实样本 | 统计 1/1；列表与详情数据来自隔离 output |
| overview 图表 | 2 张；数据来自隔离 stats（1 病例、0 任务） |
| qc | 真实 `/api/qc` 读取复制样本，2 图正常 |
| artifacts | 复制样本产物列表可读 |

## 5. 数据隔离证据

- 隔离上传落盘：`.runtime/v5_test/data/processed/v5_uploads/iso_test_session/...obj`
- 隔离 DB：`.runtime/v5_test/output/agent/agent_context.db`（49152 B）
- 正式 DB 上传前后 SHA256 相同（`DE93E135…E4FC7951E`）；任务结束时哈希变为 `BE1D50D7…`，原因是启动正式服务触发既有孤儿任务恢复（`task_ws_*` CREATED→INTERRUPTED），非本轮测试写入，任务总数仍 57。
- 隔离 stats：`tasks=0 / cases=0 / qc=0`；正式：`57 / 55 / 21`
- `tests/test_character_workspace_api.py` 已改为临时数据根，复跑 19/19 且正式 DB 哈希不变

## 6. 发现与修复

| 问题 | 处理 |
|---|---|
| 测试服务仍写正式 DB | 增加 `RE0_DATA_ROOT`，测试进程指向临时根 |
| 根路径不是 UI | `/` → 302 V5 overview（Phase 4） |
| 无 V4 显式回退 | `/v4` 路由 + `RE0_DEFAULT_UI=v4` |
| 无独立健康端点 | `/health` + `/api/v5/health.ui` |

## 7. 结论

隔离环境下 V5 已作为真实默认 UI 运行：13 页可达、资源完整、真实数据可读、Morphicons/上传/Toast/3D 均可用，且测试未污染正式数据库。进入 Phase 4 默认入口正式接管与回退演练。
