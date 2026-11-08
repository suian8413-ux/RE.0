# M4-A 数据持久化架构方案

> 状态：**方案待批**（未实施）
> 分支：`feature/v5-imaging-migration` @ `8f9320c`
> 范围：M4-A 数据持久化架构选型与设计；同时给出 M4-C / M4-E 的前置依赖
> 约束：不改 V4.3.1 冻结文件；不接触生产库；不引入需要运维的新中间件

---

## 1. 这份方案要决定什么

计划书 §M4-A 的要求是「数据持久化架构」。落地前必须先回答三个会锁定后续所有子阶段的问题：

| # | 决策点 | 影响范围 | 本方案建议 |
|---|---|---|---|
| D-1 | 产物库与事实库**合并还是分离** | M4-B 全部接口、M6 分区合并 | **分离**（保留双库） |
| D-2 | 是否引入**新的存储技术**（ORM / Postgres / DuckDB） | 部署形态、M6 上线 | **不引入** |
| D-3 | **状态恢复**的语义（票据是否落盘） | M4-E、R-5 跨进程问题 | **票据不落盘**，改用重新签发 |

选型错误的代价：D-1 选错要在 M6 返工两套 API；D-3 选错会把一次性凭证写成长期可重放凭证，**安全等级下降**。

---

## 2. 现状盘点（全部为代码实测，非推测）

### 2.1 当前有两个 SQLite 库

| 库 | 路径 | 表 | 索引 | `user_version` | journal |
|---|---|---|---|---|---|
| `agent_context.db` | `output/agent/` | `files` `conversations` `tasks` `task_events` | 3 | **0** | WAL ✅ |
| `artifact_registry.sqlite3` | `artifacts/` | `artifacts` `qc_reports` | 2 | **0** | **delete** ❌ |

实测命令与输出：

```
agent_context:     user_version=0 journal=wal
  tables: ['files','conversations','tasks','task_events']
artifact_registry: user_version=0 journal=delete
  tables: ['artifacts','qc_reports']
```

### 2.2 已有的迁移机制是假的

`src/agent/context/store.py:100` 的 `_ensure_schema()`：

```python
connection.executescript(_SCHEMA)          # 全是 CREATE TABLE IF NOT EXISTS
columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
if "worker_id" not in columns:             # 硬编码、只针对一列
    connection.execute("ALTER TABLE tasks ADD COLUMN worker_id TEXT NOT NULL DEFAULT ''")
```

问题：

1. **`CREATE TABLE IF NOT EXISTS` 对已存在的表完全不生效**。旧库升级到新代码时，新加的列永远不会出现，代码却按新 schema 读写 → `no such column`。
2. 唯一的 `ALTER` 是**硬编码单列**，加第二列就要再写一段 if，不可累积。
3. `user_version=0` 意味着**无法判断一个库处于哪个版本**，也就无法安全地跳过或重放迁移。

M4-B 至少要给 `tasks` 加 `sample_id`、给 `samples` 建表。不先修这个，M4-B 一旦部署到有存量数据的目录就会崩。

### 2.3 产物库的并发设置缺失

`src/imaging/artifacts.py:126`：

```python
def _connect(self) -> sqlite3.Connection:
    conn = sqlite3.connect(str(self.db_path))   # timeout 默认 5s
    conn.row_factory = sqlite3.Row
    return conn                                  # 没有 WAL，没有 busy_timeout
```

对比 `ContextStore._connect()`（`store.py:90`）有 `journal_mode=WAL` + `busy_timeout=30000`。

后果：两个并发任务同时 `collect_imaging_result` 时，读会被写阻塞、写会互相 `database is locked`（5 秒后抛异常）。M3-D 的 R-5 只测了**票据账本**的并发，没测**产物库**的并发——这里是一个未登记的缺口。

### 2.4 `sample_id` 没有实体表

产物表里 `sample_id` 是字符串外键，但**不存在 `samples` 表**：

```
artifacts(sample_id) ──┐
qc_reports(sample_id) ─┴─→ 没有对应的 samples 表
```

样本的 `jaw` / `mode` / `sample_kind` / `status` / 创建时间目前只存在于：
- `output/<sample_id>/manifest.json`（V4 事实源）
- `output/<sample_id>/viewport_manifest.json`（M4-C 契约）

也就是说**样本元信息 100% 在文件里，库里只有索引**。M4-B 要做「病例列表」接口时，只能扫目录——每个请求 `iterdir()` + 读 JSON，无法分页、无法按时间排序、无法按状态过滤。

