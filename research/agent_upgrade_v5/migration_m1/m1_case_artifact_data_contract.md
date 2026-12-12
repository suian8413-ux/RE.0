# M1-C Case / Artifact 数据契约设计（WP-C）

- **文档编号**：`m1_case_artifact_data_contract`
- **关联决策**：`V5-M0-DECISION-001` D04（轻量病例模型）、D05（数据库与文件系统分工）
- **基线**：`main@83c28979`
- **本文件性质**：**设计 + ER 图 + 迁移策略，不含 DDL 执行、不含数据库修改**
- **硬约束**：M1 阶段**禁止**执行任何生产数据库迁移；本文件的 DDL 仅为 M2 实施蓝本

---

## 0. 三条设计前提

### 0.1 现状盘点（只读核查）

| 项 | 现状 | 证据 |
|---|---|---|
| SQLite 表 | **4 张**：`files`、`conversations`、`tasks`、`task_events`；另有 `chat_messages` | `store.py:22-75`、`:361-379` |
| `cases` 表 | **不存在** | `grep case_id` → 零命中 |
| `artifacts` 表 | **不存在** | `grep artifact_id` → 零命中 |
| `tasks` 有无 `case_id` | **无** | `store.py:48-61` |
| 产物事实源 | `output/<sample>/manifest.json` | `schemas.py:33-45` |
| 文件事实源 | `files` 表（含 `sha256` / `validation_status` / `mesh_json`） | `store.py:23-38` |
| 计划事实源 | **两个**：`tasks.plan_json` + 内存 `context.current_plan` | `store.py:56`、`context.py` |
| 另外两处"事实源" | `tasks.jsonl`（`output/agent/`）、`plans/*.json`（`output/agent/plans/`） | M0 已核实 198 个 plan 文件 |

**关键发现：同一个业务对象（一次分割的结果）目前有 4 处记录**：`manifest.json`、`tasks.plan_json`、`tasks.jsonl`、`plans/*.json`。这是 D05 明确禁止的"多重事实源"。

### 0.2 设计原则

> **数据库存"索引与关系"，文件系统存"内容与真相"。索引可由内容重建。**

推论（本设计的最重要一条）：

> **`manifest.json` 是产物级事实源，`artifacts` 表是它的可重建索引。**
> 任何 `artifacts` 行必须能从磁盘上的 manifest 重新推导出来。
> 若某字段无法从 manifest 推导，则该字段必须由任务事件派生，而不是人工填写。

这条原则的作用：即使 `artifacts` 表完全丢失，只要 `output/` 和 `task_events` 还在，就能 100% 重建。**不存在"表坏了数据就没了"的风险。**

### 0.3 与 D05 的对应

| D05 要求 | 本设计如何满足 |
|---|---|
| SQLite = 业务元数据事实源 | Case / Task / Plan / Step / Event / Artifact 的**关系与状态** |
| 文件系统 = 大文件存储 | `.obj/.stl/.glb/.json/.zip/.png` 全部落盘 |
| 数据库记录稳定标识、相对路径、哈希、版本、归属 | `artifacts` 表字段集合（§3.3） |
| 不允许同一对象多重事实源 | §5 逐项裁定 `tasks.jsonl` 与 `plans/` 的去向 |
| 不能直接删除或迁移现有 JSONL 与 plans | §5.3 给出"只读归档 + 逐步停写"方案 |

---

## 1. 实体关系图（ER）

