# PHASE 2 — QC WARNING 根因调查报告

> 调查对象：`/api/v5/stats` 的 `qc.evaluated=21` 与 21 条非 PASS 记录
> 方法：SQLite 只读查询（`output/agent/agent_context.db`，`mode=ro`）+ 实时 `/api/qc/<sample>` 抽查 + 代码溯源 + `git blame`
> 结论：**21/21 均由同一原因触发——可选目录 `agent/reports/` 未导出；其中 20 条为现行规则 WARNING（B），1 条为历史规则版本 FAIL（D）。无一条源于真实分割/网格质量缺陷（A=0）。**

---

## 1. 数据口径

- 任务表 26 条 `COMPLETED`：
  - 21 条含 `run_quality_control` 且 `succeeded` → 计入统计；
  - 5 条为 `check_mesh` / `model_inspect` / 信息查询类，无 QC 步骤 → 正确排除（不是漏统）。
- 21 条对应 **21 个不同 sample_id**，无重复病例记录。
- 统计接口口径：`src/server/v5_agent_api.py:103-119,152-163` 从任务 `plan_json` 中取首个 succeeded 的 `run_quality_control` 步骤 `result.overall`；只统计 `status='COMPLETED'`。
- 分布实测：`{"FAIL":1,"WARNING":20}`，`PASS=0`，`evaluated=21`。

> 上一轮报告“21 条全部 WARNING”为事实性错误，正确口径是 20 WARNING + 1 FAIL。

## 2. 分类结论（21 条逐条见 CSV）

| 分类 | 含义 | 条数 | 占比 |
|---|---|---|---|
| A | 真实产物质量问题 | **0** | 0% |
| B | QC 规则/阈值配置问题 | **20** | 95.2% |
| C | 数据统计口径问题 | **0（逐条）**；全局存在 1 项口径差异风险（见 §5） | — |
| D | 历史数据/规则版本问题 | **1** | 4.8% |
| E | 证据不足 | **0** | 0% |

逐条明细：`docs/ui/finalization/QC_WARNING_CLASSIFICATION.csv`（21 行，含 task_id、sample_id、qc_type、check、原始 detail、分类、证据、建议）。

## 3. 根因链（代码级）

```
run_quality_control
  └─ run_output_qc()                       src/agent/qc.py:180-204
       checks 包含 ("agent/reports/", agent_dir/reports 是否存在)
       └─ 缺失时：
            name in (metrics.json, render_summary.json, agent/reports/)
            ⇒ Check(name, WARNING, "尚未导出报告（可选，export_report 生成）")
            // 注释明确：派生/可选产物缺失不构成"分割结果无效"
  └─ QCReport.finalize()                    src/agent/qc.py:40-47
       取所有 check 中“最差”的状态（FAIL < WARNING < NOT_EVALUATED < PASS）
       ⇒ output 报告 overall = WARNING
  └─ 任务 QC 总 overall = 最差报告 = WARNING
       ⇒ plan_json 的 run_quality_control.result.overall = WARNING
  └─ /api/v5/stats 统计该历史快照          src/server/v5_agent_api.py:103-119,160-163
       ⇒ qc.overall.WARNING += 1（20 次）
```

### 3.1 每条 WARNING 的实质检查全部 PASS

以 `task_20261105_085800_c8fcf8b3` / `00OMSZGW_v431_20261105_085804` 为例：

- `result` 报告：牙数 14=14、无缺牙、无智齿、13/14 颗网格可解析、STL/GLB 成对 → 5/5 PASS；
- `output` 报告：目录、manifest、metrics、render_summary、renders 均存在 → 5/5 PASS；仅 `agent/reports/` 缺失 → WARNING；
- `task` 报告：manifest.status=success、model、re0_git、mode → 4/4 PASS。

即：**医学产物与任务事实无质量异常**，唯一触发项是“可选的报告导出目录不存在”。

### 3.2 唯一的 FAIL 是历史规则版本

`task_20261105_085012_71eee8b0` / `000MSZGW_v431_20261105_085017`（2026-11-05 08:50:12）：

