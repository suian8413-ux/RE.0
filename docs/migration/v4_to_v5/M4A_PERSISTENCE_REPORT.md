# M4-A 数据持久化 最终验收报告

- **计划编号**：RE0-V5-IMAGING-FULL-MIGRATION-002
- **阶段**：M4-A（数据持久化：迁移框架 / 数据模型 / 对账 / 启动恢复 / 路径安全 / 故障注入）
- **分支**：`feature/v5-imaging-migration`（未合并 main，未触碰其他分支）
- **基线链**：`8f9320c`（M4-A 起点）→ `d12a38b` A1 → `191583c` A2 → `eeb4e2e` A3 → `469d32e` A4 → `8fad786` A5 → `99cdb56` 故障注入 → `069f382` 审查修复
- **日期**：2026-11-08
- **结论**：**M4-A PASS**（587 项断言全绿 + 2 项环境 SKIP，见 §8）

---

## 1. 验收目标与达成方式

用户对 M4-A 的验收期望是这一句话：

> 即使 RE.0 在任务执行过程中突然退出，重新启动后也能准确知道任务走到了哪一步、
> 哪些文件真实存在、哪些产物登记有效，以及哪些任务需要恢复或人工处理。

四个问句各自对应一套机制，且都有**真实崩溃**（子进程 `os._exit(9)`）而非模拟的证据：

| 用户的问题 | 回答它的机制 | 证据 |
|---|---|---|
| 任务走到哪一步 | `tasks.status` + `plan_json` 步骤快照；`needs_confirm_step` 从快照提取 | A4 V8 / V14；故障注入 F1、F2 |
| 哪些文件真实存在 | 磁盘是真相：`reconcile` 重扫 `output/` 与 `artifacts/`，库只是索引 | A3 R4–R13；故障注入 F3、F4 |
| 哪些产物登记有效 | `samples.status` 三态 `registered` / `incomplete` / `failed`，查询方可见 | A3 R11、R12；A4 V10 |
| 哪些任务需恢复 | 五类分流 `resume_confirm` / `rerun` / `await_input` / `none`，外加 stale 告警 | A4 V8、V9、V13；故障注入 F7、F8 |

**没有实现的「假装」**：库里有、磁盘没有的登记一律清掉（A3 R13）；目录消失的样本如实报告而不是保持正常（A4 V16）；索引没同步完的样本标 `incomplete` 而不是「已登记」（A3 R12）。

---

## 2. 架构决策落地对照（ADR-001 ~ ADR-009）

| ADR | 决策 | 落地位置 | 验收 |
|---|---|---|---|
| 001 | 事实库与派生库不合并 | `agent_context.db`（版本化+备份） / `artifact_registry.sqlite3`（可重建、不备份） | A1 T3/T4/T9 |
| 002 | `samples` 放派生库 | `artifact_schema.py` v2 | A2 U1–U7 |
| 003 | 跨库一致性：磁盘为真相 + reconcile 补偿；稳定 ID 关联 | `src/imaging/reconcile.py`；`task_artifacts.artifact_id` 逻辑引用（无跨库 FK） | A3 R1–R13 |
| 004 | 票据不落盘，重启后重签；`<instance>.<secret>` | `authorization.py` | A4 V1–V7、V18；F8 |
| 005 | R-M3B-09 作为独立安全项 A5 | `src/agent/security/path_guard.py` + 三处读取边界 | A5 P1–P11 |
| 006 | `user_version=0` 按结构探测，不得直接标最新 | `context_schema.detect_context_version`（逐级累加） | A1 T3、T18 |
| 007 | 不用全局 `isolation_level=None`，两条通道分开 | `connect()`（业务隐式事务） / `raw_connect()+transaction()`（严格原子块） | A1 T11–T13 |
| 008 | 迁移框架六项硬性能力 | `migrations.py` | A1 T1–T8、T16–T21 |
| 009 | 十项故障注入为强制验收 | `test_fault_injection.py` | 77/77（§6） |

---

## 3. 五个子任务的交付内容

### 3.1 A1 迁移框架与统一连接（`d12a38b`，116 项）

