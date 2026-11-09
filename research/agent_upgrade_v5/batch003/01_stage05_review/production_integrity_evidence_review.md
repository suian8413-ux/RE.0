# 生产数据完整性证据复核（A003-02）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-02　**权限**：R0/R1　**状态**：ACCEPTED　**等级**：数值 VERIFIED / 全程零改动 **PARTIALLY_VERIFIED**
**来源**：`W/stage0_5/evidence/test_results.json:8-16`、`T01_environment.json:26-29`、`W/stage0_5/_isolated/logs/run_all.jsonl:1-3`、`W/stage0_5/common.py:27-28,229-235`、`phase0_v2/db_baseline_change_event_report.md:9-42,133-138,156-161`、`phase0_v2/phase0_git_baseline.md:29-35`
**未决事项**：页级 diff、中间时刻覆盖、其它生产文件、时区基准

> 指令要求「不能仅复制上一份报告的结论，应记录实际找到的原始证据及其时间范围」。本文件列出**原始证据位置 + 可复核性 + 覆盖边界**。

## 1. 阶段 0.5 运行时机器证据

### 1.1 before / after 快照（VERIFIED）

| 文件 | `test_results.json:9-10`（before） | `:12-15`（after） | 判定 |
|---|---|---|---|
| `D:\RE.0\output\agent\agent_context.db` | `46805f36c421cd7a8ae72036680ceb1e614da485d113e130f9dc6a1288e8b4e5` | 同值 | ✅ 一致 |
| `D:\RE.0\output\agent\tasks.jsonl` | `38ea250927a58e1c6614067827734512d93746bb99f8a0e92b9d68af864e6860` | 同值 | ✅ 一致 |

`:16` `production_unchanged: true`。机制：`run_all.py:420` 取 before、`:441` 取 after、`:442` 比较；`common.py:229-235` 用 `read_bytes()` 求 SHA-256。

**覆盖边界（PARTIALLY_VERIFIED 的依据）**：
1. 只覆盖 **2 个文件**，不含 `plans/`(198)、`_agent/audit.jsonl`、`predictor.py`、`teeth_viewer_web.html`
2. 只在进程**开始与结束两个时刻**取样，不覆盖运行中间任意时刻
3. `common.py:233-234` 对文件缺失返回字符串 `"MISSING"`；若两时刻均缺失，before==after 仍判 true —— 本次均为真实 64 位 hex，未触发，但属逻辑隐患
4. `T01_environment.json:26-29` 的哈希来自 `run_all.py:69-72` 的 `PROD_HASH_BEFORE` **同一份快照**，不是独立二次采样

### 1.2 三轮起始哈希（VERIFIED 数值）

`run_all.jsonl:1-3` 三次 `start` 各带 `production_hashes`，三轮值相同（21:33:02 / 21:35:07 / 21:36:32 GMT+8）。**但仅 start 事件，前两轮无 after 快照**（`run_all.jsonl` 无 end 事件）→ 前两轮「运行后」不可复核。

## 2. 双基线与变更事件（报告文档记载）

| 项 | 值 | 位置 |
|---|---|---|
| 旧基线 | `247fc0a7…` / 483328 B / 2026-11-05 13:35:29 | `db_baseline_change_event_report.md:11,14`（源自 `r0/R0_data_integrity_report.md:12-17`） |
| 新观察基线 | `46805f36c421` / **503808 B(+20480)** / 2026-11-06 17:52:17 | `:12,15`（源自 `phase0_git_baseline.md:29-35`） |
| 状态 | 旧基线保留不覆盖；**变更本身未追认为已授权**、**非纯只读** | `:17-18,:40-41` |
| 变更事件 | `DB-CHG-20261106-175217`：服务重启触发 `ChatStore.__init__ executescript`（`v5_agent_api.py:42`→`store.py:402-406`） | `:31-42,:133-138` |
| `_recover_stale()` 影响 | 本次**零记录写入**（`task_events.max(ts)` 仍 11-05、tasks 38 行分布不变） | `:95-115` |
| 关联受保护文件 | `tasks.jsonl 38ea250927a5`/48167 B/66 行、plans 198、TVW `c223d521f649`、predictor `f8d6fd2997c1` | `:20-27` |

