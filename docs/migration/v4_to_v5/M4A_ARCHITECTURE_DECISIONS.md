# M4-A 架构决策记录（ADR）

> 状态：**已批准，实施中**
> 批准人：项目负责人
> 批准时间：2026-11-08
> 基线：`feature/v5-imaging-migration` @ `8f9320c`（领先 `origin/main` 22 提交）
> 本文件为决策基线，**任何变更须新增 ADR 条目，不得原地修改已有决策**

---

## ADR-001 · 产物库与事实库保持分离（不合并）

**状态**：采纳
**日期**：2026-11-08
**取代**：无

### 上下文

当前存在两个 SQLite：

| 库 | 表 | `user_version` | journal |
|---|---|---|---|
| `output/agent/agent_context.db` | `files` `conversations` `tasks` `task_events` | 0 | WAL |
| `artifacts/artifact_registry.sqlite3` | `artifacts` `qc_reports` | 0 | delete |

### 决策

**不合并**。按「事实 / 派生」二分：

| | 事实库 | 派生库 |
|---|---|---|
| 内容 | 用户上传文件、任务、任务事件、必要业务状态 | samples、Artifact 索引、QC 索引 |
| 可重建性 | **不可重建** | 可由磁盘 + manifest 重建 |
| 迁移要求 | 版本化 + 备份 + 可回滚 | 可 DROP 重扫 |
| 一致性 | 严格原子 | 最终一致（reconcile 补偿） |

### 理由

1. 把可丢弃的索引与不可丢弃的事实放进同一事务域，会让「重建索引」这个安全操作变成危险操作。
2. 派生库需要能被独立清理/重建（磁盘重扫），事实库不能。
3. `app.py:1284` 已确立安全边界：「受控产物登记库是独立业务库，不是生产 `agent_context.db`」。

### 后果

- 跨库查询需两次查询 + 应用层拼接（M4-B 承担）。
- 跨库一致性由 `reconcile()` 补偿，**不引入分布式事务**。

---

## ADR-002 · `samples` 表放入派生库

**状态**：采纳
**日期**：2026-11-08
**决策人**：项目负责人确认

### 上下文

产物表的 `sample_id` 是字符串外键，但不存在 `samples` 实体表。样本元信息（jaw / mode / sample_kind / tooth_count）目前 100% 只在 `output/<id>/manifest.json` 里。

### 决策

`samples` 表建在**派生库** `artifact_registry.sqlite3`，不在事实库。

### 理由

样本信息可由 manifest + 磁盘文件 100% 重建。放入事实库会使「重建索引」变成「重写事实」，违反 ADR-001。

### 后果

- M4-B 的病例列表接口需跨库：派生库取样本与产物，事实库补任务信息。
- **要求**：跨库查询不得随意拼接两个 SQLite；须通过稳定 ID 关联，并显式标记索引同步状态（见 ADR-003）。

---

## ADR-003 · 跨库一致性策略：以磁盘为真相 + reconcile 补偿

**状态**：采纳
**日期**：2026-11-08

### 决策

1. 事实源层级不可颠倒：

```
Level 1  磁盘（output/<sample>/manifest.json + tooth_*.stl|glb + viewport_manifest.json）
Level 2  派生库（artifact_registry.sqlite3）
Level 3  事实库（agent_context.db.tasks.plan_json）
```

2. Level 2 / 3 与 Level 1 冲突时，**以 Level 1 为准**。
3. `reconcile()` 单向修复派生库：孤儿删除 / 缺失补登记 / 哈希更新 / 无 manifest 标 `incomplete`。幂等。
4. **查询方必须能看到索引同步状态**：`samples.status` ∈ `registered` / `incomplete` / `failed`；未完成索引的样本不得被当作已完整登记返回。

### 后果

- `collect_imaging_result` 写序列改为「先落文件、后落库」，使崩溃点从「库有文件无」（不可自愈）变为「文件有库无」（可自愈）。

---

## ADR-004 · 票据不落盘，重启后重新签发

**状态**：采纳
**日期**：2026-11-08

### 选项对比

| 方案 | 安全性 | 复杂度 | 结论 |
|---|---|---|---|
| 票据持久化到 DB | ❌ 一次性凭证变成长期可重放凭证；DB 泄露 = 全部可执行 | 中 | 否决 |
| 重启后旧票失效、重新签发 | ✅ 票据生命周期 ≤ 单进程 | 低 | **采纳** |