```
                        ┌─────────────────────────┐
                        │        Case             │
                        │  （轻量病例工作单元）      │
                        │  case_id (PK)           │
                        │  display_name           │
                        │  jaw_scope              │
                        │  status                 │
                        │  created_at / updated_at│
                        └───────────┬─────────────┘
                                    │ 1
                                    │
                                    │ N
                        ┌───────────▼─────────────┐
                        │        Task             │
                        │  task_id (PK)           │
                        │  case_id (FK, 可空)      │◀── 新增字段
                        │  conversation_id        │
                        │  file_id (FK→files)     │
                        │  status                 │
                        │  plan_version           │
                        └───────────┬─────────────┘
                                    │ 1
                                    │
              ┌─────────────────────┼─────────────────────┐
              │ N                   │ N                   │ N
   ┌──────────▼────────┐  ┌─────────▼─────────┐  ┌────────▼─────────┐
   │  Plan (版本)       │  │   TaskEvent       │  │    Artifact      │
   │  task_id + version│  │  event_id (PK)    │  │  artifact_id(PK) │
   │  plan_json        │  │  event_type       │  │  case_id (FK)    │
   │  （已在 tasks 表） │  │  step_id          │  │  task_id (FK)    │
   └──────────┬────────┘  └───────────────────┘  │  step_id         │
              │ 1                                 │  kind            │
              │                                   │  rel_path        │
              │ N                                 │  sha256          │
   ┌──────────▼────────┐                          │  version         │
   │   Step (内嵌于     │                          │  parent_id       │
   │   plan_json，无表) │──────────────────────────▶│  source          │
   └───────────────────┘        产出               └──────────────────┘
                                                            │
                                                            │ N
                                                   ┌────────▼─────────┐
                                                   │   files          │
                                                   │  （上传输入，已有）│
                                                   └──────────────────┘

   ┌───────────────────┐
   │  Conversation     │  ← 与 Case 是"多对多"的弱关联：
   │  conversation_id  │     一个 Case 可跨多次会话讨论
   └───────────────────┘     一次会话可涉及多个 Case
```

### 1.1 关系基数

| 关系 | 基数 | 说明 |
|---|---|---|
| Case → Task | 1 : N | 一个病例可有多次分割/QC/导出任务 |
| Task → Plan | 1 : N（版本） | 重规划产生新版本，旧版本保留 |
| Plan → Step | 1 : N（内嵌） | Step 无独立表，存在 `plan_json` 里 |
| Step → Artifact | 1 : N | 一步可产出多个产物（N 个 STL + N 个 GLB + 1 manifest） |
| Task → Artifact | 1 : N | 冗余外键，便于按任务查询 |
| Case → Artifact | 1 : N | 冗余外键，便于按病例查询 |
| Conversation ↔ Case | N : M（弱） | **不建关联表**，通过 `Task.case_id` + `Task.conversation_id` 间接表达 |
| files → Artifact | 1 : N | 一个上传文件可参与多次分割 |

### 1.2 为什么 Step 不建表

- Step 生命周期完全隶属于 Plan（`planner.py:TaskPlan.steps`）
- Step 无跨计划引用需求
- 建表会引入"Step 表与 plan_json 里 steps 数组不一致"的新双源风险

**结论：Step 保持内嵌。** 需要按 step 查询时，从 `plan_json` 解析或用 `task_events.step_id` 索引。

### 1.3 为什么 Conversation 与 Case 不建关联表

D04 明确"不得将病例简单等同于一次聊天会话"。但它们确实有业务关联（同一病例可在多次会话中被讨论）。

建 M:N 关联表会引入"关联表与 Task 记录不一致"的风险。当前用 `Task` 作为唯一的连接点已经足够：

```sql
-- 某会话涉及的所有病例
SELECT DISTINCT case_id FROM tasks
WHERE conversation_id = ? AND case_id != '';

-- 某病例的所有讨论会话
SELECT DISTINCT conversation_id FROM tasks
WHERE case_id = ? AND conversation_id != '';
```

**当且仅当出现"讨论过但没产生任务"的需求时，才需要关联表。** 当前无此需求。

---

## 2. Case 模型

### 2.1 字段定义

| 字段 | 类型 | 必填 | 说明 | 为何需要 |
|---|---|---|---|---|
| `case_id` | TEXT PK | 是 | `case_<yyyymmdd>_<8hex>` | 稳定标识，永不复用 |
| `display_name` | TEXT | 是 | 用户可读名，默认取输入文件名去扩展名 | 用户认知锚点 |
| `jaw_scope` | TEXT | 是 | `lower` / `upper` / `both` / `unknown` | 上下颌是分割的必要参数 |
| `status` | TEXT | 是 | `active` / `archived` / `deleted` | 生命周期 |
| `source` | TEXT | 是 | `upload` / `sample_existing` / `derived` | 区分"新导入"与"已有产物归集" |
| `note` | TEXT | 否 | 自由备注 | 用户可写 |
| `created_at` | TEXT | 是 | `YYYY-MM-DD HH:MM:SS` | 与现有表风格一致 |
| `updated_at` | TEXT | 是 | 同上 | — |

### 2.2 明确**不包含**的字段（D04 要求）