**等级**：数值层 VERIFIED（本批次独立 `sha256sum` 实测全部吻合）；**变更事件本身 PARTIALLY_VERIFIED**（是报告文档记载，非阶段 0.5 运行时机器证据；且未授权，P0-R1 OPEN）。

## 3. 时间范围与时序（时区基准经 mtime 交叉验证）

- 日志时间戳为 **UTC（`Z`）**：`test_results.json` mtime `2026-11-06 21:36:50 +0800` 对应 `T10_gate.jsonl:12` 末条 `13:36:50.189929Z` → 本地 = UTC+8
- 时序（GMT+8）：DB 变更 `17:52:17` → 批次 001 审计 `20:35`（报告 mtime `20:53`）→ 阶段 0.5 三轮 `21:33:02 / 21:35:07 / 21:36:32` → 技术报告 mtime `21:38:56` → 批次 002 复核 `21:55` → 本批次 PRE-003 `22:00`
- **自洽性**：验证发生在变更之后，故 `46805f36…` 是当时已生效的新基线；哈希一致**不代表阶段 0.5 修改了生产库**
- 注意：`db_baseline_change_event_report.md:36` 的 `17:52:17` 未标时区，本判定依赖 UTC/GMT+8 换算 → **经 mtime 佐证的推断**

## 4. 本批次独立只读复核（22:00，PRE-003）

| 文件 | size | SHA-256(12) | mtime |
|---|---:|---|---|
| `output/agent/tasks.jsonl` | 48167 B | `38ea250927a5` | 2026-11-06 10:20:07 |
| `output/agent/agent_context.db` | 503808 B | `46805f36c421` | 2026-11-06 17:52:17 |
| `src/ui/teeth_viewer_web.html` | 170454 B | `c223d521f649` | 2026-11-06 17:50:17 |
| `src/inference/predictor.py` | 97803 B | `f8d6fd2997c1` | 2026-10-17 18:25:44 |
| `output/agent/plans/` | 198 个 `.json` | — | — |

`immutable=1` 只读表行数：`chat_messages 0` / `conversations 35` / `files 98` / `task_events 454` / `tasks 38` / `sqlite_sequence 1` —— 与批次 002 记录一致。

**等级 VERIFIED**：当前数值可独立重算且一致。**但「未变」对 `tasks.jsonl`/`predictor.py`/`teeth_viewer_web.html`/`plans/` 而言缺变更前哈希对照（旧基线只有 `agent_context.db 247fc0a7…`），属报告声明而非本次可复核的差分证据 → PARTIALLY_VERIFIED**。

## 5. 证据等级汇总

| 结论 | 等级 |
|---|---|
| before/after 数值相等、当前四文件哈希/大小/数量与报告一致 | **VERIFIED** |
| 双基线数值、`_recover_stale()` 零记录写入 | **VERIFIED** |
| 主仓 evidence 与 W 逐文件字节级一致 | **VERIFIED** |
| 代码 8 个 py 与 `code_manifest.md:9-16` 一致 | **VERIFIED** |
| **「阶段 0.5 全程未触碰任何生产数据」** | **PARTIALLY_VERIFIED** |
| 变更事件 `DB-CHG-20261106-175217` 的机器级证明 | **PARTIALLY_VERIFIED** |
| 页级 diff / `diagnostic_write` 写入者 / WAL checkpoint 额外字节 / 变更前后其它进程访问 | **UNKNOWN**（`db_baseline_change_event_report.md:138,156-161`） |

## 6. 未决事项 / 任务状态

- 未决：页级 diff 需 R0 快照副本（R2/授权）；生产保护机制仅是制度+两点快照，尚未运行验证（D003-02 范畴）；时区基准建议在原报告统一
- 任务状态：**A003-02 子项 ACCEPTED（文档产出）**；生产数据零写入