### 决策

1. `GrantAuthority` 保持纯内存，**票据不写任何持久化介质**。
2. 启动时扫描 `tasks.status = 'WAITING_CONFIRMATION'`，标记需恢复。
3. `tasks.issuer_instance_id` 记录签发实例；跨实例出示票据返回结构化错误 `ticket_from_other_instance`，而非含糊的「票据无效」。

### 后果

- 多 worker 部署在当前架构下**不支持**（R-5）。M6 若要多 worker，须 sticky session 或账本外置。
- 本决策使多 worker 得到**可诊断的错误**而非随机失败。

---

## ADR-005 · R-M3B-09 纳入 M4-A，作为独立安全项

**状态**：采纳
**日期**：2026-11-08
**决策人**：项目负责人确认

### 问题

`project_tools._validate_input_path()` 只做 `resolve()` + 扩展名白名单，**不校验路径在项目根内**。`run_segmentation` / `check_mesh` / `detect_jaw` 可读取项目根外任意 `.obj/.stl/.ply`。

### 决策

纳入 M4-A，编号 **A5**，独立子任务，不因「顺手」降低验收标准。

### 强制要求（10 条）

1. 明确允许读取的输入根目录。
2. 路径规范化与解析。
3. 防 `..` 穿越。
4. 防符号链接逃逸。
5. 校验真实文件类型，不只扩展名。
6. 检查路径授权与实际打开文件之间的 TOCTOU。
7. 三个工具统一路径安全策略。
8. 不影响正常项目内输入。
9. 越权返回明确结构化错误。
10. 补攻击用例与正常用例。

### 补充约束

- **不得只在 Agent 参数解析层拦截**，必须在实际文件读取边界执行校验。
- V4 CLI 若存在合法外部输入需求，须明确区分 CLI 与 V5 Agent 的授权边界，不为修安全而破坏合法工作流。

---

## ADR-006 · `user_version=0` 的基线探测（不得直接标记最新）

**状态**：采纳
**日期**：2026-11-08

### 问题

两个库存量均为 `user_version=0`，且既有 `_ensure_schema()` 用硬编码 `ALTER` 补 `worker_id`，无法判断库处于哪个版本。若把 `user_version=0` 一律视为「最新」，则含旧结构的库会被跳过迁移；若一律视为「最旧」，则会对已含新列的库重复执行 DDL。

### 决策

**按表结构探测基线版本**，而非按 `user_version` 猜测：

```python
def detect_baseline(conn) -> int:
    """返回库实际已到达的版本号（0 = 空库）。"""
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    if "tasks" not in tables:
        return 0                                  # 空库 → 从 1 开始跑
    cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
    if "worker_id" not in cols:
        return 1                                  # V4.3.1 原始结构
    return 2                                      # 已收编 ad-hoc ALTER
```

规则：

1. `user_version > 0` → 直接采用，与探测结果交叉校验，不一致则**拒绝启动**并报告（防人为篡改或半迁移）。
2. `user_version == 0` → 采用探测值，并在首次迁移时写回。

**实施补充（M4-A 复审后）**：上面的 `detect_baseline` 是决策阶段的简化版，只认
v1/v2。最终实现是 `detect_by_features` + 版本特征表，并且必须是**逐级累加**：

- 只看最高特征（「有 `chat_messages` 就是 v6」）会在「高版本对象在、低版本对象缺」
  的库上谎报 v6，导致 v5 被跳过、`task_artifacts` 永远补不上；
- v1 要求 V4.3.1 四表齐备，不只看 `tasks` 一张；
- 库里有表却认不出结构（`detected == 0`）→ **拒绝继续**，不得静默采用
  `user_version`（旧实现的 `if detected and ...` 正好漏了这一格）；
- 报错经 `explain` 回调列出缺失的结构特征，而不是只说「不一致」。

回归：A1 T18（16 条）。

---

## ADR-007 · 事务边界：不使用全局 `isolation_level=None`

**状态**：采纳
**日期**：2026-11-08

### 上下文

方案初稿提出统一 `isolation_level=None`，但会改变现有 24 处事务上下文语义（`store.py` 18 处、`artifacts.py` 6 处），使 `with conn:` 的隐式 BEGIN 失效。

