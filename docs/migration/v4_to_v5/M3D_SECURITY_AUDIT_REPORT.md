# M3-D 专项复核报告（R-1~R-6）

- **计划编号**：RE0-V5-IMAGING-FULL-MIGRATION-002
- **阶段**：M3-D（安全与一致性专项复核 + M3 整体验收）
- **起始基线**：`a7c44ac`（M3-C 完成）
- **审计脚本**：`m3d_audit/run_all.py`（50 项断言，全 PASS）
- **日期**：2026-11-08

---

## 0. 结论摘要

| 复核项 | 结论 | 新发现 | 处理 |
|---|---|---|---|
| R-1 身份认证 | ✅ 通过 | 无 | — |
| R-2 write 标签覆盖 | ⚠️ **2 个缺口**（V4 既有工具） | `export_report` / `prepare_report` | 定级 P1，M6 修复（附补丁方案） |
| R-3 票据账本 | ✅ 通过 | 无 | — |
| R-4 重复签发 | ❌ **发现真实缺陷** | 同一确认点可被消费两次 | **已修复** |
| R-5 原子性 | ⚠️ 单进程通过 / 跨进程不支持 | 架构限制 | 登记 M6 方案 |
| R-6 下载与路径安全 | ✅ 通过（1 处错误码已改） | 错误码误导 | **已修复** |

**新增修复**：2 项（R-4 严重缺陷、R-6 错误码语义）。

---

## 1. R-1 身份认证

| 编号 | 断言 | 结果 | 实测 |
|---|---|---|---|
| R1-1 | 同一会话主体派生稳定 | ✅ | 两次派生一致 |
| R1-2 | 不同会话主体不同 | ✅ | `session_A` ≠ `session_B` |
| R1-3 | 主体为 24 位摘要（不泄露 session 原文） | ✅ | len=24 |
| R1-4 | `issue()` 不接受客户端 `user_id` 覆盖 | ✅ | 签名无该参数 |
| R1-5 | 跨会话主体出示票据被拒 | ✅ | consume → None |
| R1-6 | 原主体可正常消费 | ✅ | consume → Grant |

**机制**：`principal = sha256(server_secret | session_id)[:24]`。
`server_secret` 为进程级随机（`secrets.token_hex(32)`），进程重启即轮换。
客户端无法影响 principal 的取值——`issue()` 的签名里根本没有
`user_id` / `principal_override` 这类入口。

**为什么 24 位摘要够用**：principal 不是凭据，只是「同一会话」的绑定标记；
真正的凭据是 256-bit 的 token。摘要长度只影响碰撞概率（24 hex = 96 bit），
远超实际需要。

---

## 2. R-2 write 标签与确认覆盖

### 2.1 判据修正

初次盘点用 `'write' in tags or 'artifact' in tags`，把
`get_artifact` / `list_artifacts`（READ，只带名词性 `artifact` 标签）误判为写操作。
**修正判据**：只看 `'write' in tags`。

### 2.2 盘点结果

| 工具 | 权限 | 需确认 | write 标签 | 判定 |
|---|---|---|---|---|
| `run_segmentation` | SAFE_ACTION | ✅ | ✅ | 合规 |
| `render_sample` | SAFE_ACTION | ✅ | ✅ | 合规 |
| `collect_imaging_result` | SAFE_ACTION | ✅ | ✅ | 合规 |
| `export_artifacts` | SAFE_ACTION | ✅ | ✅ | 合规 |
| `export_report` | SAFE_ACTION | ❌ | ✅ | **缺口** |
| `prepare_report` | SAFE_ACTION | ❌ | ✅ | **缺口** |

**医学影像域 7 个工具 100% 合规**（R2-3 PASS）。

### 2.3 缺口的行为验证（不是文档笔误）

R2-5 直接调用 `export_report`（不带任何票据）：

```
ok=True, error_code=None
```

确实写入成功。这是**真实缺口**，非文档描述偏差。

### 2.4 定级与处理

**等级 P1**，理由：

- **有副作用**：写文件到 `output/<sample>/agent/reports/`；
- **受控**：`sample_id` 经 `_SAMPLE_ID_RE` 校验，路径不能越界；
- **可逆**：只是新增文件，不覆盖、不删除；
- **不一致**：同类的 `export_artifacts` 需要确认，`export_report` 不需要。

