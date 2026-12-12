# A005-04 权限等级与工具权限矩阵

**批次**：`V5-BATCH-20261107-005`｜**任务**：A005-02 子项（指令 §三/§A005-02）
**权限**：R0 只读｜**状态**：`READY_FOR_REVIEW`
**核心事实**：**主仓运行期没有 `PermissionLevel` 分级放行机制**（`B004-I01`）。本文件定义的是**契约分级**，不是代码事实。不得声称「权限系统已生效」。

---

## 1. 现有真实权限机制（逐行核查）

| 机制 | 位置 | 实际行为 | 强度 |
|---|---|---|---|
| `PermissionLevel` 三态枚举 | `protocol.py:34-37` | `READ` / `SAFE_ACTION` / `DANGEROUS` | 仅**声明** |
| 注册期拒绝 | `registry.py:72-77` | 注册时若 `DANGEROUS` → 直接拒绝注册 | **有效**（但 14 工具中 **0 个 DANGEROUS**，故当前**空转**） |
| 执行期分级放行 | `executor.py:22,64,98-101` | **不存在**。`execute()` 只检查 `spec.requires_confirmation and not confirm` | **缺失** |
| 确认门禁 | `executor.py:98-101` | `requires_confirmation=True` 且 `confirm=False` → `confirmation_required` 错误返回 | **有效**（但可被 `confirm=True` 绕过） |
| `confirmation_token` | `protocol.py:160` 定义、`unified.py:105` 透传 | **全仓无任何校验点** | **无效** |
| V5 调用链确认 | `executor_v5.py:106-109` | **硬编码 `confirm=True`** | **绕过门禁** |
| 审计 | `executor.py:60` 写 `audit.jsonl` | 仅当 `audit_logger is not None`；V5 未传（`agent_core.py:38`） | **V5 路径下失效** |

## 2. 契约分级 L0/L1/L2 与真实三态的映射（**需用户裁定 D-01**）

| 契约级 | 语义 | 建议映射 `PermissionLevel` | 代码内是否存在 |
|---|---|---|---|
| **L0** 只读 | 无副作用、纯查询 | `READ` | ✅ 存在 |
| **L1** 普通计算 | 产生计算/文件副作用，可重跑覆盖 | `SAFE_ACTION` | ✅ 存在 |
| **L2** 高风险 | 不可逆、影响生产数据或算法产物 | `DANGEROUS` | ✅ 枚举存在，但**注册数 = 0** |

> **诚实声明**：`L0/L1/L2` 在 `src/` 中 **Grep 零命中**。这是**契约叙述层**的新增标签，不是代码既有概念。若用户不接受该映射，本表作废，不影响其余契约。

## 3. 14 个真实工具权限矩阵（逐工具，含真实行号）

| # | 工具 | 行号 | 真实 `PermissionLevel` | 契约级 | `requires_confirmation` | `timeout_s` | 副作用 | V5 别名 |
|---|---|---|---|---|---|---|---|---|
| 1 | `list_samples` | `project_tools.py:136-139` | `READ` | L0 | 否 | 无 | 读 `output/` | — |
| 2 | `get_sample_info` | `:140-143` | `READ` | L0 | 否 | 无 | 读 `manifest.json` | `model.inspect` / `artifact.inspect` |
| 3 | `get_metrics` | `:144-147` | `READ` | L0 | 否 | 无 | 读 `metrics.json` | — |
| 4 | `get_render_summary` | `:148-151` | `READ` | L0 | 否 | 无 | 读 `render_summary.json` | — |
| 5 | `detect_jaw` | `:152-155` | `READ` | L0 | 否 | 无 | 纯计算（内存） | `jaw.classify` |
| 6 | `check_mesh` | `:156-160` | `READ` | L0 | 否 | 无 | 纯计算（内存） | — |
| 7 | `explain_fdi` | `:161-164` | `READ` | L0 | 否 | 无 | 纯查表 | — |
| 8 | `search_docs` | `:165-168` | `READ` | L0 | 否 | 无 | 读文档索引 | `project.search` |
| 9 | **`run_quality_control`** | `:169-173` | **`READ`** ⚠ | L0⚠ | 否 | 无 | **执行 QC 真实计算，但不写文件**（`qc.py` Grep `write_text\|open(w)\|json.dump\|mkdir` = **零命中**） | `segmentation.qc` |
| 10 | `query_task_history` | `:174-178` | `READ` | L0 | 否 | 无 | 读 `tasks.jsonl` / DB | — |
| 11 | **`run_segmentation`** | `:179-186` | `SAFE_ACTION` | **L1** | **是** | **900s**（`RE0_SEG_TIMEOUT`） | **写产物目录 + `manifest.json`** | `segmentation.run` |
| 12 | **`render_sample`** | `:187-191` | `SAFE_ACTION` | **L1** | **是** | 600s | 写 `renders/` | — |
| 13 | **`prepare_report`** | `:192-197` | `SAFE_ACTION` | **L1** | **否** ⚠ | 300s | 写报告文件 | — |
| 14 | **`export_report`** | `:198-202` | `SAFE_ACTION` | **L1** | **否** ⚠ | 120s | 打 zip 写文件 | `model.export` |
| — | `capability.list` | `unified.py:62-66` | `READ` | L0 | 否 | 无 | 读能力表 | `capability.list` |

