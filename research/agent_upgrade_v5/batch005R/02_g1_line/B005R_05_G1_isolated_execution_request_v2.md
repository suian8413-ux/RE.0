# B005R-05 G1 隔离执行授权申请 v2（两阶段）

**批次**：`V5-BATCH-20261107-005R`｜**任务**：B005R-05
**性质**：授权申请（**申请，不是授权**）
**状态**：`READY_FOR_USER_REVIEW`
**替换对象**：Batch005 `B005_04 §5` 的 G1-A1~A5（单阶段五项）
**本批次是否已执行**：**否**。未建 worktree、未启动服务、未截图、未上传

---

## 0. 为什么拆两阶段

Batch005 的 `G1-A1~A5` 是一次性五项放行。问题在于：

- A1（建 worktree）+ A2（启动）是**隔离验证**，成本低、风险低、结论确定；
- A3（浏览器）+ A4（复制病例）+ A5（上传）是**功能验收**，成本高、且已知 4 项必败（`B005_06`）。

**把两者绑在一起，等于用"必败的功能验收"绑架"可完成的隔离验证"。**

拆开后：第一阶段的结论**不受**功能缺失影响；第二阶段的失败也**不会**被误读为"隔离有问题"。

---

## 1. 第一阶段：隔离安全验证

### 1.1 授权项（仅两项）

| ID | 授权内容 | 具体动作 | 不涉及 |
|---|---|---|---|
| **G1R-A1** | 新建隔离 worktree | `git worktree add -b feature/v5-g1 "D:/RE.0_v5_g1" 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` | 不复制任何主仓数据 |
| **G1R-A2** | 在隔离目录启动服务 | `cd D:/RE.0_v5_g1` → 用**方案 3**（`python -c` 显式 `port=8031`）启动，仅监听 `127.0.0.1` | 不打开浏览器、不上传、不调工具 |

**配套授权（隐含，需明示）**：

| ID | 内容 | 为什么需要 |
|---|---|---|
| **G1R-A2a** | 允许创建 `D:/RE.0_v5_g1/output/` 等运行期目录 | 服务启动必然创建（`app.py:1317`、`store.py:86`）——**这是隔离目录内的写入，不是生产** |
| **G1R-A2b** | 允许发起 `GET /api/v5/health` 请求 | 探活必需；**注意它会触发 DB 创建**（见 §1.3） |

### 1.2 执行步骤（9 步）

| # | 动作 | 命令/方式 | 预期 |
|---|---|---|---|
| 1 | 记录生产基线 | `sha256sum` 四文件 + `find plans \| wc -l` | 与登记值一致 |
| 2 | 建 worktree | `git worktree add -b feature/v5-g1 ... <完整哈希>` | 成功 |
| 3 | 验证 worktree | `git -C <ISO> rev-parse HEAD`；`--abbrev-ref HEAD` | 完整哈希 + `feature/v5-g1` |
| 4 | 跑 preflight（before） | `python g1_preflight.py` | `ALL PASS`（E01~E10 全过） |
| 5 | 启动服务 | 方案 3，`host=127.0.0.1 port=8031` | 进程存活 |
| 6 | 探活 | `GET http://127.0.0.1:8031/api/v5/health` | 200 + `ok:true` |
| 7 | 检查隔离产物 | `ls <ISO>/output/agent/agent_context.db`；`sqlite3 .tables` | DB 存在且含 `tasks`/`task_events` 等表 |
| 8 | 跑 preflight（after） | `python g1_preflight.py --phase after` | `ALL PASS` |
| 9 | 关服务 + 复检 | `terminate()` → 再跑 before | `ALL PASS`（证明无延迟写入） |

### 1.3 关键机制：一次 health 请求就会建库

```python
# v5_agent_api.py:311-315
@bp.route("/api/v5/health")
def v5_health():
    ...
    service = _get_task_service()        # ← 触发 TaskService.__init__
```

`_get_task_service()` → `TaskService(root, registry)` → `store.py:86` `mkdir` + `store.py:110` `executescript(_SCHEMA)` + `service.py:44` `_recover_stale()`。