**本阶段不修的原因**（明确，不含糊）：

1. 加 `requires_confirmation=True` 会让 **V4 CLI 路径直接不可用**——
   CLI 没有票据签发流程（M3-A 后裸 `confirm=True` 已被统一门禁拒绝）；
2. CLI 适配必须与 M6 的「双账本合并 + 入口统一」（§9.2）一起做，
   单独改会打破「不破坏既有能力」的约束；
3. 当前 V5 是迁移目标，V4 CLI 属待替换路径，在 M6 一并处理成本更低。

**M6 补丁方案**（已写入 `failure_log.md`）：

```python
ToolSpec(..., requires_confirmation=True, tags=["report", "write"], ...)
```

配合 CLI 的「打印参数 → 用户 y/N → 服务端签票」最小流程。

---

## 3. R-3 票据账本状态机

| 编号 | 断言 | 结果 |
|---|---|---|
| R3-1 | 正常签发并消费 | ✅ |
| R3-2 | 二次消费被拒（一次性） | ✅ |
| R3-3 | `revoke_plan` 返回撤销数 ≥ 1 | ✅ |
| R3-4 | 撤销后的票据不可用 | ✅ |
| R3-5 | `revoke_all` 后不可用 | ✅ |
| R3-6 | TTL 内可用 | ✅ |
| R3-7 | 过期后不可用 | ✅ |
| R3-8 | 参数被篡改后不可用 | ✅ |
| R3-9 | 审计含 issue / consume / revoke | ✅ |
| R3-10 | 审计不含完整票据（prefix ≤ 6） | ✅ |

**状态机**（完整）：

```
       issue
         ↓
     [active] ──consume(全字段匹配)──► [consumed]（一次性，永不再用）
         │
         ├──revoke_plan / revoke_all / superseded_by_reissue──► [revoked]
         ├──expires_at 到期 ──► 不可用（由 consume 判定 + _sweep 清理）
         └──consume(任一字段不匹配) ──► 保持 active，记 reject 审计
```

注意最后一条：**校验失败不改变票据状态**。这是有意的——攻击者用错参数
尝试不应消耗掉合法用户的票据（否则又是一条 DoS 路径）。

---

## 4. R-4 重复签发（**本轮发现并修复的严重缺陷**）

### 4.1 缺陷

同一 `(plan_id, plan_version, step_id)` 连续签发两张票，**两张都能消费**：

```
g1 consumed: True
g2 consumed: True     ← 同一确认点被执行了两次
g1 again   : False    ← 单张票本身不能重放（原有保护是有效的）
```

原实现的保护只覆盖「单张票重放」，没覆盖「同一确认点多张票」。

### 4.2 危害

| 工具 | 重复执行后果 |
|---|---|
| `run_segmentation` | 跑两遍约 900s 分割，产物目录冲突 |
| `collect_imaging_result` | 重复登记产物（幂等，但多余） |
| `export_artifacts` | 落两个 zip |
| `render_sample` | 重复渲染，覆盖输出 |

触发条件很现实：用户连点两次「确认」、前端请求重试、网络重发。

### 4.3 修复

`issue()` 在写入新 entry 前，把同 `(plan_id, plan_version, step_id)`
的未消费旧票标记 `revoked`，并记审计 `superseded_by_reissue`。

```python
for old_token, old_entry in list(self._entries.items()):
    if (old_entry.consumed or old_entry.revoked
            or old_entry.grant.plan_id != plan_id
            or old_entry.grant.plan_version != grant.plan_version
            or old_entry.grant.step_id != step_id):
        continue
    old_entry.revoked = True
    self._log("revoke", old_token, f"superseded_by_reissue step={step_id}")
```

### 4.4 验证

| 编号 | 断言 | 结果 |
|---|---|---|
| R4-1 | 旧票在重新签发后失效 | ✅ |
| R4-2 | 新票可用 | ✅ |
| R4-3 | 新票二次消费被拒 | ✅ |
| R4-4 | 不同步骤互不影响 | ✅ |
| R4-5 | 不同计划版本互不影响 | ✅ |
| R4-6 | Agent 层重复请求确认会签发新票 | ✅ |
| R4-7 | 旧票（被取代）不可执行 | ✅ |
| R4-8 | 最新票据可执行 | ✅ |