| 不包含 | 理由 |
|---|---|
| `patient_name` / `patient_id` | D04 明令禁止引入患者身份信息 |
| `id_card` / `phone` / `address` | 同上 |
| `birth_date` / `gender` | 属于患者档案，不是病例工作单元 |
| `institution` / `department` | 属于部署配置，不是每个病例的属性 |
| `diagnosis` / `treatment_plan` | 属于临床决策，当前系统不做 |

**这条"不包含"清单必须写进代码注释**，防止后续有人"顺手加个患者姓名"。

### 2.3 关键设计：Case 是"工作单元"不是"患者档案"

```
患者档案（不做）          病例工作单元（做）
┌──────────────┐        ┌──────────────────┐
│ 张三          │        │ case_20261107_a3f│
│ 男 / 45 岁    │   ≠    │ 上颌              │
│ 病历号 001    │        │ 输入: scan.obj    │
│ 三次就诊记录   │        │ 任务: 2 次分割     │
└──────────────┘        │ 产物: 14 颗牙      │
                        └──────────────────┘
```

**一个 Case 对应"一次影像处理工作"，不跨时间累积。** 同一患者多次就诊 = 多个 Case，它们之间**没有关联**。这是刻意的简化——一旦建立患者实体，就要处理隐私、合规、脱敏，超出 V5 当前范围。

### 2.4 Case 与 Task 的关系

**新增 `tasks.case_id`（可空）。**

为什么可空：
- V4 遗留任务（38 条）没有 case 概念
- 只读查询类任务（`list_samples`）不需要 case
- 强制非空会阻断现有链路

**回填规则**：M2 迁移时，从 `tasks.plan_json` 里 `run_segmentation` 步骤的 `result.output_dir` 取目录名，映射为 `sample_id`，再归集为 `case_id = "case_legacy_" + sample_id`。无法归集的留空并记入 `NEEDS_REVIEW` 清单。

---

## 3. Artifact 模型

### 3.1 什么算 Artifact

| 算 | 不算 |
|---|---|
| `tooth_<FDI>.stl` 单牙网格 | `agent_context.db`（这是元数据库本身） |
| `tooth_<FDI>.glb` 单牙渲染件 | `tasks.jsonl`（待归档的日志，见 §5） |
| `manifest.json` | `plans/*.json`（同上） |
| `agent/metrics.json` | 临时文件 `*.tmp` |
| `agent/render_summary.json` | `__pycache__` 等构建产物 |
| `overview.png` 等渲染图 | — |
| 导出 `.zip` | — |
| `cut_preview/*.obj` | — |

**判定规则**：落在受管目录内、有稳定相对路径、可计算 sha256、被 manifest 或任务事件引用。

### 3.2 字段定义

| 字段 | 类型 | 说明 | 可从 manifest 推导？ |
|---|---|---|---|
| `artifact_id` | TEXT PK | `art_<16hex>` | ✗（新生） |
| `case_id` | TEXT FK | 归属病例 | ✓（由 output_dir 名映射） |
| `task_id` | TEXT FK | 产出任务 | ✓（由产出它的任务得知） |
| `step_id` | TEXT | 产出步骤 | ✓（同上） |
| `kind` | TEXT | 见 §3.3 | ✓（由扩展名 + 路径模式） |
| `rel_path` | TEXT | **相对 `<root>` 的路径** | ✓（由 output_dir 与文件名） |
| `sha256` | TEXT | 内容哈希 | ✓（计算文件得到） |
| `size_bytes` | INTEGER | 文件大小 | ✓ |
| `version` | INTEGER | 同一逻辑产物的第几版 | ✗（需与同 kind+scope 的已有记录比较） |
| `parent_id` | TEXT | 上一版 artifact_id | ✗（由 version 推导） |
| `fdi_id` | INTEGER | 牙位（仅单牙产物） | ✓（从文件名 `tooth_31.stl` 解析） |
| `jaw` | TEXT | `lower`/`upper` | ✓（manifest.jaw） |
| `source` | TEXT | `segmentation`/`render`/`report`/`export`/`cut_preview` | ✓（由产出步骤的 action） |
| `status` | TEXT | `present`/`missing`/`superseded` | ✗（需定期核验） |
| `created_at` | TEXT | 产出时间 | ✓（文件 mtime 或 task 完成时间） |