另注：`m3b_isolated/sample_registry.json` 是测试夹具，`src/` 下**没有任何生产代码引用它**（已 grep 确认）。不要误以为已有样本注册表。

### 2.5 跨库写入没有事务边界

`collect_imaging_result` 的真实写序列（`imaging_tools.py:279-313`）：

```
1. 校验 output/<sample>/manifest.json 存在
2. adapter.process_sample()  →  写 artifacts 库（register + save_qc）
3. 写 output/<sample>/viewport_manifest.json
4. 返回
```

`_persist_task_state` 则写 `agent_context.db`。**两个库、两个连接、无协调**。进程在 2 和 3 之间崩溃 → 库里已登记产物，但视口 manifest 不存在 → M4-C 前端拿不到视图。

### 2.6 `artifacts` 用 `INSERT OR REPLACE`

`artifact_id` 由 `sha256(sample:kind:fdi:fmt:rel)[:16]` 生成，所以重复 collect 是幂等覆盖，这点是对的。但 `INSERT OR REPLACE` 语义上是 **DELETE + INSERT**，一旦将来加外键（如 `task_artifacts.artifact_id REFERENCES artifacts`），会触发级联删除。M4-A 加关联表时必须注意。

---

## 3. 核心判据：事实 vs 派生

这是整个方案的支点。两类数据的**可重建性**完全不同，因此保护等级必须不同。

| 维度 | **事实数据**（fact） | **派生数据**（derived） |
|---|---|---|
| 内容 | 用户上传的文件、用户发起的任务、会话、事件流 | 样本、产物登记、QC 记录、视口 manifest |
| 存在位置 | `agent_context.db` | `artifact_registry.sqlite3` |
| 丢失后能否恢复 | **不能**（用户没说第二遍就没了） | **能**（扫磁盘 + 读 manifest 重建） |
| 事实源 | 数据库本身 | **磁盘文件**（`output/<sample>/`） |
| 迁移要求 | 必须版本化 + 备份 + 可回滚 | 可以 `DROP TABLE` 后重扫 |
| 一致性要求 | 严格原子 | 最终一致即可（可补偿） |
| 损坏处置 | 从备份恢复，否则数据丢失 | 删库重扫 |

**推论：跨库一致性不需要分布式事务。** 因为派生库随时可以重算，崩溃后的正确动作是「跑一次 reconciliation」，而不是「两阶段提交」。这消除了方案里最大的一块复杂度。

### 3.1 事实源的层级（不可颠倒）

```
Level 1  output/<sample_id>/manifest.json + tooth_*.stl/glb   ← 唯一真相
Level 2  artifact_registry.sqlite3                            ← 真相的索引
Level 3  agent_context.db.tasks.plan_json                     ← 用户意图的快照
```

任何 Level 2 / 3 的内容与 Level 1 冲突时，**以 Level 1 为准**。M3-D 的 R-6 已经用「污染 DB」验证过工具层不信 DB（`artifact_record_invalid` / `artifact_integrity_mismatch`），这个原则要在 M4-A 固化成 `reconcile()`。

---

## 4. 候选方案对比

### 方案 A：合并为单库

把 `artifacts` / `qc_reports` 迁进 `agent_context.db`。

| 优点 | 缺点 |
|---|---|
| 单库单事务，跨表 JOIN 简单 | **破坏 M3-A 已确立的安全边界**：「产物登记库是独立业务库，不是生产 `agent_context.db`」（`app.py:1284` 原注释） |
| 只需一套迁移 | 派生库无法独立重建——想清理产物索引就得动事实库 |
| 运维简单 | WAL 写锁全局竞争：产物批量登记会阻塞任务状态写入 |

**否决**：把可丢弃的数据和不可丢弃的数据放进同一个事务域，等于让「重建索引」这个安全操作变成危险操作。

### 方案 B：保持双库 + 补齐各自的工程化

不合并，但把两库都升级到同一工程标准（版本化迁移、统一并发设置、显式关联、补偿机制）。

| 优点 | 缺点 |
|---|---|
| 保住事实/派生的边界 | 需要显式维护跨库关联 |
| 派生库可随时重建 | 跨库查询要两次查询 + 应用层拼接 |
| 迁移影响面小 | 无跨库事务（用补偿替代，见 §5.4） |

**推荐**。

### 方案 C：引入 ORM / 外部数据库

SQLAlchemy / Postgres / DuckDB。

**否决理由（按重要性排序）**：