- 版本化迁移：`PRAGMA user_version` **与迁移同事务**提交，不会出现「列加了版本没升」。
- 整链单事务：任一迁移失败，全部回滚，`user_version` 停在迁移前（T8）。
- 幂等：每条迁移 `IF NOT EXISTS` / 先探测列再 `ALTER`，启动可反复调用（T2、T10）。
- 探测**逐级累加**：v1..vN 结构齐备才承认 vN（T18）。旧实现「有 `chat_messages` 就是 v6」会在「高版本对象在、低版本对象缺」的库上谎报 v6，导致 v5 被跳过、`task_artifacts` 永远补不上。
- 认不出结构时拒绝：库里有表却对不上任何版本 → 抛错，不静默信任 `user_version`，也不往里加表（T18-9~13）。
- 备份：有版本号的库变更前 `VACUUM INTO`；备份失败**中止迁移**而不是无备份硬上。
- 行数完整性在**事务内**判定：一旦减少直接回滚（T19）。放在 COMMIT 之后等于损坏已落盘、报告无人读。
- 连接：`connect()` 保留 Python 隐式事务；`raw_connect()` 关闭它，交给 `transaction()` 显式 `BEGIN IMMEDIATE` / SAVEPOINT 嵌套（T11–T13）。
- 静态约束：`src/` 下不存在绕过统一策略的裸 `sqlite3.connect`（T15）。

### 3.2 A2 数据模型（`191583c`，81 项）

- `samples`：`sample_id` 主键、状态三态、`manifest_sha`、`source_path`；upsert 保留 `created_at`。
- `task_artifacts`：任务↔产物显式边，主键 `(task_id, artifact_id)`，`ON DELETE CASCADE`。
- `tasks.sample_id` / `tasks.issuer_instance_id` 由迁移链补齐。
- 会话消息 `seq` 并发安全（U14）：`读 MAX+1 → 插入` 用 `BEGIN IMMEDIATE` 包住，`client_msg_id` 撞唯一索引按幂等命中返回既有行。

### 3.3 A3 文件先于库 + reconcile（`eeb4e2e`，73 项）

- `prepare_sample()` 纯只读：不写文件、不写库（R1）。
- `persist_result()` 顺序固定：viewport manifest 落盘**之前**不得有任何库写入（R2）。
- `reconcile` 以磁盘为准：空库补登记、幂等、清孤儿、刷新哈希、目录消失移除、`dry_run` 只报告、单样本范围隔离（R4–R10）。
- 三态诚实：manifest 声明失败 → `failed` 但保留索引；manifest 损坏 → `incomplete`（R11、R12）。

### 3.4 A4 启动恢复与实例标识（`469d32e`，155 项）

- `recover_on_startup()`：扫非终态任务 → 五类分流；读 `output`/`artifacts` 下的残留临时文件**只报告不删除**。
- `issuer_instance_id` 落库；`stale` 判定区分「本实例上次留下的」与「别的实例留下的」。
- 票据 `<instance>.<secret>`：`instance_of()` / `accepts()`；跨实例出示返回可诊断错误，三个入口（`handle` / `replan` / `confirm`）统一答复（V18）。
- `GET /api/v5/startup`（`?recheck=1` 强制重跑），懒计算 + 缓存 + `RE0_SKIP_STARTUP_CHECK` 运维开关（V17）。
- 「只读」的范围写明：只读事实源；派生库会被 `reconcile` 增删、过期备份会被清理（V11 仍断言不写任务状态、不写事件）。

### 3.5 A5 R-M3B-09 路径安全（`8fad786`，85 项 / 2 SKIP）

七层校验，全部在**真实文件读取边界**执行，不在参数解析层：

1. 允许根白名单（`InputPolicy.for_project`，`RE0_INPUT_ROOTS` 可扩展）
2. `realpath` 规范化 + `normcase` 前缀比较
3. 拒绝 `..`
4. 防 symlink / Windows 目录联接逃逸（含 reparse point，`os.path.islink` 对 junction 返回 False）
5. 真实类型嗅探（不走扩展名）：PLY / STL-ascii / STL-binary（要求 `84+50n == size`）/ OBJ
6. TOCTOU：`open → fstat → 比对 st_dev/st_ino → 同句柄读`
7. 结构化错误：12 个错误码，`PathGuardError.to_dict()` 可 JSON 序列化