- 同样 14 项实质检查 PASS；
- `agent/reports/` 缺失被记为 **FAIL**，detail=`缺失`；
- `git blame src/agent/qc.py:190-199`：2026-11-05 12:46:54 的提交 `b652b8b` 将“派生/可选产物缺失”从 FAIL 改为 WARNING，并补充“尚未导出报告（可选）”文案。
- 该记录生成于 08:51，早于规则切换；**按现行规则重跑应为 WARNING**。属历史规则版本差异（D），不是当前代码缺陷。

## 4. 为什么 20 条 WARNING 集中出现

- `export_report` 是独立的可选工具/步骤；分割主流程 `run_segmentation → get_sample_info → run_quality_control` 不会自动生成 `agent/reports/`。
- 真实目录核查：80 个 output 目录中仅 **2 个**存在 `agent/reports/`（`00OMSZGW`、`01343APK_upper_tooltest`，均不在 21 条评估记录内）；41 个有 `renders`，44 个有 manifest。
- 因此凡是“分割后立刻质检、且未单独导出报告”的任务，全部得到 output WARNING → 任务 overall WARNING。这是规则设计的**系统性结果**，不是随机质量问题。

## 5. 前端统计口径核查（C 类）

### 5.1 数值一致性：一致

- 后端 `/api/v5/stats`：`evaluated=21`，`overall={FAIL:1, WARNING:20}`；
- 总览环形图：PASS 0 / WARNING 20 / FAIL 1；总览卡 `通过率 = PASS/evaluated = 0%`；
- QC 页实时 `/api/qc/<sample>`：最新病例 `result=PASS / output=WARNING / task=PASS`，总体 WARNING；
- 结论：前端**没有**篡改或错误聚合，0% 是 PASS 占比的真实结果。

### 5.2 口径差异风险：存在但当前未触发

- `/api/v5/stats` 读取的是**任务完成时的 plan_json 历史快照**；
- QC 页读取的是**当前病例目录的实时 `/api/qc`**；
- 若某病例在任务完成后补跑 `export_report`，实时 QC 会变为 PASS，而任务历史快照仍是 WARNING，两处会不一致。
- 当前 21 条样本均仍缺 `agent/reports/`，实时与历史一致；该风险属设计口径问题（C），非当前数据错误。
- 建议（不在本轮实施）：在 QC 页标注“任务时点快照 / 当前实时”差异，或让 stats 明确标注为历史口径。

### 5.3 前端展示修复（已实施）

总览“QC 通过率”卡片原先只写“已评估 21 例任务”，在 0% 时容易被误解为“全部失败”。现改为：

```
已评估 21 例 · 警告 20 / 失败 1
```

仅改变展示文案，不改变任何统计数据（`overview.html` 的 `renderCards()`）。

## 6. 处置建议（不修改医学 QC 规则）

| 优先级 | 建议 | 归属 | 本轮 |
|---|---|---|---|
| P1 | 在 QC 报告 UI 中把“可选产物缺失”与“实质质量警告”分层展示（例如 optional 标记） | 前端/产品 | 可在后续 UI 批次做，本轮不改 QC 规则 |
| P1 | 后端评估：`overall` 是否应排除 optional 检查，或将其降为 INFO/NOT_EVALUATED | 医学 QC 规则负责人 | **不擅自修改** |
| P2 | 统计接口在响应中增加 `qc.caliber: "task_snapshot"` 与 `optional_warnings` 计数 | 后端统计（非医学规则） | 需评审，未实施 |
| P2 | 历史 FAIL 记录保留原样，不以新规则回写 | 数据治理 | 遵守 |

## 7. 结论

1. **21/21 非 PASS 记录不是 21 个独立质量问题**，而是同一可选产物缺失规则的系统性结果。
2. **A=0**：没有发现牙数、缺牙、网格健康、STL/GLB 成对等真实产物质量失败。
3. **B=20、D=1**：现行规则将可选报告缺失计入 WARNING；唯一 FAIL 是旧规则版本的历史快照。
4. **前端无数据造假**；0% 通过率为真实 PASS 占比，但展示文案已优化为“警告 20 / 失败 1”。
5. **不建议**为了看板好看而修改 QC 规则、阈值或历史记录；相关建议已登记，交由医学 QC 负责人决策。
