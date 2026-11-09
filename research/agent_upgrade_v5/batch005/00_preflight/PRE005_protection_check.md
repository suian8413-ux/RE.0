# PRE-005 保护边界检查报告

**批次**：`V5-BATCH-20261107-005`｜**任务**：PRE-005 启动核查（2/4）
**权限**：R0 只读｜**状态**：`VERIFIED`｜**方式**：`hashlib.sha256` 读取原始字节 + `os.stat` 读取 size/mtime

---

## 1. 生产与受保护文件实测值

| 文件 | 大小 (B) | SHA-256 前 12 | mtime | 登记基线 | 判定 |
|---|---|---|---|---|---|
| `output/agent/tasks.jsonl` | **48167** | **`38ea250927a5`** | 2026-11-06 10:20:07 | `38ea250927a5` | **OK 未变** |
| `output/agent/agent_context.db` | **503808** | **`46805f36c421`** | 2026-11-06 17:52:17 | `46805f36c421` | **OK 未变** |
| `src/ui/teeth_viewer_web.html` | **170454** | **`c223d521f649`** | 2026-11-06 17:50:17 | `c223d521f649` | **OK 未变** |
| `src/inference/predictor.py` | **97803** | **`f8d6fd2997c1`** | 2026-10-17 18:25:44 | `f8d6fd2997c1` | **OK 未变** |
| `output/agent/plans/` | **198** 个 `.json` | — | — | 198 | **OK 未变** |

**四项哈希 + plans 数量与批次 003-A / 004 登记值完全一致，零变化。**

> 说明：`agent_context.db` 的 mtime `2026-11-06 17:52:17` 是**批次 002 已登记的历史变更时刻**（服务重启触发 `ChatStore` 建表 + `_recover_stale()`），不是本批次新变更。旧基线 `247fc0a7…` 持续保留，**未覆盖、未删除**。

## 2. 双基线保留状态

| 基线 | 值 | 保留情况 |
|---|---|---|
| 历史原始基线（R0 报告期） | `247fc0a7…` / 483328 B | **保留**于 `phase0_v2/db_baseline_change_event_report.md:17` |
| 当前审计观察基线（用户追认） | `46805f36c421` / 503808 B | **保留**于本报告 + `PRE005_risk_baseline.md` |

**未执行任何「用新值覆盖旧值」操作。**

## 3. 只读核验方式声明

- 数据库核验如涉及，使用 `file:...?mode=ro&immutable=1` URI 只读打开
- **本批次未构造 `ChatStore` / `TaskService` 对象**（避免触发 DDL 或 `_recover_stale()`）
- **未执行任何写入型 SQL**、未调用 `jsonl` 追加路径
- 哈希计算仅 `open(path,'rb').read()` 读取

## 4. 受保护清单（本批次绝对禁止）

| 对象 | 本批次动作 |
|---|---|
| `src/inference/predictor.py` | 零读取修改、零写入 |
| `src/ui/teeth_viewer_web.html` | 零修改（含既有「使用新版本」按钮，保持原状） |
| `output/agent/agent_context.db` | 零写入 |
| `output/agent/tasks.jsonl` | 零写入 |
| `output/agent/plans/*.json` | 零写入、零删除 |
| 用户未提交资料 | 零删除、零覆盖 |
| 牙齿分割算法 / FDI 牙位规则 / 产物语义 / QC 语义 | 仅文档引用，零修改 |
| 历史证据（batch003/004、stage0_5 evidence） | 零覆盖、零清理 |

## 5. 停止条件核对（指令第二章 + 第九章）

| 停止条件 | 是否触发 |
|---|---|
| 生产数据库哈希变化 | **否** |
| 生产 JSONL 被修改 | **否** |
| 受保护文件被修改 | **否** |
| 其他 Agent 修改同一共享文件 | **否**（无并发写） |
| 隔离环境污染 | **否**（venv/evidence/logs 完整） |
| 交付物缺失 | **否**（见 `PRE005_delivery_inventory.md`） |
| 工作区状态不明 | **否** |

**无停止条件触发，可继续执行 Batch 005 授权范围内的 R0/R1 工作。**

## 6. 与批次 004 结束值的逐项比对

```
批次004 结束时登记 → 本批次实测
tasks.jsonl          38ea250927a5 → 38ea250927a5   OK
agent_context.db     46805f36c421 → 46805f36c421   OK
teeth_viewer_web.html c223d521f649 → c223d521f649   OK
predictor.py         f8d6fd2997c1 → f8d6fd2997c1   OK
plans/               198          → 198            OK
```

**结论：批次 004 → 005 之间，生产数据与受保护文件零变化。**