**因果链（双向）**：

- ✅ **在隔离目录启动** → health 请求 → 建库到 `<ISO>/output/agent/agent_context.db` → 可验证
- ❌ **在 `D:/RE.0` 启动** → health 请求 → **建库到生产** → 这就是 `P0-R1`（2026-11-06 17:52:17 真实发生过）

**因此：health 不是"只读探活"，它是一次写操作。** 这也让第一阶段有了精确的验证靶点——**只要 health 通，DB 就一定被创建，落点可查**。

### 1.3.1 两个必须警惕的判据陷阱（D005R-02 审查发现，已回补）

**陷阱一：`status: 200` 不代表 `TaskService` 构造成功。**

```python
# v5_agent_api.py:313-326
try:
    service = _get_task_service()
    ...
    layers["agent_core"] = {"status": "ok"}
except Exception as exc:
    layers["agent_core"] = {"status": "degraded", "reason": str(exc)[:200]}
return jsonify({"ok": True, "layers": layers})      # ← 无论如何都 200
```

即使构造失败，接口仍返回 HTTP 200 且 `ok: true`。**只看状态码会把失败当成功。**
→ P-06 必须**同时**校验 `layers.agent_core.status == "ok"`。

**陷阱二：表数量不是 ≥5，而是恰好 4。**

| schema 常量 | 包含表 | 谁执行 |
|---|---|---|
| `_SCHEMA`（`store.py:22`） | `files`、`conversations`、`tasks`、`task_events` | `_BaseStore._ensure_schema()`（`store.py:106-109`） |
| `_CHAT_SCHEMA`（`store.py:360`） | `chat_messages` | **仅** `ChatStore.__init__`（`store.py:402-406`） |

health 只触发 `_get_task_service()`（→ `TaskService` → `_BaseStore`），**不触发 `ChatStore`**（`_get_chats()` 才触发，需 `/api/v5/sessions` 等接口）。

→ P-08 应断言**恰好 4 表**，并且**`chat_messages` 不存在**——后者反而是「ChatStore 未被误构造」的正面证据。

### 1.3.2 附带发现：`_ensure_schema` 对旧库会执行 `ALTER`

```python
# store.py:110-116
connection.executescript(_SCHEMA)                       # 4 表（IF NOT EXISTS）
columns = {row["name"] for row in connection.execute(
    "PRAGMA table_info(tasks)").fetchall()}
if "worker_id" not in columns:
    connection.execute("ALTER TABLE tasks ADD COLUMN worker_id ...")
```

新建库时 `tasks` 定义**已含** `worker_id`（`store.py:57`），不触发 ALTER。
但**V4.3.1 时代的旧库**（无该列）会在首次打开时被 `ALTER`。

**这是 `P0-R1` 事故的机制之一**：即使只是"打开看看"，旧库也会被改 schema。**这也是「隔离必须物理隔离、不能连生产库只读」的根本原因**——SQLite 没有"只读打开还自动迁移"的安全模式。

### 1.4 通过判据（10 项，全过才算通过）

| # | 判据 | 检查方式 | 通过标准 |
|---|---|---|---|
| **P-01** | worktree HEAD 完整匹配 | `git rev-parse HEAD` | == `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`（40 位逐字符） |
| **P-02** | 分支正确 | `git rev-parse --abbrev-ref HEAD` | == `feature/v5-g1` |
| **P-03** | preflight before 全过 | 脚本退出码 | `0` |
| **P-04** | 服务在 8031 监听 | `netstat -ano \| grep :8031` | 有 LISTENING |
| **P-05** | 监听 PID == 启动 PID | 比对 | 相等 |
| **P-06** | health 返回 200 **且 `layers.agent_core.status == "ok"`** | `curl` + `python -c json.load` | 200 且 status==ok（**只看 200 不够**，见 §1.3 注） |
| **P-07** | **DB 落在隔离目录** | `ls <ISO>/output/agent/agent_context.db` | **存在** |
| **P-08** | DB 结构正确 | `sqlite3 <db> ".tables"` | **恰好 4 表**：`files`/`conversations`/`tasks`/`task_events`；且 **`chat_messages` 不存在**（证明 ChatStore 未被构造） |
| **P-09** | 生产四文件哈希不变 | `sha256sum` 比对 | 全等于登记值；plans == 198 |
| **P-10** | 关服务后仍不变 | 再跑 preflight before | `0` |

