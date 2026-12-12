# V5 激活 Git 变更记录

> 分支：`feature/v5-ui-morphicons-001`
> 代码交付 HEAD：`0fd9dda`
> 本地提交：6 个（未 push、未合并 main）

---

## 提交 1 — `5bd865d`

**chore(ui): 保存并行高彩批次基础（总览页/样式/失败日统计）**

| 文件 | 变更 |
|---|---|
| `src/ui/v5/pages/overview.html` | 新增（并行新建；V5 默认入口必需，整文件保留） |
| `src/ui/v5/css/app.css` | +32 行并行高彩样式块（仅 hunk 0） |
| `src/server/v5_agent_api.py` | +7/-1：`daily.failed` 聚合（仅并行 hunk） |

验证：13 页 200、charts 渲染、stats daily.failed 可用。

## 提交 2 — `9ae6369`

**fix(ui): V5 全站收尾（响应式 / Toast / 图标 / 统计卡）**

| 文件 | 变更 |
|---|---|
| `css/app.css` | 375px 窄屏加固块（本轮） |
| `css/character.css` | `min-width:0`、时间线断行 |
| `css/components.css` | 删除 `.v5-toast*` 重复样式 |
| `css/viewer.css` | 删除（零引用） |
| `index.html` | 高彩入口 8 卡 + 总览 CTA |
| `js/ui.js` | 弹窗关闭 SVG |
| `js/store.js` | 删除重复 Toast |
| `js/character_page.js` | Toast 统一 |
| `js/shell.js` | 浮层关闭 SVG、面包屑根链接 |
| `js/agent_console.js` | 附件 SVG、牙数 FDI 兜底 |
| `pages/*.html` | 统计卡、图标、下拉宽度、牙数兜底 |
| `tests/test_ui_finalization.mjs` | 新增 15 项守卫 |

验证：三引擎 78/78 200、375 溢出 0、Toast/弹窗/上传/Morph 通过；15/15 守卫。

## 提交 3 — `5ddeb98`

**feat(v5): 默认入口接管 V5、V4 回退与测试数据隔离**

| 文件 | 变更 |
|---|---|
| `src/server/ui_switch.py` | 新增版本/回退判定 |
| `src/server/app.py` | `/` → V5；`/v4`；`/health`；上传/审计数据根 |
| `src/server/v5_agent_api.py` | `ui` 版本、stats 数据根、上传数据根（仅本轮 hunk） |
| `run.py` | 默认 URL `/`；启动日志 UI 版本 |
| `src/utils/paths.py` | `RE0_DATA_ROOT` / `effective_data_root()` |
| `src/agent/context/store.py` | DB 数据根 |
| `src/agent/context/upload.py` | 上传数据根 |
| `src/agent/planner.py` | 输出/计划数据根 |
| `src/agent/qc.py` | QC 样本路径数据根（不改规则） |
| `src/agent/taskstore.py` | tasks.jsonl 数据根 |
| `tests/test_v5_activation.py` | 新增 16 项激活测试 |
| `tests/test_character_workspace_api.py` | 临时数据根 |
| `.gitignore` | `.runtime/` |
| `docs/ui/activation/PHASE0-5` | 过程文档 |

验证：

- `/` 302 V5；`RE0_DEFAULT_UI=v4` 302 `/v4`；`/v4` 200。
- 隔离上传落 `.runtime/v5_test`；测试上传未写正式 DB（正式库仅因启动恢复将一条遗留 `task_ws_*` 标为 INTERRUPTED，任务总数仍 57）。
- 16/16 激活测试；92/92 总计。
- 三引擎 78/78 200、375 溢出 0。

## 提交 4 — `0fd9dda`

**docs(ui): 归档 V5 收尾、Morphicons 与激活验收记录**

| 文件 | 内容 |
|---|---|
| `docs/ui/V5_UI_*` | 上一轮 UI 验收与最终报告 |
| `docs/ui/finalization/*` | QC 根因、跨浏览器、回归、CSV |
| `docs/ui/morphicons/*` | 研究/验证/架构/计划 |

## 文档提交（本文件所在提交）

`docs/ui/activation/V5_ACTIVATION_FINAL_REPORT.md`、`V5_ACTIVATION_ACCEPTANCE_CHECKLIST.md`、`V5_ROLLBACK_GUIDE.md`、`V5_GIT_CHANGELOG.md`、`PHASE6_GIT_DELIVERY.md`。

---

## 未提交（归属明确，保持原样）

| 文件 | 归属 | 原因 |
|---|---|---|
| `src/ui/v5/js/charts.js` | 并行 Agent | 零值不画柱（1 行），不影响激活 |
| `docs/frontend_rebuild/ui_design_spec.md` | 并行 Agent | 高彩规范 |
| `docs/frontend_rebuild/page_completion.md` | 并行 Agent | 高彩批次记录 |
| `docs/frontend_rebuild/screenshots/*.png` | 并行 Agent | 高彩截图 |
| `research/ui_morphicons/playground/stress.html` | Morphicons 研究线 | 非生产 |
| `docs/notes/*.log` | 历史日志 | 不纳入交付 |
| `.workbuddy/`、`.zcode/` | 工具产物 | 不纳入交付 |

## 回滚点

- 默认入口/隔离：`git revert 5ddeb98`（会同时撤销 `/v4`、`/health`、`RE0_DATA_ROOT`）。
- UI 收尾：`git revert 9ae6369`（不推荐，V5 页面会缺响应式/图标修复）。
- 并行基础：`5bd865d`（不建议撤销，overview 与样式必需）。

## 安全声明

- 未 push。
- 未合并 main。
- 未部署。
- 未删除历史数据/病例/任务/QC/产物。
- 未修改医学算法、QC 规则、授权内核、任务状态机。