三个读取者统一（P7/P11）：`run_input_qc`（check_mesh）、`load_mesh_for_classifier`（detect_jaw）、`SegmentationBackend.run`（run_segmentation）。绕过工具层直调读取函数同样被拦（P11）。

CLI 与 Agent 的边界分开：`RE0_ALLOW_OUTSIDE_INPUT` / `InputPolicy.unrestricted_policy()` 只给 `cli.py` 用，V5 Agent 一律受限（默认不传 policy 也是受限的，P11-7/8）。

---

## 4. 用户批复中的两条附加要求

### 4.1 「跨库查询必须有明确一致性策略」（决定 1）

- `samples` 进派生库，但**不假装它是事实**：`samples.status` 明确标 `registered/incomplete/failed`，未完成索引的样本查询方看得见。
- 两库只通过**稳定 ID**（`sample_id` / `artifact_id`）关联，没有跨库外键、没有运行时拼接两个连接的临时查询。
- 不一致由 `reconcile` 修复，方向固定：磁盘 → 派生库；事实库只被 reconcile 读取，不被它写。
- 冲突以磁盘为准（A3 R13：库里多出来的记录被清除）。

### 4.2 「R-M3B-09 作为独立安全子任务，不得降低验收标准」（决定 2）

十条强制要求逐条落点见 `M4A5_PATH_SAFETY.md` 的对照表。其中两条最容易走形的，做法是：

- **不能只在参数解析层拦**：校验函数 `resolve_input()` 被三个真实读取者调用，工具层只做错误码转换；P11 专门绕过工具层直调读取函数，仍被拦。
- **不为安全破坏合法工作流**：P8 覆盖中文路径、空格、2 万三角面大文件、CLI 根外输入；H1 修复本身就是这条要求的直接结果（大 OBJ 曾被误判成「内容不是网格」）。

---

## 5. 十项故障注入（用户强制清单）

原则：**用真实崩溃，不用模拟**。F1/F2 起子进程，在指定点 `os._exit(9)`，不做任何清理。

| # | 场景 | 注入方式 | 关键断言 | 结果 |
|---|---|---|---|---|
| 1 | 文件写完、库未登记前退出 | 子进程写文件后 `os._exit(9)` | 重启后样本标 `incomplete`；`reconcile` 补齐登记且不重复 | ✅ |
| 2 | 登记中退出（写了一半） | 子进程写部分产物后 `os._exit(9)` | 件数如实（`2×牙数+1`），不冒充完整 | ✅ |
| 3 | Manifest 有、索引缺 | 删库保留磁盘 | 启动恢复报「索引缺失」并由 reconcile 补 | ✅ |
| 4 | 索引有、文件无 | 删文件保留库 | 孤儿登记被清除，样本目录消失则移除样本 | ✅ |
| 5 | 迁移中途异常 | 追加会抛错的迁移（新库 / 老库两段） | 整链回滚，`user_version` 不变，无半成品表 | ✅ |
| 6 | 两任务并发写产物库 | 双线程 + Barrier | 无异常、14 件产物不丢、仍 WAL、无需修复 | ✅ |
| 7 | 启动发现遗留临时文件 | 造 `*.tmp` / `*.part` / `~$*` | 报告列出但**不删除** | ✅ |
| 8 | 重启后旧 Grant 被拒 | 新进程 + 新账本出示旧票 | 拒绝且工具未执行 | ✅ |
| 9 | 不同 Worker 不匹配实例票据 | 两实例账本 | 拒绝原因可诊断；「被拒不等于被消费」 | ✅ |
| 10 | reconcile 重复执行 | 连续两次启动 | 第二次零新增零删除 | ✅ |

合计 **77 项断言**。场景 6 在本轮暴露出一个既有并发缺陷（见 §7.2），已修复。

---

## 6. 独立代码审查的问题闭环

审查结论：**必须修 4 项**（H1、M1、M2、M5），**建议修 7 项**。修复提交 `069f382`。

### 6.1 必修 4 项