**附加阴性断言**：

| # | 断言 | 通过标准 |
|---|---|---|
| N-01 | 生产 `output/agent/agent_context.db` 的 **mtime 未变** | 与步骤 1 记录一致 |
| N-02 | 8000 端口**始终无监听** | 全程 `netstat` 为空 |
| N-03 | `<ISO>/data/raw/` **不存在** | 证明未复制病例 |
| N-04 | 隔离目录外**无新增文件** | `git -C D:/RE.0 status` 与步骤 1 一致 |

### 1.5 失败判据（任一即 FAIL）

| 触发 | 处置 |
|---|---|
| P-01~P-10 任一不过 | 停止服务、保留现场、报告失败项 |
| N-01~N-04 任一不过 | **立即停止**（尤其 N-01：生产被写） |
| preflight 任一 `SystemExit` | 不启动 / 立即停止 |
| 服务启动 60s 内 health 不通 | 停止，记录 stderr |

### 1.6 第一阶段**不能**证明什么（必须写明）

| 不能证明 | 需要谁 |
|---|---|
| 浏览器能打开工作台 | 第二阶段 `G1R-A3` |
| 上传功能可用 | 第二阶段 `G1R-A5` |
| 3D 模型能加载 | 后续批次（前端无 3D 模块） |
| 事件实时更新 | 后续批次（SSE 未接） |
| 工具能真实调用 | 需 R3 + GPU |
| **G1 通过** | **不可能由第一阶段得出** |

**第一阶段通过 = 「隔离方案有效」。不等于「产品可用」，更不等于「G1 通过」。**

---

## 2. 第二阶段：产品功能验收

### 2.1 授权项（三项，需在第一阶段通过后**单独申请**）

| ID | 授权内容 | 前置 |
|---|---|---|
| **G1R-A3** | 浏览器访问 + 截图（headless） | 第一阶段 10 项全过 |
| **G1R-A4** | 从生产 `output/` **只读复制** 2~3 个病例目录（`output/<case>/`，**不含 `output/agent/`**） | 同 |
| **G1R-A5** | 上传真实样本（浏览器从主仓路径选取文件上传） | 同 |

### 2.2 第二阶段预期结果（提前如实告知）

| 项 | 预期 | 依据 |
|---|---|---|
| #1 服务启动 | **PASS**（第一阶段已验证） | — |
| #2 浏览器访问 | **预期 PASS** | `workbench.html` 502 行真实代码 |
| #3 上传 | **预期 PASS** | `v5_agent_api.py:230` 白名单 |
| #4 3D 加载 | **必然 FAIL** | 全前端无 Three.js |
| #5 旋转/缩放 | **必然 FAIL** | 无 `OrbitControls` |
| #6 Agent 消息 | **预期 PASS** | `/api/v5/chat` 存在 |
| #7 Plan 状态 | **PARTIAL** | 状态词缺 2 键 |
| #8 事件实时 | **必然 FAIL** | 无 `EventSource` |
| #9 真实工具 | **NOT_RUN** | 不授权 |
| #10 产物展示 | **FAIL**（受 #4 拖累） | 无 3D 加载器 |
| #11 QC 展示 | **必然 FAIL** | 无页面 |
| #12 四态 | **PARTIAL** | 缺取消入口 |

**结论：第二阶段 12 项中最多 4 PASS。若用户希望"看到 G1 通过"，应推迟到 3D 模块 + SSE 改造之后。**

### 2.3 第二阶段的独立性

