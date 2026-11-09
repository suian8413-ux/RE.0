# 阶段 0.5 剩余 UNKNOWN 与新增观察项（A003-02）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-02　**权限**：R0/R1　**状态**：ACCEPTED　**等级**：见逐项
**来源**：`stage0_5/stage0_5_environment_and_risks.md:69-75`、`stage0_5_technical_validation_report.md:15,83-91`、A003-02 各复核文件
**未决事项**：全部保持，不擅自关闭（用户 §10.2「UNKNOWN 不得擅自改成已解决」）

## 1. 原有五项 UNKNOWN（全部保持）

| # | 内容 | 原状态 | 本批次新增可判定事实 | **v3 状态** |
|---|---|---|---|---|
| 1 | 生产 `.venv` 的 `pydantic` 版本 | UNKNOWN | 无（本批次未读取生产 venv，避免跨环境污染）；仅知隔离 `pydantic==2.14.3` | **UNKNOWN** |
| 2 | LangGraph 1.x 具体 API 差异 | UNKNOWN | 无（未安装 1.x、未测试） | **UNKNOWN** |
| 3 | 真实 `UnifiedToolService` 与 `IsolatedToolRegistry` 接口重合度 | UNKNOWN | A003-05 只读盘点给出**确证的不兼容点**（同名不同构，见 `02_agent_line/tool_interface_mapping_matrix.md`），但「完整适配映射/是否可经 Adapter 达成」仍待设计验证 | **UNKNOWN**（范围收窄，不升级为 VERIFIED） |
| 4 | 23 个 PID 中部分来自失败轮次，去重后的最小必要进程数 | UNKNOWN | 已归因 23 = 3(轮1) + 10(轮2) + 10(轮3)；本轮 T06 重启链最小 = **3 个 PID**（36056/49748/8168） | **UNKNOWN 保持**（归因为时间戳关联推断；退出码/存活状态/重试语义仍不可考）。新增事实另标 PARTIALLY_VERIFIED |
| 5 | `SqliteSaver` 高并发 checkpoint 写入锁行为 | UNKNOWN | 无（无压力测试证据） | **UNKNOWN** |

## 2. 本批次复核新增的不可核验项（不可考）

| ID | 内容 | 原因 | 等级 |
|---|---|---|---|
| `B003-U01` | 三轮之间 `run_all.py`/`common.py`/`workflow.py` 的**中间版本内容** | `stage0_5/` git 未跟踪（`?? stage0_5/`）、`git log --all -- stage0_5/` 空、无备份；第 1 轮断言改动逐行不可考 | UNKNOWN |
| `B003-U02` | 第 1、2 轮 console 输出与 `T*.json`/`test_results.json`/`session.json` | 每轮 `write_text` 覆盖；主仓无副本 | UNKNOWN |
| `B003-U03` | 前两轮 `production_hashes_after` | `run_all.jsonl` 仅 start 事件 | UNKNOWN |
| `B003-U04` | 23 个 PID 的退出码、退出时间、存活状态；「重试」语义 | `resume_driver.jsonl` 只记 `process_start` | UNKNOWN |
| `B003-U05` | Checkpoint ID（指令要求核对项） | 证据文件无此字段，仅 thread_id + SQLite 文件 | UNKNOWN |
| `B003-U06` | `run_all.py:259` 声称的「interrupt payload 含 plan/task_id/token」是否真实成立 | 该断言硬编码 True；`driver.jsonl:4-5` stdout 片段未含 payload 字段 | UNKNOWN |
| `B003-U07` | `requirements-stage05.lock` 与**实际已安装包版本**是否一致 | 本批次不安装、不在隔离 venv 执行 pip（R0/R1 边界） | UNVERIFIED |
| `B003-U08` | 工具数量口径 11 / 13 / 14 何者为权威 | `project_tools.py:3` 注释「11」、`app.py:589`「13」、注册实测 14 | UNKNOWN |
| `B003-U09` | 诊断事件 `diagnostic_write`(生产库 1 条) 写入者、WAL checkpoint 额外字节、变更前其它进程访问 | `db_baseline_change_event_report.md:156-161` 已登记 | UNKNOWN |
| `B003-U10` | 「未变」对 `tasks.jsonl`/`predictor.py`/`teeth_viewer_web.html`/`plans/` 的差分证据 | 缺变更前哈希对照（旧基线仅 `agent_context.db`） | PARTIALLY_VERIFIED |

## 3. 新增观察项（风险登记，不修改历史代码）

| ID | 级别 | 内容 | 责任线 | 状态 |
|---|---|---|---|---|
| `B003-OBS-01` | P2 / OPEN | `run_all.py:259` 恒真断言 + `>=90` 门禁阈值 + `>=3` PID 阈值被累积日志稀释；影响「124 项断言全部有效通过」的证据等级 | D | OPEN |
| `B003-OBS-02` | P1 / OPEN | 主仓与隔离侧 `ToolCallRequest`/`ToolSpec`/`ToolError`/`ToolCallResult` **同名不同构**，LangGraph 不能直调 `UnifiedToolService` | A | OPEN（A003-05 给出适配设计） |
| `B003-OBS-03` | P2 / OPEN | 技术验证报告 `:15`「23 个独立 PID」易被误读为重启链规模（实为累积日志数） | A/D | OPEN（是否加注由用户决定） |
| `B003-OBS-04` | P2 / OPEN | `_isolated/logs/` 未归档到主仓；若隔离 worktree 被清理，失败证据丢失 | D | OPEN（归档需 R2/授权） |

> 四项均为**观察/登记**，非整改；本批次未修改任何代码或历史文档（用户严格禁止 R2/R3）。

## 4. 用户裁定遵守情况

| 裁定 | 执行 |
|---|---|
| MITIGATED ≠ CLOSED | `S05-R09/R10` 保持 MITIGATED，未标 CLOSED（`risk_register_v3.md` §3） |
| UNKNOWN 不得擅自改成已解决 | 原 5 项全部保持 UNKNOWN；第 4 项新增事实单独标 PARTIALLY_VERIFIED，不改原条目 |
| 不重跑历史失败轮次 | 全程只读，未运行 `run_all.py` / `resume_driver.py` |
| 不覆盖、不清理剩余失败证据 | 隔离环境零写入 |
| 不因报告自述自动 VERIFIED | 总体结论 PARTIALLY_VERIFIED |

## 5. 未决事项 / 任务状态

- 未决：全部 UNKNOWN 与观察项；`B003-OBS-01/04` 的整改需 R2；`B003-OBS-02` 的适配实施需 R3
- 任务状态：**A003-02 ACCEPTED（6 份文件全部产出）**