| 编号 | 问题 | 修法 | 回归 |
|---|---|---|---|
| **H1**（高） | `_looks_obj` 只看前 64KB，约 2000 个顶点就吃满预算，真实牙颌网格的 `f` 行必在窗外 → 合法大 OBJ 被判 `input_type_mismatch` | 三级判定：头部同时有 v/f → 是 OBJ；头部有 v 且文件更大 → 读尾部 256KB 找 f（常数代价）；非常规 v/f 交错才退回有预算的顺序扫描。判定仍在那枚已校验的 fd 上完成，TOCTOU 窗口没变大 | A5 P12（10 项） |
| **M1**（中） | `detect_context_version` 只认最高特征；`if detected and ...` 让 `detected==0` 跳过交叉校验 | 逐级累加 `detect_by_features`（两条链共用）；`detected==0` 且库里有表 → 拒绝并列出缺失特征 | A1 T18（16 项） |
| **M2**（中） | 行数完整性校验在 COMMIT 之后，且 `report.ok` / `data_preserved` 无人消费 | 校验移入事务内，行数减少直接抛错回滚；`_ensure_schema` 真正消费报告 | A1 T19（10 项） |
| **M5**（中） | `ticket_from_other_instance` 未进可恢复白名单；且经 `inspect()` 在主链路上不可达 | `_prepare_grants` 单列第三返回值（据 `accepts()` 精确区分「别家的票」与「伪造票据」），三个入口统一答复；执行器把该码归入「待确认」而非 `failed` | A4 V18（19 项） |

### 6.2 建议 7 项：修了 3 项，其余 4 项明确接受

| 编号 | 处置 | 说明 |
|---|---|---|
| M3 备份条件/空库判定 | ✅ 已修 | 注释与代码不一致（说「有数据」实际按版本）；备份失败原来冒成 `OSError`（指向磁盘/权限）→ 改为 `MigrationError`「迁移前备份失败，已中止」 |
| M4 `add_message` seq 竞态 | ✅ 已修 | 见 §3.2；补 U14 |
| M6 「只读」承诺与实际不符 | ✅ 已修 | `recover_on_startup` 写明「只读事实源」，派生库会被 reconcile 增删、过期备份会被清理 |
| 宽泛 `except`（`agent_core.py:442`、`service.py:32`、`recovery.py:294`） | ⏸ 接受 | 这三处都是「附加信息失败不应影响主流程」的边界（事件回调、可选服务、启动报告字段）。收窄会把辅助失败升级成主流程失败，与本阶段目标相反。已在此记录取舍，不作为遗留缺陷 |
| L1 / L2 / L4 | ⏸ 接受 | 均为可读性/命名/重复代码类问题，不涉及行为正确性 |
| L8 / L9（TOCTOU 声明偏强） | ⏸ 接受 + 已在文档降调 | `M4A5_PATH_SAFETY.md`「已知限制」已写明：同句柄读消除了「校验与读取之间被换文件」，但不防御**已通过校验之后**文件内容被原地改写（同 inode 写）；需要更强保证要引入文件锁或内容哈希复核，属 M4-B 之后议题 |
| L10 | ⏸ 接受 | 与 L1 同类，不影响验收 |

### 6.3 审查明确「未发现问题」的部分（记录以备复核）

`_session()` 的 commit/rollback/close、读操作误用写事务、SAVEPOINT 成对、SQLite DDL 可事务回滚（`:memory:` 实测）、`_is_within` 根边界、`reject_dotdot` 不误伤、`accepts` 不构成后门、6 位前缀不泄漏票据、`instance_of` 多点解析、三处校验前均未打开文件。

---

## 7. 额外发现（本轮修掉的既有缺陷）

### 7.1 大 OBJ 被误判（H1 的实质影响）

不是「测试不足」，而是**真实牙颌数据必然触发**：一行 `v x y z` 约 30 字节，64KB 只装得下约 2000 个顶点，而临床网格动辄数万顶点。修复前，任何真实 `.obj` 输入都会在路径校验阶段被判「内容不是可识别网格」。

### 7.2 并发首次建库间歇失败（既有缺陷，非本轮引入）