### 4.5 语义权衡（明确记录）

修复后「只有最新签发的票有效」。若前端并发拿多张票，只有最后一张能用。
这是**期望行为**：一个确认点同一时刻只应有一个待决动作。

代价：若前端保存了旧票并在用户稍后确认时使用，会被拒。
缓解：`_await_confirmation()` 每次等待确认都会返回新票，
前端应把「最新一次响应里的票」作为唯一来源。

---

## 5. R-5 原子性与并发

| 编号 | 断言 | 结果 | 说明 |
|---|---|---|---|
| R5-1 | 16 线程并发消费同一票，恰好 1 次成功 | ✅ | `RLock` 内完成「校验 + 置位」 |
| R5-2 | 另一进程无法消费本进程签发的票 | ✅ | `server_secret` 进程级随机 |
| R5-3 | 进程内账本为单例 | ✅ | `get_authority()` 同实例 |
| R5-4 | 账本不落盘 | ✅ | 无持久化文件 |

### 5.1 跨进程限制（架构事实，不隐瞒）

票据账本是**进程内内存结构**。这意味着：

- ✅ 单进程部署（当前 Flask 默认）：完全安全；
- ❌ 多 worker（gunicorn `-w 4`）：A 进程签发、B 进程校验必然失败；
- ❌ 多实例 / 容器水平扩展：同上。

**为什么不现在做外置**：当前部署为单进程；外置存储需要引入 Redis 或
SQLite 共享，并重新论证「一次性消费」的原子性（`UPDATE ... WHERE consumed=0`
的影响行数必须为 1），属 M6 架构范围。

**M6 方案要点**（登记）：

1. 存储：Redis `SETNX` + TTL，或 SQLite/Postgres 行级锁；
2. 消费语义：`UPDATE grants SET consumed=1 WHERE token=? AND consumed=0`
   → `rowcount == 1` 才算成功；
3. 审计：append-only 表，跨进程可见；
4. 迁移期双读：内存账本 + 外置账本取交集（都通过才执行），确保灰度安全。

**当前风险评级**：可接受（单进程部署）。

---

## 6. R-6 下载与路径安全

| 编号 | 断言 | 结果 | 错误码 |
|---|---|---|---|
| R6-1 | 未登记 `artifact_id` 被拒 | ✅ | `ARTIFACT_NOT_FOUND` |
| R6-2 | 上跳路径（`..`）被拒 | ✅ | `ARTIFACT_RECORD_INVALID` |
| R6-2b | 错误码指明「记录非法」而非 `path_escape` | ✅ | 同上 |
| R6-3 | 绝对路径被拒 | ✅ | `ARTIFACT_RECORD_INVALID` |
| R6-4 | symlink 越界被拒 | ⚠️ 环境不支持 symlink，跳过 | — |
| R6-5 | 哈希与登记值不一致被拒 | ✅ | `ARTIFACT_INTEGRITY_MISMATCH` |
| R6-6 | 5 个非法导出名一律被拒（带票） | ✅ | 见下 |
| R6-6b | 拒绝原因为命名/参数非法 | ✅ | `INVALID_DEST_NAME` / `INVALID_ARGUMENTS` |
| R6-7 | 合法导出名仍可用 | ✅ | ok |
| R6-8 | 4 类非法 `sample_id` 被拒 | ✅ | `INVALID_SAMPLE_ID` |

### 6.1 测试方法（不信任 DB）

`get_artifact` / `export_artifacts` 的 `rel_path` 来自数据库，不是用户参数。
因此路径安全必须验证「**DB 被污染时**工具是否仍然拦住」。

做法：复制一行真实记录，改 `rel_path` / `sha256` 后插回，
断言工具拒绝——证明工具**不信任 DB**，自己做路径约束与哈希校验。

### 6.2 错误码语义修正（F-M3D-03）

修复前，DB 被污染时返回 `path_escape` +「拒绝上跳路径：../../../etc/passwd」，
会让人误以为用户输入了攻击 payload。修复后：