**7 个字段可推导，5 个不可。** 不可推导的字段（`artifact_id`/`version`/`parent_id`/`status`/`created_at` 的精确值）必须在重建时重新生成——这解释了为什么 `artifacts` 表**不能完全无状态**，但**可以完全重建**（重建后 `artifact_id` 会变，但 `rel_path + sha256` 不变，业务上等价）。

### 3.3 `kind` 枚举

| kind | 路径模式 | 说明 |
|---|---|---|
| `manifest` | `<sample>/manifest.json` | 产物清单（**本身也是事实源**） |
| `tooth_stl` | `<sample>/tooth_<fdi>.stl` | 单牙网格 |
| `tooth_glb` | `<sample>/tooth_<fdi>.glb` | 单牙渲染件 |
| `metrics` | `<sample>/agent/metrics.json` | 指标 |
| `render_summary` | `<sample>/agent/render_summary.json` | 渲染摘要 |
| `render_image` | `<sample>/agent/*.png` | 渲染图 |
| `report_zip` | `_reports/<sample>_<ts>.zip` | 导出包 |
| `cut_preview` | `cut_preview/<base>_cut_preview.obj` | 切割预览 |

### 3.4 `rel_path` 必须是相对路径

**强制规则**：`rel_path` 相对 `<root>`，**不允许绝对路径**。

理由：
1. 项目根目录可移动（当前 `D:\RE.0`，未来可能变）
2. 绝对路径会把开发机路径泄漏进数据库（M0 已发现 `state-badges.html` 曾需检查绝对路径泄漏）
3. 跨环境恢复时绝对路径必然失效

**反例（现状）**：`segmentation.py` 的 `manifest.input.path` 和 `manifest.model.path` 都是**绝对路径**（`str(input_path)` / `str(model_path.resolve())`）。

**处置**：`manifest.json` 保持绝对路径（它是 V4 既有格式，改动会破坏 V4 兼容），但 `artifacts.rel_path` 在入库时**转换为相对路径**。转换函数必须做 `is_relative_to(root)` 校验，越界则拒绝入库并记 `NEEDS_REVIEW`。

### 3.5 版本规则

```
逻辑产物标识 = (case_id, kind, fdi_id, jaw)
version = 同标识下已有记录的最大 version + 1
parent_id = 同标识下 version == 本次 version - 1 的 artifact_id
```

**什么情况产生新版本**：
- 同一病例重新分割（`unique_output_dir` 会生成新目录 `xxx_v431_<ts>`）
- 重新渲染
- 手动精修后保存（未来）

**什么情况不产生新版本**（覆盖）：
- 同一 `sample_id` 下重跑但 `overwrite=True`（当前默认 False，`schemas.py:12`）
- 这种情况**不应存在**——`unique_output_dir` 已保证不覆盖。若出现，记 `WARNING`。

### 3.6 产物生命周期

```
       产出
        │
        ▼
   ┌─────────┐   核验失败   ┌──────────┐
   │ present │────────────▶│ missing  │
   └────┬────┘              └────┬─────┘
        │                        │ 文件恢复
        │ 同标识新版本            │
        ▼                        ▼
   ┌───────────┐           ┌─────────┐
   │ superseded│           │ present │
   └───────────┘           └─────────┘
        │
        │ Case 归档/删除
        ▼
   （随 Case 一起进入 archived/deleted）
```

**`present` → `missing` 的检测**：定期核验（`verify_artifacts`）或按需核验（用户打开病例时）。

**关键约束：`missing` 不自动删除记录。** 文件消失是可恢复状态（可能只是挂载盘没插）。记录保留，`status` 标 `missing`。

---

## 4. 文件系统目录规划

### 4.1 现有结构（必须保持兼容）

```
<root>/
├── output/
│   ├── <sample_id>/                  ← 病例目录（= 当前事实上的 case）
│   │   ├── tooth_<FDI>.stl
│   │   ├── tooth_<FDI>.glb
│   │   ├── manifest.json
│   │   └── agent/
│   │       ├── metrics.json
│   │       ├── render_summary.json
│   │       └── *.png
│   ├── <base>_v431_<ts>/             ← unique_output_dir 生成
│   ├── cut_preview/
│   ├── _agent/
│   └── _reports/
├── models/finetuned/                 ← 模型权重（受保护）
└── data/processed/v5_uploads/        ← V5 上传
```

### 4.2 目标结构（M2 实施，**不改现有目录**）