1. **部署形态**：RE.0 现在是单机、`127.0.0.1`、零运维。引入 Postgres 意味着用户要装服务、配端口、管备份。计划书从未授权改变部署形态。
2. **数据量**：单样本 14 牙 × 2 格式 ≈ 30 条记录。全库万级。SQLite 在这个量级是过设计都算不上的选择。
3. **ORM 会掩盖真实 schema**：M6 要做双账本合并和分区合并，需要精确控制每条 SQL。ORM 的惰性加载/隐式事务反而增加不确定性。
4. **可审计性**：M3 全系列报告的证据都是「直接读 SQLite 验证真实落盘」。加一层 ORM 会让证据链变长。

结论：**M4 不引入任何新依赖**。

### 4.1 决策

采纳 **方案 B**，按 §5 的设计实施。

---

## 5. 推荐方案详细设计

### 5.1 迁移框架（解决 §2.2）

统一到 `src/agent/persistence/migrations.py`，两个库共用：

```python
# 有序、只增不改、每个迁移幂等
Migration = tuple[int, str, Callable[[sqlite3.Connection], None]]

CONTEXT_MIGRATIONS: list[Migration] = [
    (1, "baseline_v431",        _noop),              # 既有 4 表，仅回填版本号
    (2, "tasks.worker_id",      _m2_worker_id),      # 收编现有 ad-hoc ALTER
    (3, "tasks.sample_id",      _m3_task_sample),    # M4-B 需要
    (4, "task_artifacts",       _m4_task_artifacts), # 任务↔产物显式边
]

ARTIFACT_MIGRATIONS: list[Migration] = [
    (1, "baseline_m3b",         _noop),
    (2, "samples",              _m2_samples),        # 见 §5.2
    (3, "artifacts.indexes",    _m3_artifact_idx),   # (sample_id, kind)
]
```

执行语义：

```
current = PRAGMA user_version
if current == 0 and 表已存在:      # V4.3.1 / M3-B 的老库
    current = 1                    # 认定为 baseline，不重建
for version, name, fn in MIGRATIONS:
    if version <= current: continue
    BEGIN IMMEDIATE
        fn(conn)
        PRAGMA user_version = version     # 同一事务内提交
    COMMIT
```

关键约束：

1. **迁移只在事务内改 `user_version`**，失败则整体回滚，不会出现「列加了但版本没升」的半状态。
2. **迁移只增不改**。已发布的迁移禁止修改（改了就与线上库的 `user_version` 语义脱节）。
3. **启动时校验**：`user_version > 代码已知最大版本` → 拒绝启动并明确报错（防止新版库被旧代码打开后写坏）。
4. 迁移前对**事实库**做一次 `VACUUM INTO` 备份（SQLite 原生，原子、不锁读）；派生库不备份。

### 5.2 数据模型

#### 事实库 `agent_context.db`（新增 1 表 + 2 列）

```sql
-- 任务 ↔ 产物的显式关联（解决 §2.4 的隐式约定）
CREATE TABLE task_artifacts (
    task_id     TEXT NOT NULL,
    artifact_id TEXT NOT NULL,          -- 逻辑引用派生库，不设 FK（跨库无法约束）
    sample_id   TEXT NOT NULL,
    step_id     TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    PRIMARY KEY (task_id, artifact_id)
);
CREATE INDEX idx_task_artifacts_sample ON task_artifacts(sample_id);

ALTER TABLE tasks ADD COLUMN sample_id TEXT NOT NULL DEFAULT '';   -- 任务产出哪个样本
ALTER TABLE tasks ADD COLUMN issuer_instance_id TEXT NOT NULL DEFAULT '';  -- 见 §5.5
```

#### 派生库 `artifact_registry.sqlite3`（新增 1 表）

```sql
CREATE TABLE samples (
    sample_id    TEXT PRIMARY KEY,
    sample_kind  TEXT NOT NULL,          -- synthetic / uploaded / real
    jaw          TEXT NOT NULL DEFAULT 'unknown',
    mode         TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL,          -- registered / incomplete / failed
    tooth_count  INTEGER NOT NULL DEFAULT 0,
    source_path  TEXT NOT NULL DEFAULT '',   -- 原始输入（相对项目根）
    manifest_sha TEXT NOT NULL DEFAULT '',   -- manifest.json 的哈希，用于检测变更
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
```

**为什么 `samples` 放派生库而不是事实库**：样本信息可由 `output/<id>/manifest.json` 100% 重建（含 jaw/mode/kind/tooth_count）。放进事实库会让「重建索引」变成「重写事实」。

