# V5 迁移当前基线（G0 · 2026-11-08）

> 依据：`V5-MIGRATION-ACCELERATION-001` 第二章。本文档只记录**本轮实测**，
> 不引用旧计划书的推断。证据等级标注：`[实测]` = 本轮命令输出；
> `[读码]` = 本轮源码定位；`[历史]` = 旧报告记录、本轮未复验。

---

## 1. Git 与开发环境（计划书 §2.1 十项）

| # | 检查项 | 实测结果 |
|---|---|---|
| 1 | 当前分支 | `feature/v5-imaging-migration` `[实测]` |
| 2 | 当前 HEAD | `5bfbc67 docs(m4-a): 最终验收报告 + 架构决策与路径安全文档校准` `[实测]` |
| 3 | 工作区状态 | **干净**（无已跟踪改动、无未跟踪文件） `[实测]` |
| 4 | 相关 Worktree | 13 个（见下） `[实测]` |
| 5 | M4-A 实际提交 | `d12a38b` A1 → `191583c` A2 → `eeb4e2e` A3 → `469d32e` A4 → `8fad786` A5 → `99cdb56` 故障注入 → `069f382` 审查修复 → `5bfbc67` 报告 `[实测]` |
| 6 | M3-A~D 实际提交 | `2fa8245` A → `5851eb5` B → `a7c44ac` C → `8f9320c` D `[实测]` |
| 7 | main 状态 | `1af17d0`（角色系统 FINAL-MERGE） `[实测]` |
| 8 | 与 main 的差异 | 迁移分支**独有 19 个提交**，**落后 main 17 个提交**；`360 files changed, 127889 insertions(+), 344 deletions(-)` `[实测]` |
| 9 | 其他 AI 是否在改医学影像文件 | main 工作树仅 1 个已跟踪改动（`docs/notes/v43_flask.log`）+ 一批未跟踪的 `research/agent_upgrade_v5/**`、`docs/companion/**` 产物；**无 `src/**` 冲突** `[实测]` |
| 10 | 未提交工作 | 迁移工作树：无。main 工作树：有，但均不属本次迁移范围 `[实测]` |

**Worktree 全量**：`D:/RE.0`(main)、`_b005_security`、`_char002`、`_char002_1`、
`_character_migration`、`_imaging_migration`、`_m4a_baseline`(detached)、`_p3_channel`、
`_v5_impl`、`_v5_phase1_1`、`_v5_phase1_2`、`_v5_stage05_langgraph`、`_visual001`。

**文件归属判定**：
- 属本次迁移：`src/agent/**`（29）、`src/imaging/**`（12）、`src/ui/**`（12）、`src/server/**`（2）、
  `m2_isolated/`、`m3*_isolated/`、`m3_security/`、`m3d_audit/`、`m4a_isolated/`、`tests/test_*.py`(5)、
  `docs/migration/v4_to_v5/**`。
- 不属本次迁移（禁止触碰）：main 的 `research/agent_upgrade_v5/**`、`docs/companion/**`、
  角色系统 `src/**` 相关文件、其余 11 个 worktree。

**结论**：迁移分支与 main 已分叉（前 19 / 后 17）。本轮**不合并 main**（计划书 §12.2-8 属决策边界）。

---

## 2. 运行环境

| 项 | 值 | 证据 |
|---|---|---|
| Python 解释器 | `D:/RE.0/.venv/Scripts/python.exe` | `[实测]` 系统 python 缺 numpy/trimesh |
| 关键依赖 | numpy / trimesh / torch / flask | `[实测]` 可导入 |
| 模型权重 | `models/finetuned/lower_unet_best.pth`(22MB)、`upper_unet_best.pth`(22MB)、`models/agent/jaw_classifier_latest.pth`(1.2MB) | `[实测]` |
| 真实输入样本 | `data/raw/train/lower/*.obj`（含 `00OMSZGW`、`01343APK` 等）、`data/raw/inference/0Y047OQK_lower.stl` | `[实测]` |
| 真实 V4 产物 | 主仓 `D:/RE.0/output/` 共 **71 个**样本目录（如 `output/00OMSZGW/`：`tooth_31..37` 的 `.stl`+`.glb` + `manifest.json` + `agent/`） | `[实测]` |
| **迁移工作树 `output/`** | **只有 `_agent`、`agent` 两个目录，无任何真实分割样本** | `[实测]` |

> **关键事实**：迁移工作树内**从未产出过真实分割结果**。M2/M3 全部使用
> 隔离目录（`m2_isolated/inputs/synthetic_arch.stl` 等）中的合成夹具。
> 真实牙颌与权重都在本工作树可达（同一仓库），但尚未被 V5 链路使用过。

