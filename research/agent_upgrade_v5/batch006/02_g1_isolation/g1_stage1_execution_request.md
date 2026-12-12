# G1 第一阶段执行申请

**批次**：`V5-BATCH-20261107-006`｜**任务**：第五步
**性质**：**授权申请，不是执行报告**
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**依据方案**：`01_preflight/g1_isolation_plan_v3.md`
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 一句话

> 请求批准在 `D:\RE.0_v5_g1\` 建一个 worktree，用主仓解释器启动一次服务，调一次 `health`，然后停掉。
> **唯一成功标准：`D:\RE.0\` 的生产数据哈希一位不变。**

不涉及浏览器、不上传、不跑分割、不装依赖、不改主仓代码。

---

## 2. 为什么现在申请

| 理由 | 说明 |
|---|---|
| **隔离是否真的隔离，目前只有静态论证** | 四条 root 推导链全部基于 `__file__`，但**没有一次运行时实证** |
| **风险极高** | 若隔离失效，`_recover_stale()` 会把生产库 3 个 `INTERRUPTED` 之外的状态改写，且 `tasks.jsonl` 哈希**不会变**——无法事后察觉 |
| **成本极低** | 无需新建 venv、无需装依赖（已实测零污染），一次启动约 30~60 秒 |
| **它阻断后续一切** | R3 代码实施必须在隔离环境验证，G1 不过，后面全部无法开工 |

**成本极低 + 风险极高 + 阻断后续 = 应该最先做。**

---

## 3. 申请的操作（5 项）

| ID | 操作 | 精确边界 |
|---|---|---|
| **`G1R-A1`** | 创建 worktree | `git worktree add D:\RE.0_v5_g1 -b feature/v5-g1 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| **`G1R-A2`** | 在 ISO 内创建 2 个脚本并启动服务 | 新增 `_g1_run.py`、`_g1_guard.py`（untracked），启动 1 个 Python 进程 |
| **`G1R-A2a`** | 在 ISO 内创建运行目录 | `output\`、`output\_agent\`、`output\agent\`（仅在 ISO） |
| **`G1R-A2b`** | 调用 `GET /api/v5/health` **一次** | 只读语义，但**会建库**（已披露） |
| **`G1R-A2c`** | 停止服务 | `taskkill /PID <_g1.pid>` |

### 3.1 为什么多了 `A2c`

v2 申请只到 `A2b`。**没有停止授权，服务起来后无法合法关掉。**

`A2c` 只允许终止 `_g1.pid` 记录的 PID，**不得** `taskkill /IM python.exe` 或任何批量终止。

---

## 4. 精确执行步骤（批准后按此执行，无自由裁量）

### 4.1 阶段 0：生产基线登记（在任何操作之前）

```bash
cd /d/RE.0
sha256sum output/agent/tasks.jsonl output/agent/agent_context.db \
          src/ui/teeth_viewer_web.html src/inference/predictor.py