```
<root>/
├── output/
│   └── （保持原样，不动）
├── data/
│   ├── processed/
│   │   └── v5_uploads/
│   │       └── case_<id>/            ← 新增：按 case 分目录
│   │           └── <8hex>_<name>.obj
│   └── cases/                        ← 新增：case 元数据镜像（可选）
│       └── case_<id>/
│           └── case.json             ← 与 DB 冗余？见 §4.4
├── models/                           ← 不动
└── exports/                          ← 新增：用户导出目标
    └── case_<id>/
```

**关键决策：`output/<sample_id>/` 的路径格式不改变。**

理由：改动会让 V4 的 `/output/<path>`、`/api/teeth/<sample>`、`/api/qc/<sample>` 全部失效，也会让 198 个历史 plan 里的绝对路径失效。**迁移期不能动它。**

Case 与 sample 的映射通过 `artifacts.rel_path` 的第一段实现：

```
rel_path = "output/00OMSZGW_v431_20261107_101530/tooth_31.stl"
           └─┬─┘ └──────────────┬──────────────┘
           固定前缀          第 2 段 = sample_id = case 的物理载体
```

### 4.3 命名规范

| 对象 | 规则 | 例 |
|---|---|---|
| `case_id` | `case_<yyyymmdd>_<8hex>` | `case_20261107_a3f9c1e2` |
| `artifact_id` | `art_<16hex>` | `art_7d2e9f0a1b3c4d5e` |
| 上传文件 | `<8hex>_<sanitized_original>` | `a3f9c1e2_scan.obj` |
| 分割目录 | 沿用 `unique_output_dir`，**不改** | `00OMSZGW_v431_20261107_101530` |
| 导出包 | `<sample_id>_<state>_<ts>.zip` | `00OMSZGW_seg_20261107_1020.zip` |

**所有 id 生成必须用 `uuid4().hex` 或 `secrets`，禁止时间戳单独作物一标识**（会碰撞）。

### 4.4 关于 `data/cases/<id>/case.json`

**决定：不建。**

理由：D05 要求"不允许对同一个业务对象形成互相冲突的独立事实源"。`case.json` + DB `cases` 表 = 两个 Case 事实源。

**替代**：Case 元数据**只在 DB**。文件系统只存 Case 的**输入文件与产物**（内容），不存 Case 的元数据（名称、状态）。

### 4.5 目录规划的一条硬约束

> **任何新增目录都不得成为新的"事实源"。**
>
> `output/` 下的内容由 manifest 自描述（事实源）；
> DB 记录索引（可重建）；
> 除此之外不允许第三处记录同一对象的状态。

---

## 5. `tasks.jsonl` 与 `plans/` 的去向（D05 要求"逐项盘点"）

### 5.1 逐项盘点

| 位置 | 内容 | 写入方 | 读取方 | 与 DB 是否重复 |
|---|---|---|---|---|
| `output/agent/tasks.jsonl` | 任务记录追加日志 | 待核实 | `/api/tasks` **回退路径** | **是**（与 `tasks` 表重复） |
| `output/agent/plans/*.json`（198 个） | 每个 plan 快照 | `save_plan()`（`service.py:240`） | 待核实 | **是**（与 `tasks.plan_json` 重复） |
| `output/agent/agent_context.db` | 4 表 | 各处 | 各处 | 主事实源 |

### 5.2 结论

| 对象 | 裁定 | 理由 |
|---|---|---|
| `tasks.jsonl` | **降级为只读归档**，停止新增写入 | `/api/tasks` 当前是"SQLite 优先，回退 jsonl"。DB 已成为主源，jsonl 只在 DB 不可用时兜底。保留读取能力，停止写入 |
| `plans/*.json`（198 个） | **保留不动，停止新增** | ①它们是历史证据，删除不可逆 ②`tasks.plan_json` 已含完整快照 ③但"停止写入"需确认无读取方依赖 |

### 5.3 迁移策略（**M1 不执行，M2 申请后执行**）

**Phase 1（只读核对，可立即做）**
1. 确认 `tasks.jsonl` 的写入点（`grep jsonl`）
2. 确认 `plans/` 的读取点（`grep save_plan / load_plan`）
3. 对比 `tasks.jsonl` 记录数 vs `tasks` 表行数，找出只存在于一方的记录