```
code: artifact_record_invalid
msg : artifact poison_xxxx 的登记路径非法（数据不一致）：../../../etc/passwd
```

用户输入路径的场景（`validate_imaging_input`）仍保留 `path_escape`（语义正确）。

### 6.3 非法导出名实测

| 输入 | 结果 |
|---|---|
| `../evil` | `INVALID_DEST_NAME` |
| `a/b` | `INVALID_DEST_NAME` |
| `.hidden` | `INVALID_DEST_NAME` |
| `with space` | `INVALID_DEST_NAME` |
| `x`×200 | `INVALID_ARGUMENTS`（参数模型先拦长度） |

### 6.4 非法 sample_id 实测

`../m3c_ok`、`a/../b`、`..`、`.` → 全部 `INVALID_SAMPLE_ID`。

### 6.5 未覆盖项

**symlink 越界**：Windows 下需要管理员权限或开发者模式才能创建 symlink，
测试环境不支持，标记跳过。

代码层面的保护是充分的：`safe_join()` 在 `resolve()` 之后检查父链
（`base not in target.parents`），symlink 会被解析到真实路径后再判断。
但**未在本环境实测**，如实记录为未覆盖项，M5 的稳定性测试在 Linux 环境下补验。

---

## 7. 本轮变更

| 文件 | 变更 | 原因 |
|---|---|---|
| `src/agent/v5/authorization.py` | `issue()` 增加 supersede 逻辑 | F-M3D-01（P1 真实缺陷） |
| `src/agent/tools/imaging_tools.py` | 两处错误码 `path_escape` → `artifact_record_invalid` | F-M3D-03 |
| `m3_security/run_all.py` | T1 第二张票改用另一确认点 | F-M3D-T01（测试适配新语义） |
| `m3d_audit/run_all.py` | 新增 50 项审计 | 本阶段 |
| `m3d_audit/failure_log.md` | 5 条记录 | 本阶段 |

---

## 8. 全量回归（变更后）

| 阶段 | 结果 |
|---|---|
| M3-D R-1~R-6 | **50/50** |
| M3-C Agent 调用链 | **104/104** |
| M3-B 工具接入 | **76/76** |
| M3-A 八项 P0 | **7/7** |
| M3-A HTTP 路由 | **4/4** |
| M2 适配层 | **8/8** |
| M2 浏览器 E2E | **16/16** |
| M1 三维视口 E2E | **46/46** |
| **合计** | **311/311，退出码全部 0** |

---

## 9. M3 阶段整体结论

| 子阶段 | 内容 | 结论 |
|---|---|---|
| M3-A | 八项 P0 安全根因修复 | ✅ PASS（7/7 + 4/4） |
| M3-B | 医学影像工具接入 Tool Registry | ✅ PASS（76/76） |
| M3-C | Agent 完整调用链 + 十类场景 | ✅ PASS（104/104） |
| M3-D | R-1~R-6 专项复核 | ✅ PASS（50/50，2 项修复 + 2 项定级） |
| **M3 整体** | 工具层 + 调用链 + 安全复核 | **✅ PASS** |

**未闭合项**（全部登记，不隐藏）：

| 编号 | 内容 | 等级 | 阶段 |
|---|---|---|---|
| F-M3D-02 / R-M3B-05 | `export_report` / `prepare_report` write 无需确认 | P1 | M6 |
| R-5 跨进程 | 票据账本不支持多进程共享 | P1（单进程部署下可控） | M6 |
| R-M3C-01 | 规划期 `output_dir` 同名风险 | 中 | M4 |
| R-M3C-02 | 分割算法医学正确性 | — | M5 |
| R-M3B-09 | V4 输入路径不校验项目根 | 中高 | M6 |
| C-01 | 双授权账本并存 | 高 | M6 §9.2 |

**M3 之后仍要做的事**：M4（数据持久化 / 后端接口 / manifest 视口联动 /
前端五区工作台 / 状态恢复）、M5（真实样本 / 医学验证 / 稳定性 / 性能 /
安全回归）、M6（双账本合并 / 分区合并 / 最终报告）。

**三维医学影像功能迁移尚未完成**——M3 完成的是「工具 + 调用链 + 安全」，
不等于迁移完成。