- **现象**：故障注入场景 6「两任务并发写产物库」约每 3 轮挂 1 轮，报 `[v1 baseline_m3b] 迁移执行失败：attempt to write a readonly database`。真实双 worker 同时启动就会踩到。
- **基线复现**：在干净 HEAD（`99cdb56`）工作树上连跑 3 次，第 3 次同样 73/4。
- **根因**：`journal_mode` 是**库级持久设置**，却被写成每条连接都执行一次 `PRAGMA journal_mode=WAL`。重复设置对**结果**是幂等的，对**代价**不是——它要抢写锁，Windows 上输掉竞争的那条连接会停在 `SQLITE_READONLY`，之后每次写入都失败。两条连接路径（`connect` / `raw_connect`）都有这个问题。
- **修法**：`_ensure_wal()` 先读当前模式，已是 WAL 就只读一次头、不再抢锁；另给迁移链加了**有界重试**（只对 `locked`/`busy`/`readonly` 生效，非瞬时错误只尝试一次，避免把真 bug 掩盖成「重试也没用」）。
- **验证**：同一压测脚本修复前第 0 轮即失败，修复后 15/15 通过；整套 M4-A 连跑 3 轮全绿。确定性用例 A1 T21 用 `set_trace_callback` 直接观测「已是 WAL 时不再发出切换语句」。

---

## 8. 全量回归（本轮重新执行，未沿用任何旧数字）

### 8.1 M4-A 验收

| 套件 | 断言 | 结果 |
|---|---|---|
| A1 迁移框架与统一连接 | 116 | ✅ 116/0 |
| A2 数据模型与索引关系 | 81 | ✅ 81/0 |
| A3 文件先于库与 reconcile | 73 | ✅ 73/0 |
| A4 启动恢复与实例标识 | 155 | ✅ 155/0 |
| A5 路径安全（R-M3B-09） | 87 | ✅ 85/0，**2 SKIP** |
| 十项故障注入 | 77 | ✅ 77/0 |
| **小计** | **589** | **✅ 587 PASS / 0 FAIL / 2 SKIP** |

连跑 3 轮，六套件数字完全一致（含耗时波动范围内）。

### 8.2 既有阶段回归

| 阶段 | 结果 |
|---|---|
| M2-B 隔离测试 | ✅ 8/0 |
| M3-A 八项 P0 安全 | ✅ 7/0 |
| M3-B 影像工具接入 | ✅ 76/0 |
| M3-C Agent 调用链 | ✅ 104/0 |
| M3-D 安全复核 | ✅ 50/0 |

### 8.3 单元测试

| 套件 | 结果 |
|---|---|
| `test_v431_execution` | ✅ 18 |
| `test_v5_agent_core` | ✅ 10/10 |
| `test_v42_upload` | ✅ 15 |
| `test_tool_executor_v5` | ✅ 27/27 |
| `test_auto_jaw_backend` | ✅ 4/4 |
| `test_agent_tools` | ✅ 2/2 |
| `test_jaw_classifier` | ✅ 6/6 |
| `test_v431_recovery` | ✅ 13 |

### 8.4 环境依赖失败（与 M4-A 无关，已用基线对照确认）

隔离工作树缺少 gitignore 的真实样本（`00OMSZGW` / `01343APK`），以下 7 项在 **HEAD `99cdb56` 的干净工作树上同样失败**，逐条比对一致：

`test_qc_module`、`test_task_store`、`test_task_planner`、`test_agent_chat`（18/19）、`test_router_safety`、`test_intent_routing`、`test_agent_router`。

对照方法：`git worktree add … HEAD --detach` 建干净树 → 跑同一批用例 → 报错文本逐字相同 → `git worktree remove`。

---

## 9. 已知限制与残余风险