**Phase 2（停写，不改读）**
1. 注释掉 `tasks.jsonl` 的追加写入
2. 注释掉 `save_plan()` 调用（`service.py:240`，注意它在 `try/except OSError` 里，本身不致命）
3. **保留所有读取路径**，观察一个版本周期

**Phase 3（归档，不删除）**
1. `output/agent/plans/` → `output/agent/_archive/plans_20261107/`
2. `tasks.jsonl` → `output/agent/_archive/tasks_20261107.jsonl`
3. 归档后**不提供写入路径**，只提供只读查询

**Phase 4（可选，需单独授权）**
- 确认无引用后删除归档

**禁止**：在 Phase 1 未完成前执行任何 Phase 2+ 动作。**M1 只做 Phase 1 的设计，不执行。**

---

## 6. 数据库迁移策略（设计，不执行）

### 6.1 M2 需要的新增（DDL 蓝本，**本阶段不执行**）

```sql
-- 新增表 1：cases
CREATE TABLE IF NOT EXISTS cases (
    case_id       TEXT PRIMARY KEY,
    display_name  TEXT NOT NULL,
    jaw_scope     TEXT NOT NULL DEFAULT 'unknown',
    status        TEXT NOT NULL DEFAULT 'active',
    source        TEXT NOT NULL DEFAULT 'upload',
    note          TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status, updated_at);

-- 新增表 2：artifacts
CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id  TEXT PRIMARY KEY,
    case_id      TEXT NOT NULL DEFAULT '',
    task_id      TEXT NOT NULL DEFAULT '',
    step_id      TEXT NOT NULL DEFAULT '',
    kind         TEXT NOT NULL,
    rel_path     TEXT NOT NULL,
    sha256       TEXT NOT NULL,
    size_bytes   INTEGER NOT NULL DEFAULT 0,
    version      INTEGER NOT NULL DEFAULT 1,
    parent_id    TEXT NOT NULL DEFAULT '',
    fdi_id       INTEGER,
    jaw          TEXT NOT NULL DEFAULT '',
    source       TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'present',
    created_at   TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_artifacts_path
    ON artifacts(rel_path, sha256);
CREATE INDEX IF NOT EXISTS idx_artifacts_case
    ON artifacts(case_id, kind, fdi_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_task
    ON artifacts(task_id, kind);

-- 修改表：tasks 增加 case_id（可空，向后兼容）
ALTER TABLE tasks ADD COLUMN case_id TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS idx_tasks_case ON tasks(case_id, created_at);
```

### 6.2 迁移的四条安全规则

| 规则 | 理由 |
|---|---|
| 只 `CREATE TABLE IF NOT EXISTS` + `ALTER TABLE ADD COLUMN` | 两者都是**可重入**操作，重复执行无副作用。与现有 `_ensure_schema()` 的做法一致（`store.py:107-117`） |
| **不 `DROP`、不 `RENAME`、不改既有列类型** | 不可逆 |
| 新列一律带 `DEFAULT` | 存量行自动填充，无需 UPDATE |
| 迁移前必须做全库备份（文件级拷贝） | 唯一可靠的退路 |

### 6.3 回填脚本设计（不执行）

```python
# 伪代码：从磁盘重建 artifacts
for sample_dir in (root / "output").iterdir():
    manifest = sample_dir / "manifest.json"
    if not manifest.is_file(): continue        # 跳过非产物目录
    m = json.loads(manifest.read_text())
    case_id = ensure_case_for_sample(sample_dir.name, m)
    for tooth in m["teeth"]:
        upsert_artifact(kind="tooth_stl", rel_path=rel(tooth["stl_path"]), ...)
        upsert_artifact(kind="tooth_glb", rel_path=rel(tooth["glb_path"]), ...)
    upsert_artifact(kind="manifest", rel_path=rel(manifest), ...)
```

**幂等性**：`upsert` 以 `(rel_path, sha256)` 为唯一键。重复执行不产生重复行。

**可验证性**：回填后应满足 `SELECT COUNT(*) FROM artifacts WHERE kind='tooth_stl'` == `find output -name "tooth_*.stl" | wc -l`。

### 6.4 一个必须回答的问题：`files` 表与 `artifacts` 表的关系