**代价**：M4-B 的「病例列表」需要跨库——先查派生库拿 `sample_id` 列表，再查事实库补任务信息。这个代价可以接受：列表接口 90% 的字段来自派生库，只有「最近任务」需要第二次查询，而且可缓存。

### 5.3 统一并发设置（解决 §2.3）

抽 `src/agent/persistence/sqlite.py::connect(path)`：

```python
def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")     # 两库统一
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")      # 事实库内部 FK 生效
    conn.execute("PRAGMA synchronous=NORMAL")   # WAL 下的合理取舍
    return conn
```

`ArtifactStore` 与 `ContextStore` 全部改为调用它。**禁止任何地方直接 `sqlite3.connect`**——加一条 lint 断言进 M4-A 的测试。

`isolation_level=None` 意味着手动管理事务。这比 Python 的隐式事务更可预测（隐式事务会在 DDL 前自动提交，是迁移框架的经典坑）。

> **实施修正（M4-A 复审后落地，`069f382`）**：上面是初稿。实际实现有三处不同，
> 均为实测反馈驱动，以代码为准：
>
> 1. **不用全局 `isolation_level=None`**（ADR-007 已改）：`connect()` 保留 Python
>    隐式事务供业务使用，`raw_connect()` 才关掉它、交给 `transaction()` 显式控制。
> 2. **`journal_mode=WAL` 不再无脑执行**：它是库级持久设置，重复设置要抢写锁；
>    并发首次建库时输掉竞争的连接会停在 `SQLITE_READONLY`，之后每次写入都失败
>    （故障注入场景 6 实测约每 3 轮挂 1 轮）。改为 `_ensure_wal()` 先读后写。
> 3. **`synchronous` 没有采纳初稿的 `NORMAL`**：保持不变（SQLite 默认 `FULL`）。
>    改为 `NORMAL` 会牺牲「提交即落盘」的保证，与 M4-A「进程突然退出后能说清楚」
>    的目标冲突；若要为吞吐量换耐久性，必须单独立项评估。
>    `foreign_keys` 两库都开（默认），派生库没有 FK 声明所以无实际影响。

### 5.4 一致性策略（解决 §2.5）

不引入两阶段提交，改用**能力补偿**：

```python
def reconcile(store: ArtifactStore, root: Path,
              sample_id: str | None = None) -> ReconcileReport:
    """以磁盘为真相，修复派生库。幂等，可随时执行。"""
    # 1. 扫磁盘：output/<sample>/manifest.json + tooth_*.stl/glb
    # 2. 库里有、磁盘没有  → 删除记录（孤儿）
    # 3. 磁盘有、库里没有  → 补登记
    # 4. 两边都有、哈希不符 → 更新记录 + 记 warning
    # 5. 无 manifest 的目录 → 标记 samples.status='incomplete'
```

触发时机：

| 时机 | 范围 | 理由 |
|---|---|---|
| `collect_imaging_result` 成功后 | 单样本 | 顺带修复，成本≈0 |
| `get_viewport_manifest` 发现文件缺失 | 单样本 | 就地自愈 |
| 服务启动 | 全库（异步） | 崩溃后收敛 |
| 显式工具 `reconcile_artifacts`（M4-B 新增） | 可选范围 | 运维入口 |

`collect_imaging_result` 的写序列改为**先写文件、后写库**：

```
1. 校验 manifest
2. adapter.process_sample()  → 只计算，不落库
3. 写 viewport_manifest.json         ← 先落盘
4. 注册 samples + artifacts + qc     ← 后落库
5. 失败则文件留着（可被 reconcile 补登记），库不动
```

这样崩溃点从「库有文件无」变成「文件有库无」，而后者 `reconcile` 能自动修。

### 5.5 状态恢复（解决 §2.6 / M4-E 前置）

**核心决策：票据不落盘。**

| 方案 | 安全性 | 复杂度 | 结论 |
|---|---|---|---|
| 票据持久化到 DB | ❌ 一次性凭证变成长期可重放凭证；DB 泄露 = 全部可执行 | 中 | 否决 |
| 重启后旧票全失效，重新签发 | ✅ 票据生命周期 ≤ 单进程 | 低 | **采纳** |

实现：

1. 服务启动时扫描 `tasks.status = 'WAITING_CONFIRMATION'`，标记 `resume_required`。
2. 前端（M4-D）拿到该标记 → 显示「任务已恢复，请重新确认」，重新走一次确认流程。
3. `tasks.issuer_instance_id` 记录签发进程的实例 ID。`_prepare_grants` 发现票据的 issuer 与当前实例不符 → 返回 `ticket_from_other_instance`（明确错误），而不是含糊的「票据无效」。