| # | 限制 | 影响 | 处置 |
|---|---|---|---|
| 1 | 文件级 symlink 的 2 条用例在本机 **SKIP**（Windows 需特权，`WinError 1314`） | 该分支用目录联接覆盖了同一代码路径，但文件级 symlink 本身未验证 | **换环境（Linux/macOS 或有特权的 Windows）必须复验**，见 §10 |
| 2 | `SegmentationBackend` 的残余风险：`predictor.py` 是 V4.3.1 冻结文件，只接受路径而非句柄 | 校验与 `predictor` 内部打开之间存在理论窗口 | 冻结文件不改是本轮边界；已在代码注释标注，留待解冻后改为传入已校验句柄 |
| 3 | TOCTOU 只保证「同句柄读」，不防「通过校验后原地改写同一 inode」 | 攻击者需已具备写该文件的权限 | 见 §6.2 L8/L9；如需更强保证要引入锁或哈希复核 |
| 4 | 会话消息 `seq` 依赖「只有一个写者路径」；若将来有别的代码直接 `INSERT INTO chat_messages` | 可能重号 | 已加注释；建议 M4-B 增加写入口唯一性静态检查 |
| 5 | 环境无 `pytest`，单元测试以脚本方式运行 | 无法用 `-k` 过滤 | 与既有工程约定一致，不阻塞 |
| 6 | 迁移链整体单事务，依赖「DDL 毫秒级」这一前提 | 将来若出现大数据量回填，会长时间持锁 | 已在 `migrations.py` 注释写明：届时分批 + 断点续传，并须补 ADR |

---

## 10. 换环境复验清单

在 Linux / macOS / 有特权的 Windows 上必须执行，通过后才可认为 A5 完整：

1. `test_a5_path_safety.py` 的 **P4-1 文件级符号链接逃逸**（期望：`input_symlink_escape`）
2. `test_a5_path_safety.py` 的 **P4-5 根内符号链接放行**（期望：正常通过）
3. 两项通过后，SKIP 数应从 2 降为 0，A5 记为 87/87

---

## 11. 边界遵守情况

| 边界（用户原文） | 执行情况 |
|---|---|
| 不合并其他 AI 分支、不改 main | ✅ 全程只在 `feature/v5-imaging-migration`，main 未动 |
| 不接触生产数据 | ✅ 所有测试在临时目录；未打开仓库外的真实库；仓储内的测试库仅由测试写入并还原 |
| 不改 V4.3.1 冻结文件 `src/inference/predictor.py`、`src/ui/teeth_viewer_web.html` | ✅ 未改（`git diff` 无这两个文件） |
| 不引入 ORM / PostgreSQL / Redis | ✅ 仅标准库 `sqlite3` 与既有依赖 |
| 不得沿用 M3 的 311/311，必须重新执行回归 | ✅ §8 全部为本轮重新执行的结果 |

---

## 12. 后续里程碑

| 阶段 | 内容 | 与本阶段的接口 |
|---|---|---|
| M4-B | 产物查询：分页/过滤/排序（v3 索引已就位） | 用 `samples` + `task_artifacts`；`incomplete` 样本查询方可见 |
| M4-C | 任务恢复执行（`resume_confirm` 真正续跑） | 用 A4 的分流结果；票据重签走 `GrantAuthority` |
| M4-D | 多实例部署（sticky session 或外置票据账本） | A4 已把跨实例拒绝做成可诊断，接外置账本时只需替换 `GrantAuthority` |
| M4-E | 观测与运维（备份策略、启动报告接入监控） | `GET /api/v5/startup` 已可直接被探针消费 |
| M5 | …… | —— |

---

## 13. 复现方式

```bash
cd /d/RE.0_imaging_migration/m4a_isolated

# 六套件（必须用项目 venv：系统 python 缺 numpy/trimesh）
for t in test_a1_migration test_a2_model test_a3_reconcile \
         test_a4_recovery test_a5_path_safety test_fault_injection; do
  /d/RE.0/.venv/Scripts/python.exe tests/$t.py
done

# 既有阶段
(cd ../m2_isolated   && /d/RE.0/.venv/Scripts/python.exe tests/run_all.py)
(cd ../m3_security   && /d/RE.0/.venv/Scripts/python.exe run_all.py)
(cd ../m3b_isolated  && /d/RE.0/.venv/Scripts/python.exe tests/run_all.py)
(cd ../m3c_isolated  && /d/RE.0/.venv/Scripts/python.exe tests/run_all.py)
(cd ../m3d_audit     && /d/RE.0/.venv/Scripts/python.exe run_all.py)
```

每套件的机器可读结果写入 `m4a_isolated/logs/*.json`（`a1`–`a5`、`fault_injection`），
其中含逐条 `name / ok / detail`，可直接用于回归比对。