| | `files` | `artifacts` |
|---|---|---|
| 存什么 | **输入**（用户上传的网格） | **产物**（系统生成的结果） |
| 谁产生 | 用户 | 工具执行 |
| 是否可重算 | 否（用户的东西） | 是（可重跑分割） |
| 共享 `sha256` | 是 | 是 |

**决定：两表分立，不合并。**

理由：输入与产物的生命周期、权限、可重建性完全不同。合并会让"用户删了上传文件但产物还在"这类场景无法表达。

**关联方式**：`manifest.input.sha256` == `files.sha256`，通过 sha256 弱关联，不建外键。

---

## 7. 删除与恢复策略

### 7.1 三级删除

| 级别 | 动作 | 可恢复 | 触发 |
|---|---|---|---|
| **L1 软删除** | `cases.status = 'deleted'`；产物文件**不动** | 是（改回 `active`） | 用户点"删除病例" |
| **L2 归档** | 目录移到 `output/agent/_archive/cases_<ts>/` | 是（移回） | 用户点"归档"或超过 N 天 |
| **L3 物理删除** | 删目录 + 删 DB 行 | **否** | **需二次确认 + 单独授权** |

**默认只做 L1。** L2 需用户显式操作。L3 在 V5 当前阶段**不提供**。

### 7.2 为什么 L3 不提供

- 医学影像产物可能是审计证据
- 误删不可逆
- 当前无"存储配额"压力

若未来需要，必须先有：回收站（可恢复 N 天）+ 二次确认 + 操作审计 + 单独授权。

### 7.3 恢复路径

| 场景 | 恢复方式 |
|---|---|
| 误标 deleted | `UPDATE cases SET status='active'` |
| 文件被外部删除 | `status` 标 `missing`，重新分割生成新版本 |
| DB 损坏 | 从 `manifest.json` 重建（§6.3） |
| `artifacts` 表丢失 | 同上，完全重建 |

---

## 8. 与现有代码的兼容性核验

| 现有接口 | 是否受影响 | 说明 |
|---|---|---|
| `/output/<path>`（静态服务） | **否** | 目录结构不变 |
| `/api/teeth/<sample>` | **否** | 仍返回 `{name, glb_url}` |
| `/api/qc/<sample_id>` | **否** | `run_full_qc` 签名不变 |
| `/api/samples` | **否** | 仍扫 `output/` 目录 |
| `TaskService.payload()` | **是**（新增 `case_id` 字段） | 向后兼容（新增字段） |
| `tasks.list()` | **是**（新增列） | `SELECT *` 自动包含，旧消费者忽略即可 |
| `save_plan()` | 计划停写 | 见 §5.3 Phase 2 |
| `manifest.json` 格式 | **否** | 不改 `schemas.py` |

**结论：本设计对现有读取路径零破坏。** 唯一的行为变化是"停止写 `plans/`"，且这是 Phase 2 的事。

---

## 9. 本设计的边界

1. **不含 DDL 执行。** §6.1 的 SQL 是 M2 蓝本，M1 不执行。
2. **不含迁移脚本实现。** §6.3 是伪代码。
3. **未修改 `schemas.py`。** `manifest.json` 格式保持不变，`artifacts` 表是它的索引。
4. **未修改 `store.py`。** 新增表的设计在 M2 申请后实施。
5. **§5 的 Phase 2+ 未执行**，仅做 Phase 1 的设计。

---

## 10. 三个待裁定项

| 编号 | 事项 | 选项 | 影响 |
|---|---|---|---|
| **M1C-D01** | `tasks.jsonl` 是否停止写入 | ①停写保留读（建议）②继续双写 ③只写不读 | 决定是否存在第三事实源 |
| **M1C-D02** | 历史 38 条任务的 `case_id` 如何回填 | ①按 `output_dir` 名归集（建议）②留空 ③全部归入一个 `case_legacy` | 影响历史数据可用性 |
| **M1C-D03** | Case 是否支持"跨输入合并"（同一患者上下颌分两次上传） | ①不支持，一 Case 一输入（建议）②支持多输入 | 影响 `cases` 表是否需要 `case_inputs` 关联表 |

**M1C-D03 影响最大**：若选 ②，需要新增 `case_inputs` 表，Case 与 files 变 M:N。建议选 ①，理由是"上下颌分两次上传"在当前 V5 不是主要场景，且可用两个 Case 表达。

---

**WP-C 设计完成。等待与 WP-A/B/D 联合一致性核验。**