第 3 点同时给 R-5 的跨进程问题一个**诚实的出口**：M6 若要多 worker，必须改成 sticky session 或把账本外置；在那之前，多 worker 部署会得到可诊断的错误而不是随机失败。

### 5.6 不做什么（明确边界）

- ❌ 不引入 ORM / 连接池 / 外部数据库
- ❌ 不做跨库分布式事务
- ❌ 不做票据持久化
- ❌ 不改 V4 冻结文件（`predictor.py` / `teeth_viewer_web.html`）
- ❌ 不动 M6 的双账本合并（C-01，属 §9.2）
- ❌ 不做数据加密 / 多租户隔离（计划书未要求；且会改变威胁模型）

---

## 6. 实施拆解

批准后按此顺序执行，每步独立可验收：

| 步骤 | 内容 | 验收 | 预估改动 |
|---|---|---|---|
| **M4-A1** | 迁移框架 + 两库接入 + 统一 `connect()` | 老库（`user_version=0`）升级不丢数据；重复启动幂等；版本超前时拒绝启动 | 新增 `persistence/` 3 文件，改 2 处 |
| **M4-A2** | `samples` 表 + `task_artifacts` 表 + `tasks` 两列 | 表结构断言；迁移可重放 | 迁移脚本 2 个 |
| **M4-A3** | `reconcile()` + 写序列调整（文件先于库） | 造「库多一条/少一条/哈希不符」三种脏数据，全部自愈；崩溃注入测试 | `artifacts.py` + `imaging_tools.py` |
| **M4-A4** | 启动恢复标记 + `issuer_instance_id` | 重启后待确认任务可续；跨实例票据报明确错误 | `agent_core.py` + `store.py` |

产出报告：`M4A_PERSISTENCE_REPORT.md`（含迁移前后数据一致性证据、崩溃注入记录）。

---

## 7. 风险与未决项

| # | 风险 | 等级 | 处置 |
|---|---|---|---|
| R-M4A-01 | 迁移过程中进程被杀 → 事务回滚，但备份文件残留 | 低 | 备份命名带时间戳，启动时清理 7 天前的 |
| R-M4A-02 | `INSERT OR REPLACE` 在加 FK 后触发级联删除 | 中 | 加 `task_artifacts` 时不设 FK（跨库）；`samples` 与 `artifacts` 同库，若加 FK 需先把 `INSERT OR REPLACE` 改 `ON CONFLICT DO UPDATE` |
| R-M4A-03 | 服务启动全库 reconcile 在大库上可能慢 | 低 | 异步执行 + 单次限时；当前数据量 < 万行，实测后定 |
| R-M4A-04 | `isolation_level=None` 后所有既有 `with conn:` 用法语义改变 | **中高** | A1 必须逐个 review 现有 `with self._connect()` 调用点（`artifacts.py` 4 处、`store.py` 约 10 处），改成显式 `BEGIN/COMMIT` |
| R-M4A-05 | 派生库重建期间读到空列表 | 低 | reconcile 用单事务写，读方看到的是旧快照 |

### 需要你确认的两点

1. **`samples` 表放派生库**（可重建，但 M4-B 列表接口要跨库查询）还是**放事实库**（查询简单，但「重建索引」会变成「重写事实」）？我建议前者，理由见 §5.2。
2. **M4-A 是否要顺带修 R-M3B-09**（`project_tools._validate_input_path()` 不校验路径在项目根内，V4 三个工具可读任意 `.obj/.stl/.ply`）？它属于 M3 登记的 M6 范围，但和 M4-A 改的是同一个写路径，一起改成本最低。

---

## 附：本方案引用的实测证据

| 论断 | 证据位置 |
|---|---|
| 两库 `user_version=0` | `PRAGMA user_version` 实测输出（§2.1） |
| 产物库是 `delete` journal | 同上 |
| 迁移是硬编码单列 | `src/agent/context/store.py:100-108` |
| 产物库无 WAL / busy_timeout | `src/imaging/artifacts.py:126-130` |
| `samples` 表不存在 | 两库表清单实测 |
| `sample_registry.json` 无生产引用 | `grep -rn sample_registry src/` 无结果 |
| 跨库无事务 | `imaging_tools.py:279-313` 与 `agent_core.py:357-372` 分属两库 |
| 工具层不信 DB | M3-D R-6，`M3D_SECURITY_AUDIT_REPORT.md` |