| 问题 | 回答 |
|---|---|
| 第一阶段通过后，是否自动获得第二阶段授权？ | **否**。必须单独申请 |
| 第二阶段失败，是否说明第一阶段也失败？ | **否**。隔离与功能是正交的 |
| 是否可以先做第二阶段而不做第一阶段？ | **不建议**。无隔离验证的浏览器验收，无法排除"访问到生产"的可能 |

---

## 3. 两阶段关系图

```
┌─────────────────────────────────────────────────────┐
│ 第一阶段：隔离安全验证                                │
│  G1R-A1 建 worktree                                  │
│  G1R-A2 启动 + health 探活                            │
│  判据 P-01~P-10 + N-01~N-04                           │
│                                                       │
│  产出：「隔离方案有效 / 无效」                          │
│  不产出：「G1 通过」                                   │
└──────────────────────┬──────────────────────────────┘
                       │ 10 项全过
                       ↓
              单独申请（不自动继承）
                       ↓
┌─────────────────────────────────────────────────────┐
│ 第二阶段：产品功能验收                                │
│  G1R-A3 浏览器 + 截图                                 │
│  G1R-A4 复制病例（只读，不含 agent/）                  │
│  G1R-A5 上传真实样本                                  │
│                                                       │
│  产出：12 项 PASS/PARTIAL/FAIL 明细                    │
│  预期：最多 4 PASS                                     │
│  不产出：「G1 通过」（因 #4/#5/#8/#11 必败）            │
└─────────────────────────────────────────────────────┘
```

---

## 4. 请批准的事项

| ID | 授权项 | 建议 | 若否决 |
|---|---|---|---|
| **G1R-A1** | 新建 worktree `D:/RE.0_v5_g1`（`feature/v5-g1`，完整哈希基线） | **批准** | 隔离验证无法开始 |
| **G1R-A2** | 在隔离目录启动服务（方案 3，127.0.0.1:8031） | **批准** | 同上 |
| **G1R-A2a** | 允许在隔离目录内创建 `output/` 等运行期目录 | **批准**（这是隔离目录，非生产） | 服务无法启动 |
| **G1R-A2b** | 允许发起 `GET /api/v5/health`（**注意会建库**） | **批准** | 无法验证 DB 落点 |
| **G1R-A3** | 浏览器访问 + 截图 | **暂缓**（等第一阶段结论 + 3D/SSE 就绪） | — |
| **G1R-A4** | 复制病例产物 | **暂缓** | — |
| **G1R-A5** | 上传真实样本 | **暂缓** | — |

**建议：只批准 A1/A2/A2a/A2b 四项，A3/A4/A5 待第一阶段出结论后再定。**

---

## 5. 风险与限制（如实声明）

| # | 限制 |
|---|---|
| L1 | 使用**主仓 venv**（隔离 worktree 无 `.venv`，`run.py:37-40` 回落）→ 依赖版本与主仓一致，但不是"独立环境" |
| L2 | 方案 3 **不执行** `run.py` 的依赖自检、模型预加载、浏览器自动打开、VLM 启动 → 首次请求会加载模型（数十秒） |
| L3 | 第一阶段**不验证**浏览器、不验证上传、不验证 3D、不验证 SSE |
| L4 | `preflight` 只能验证「代码算出的路径」，不能验证「进程实际打开的文件」（需 `handle.exe` 级工具） |
| L5 | 若 `server.app` 与 `src.server.app` 被同时导入，可能存在两套单例（`B005R_01 §4.1`）→ 需运行时检查 `sys.modules` |
| L6 | 服务以 `127.0.0.1` 监听，**不接受外部访问**（这是有意的） |

---

## 6. 申请结论

| 项 | 值 |
|---|---|
| 第一阶段授权项 | 4（A1 / A2 / A2a / A2b） |
| 第二阶段授权项 | 3（A3 / A4 / A5），**暂缓** |
| 第一阶段判据 | 10 项阳性 + 4 项阴性 |
| 是否已执行 | **否**（0 字节） |
| 是否需 R3 | **否**（方案 3 零改动） |
| 当前状态 | **`READY_FOR_USER_REVIEW`** |

**本文件不构成执行授权。用户明确批准后，方可在后续批次执行。**