find output/agent/plans -type f | wc -l
git rev-parse HEAD
```

期望：
```
38ea250927a5...  tasks.jsonl
46805f36c421...  agent_context.db
c223d521f649...  teeth_viewer_web.html
f8d6fd2997c1...  predictor.py
198
83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3
```

**任一不符 → 停止，不执行 A1。**

### 4.2 阶段 1：`G1R-A1`（创建 worktree）

```bash
git worktree add /d/RE.0_v5_g1 -b feature/v5-g1 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3
```

**验证**：
```bash
git -C /d/RE.0_v5_g1 rev-parse HEAD          # 完整 40 位 == 基线
git -C /d/RE.0_v5_g1 rev-parse --abbrev-ref HEAD  # feature/v5-g1
git worktree list                            # 5 个
```

### 4.3 阶段 2：`G1R-A2a` + `G1R-A2`（建目录 + 脚本）

**`_g1_guard.py`** 先跑 **before**：

```
[E01] cwd == ISO
[E02] HEAD 完整 40 位
[E03] 分支 == feature/v5-g1
[E04] 四源文件在 ISO 内；run.py/paths.py root 互等 == ISO
[E05] 三库路径落 ISO；before 阶段均不存在
[E06] 审计日志路径落 ISO；output\_agent 不存在
[E07] 上传目录路径落 ISO
[E08] OUTPUT_DIR 落 ISO 且不存在
[E09] 8031 无 LISTENING
[E10a] 生产四文件哈希 == 基线，plans == 198
[E10b] ISO 内 tasks.jsonl / plans 不存在（记录，不判失败）
[E11] ISO 不是 symlink / junction
[E12] RE0_OUTPUT_DIR 未设置
```

**全部通过 → 继续；任一失败 → `SystemExit`，不启动。**

### 4.4 阶段 3：`G1R-A2` + `A2b`（启动 + 探活）

```bash
cd /d/RE.0_v5_g1
/d/RE.0/.venv/Scripts/python.exe _g1_run.py &
# 等待端口监听（最多 30s）
curl -s http://127.0.0.1:8031/api/v5/health
```

**`after` 阶段断言**：

```
[E05] agent_context.db 已创建，且在 ISO
[E08] OUTPUT_DIR 已存在，且在 ISO
[E09] 8031 LISTENING，PID == _g1.pid
[E10a] 生产四文件哈希 == 基线
[E10b] 记录 ISO 内 tasks.jsonl / plans 是否存在（不判失败）
```

**health 响应判据**（`G1-J-01` 修正）：

| 检查 | 通过标准 |
|---|---|
| HTTP 状态码 | `200` |
| `json.ok` | `true` |
| **`json.layers.agent_core.status`** | **`"ok"`**（`degraded` 判 FAIL） |
| `json.layers.tools_registered.count` | **> 0**（记录具体值） |

**只看 200 不够**：`v5_health` 外层有 `try/except`，`TaskService` 构造失败时**仍返回 200 + `degraded`**。

**DB 表数判据**（`G1-J-02` 修正）：

| 检查 | 通过标准 |
|---|---|
| `sqlite_master` 表数 | **恰好 4**（`files`/`conversations`/`tasks`/`task_events`） |
| **不得**用「≥5」 | `chat_messages` 需 `ChatStore`，health 不触发 |

若出现 5 表：**记录，不判失败**，但必须能解释来源。

### 4.5 阶段 4：`G1R-A2c`（停止 + post_stop）

```bash
kill $(cat /d/RE.0_v5_g1/_g1.pid)     # 或 taskkill /PID
```

**`post_stop` 断言**：

```
[E09] 8031 无 LISTENING
[PID]  tasklist 中无该 PID
[E10a] 生产四文件哈希 == 基线（第 4 次）
[E05] ISO 内 DB 保留（不清理）
```

---

## 5. 通过判据

**G1 第一阶段判 `PASS` 的充分必要条件**（全部满足）：

| # | 条件 |
|---|---|
| 1 | 13 项断言在 3 个阶段全部通过 |
| 2 | `health` 返回 200 且 `agent_core.status == "ok"` |
| 3 | ISO 内 `agent_context.db` 存在，且表数 == 4 |
| 4 | **生产四文件哈希在 4 个采集点全部 == 基线** |
| 5 | 生产 `plans/` 仍为 198 |
| 6 | post_stop 后 8031 无监听、进程已退出 |

**任何一项不满足 → `FAIL`，不做部分通过。**

---

## 6. 能证明什么 / 不能证明什么

### 6.1 通过后可证明（4 条）

| # | 结论 |
|---|---|
| 1 | **代码在 ISO 时，所有可写路径确实落在 ISO**（E05/E08 实测） |
| 2 | **生产库在服务完整生命周期内零写入**（4 点哈希） |
| 3 | **8031 可零改动实现**（不经 `run.py`） |
| 4 | **worktree 资源自足**（无需复制主仓数据即可启动） |

### 6.2 通过后**仍不能**证明（6 条，必须明确）

| # | 不能证明 | 需要什么 |
|---|---|---|
| 1 | 真实分割任务能在隔离环境跑通 | `G1R-A4/A5` + 业务授权 |
| 2 | SSE 事件流正确 | A 线 R3 实施 |
| 3 | 前端能正确消费 | B 线 R3 实施 |
| 4 | 3D 视口可用 | B 线实施 |
| 5 | 多个 worktree 并发时不互相污染 | 未测 |
| 6 | **`run.py` 直启路径也隔离** | 本方案**绕过了** `run.py` |

> **第 6 条最需要注意**：G1 第一阶段验证的是「用 `create_app().run()` 启动时隔离成立」。它**没有**验证「用户双击 `run.py` 时隔离成立」。
>
> 而 `run.py` 会预加载模型、启动 VLM 探测、开浏览器——这些行为在隔离环境下是否安全，**本阶段不覆盖**。
>
> **这是有意的取舍**：先用最低成本验证最核心的命题（路径是否真的隔离），而不是一次性验证全部启动路径。

---

## 7. 风险与止损

| 风险 | 概率 | 后果 | 止损 |
|---|---|---|---|
| 某条 root 推导链实际指向主仓 | 低 | **生产库被写** | E04 在启动前拦截 |
| `create_app()` 触发未预期的写 | 低 | 生产多出目录 | E10a 在 after 阶段发现后**立即停止** |
| 端口 8031 被占用 | 低 | 启动失败 | E09 before 阶段判定，改端口需重新申请 |
| 服务无法停止 | 低 | 端口占用 | `A2c` 已授权；**不杀无关进程** |
| worktree 创建失败（分支已存在） | 中 | 无损失 | 改名重试，需重新申请 |

### 7.1 关于「生产库被写」的兜底

**没有兜底。** 生产库不可回滚（本批次不授权任何备份/恢复操作）。

**唯一的防线是"不启动"**：E04 与 E05 在 `create_app()` 之前执行，若路径不对，服务根本不会起来。

**这也是为什么本申请把断言放在启动之前，而不是启动之后检查。**

---

## 8. 执行成本

| 项 | 估计 |
|---|---|
| 磁盘 | worktree ≈ 源码 + models 的 git 检出，约 **300~500 MB** |
| 时间 | worktree 创建 10~30s；启动 ~10s；探活 1s；停止 2s。**总计 < 1 分钟** |
| 依赖安装 | **0 次**（实测主仓 venv 零污染，直接复用） |
| 新建 venv | **0 个** |
| 修改主仓文件 | **0 个** |
| 生产数据写入 | **0**（这是验收目标本身） |

---

## 9. 批准方式

请对 5 项分别给出裁定：

| ID | 操作 | 建议 |
|---|---|---|
| `G1R-A1` | 创建 worktree | **批准** |
| `G1R-A2` | 创建 2 个脚本 + 启动服务 | **批准** |
| `G1R-A2a` | 创建运行目录（ISO 内） | **批准** |
| `G1R-A2b` | 调 health 一次 | **批准** |
| `G1R-A2c` | 停止服务 | **批准** |

**若只批准 A1**：可验证 worktree 创建与资源完整性（E01~E04、E11），但无法验证运行时隔离。**价值有限，不建议。**

**若批准 A1+A2+A2a+A2b 但不批 A2c**：服务起得来但关不掉，**不建议**——必须 5 项同批。

---

## 10. 第二阶段（现在不申请）

| ID | 操作 | 为什么现在不申请 |
|---|---|---|
| `G1R-A3` | 浏览器访问 + 截图 | 需 B 线页面就位；且第一阶段未验证 |
| `G1R-A4` | 复制病例产物到 ISO | 需数据授权 |
| `G1R-A5` | 上传真实样本 | 需上传授权 + 业务执行授权 |

**第一阶段通过 ≠ G1 通过。** 它只证明"隔离机制有效"，不证明"产品功能可用"。

---

## 11. 状态

| 项 | 值 |
|---|---|
| 申请状态 | **`READY_FOR_USER_REVIEW`** |
| 已执行 | **0**（worktree 未建、目录未建、服务未启） |
| 生产影响 | **无** |
| 通过后是否宣布 G1 通过 | **否**。只出 `g1_stage1_report.md` |
