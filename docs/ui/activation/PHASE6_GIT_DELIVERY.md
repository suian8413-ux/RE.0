# PHASE 6 — Git 整理与本地提交

> 分支：`feature/v5-ui-morphicons-001`
> 提交：6 个本地提交（未 push、未合并 main）
> 结论：本轮独占文件已提交；并行未提交成果按 hunk 精确拆分或原样保留。

---

## 1. 提交清单

| # | 提交 | 内容 |
|---|---|---|
| 1 | `5bd865d` `chore(ui): 保存并行高彩批次基础（总览页/样式/失败日统计）` | `overview.html`（并行新建，整文件保留）、`app.css` 并行样式块（hunk 0）、`v5_agent_api.py` 的 `daily.failed` 两个 hunk |
| 2 | `9ae6369` `fix(ui): V5 全站收尾（响应式 / Toast / 图标 / 统计卡）` | 375px 加固、双 Toast 收敛、SVG 图标、真实统计卡、`viewer.css` 删除、15 项 UI 守卫 |
| 3 | `5ddeb98` `feat(v5): 默认入口接管 V5、V4 回退与测试数据隔离` | `ui_switch.py`、`/`→V5、`/v4`、`/health`、`run.py`、`RE0_DATA_ROOT`、16 项激活测试、Phase 0-5 文档 |
| 4 | `0fd9dda` `docs(ui): 归档 V5 收尾、Morphicons 与激活验收记录` | 既有 UI 报告、QC 根因、跨浏览器/回归、Morphicons 研究 |

提交历史：

```
0fd9dda docs(ui): 归档 V5 收尾、Morphicons 与激活验收记录
5ddeb98 feat(v5): 默认入口接管 V5、V4 回退与测试数据隔离
9ae6369 fix(ui): V5 全站收尾（响应式 / Toast / 图标 / 统计卡）
5bd865d chore(ui): 保存并行高彩批次基础（总览页/样式/失败日统计）
8a37d9c feat(ui): Morphicons 动态图标生产集成与全站验证
```

## 2. 混合文件处理

| 文件 | 处理 |
|---|---|
| `app.css` | 并行块（+32）在 `5bd865d` 单独提交；本轮 375px 块在 `9ae6369` 提交。提交历史可区分归属。 |
| `v5_agent_api.py` | 并行 `daily.failed`（2 hunk）在 `5bd865d`；本轮 UI 版本/数据根/上传（5 hunk）在 `5ddeb98`。`git apply --cached` 按 hunk 暂存。 |
| `overview.html` | 并行新建文件必须随默认入口交付；整文件在 `5bd865d` 提交，提交说明标注原始归属。 |
| `run.py` | 并行默认 URL 与本轮根路径接管位于同一 hunk；最终内容以本轮为准，整体在 `5ddeb98` 提交。 |
| `charts.js` | 并行“零值不画柱”单行，**未提交**；不影响 V5 运行。 |
| `ui_design_spec.md`、`page_completion.md`、高彩截图、`stress.html`、`v43_flask.log` | 并行/历史成果，**原样保留未提交**。 |

> `app.css` 的并行块在 `9ae6369` 中发生了行尾（LF→CRLF）归一化，内容未变；`git diff -w` 仅显示本轮新增块。已在最终报告登记。

## 3. 未提交剩余（有明确归属）

| 路径 | 归属 | 原因 |
|---|---|---|
| `docs/frontend_rebuild/page_completion.md` | 并行 Agent | 高彩批次文档 |
| `docs/frontend_rebuild/ui_design_spec.md` | 并行 Agent | 高彩规范 |
| `docs/frontend_rebuild/screenshots/*.png` | 并行 Agent | 高彩截图 |
| `research/ui_morphicons/playground/stress.html` | Morphicons 研究线 | 非生产 |
| `src/ui/v5/js/charts.js` | 并行 Agent | 零值不画柱（1 行） |
| `docs/notes/*.log` | 历史日志 | 不纳入交付 |
| `.workbuddy/`、`.zcode/` | 工具产物 | 不纳入交付 |

除上述外，工作区无未归属差异。

## 4. 提交前验证

- 92/92 测试通过（61 既有 + 15 UI 收尾 + 16 激活）。
- 13 页 × 2 视口 = 200；三引擎 78/78 = 200；JS 异常 0；375px 溢出 0。
- 测试上传未写正式 DB；正式库仅因启动恢复将一条遗留 `task_ws_*`（CREATED）标为 INTERRUPTED，任务总数仍 57，未新增/删除。
- `/` → V5、`RE0_DEFAULT_UI=v4` → `/v4` 均实测。

## 5. 提交后状态

```
git status --porcelain
 M docs/frontend_rebuild/page_completion.md
 M docs/frontend_rebuild/screenshots/ui_cases_colorful.png
 M docs/frontend_rebuild/screenshots/ui_tasks_colorful.png
 M docs/frontend_rebuild/screenshots/ui_workbench_colorful.png
 M docs/frontend_rebuild/ui_design_spec.md
 M docs/notes/v43_flask.log
 M research/ui_morphicons/playground/stress.html
 M src/ui/v5/js/charts.js
?? ...（日志、截图、工具产物）
```

已提交文件无剩余 diff；未提交文件均为并行/历史/工具产物。

## 6. 结论

- 6 个本地提交，主题清晰，未 push、未合并 main。
- 混合文件按 hunk 拆分，无法拆分的 `overview.html` 以“保留并行成果”提交并标注归属。
- 工作区剩余差异全部有明确归属，未丢失任何并行成果。