### 决策

**不全局关闭自动提交**。改为两条明确通道：

| 用途 | API | 事务控制 |
|---|---|---|
| 业务读写 | `connect(path)` | 保留 Python 默认 DEFERRED 隐式事务，既有 `with conn:` 语义不变 |
| 严格原子 / 迁移 | `transaction(conn, mode)` | 显式 `BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK`，使用独立连接 |

### 理由

1. 消除 R-M4A-04 的「大面积语义变更」风险——不让修 bug 引入更多 bug。
2. 迁移需要 DDL 事务控制，业务代码不需要；两套通道各取所需。
3. 每个 `_session()` / `with self._connect()` 调用点仍需**逐个审查并登记原子性需求**（见 A1 审查表）。

---

## ADR-008 · 迁移框架的六项硬性能力

**状态**：采纳

| 能力 | 实现方式 |
|---|---|
| Schema 版本记录 | `PRAGMA user_version`，与迁移在同一事务内提交 |
| 顺序迁移 | 有序列表，只跑 `version > current` |
| 重复执行安全 | 每条迁移必须幂等；启动可反复调用 |
| 迁移失败处理 | 事务回滚；记录失败迁移号与异常到日志；不写 `user_version` |
| 备份与回滚策略 | 事实库迁移前 `VACUUM INTO` 备份；派生库不备份（可重建）。备份失败即**中止迁移**（不留无退路的变更） |
| 旧数据完整性验证 | 行数对比在**事务内**判定：一旦减少立即抛错、整链回滚（放在 COMMIT 之后等于损坏已落盘） |

版本超前处置：`user_version > 代码最大版本` → **拒绝启动**，明确报错「库由更新版本写入」。

结构探测（实施补充）：`detector` 必须**逐级累加**——v1..vN 的结构全齐备才承认 vN，
不得只看最高特征（否则「高版本对象在、低版本对象缺」的库会被谎报成高版本，
缺的那条迁移被跳过、对象永远补不上）。库里有表却认不出结构时**拒绝继续**，
不得静默信任 `user_version`。

---

## ADR-009 · 十项故障注入为强制验收项

**状态**：采纳
**日期**：2026-11-08
**决策人**：项目负责人要求

正常执行通过不等于持久化架构可靠。以下场景**必须**有自动化测试与预期结果，不得只写在设计文档中：

| # | 场景 | 预期结果 |
|---|---|---|
| 1 | 文件写入完成、数据库登记前进程退出 | 重启 reconcile 补登记，产物可用，不重复 |
| 2 | 数据库登记过程中进程退出 | 事务回滚，无半条记录；文件仍在，reconcile 可补 |
| 3 | Manifest 已写入，Artifact 索引缺失 | 标记 `samples.status='incomplete'`，查询方可见，不谎报完整 |
| 4 | Artifact 索引存在，磁盘文件不存在 | 孤儿记录被拒绝读取（`artifact_record_invalid`），reconcile 清理 |
| 5 | 迁移到一半异常 | 整体回滚，`user_version` 不变，库仍可用 |
| 6 | 两任务并发写产物库 | 均成功或一方明确失败；无 `database is locked`；无记录损坏 |
| 7 | 启动发现遗留临时文件 | 识别并清理/忽略，不当作正式产物登记 |
| 8 | 进程重启后旧 Grant 被拒绝 | 结构化错误，明确「需重新确认」，不误报成功 |
| 9 | 不同 Worker 使用不匹配实例票据 | `ticket_from_other_instance`，可诊断 |
| 10 | reconcile 重复执行 | 不产生重复记录，不破坏已有产物，结果幂等 |

---

## 附：不可越过的边界

| 边界 | 说明 |
|---|---|
| 分支 | 仅在 `feature/v5-imaging-migration` / worktree `D:/RE.0_imaging_migration` |
| main | 不合并、不推送、不修改 |
| 其他 AI 分支 | 不合并 |
| V4.3.1 冻结文件 | `src/inference/predictor.py`、`src/ui/teeth_viewer_web.html` 不修改 |
| 生产数据 | 不接触，仅合成样本 |
| 新基础设施 | 不引入 ORM / PostgreSQL / Redis；若实际证据推翻决策，须先报告 |
| 测试结果 | 不得沿用 M3 的 311/311；M4-A 完成后须重新执行全量回归 |