---

## 3. 代码规模基线

| 层 | 文件 | 行数 | 证据 |
|---|---|---|---|
| Agent（全部） | 30+ `.py` | 17,182 | `[实测]` |
| V5 Agent 核心 | `v5/agent_core.py` | 537 | `[实测]` |
| 计划器 | `v5/planner_v5.py` | 372 | `[实测]` |
| 授权 | `v5/authorization.py` | 366 | `[实测]` |
| 执行器 | `v5/executor_v5.py` | 337 | `[实测]` |
| 恢复 | `v5/recovery.py` | 324 | `[实测]` |
| 影像工具 | `tools/imaging_tools.py` | 661 | `[实测]` |
| 项目工具 | `tools/project_tools.py` | 657 | `[实测]` |
| 路径安全 | `security/path_guard.py` | 521 | `[实测]` |
| 持久化 | `persistence/*.py` | 376+219 | `[实测]` |
| V5 API（blueprint） | `server/v5_agent_api.py` | 405 | `[实测]` |
| V4 主应用 | `server/app.py` | 1,365 | `[实测]` |
| V4 前端 | `ui/teeth_viewer_web.html` | 4,503 | `[实测]` |
| V5 前端 | `ui/v5/**`（10 文件） | 911 | `[实测]` |
| V5 视口 | `ui/v5/js/viewport_core.js` | 499 | `[实测]` |

路由数量：V4 `app.py` **24 个** `@app.route`；V5 blueprint **11 个** `@bp.route` `[实测]`。

---

## 4. 已完成的迁移阶段（按实际提交）

| 阶段 | 交付 | 验收 | 证据 |
|---|---|---|---|
| M0 | V4/V5 双向盘点 | 文档 | `f61c422` |
| M1 | 三维工作区（真实 WebGL） | 视口可加载 | `824e4e6` |
| M2 | 医学影像核心隔离适配 | 8/8 + smoke | `680b618` |
| M3-A | 八项 P0 安全根因修复 | 7/7 | `2fa8245` |
| M3-B | 影像工具接入 Registry | 76/76 | `5851eb5` |
| M3-C | Agent 完整调用链 | 104/104 | `a7c44ac` |
| M3-D | 安全审计 R-1~R-6 | 50/50 | `8f9320c` |
| M4-A1 | 版本化迁移 + 统一连接 | 116/116 | `d12a38b` |
| M4-A2 | samples + task_artifacts | 81/81 | `191583c` |
| M4-A3 | reconcile + 文件先于库 | 73/73 | `eeb4e2e` |
| M4-A4 | 启动恢复 + 实例标识 | 155/155 | `469d32e` |
| M4-A5 | 路径安全（R-M3B-09） | 85/85 + 2 SKIP | `8fad786` |
| M4-A 故障注入 | 十项自动化 | 77/77 | `99cdb56` |

**M4-B / M4-C / M4-D / M4-E：未开始。**

---

## 5. 当前能力快照（一句话版）

- **后端 Agent 链路已完整**：`planner_v5` 能生成 `segment → collect → qc → export`
  四步计划，`collect` 后自动生成 `re0.viewport.manifest/v1`。`[读码]`
- **HTTP 查询层缺失**：V5 blueprint 11 个路由中**没有**任何 artifacts / qc /
  manifest 查询端点（`grep -c "artifacts" src/server/v5_agent_api.py` → 0）。`[实测]`
- **前端消费缺失**：`workbench.html` 对 `artifacts`/`viewport_manifest` 零引用；
  视口只能由外部注入 manifest URL 才加载；牙位图恒传 `null`。`[实测]`
- **任务历史后端已通、前端为占位**：`/api/tasks` 真实读 V5 任务库；
  `tasks.html` 仅 12 行。`[实测]`
- **真实 E2E 从未跑过**：迁移工作树 `output/` 无真实产物；M3-C 的分割用例
  只验证到「确认前暂停」，未真实执行分割。`[实测]`

---

## 6. 本轮未验证的事项（不得默认为通过）

| 项 | 原因 |
|---|---|
| V4 真实运行（312/312 单元、14/14 HTTP） | 本轮未重跑（属 V4 侧，非迁移范围） |
| 真实牙颌分割的医学正确性 | 无医学评价标准，`dental_semantics` 恒 `NOT_VERIFIED` |
| 2 条文件级 symlink 用例 | Windows 需特权，`SKIP`（R-M4A-01） |
| 同一 inode 原地改写 TOCTOU | 已知限制，未修（R-M4A-03） |
| `export_report` / `prepare_report` 确认边界 | 未审（R-M4A-05） |