**分布**：`READ` 10（+ `capability.list` 共 11）、`SAFE_ACTION` 4、`DANGEROUS` **0**。

## 4. 三个必须登记的权限缺陷

| ID | 缺陷 | 证据 | 影响 | 建议 |
|---|---|---|---|---|
| `PERM-01` | **`run_quality_control` 被标为 `READ`**，但它执行真实 QC 计算（4 类子检测，遍历网格） | `project_tools.py:169-173`；`_run_quality_control` `:347-350` → `qc.run_full_qc`；**`qc.py` 无写文件操作（已核实）** | 语义偏差较轻：**无写副作用**，但属「计算型 READ」。Agent 可在无确认下触发较重计算（CPU 占用），审计只记为「读」 | 契约层把它归 **L1（计算）**；**不强制确认**（因无写副作用）。是否改代码 = 用户裁定（D-09） |
| `PERM-02` | **`prepare_report` / `export_report` 有文件副作用但 `requires_confirmation=False`** | `:192-202` | 无确认下写文件/打 zip | 契约层要求 Adapter 在 L2 场景（覆盖既有产物）时强制确认；**日常导出不拦** |
| `PERM-03` | **L2 为空集**：14 工具中 0 个 `DANGEROUS` | `registry.py:72-77` 的拒绝逻辑**从未被触发** | 「DANGEROUS 会被拒绝」是**未被执行过的代码路径** | 登记为事实；未来引入删除/覆盖类工具时才有意义 |

## 5. Adapter 权限预检规则（设计，不实现）

```
Adapter.call(req):
  1. spec = capability_of(req.tool_id)        # 来自 capability.list / 静态映射
  2. 若 spec.status ∈ {UNAVAILABLE, NOT_IMPLEMENTED} → TOOL_UNAVAILABLE（不执行）
  3. 若 spec.status == DEGRADED → 允许执行，但必须在 warnings 附 status_reason
  4. contract_level = LEVEL_MAP[req.tool_id]  # L0/L1/L2
  5. 若 contract_level == L2 且 req.confirm != True → CONFIRMATION_REQUIRED（不执行）
  6. 若 contract_level == L1 且 spec.requires_confirmation 且 req.confirm != True
       → CONFIRMATION_REQUIRED（不执行）
  7. 若 req.confirm == True → 必须校验 confirmation_token（见 A005-05），失败 → PERMISSION_DENIED
  8. 通过 → 调 UnifiedToolService.call()
```

**关键**：第 7 步是**补主仓缺失的令牌校验**。这不是「重复校验」，因为主仓**从未校验**。

## 6. 「不得只在文档里定义权限」的落实声明

| 指令要求 | 本批次状态 | 说明 |
|---|---|---|
| 不能只在文档定义权限而调用链无条件执行 | ⚠ **当前生产调用链确实仍无条件执行** | 本批次 R3 未授权，**无法修复**。如实登记为 `B005-R01` |
| 需有明确实施方案 | ✅ 本节 §5 已给规则；A005-05 给令牌协议；A005-06 给审计 | 方案齐备，**实施需 R3** |
| 不得声称已生效 | ✅ 本文件首行即声明 | — |

## 7. 需用户裁定

| ID | 决策 |
|---|---|
| **D-01** | 是否接受 L0/L1/L2 ↔ `READ/SAFE_ACTION/DANGEROUS` 映射 |
| **D-09** | 是否批准后续将 `run_quality_control` 从 `READ` 改为 `SAFE_ACTION`（需 R3） |
| **D-10** | 是否为 `prepare_report`/`export_report` 增加 `requires_confirmation`（需 R3） |

## 8. UNKNOWN

| # | UNKNOWN |
|---|---|
| 1 | ~~`run_quality_control` 是否真的写文件~~ → **已核实：不写文件**（`qc.py` 零写操作，`_run_quality_control` 仅 `return run_full_qc(...)`） | 已解决；PERM-01 严重度下调 |
| 2 | `render_sample` / `prepare_report` 的写入目标是否可能覆盖既有产物（未核实路径拼接） |
| 3 | 生产环境是否存在 `RE0_SEG_TIMEOUT` 覆盖（未读环境） |
| 4 | `run_full_qc` 的最坏耗时（影响 Adapter 是否需要为「计算型 READ」加软超时） |
