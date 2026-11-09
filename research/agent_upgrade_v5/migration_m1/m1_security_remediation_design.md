# M1-A 安全整改设计（WP-A）

- **文档编号**：`m1_security_remediation_design`
- **关联决策**：`V5-M0-DECISION-001` D01（三项 P0 最高优先级）
- **关联风险**：M0-R-01 / M0-R-02 / M0-R-03（P0）、M0-R-06 / M0-R-07（P1）
- **基线**：`main@83c28979`
- **本文件性质**：**设计，不含实现**。所有代码位置为只读核查所得的真实行号。
- **禁止声明**：本设计**不是**代码实施授权，实施需单独申请。

---

## 0. 设计目标与不做什么

### 0.1 三个必须达到的状态

| # | 目标 | 可验证判据 |
|---|---|---|
| G-1 | **任何具有副作用的工具执行，都必须持有服务端签发、绑定具体步骤、一次性消费的凭据** | 无票据调用 4 个入口全部返回 `CONFIRMATION_REQUIRED`，且**没有任何工具 handler 被调用** |
| G-2 | **任何工具的文件读取，都必须落在显式声明的根目录内** | 传入 `C:\Windows\win.ini`、`/etc/passwd`、`..\..\x.obj` 全部返回 `PATH_OUT_OF_BOUNDS` |
| G-3 | **上传文件在进入推理链前，必须通过真实网格解析** | 上传 `.obj` 后缀的文本文件被拒绝，`validation_status` 不为 `not_validated` |

### 0.2 明确不做的

- 不做多用户账号体系（无登录页、无密码、无 RBAC）
- 不做 OAuth / OIDC / JWT 生态
- 不引入新的第三方安全库（不新增依赖）
- 不改数据库表结构（M1 无此授权；设计上采用**零新表**方案）
- 不做传输加密（HTTPS 终止属部署层，不在本轮）

### 0.3 一条贯穿全篇的设计原则

> **授权判断只能在"工具真正要被调用的那一层"做。**
>
> 前端隐藏按钮、路由层检查参数、状态机检查状态——这三者都**不能**代替执行器层的授权。
> 因为只要还有第二条路径能到达 handler，前面所有检查都白做。

这条原则直接来自 M0 审计的教训：R2-D01 隐藏了前端按钮，但 `TaskService.confirm()` 一行没改，攻击面**丝毫未减**。

---

## 1. 现状：授权链的真实形状（只读核查结论）

### 1.1 四层结构，没有任何一层校验凭据

```
┌─ L1 路由层 ────────────────────────────────────────────┐
│ E1  POST /api/v5/chat          action="confirm"         │  v5_agent_api.py:152
│ E2  POST /api/tasks/<id>/confirm                        │  app.py:519-528
│ E3  POST /agent/v3/chat        confirm=true             │  app.py:442 / :459
│ E4  聊天文本 ∈ {"是","确认","ok",...}                    │  chat/agent.py:24, :100
│ 共同点：都不校验任何凭据                                 │
└────────────────────────┬────────────────────────────────┘
                         ▼
┌─ L2 编排层 ────────────────────────────────────────────┐
│ V5: confirm_and_continue(ctx, step_id)                  │  agent_core.py:146
│ V4: TaskService.confirm(task_id)                        │  service.py:158
│ 唯一检查：task["status"] == "WAITING_FOR_CONFIRMATION"   │  service.py:160
└────────────────────────┬────────────────────────────────┘
                         ▼
┌─ L3 执行器层 ──────────────────────────────────────────┐
│ V5: if step.status == "needs_confirmation"              │  executor_v5.py:79
│       and confirm_step != step.step_id: 暂停             │
│     然后 confirm=True 硬编码                             │  executor_v5.py:109
│ V4: step_confirm = confirm (布尔)                        │  planner.py:333-338
└────────────────────────┬────────────────────────────────┘
                         ▼
┌─ L4 工具层 ────────────────────────────────────────────┐
│ if spec.requires_confirmation and not confirm:           │  executor.py:98-101
│     return confirmation_required                         │
│ 唯一门禁就是一个 bool                                    │
└─────────────────────────────────────────────────────────┘
```

### 1.2 四个精确缺陷（每一条都有行号）

| # | 缺陷 | 位置 | 后果 |
|---|---|---|---|
| **D-1** | `confirmation_token` 字段存在但**从不读取** | `protocol.py:160` 声明；`executor.py:131-151` `execute_v5()` 只透传 `request.confirm`，从未触碰 `confirmation_token` | 协议看起来有票据，实际是装饰 |
| **D-2** | `confirm=True` 在 V5 执行器中**无条件硬编码** | `executor_v5.py:106-109`，注释写"确认门禁已在计划层满足" | 只要 `confirm_step == step.step_id` 就执行。**`step_id` 不是随机值，而是固定 5 词表：`inspect` / `jaw` / `segment` / `qc` / `export`**（`planner_v5.py:167-177` `_step(step_id=...)`），**不需要读响应即可猜中** |
| **D-3** | `TaskService.confirm()` 只查状态，不查凭据 | `service.py:158-169` | 任何知道 `task_id` 的人都能确认；`task_id` 可从**无认证的** `GET /api/tasks` 枚举 |
| **D-4** | 聊天文本匹配即授权 | `chat/agent.py:24` `_YES = {"y","yes","是","好","可以","执行","确认","ok","嗯"}`；`:100-104` 命中即 `_execute_action(action, confirm=True)` | 发一个字符串"是"就能触发执行，**不需要 task_id、不需要 step_id** |

### 1.3 缺陷的真实成因：`confirm` 是布尔，不是能力

四层里每一层都在问同一个问题："`confirm` 是不是 `True`？"

但 `confirm=True` 是一个**可以由调用方单方面断言的事实**。它不携带：
- 谁确认的
- 确认的是哪个任务的哪一步
- 确认的是哪个版本的计划
- 什么时候确认的
- 是否已经用过

**只要授权判断的输入是一个布尔，前端的任何改动都不可能改变攻击面。**

### 1.4 一条对 M0 结论的修正（诚实记录）

M0 报告中我把 `ToolSpec.status` 全默认 `AVAILABLE` 描述为"无意的疏漏"。**这个判断不准确**。

`protocol.py:8-11` 的模块 docstring 明确写着：

> 状态必须来自真实检测或明确配置，不允许仅凭注册就认定 AVAILABLE
> （本模块的默认 AVAILABLE 仅用于 V4.3.1 已真实验收的 14 个存量工具，新工具必须显式声明状态）。

所以默认值是**有意的、有文档依据的**，且约束范围明确（只覆盖 14 个存量工具）。

**真正的问题变成**：这个"已验收"的假设**没有运行时校验点**。模型文件被删、`torch` 未装、`output/` 不可写时，系统仍然报 `AVAILABLE`。

改进后的风险表述（M1 沿用此版）：

| 原表述（M0） | 修正表述（M1） |
|---|---|
| "能力清单说谎，零探测" | "能力状态是**注册期静态假设**而非**运行期探测结果**；假设失效时无降级路径" |

对应处置不是"补探测"这么简单，而是**引入 `probe()` 契约 + 缓存 + 失效重探**。

---

## 2. 核心设计：确认票据（ConfirmationGrant）

### 2.1 为什么是票据，不是"加强的布尔"

| 方案 | 能否防重放 | 能否防伪造 | 能否绑定步骤 | 需不需要新表 |
|---|---|---|---|---|
| A. `confirm=True`（现状） | ✗ | ✗ | ✗ | 否 |
| B. 服务端生成随机 token + DB 表 | ✓ | ✓ | ✓ | **需要** |
| C. HMAC 自包含票据 | ✓（配账本） | ✓ | ✓ | **不需要** |
| **D. C + 复用 `task_events` 作消费账本** | ✓ | ✓ | ✓ | **不需要** |

选 **D**。理由：
1. M1 无改表授权，D 方案零新表
2. `task_events` 已有 `(task_id, event_id)` 索引，按 task 查消费记录是索引扫描
3. 票据内容自包含，服务无状态即可验签

### 2.2 票据结构

```
grant = base64url(payload_json) + "." + base64url(hmac_sha256(payload_json, SECRET))
```

`payload_json` 字段：

| 字段 | 类型 | 含义 | 为什么必须有 |
|---|---|---|---|
| `v` | int | 协议版本，当前 `1` | 未来演进不破坏旧票据 |
| `jti` | str(16 hex) | 票据唯一 ID | 单次消费的键 |
| `task_id` | str | 绑定任务 | 防跨任务重放 |
| `plan_id` | str | 绑定计划 | 防换计划重放 |
| `plan_version` | int | 绑定计划版本 | 防"旧计划确认用于新计划" |
| `step_id` | str | 绑定具体步骤 | **防"确认第 1 步，执行第 5 步"** |
| `tool_id` | str | 绑定工具名 | 防步骤内容被替换 |
| `sub` | str | 主体标识（`session:<id>` 或 `local`） | 防跨会话盗用 |
| `iat` | int | 签发时间（epoch 秒） | 审计 |
| `exp` | int | 过期时间（epoch 秒） | 限时 |

**`SECRET` 的来源**：进程启动时生成 32 字节随机值（`secrets.token_bytes(32)`），**不落盘、不入库**。

代价：进程重启后所有在途票据失效。这是**有意的**——重启后任务已被 `_recover_stale` 标记为 `INTERRUPTED`（`service.py:46-86`），本来就不该继续确认。

### 2.3 签发时机（唯一签发点）

**只有一处**：`V5Agent.handle()` 在构造出 `waiting_confirmation` 结果时签发。

```
agent_core.py:100-105  （report.status == "waiting_confirmation" 分支）
  → 为 report.needs_confirm_step 生成 grant
  → 写入响应 data.confirmation_grant
```

V4 路径（`TaskService.start()` 同步执行到第一个 SAFE_ACTION，`service.py:155`）在 `_PLAN_TO_TASK` 映射为 `WAITING_FOR_CONFIRMATION` 时（`service.py:226`）签发。

**签发点必须与"产生等待状态的点"是同一个点。** 分开写就必然出现"有等待状态但没有票据"的窗口。

### 2.4 校验时机（唯一校验点）

**只有一处**：`ConfirmGate.authorize(grant, expectation) -> GrantDecision`。

放在 `src/agent/security/confirm_gate.py`（新模块，纯函数式，无 IO 除账本查询）。

**所有四个入口都必须调用它，且必须在 L2 之前调用**：

```
L1 路由 → 【ConfirmGate.authorize】 → L2 编排 → L3 执行器 → L4 工具
                ▲
                └── 唯一的授权判断点
```

### 2.5 校验的七项，以及每一项失败的语义

| 序 | 检查 | 失败码 | 返回给用户的话 |
|---|---|---|---|
| 1 | 签名有效 | `GRANT_FORGED` | 确认凭据无效，请重新发起该操作 |
| 2 | `exp` 未过 | `GRANT_EXPIRED` | 确认已过期，请重新发起该操作 |
| 3 | `jti` 未被消费 | `GRANT_REPLAYED` | 该确认已使用过，不能重复提交 |
| 4 | `task_id`/`plan_id`/`plan_version`/`step_id`/`tool_id` 全等 | `GRANT_MISMATCH` | 确认凭据与当前任务不匹配 |
| 5 | `sub` 与当前会话一致 | `GRANT_WRONG_SUBJECT` | 确认凭据不属于当前会话 |
| 6 | 任务状态 ∈ {`WAITING_FOR_CONFIRMATION`} | `GRANT_STATE_INVALID` | 任务当前状态不允许确认 |
| 7 | `plan_version` == 任务当前 `plan_version` | `GRANT_STALE_PLAN` | 计划已更新，请基于最新计划重新确认 |

**顺序不能调换**：先验签（1）再查过期（2）再查重放（3）再比对绑定（4-5）再查状态（6-7）。

理由：若先查状态，攻击者可通过状态码差异探测票据是否有效（侧信道）。

### 2.6 单次消费：复用 `task_events` 作账本

**消费动作**（在 `authorize` 通过后、返回 `ALLOW` 之前）：

```sql
INSERT INTO task_events (task_id, ts, event_type, step_id, status, detail)
VALUES (?, ?, 'confirmation_consumed', ?, 'CONSUMED', ?)
-- detail = jti
```

**查重**：

```sql
SELECT 1 FROM task_events
WHERE task_id = ? AND event_type = 'confirmation_consumed' AND detail = ?
LIMIT 1
```

**并发安全**：`INSERT` 依赖 SQLite 写锁。两个并发确认同一票据时，其中一个会因唯一性冲突失败——但 `task_events` 没有 `(task_id, detail)` 唯一索引。

因此需要**一个原子检查**：

```python
with conn:  # 显式事务
    conn.execute("BEGIN IMMEDIATE")   # 立即取写锁
    row = conn.execute(查重SQL).fetchone()
    if row: raise Replayed
    conn.execute(消费INSERT)
```

`BEGIN IMMEDIATE` 保证"查重 + 写入"在同一个写事务内原子完成，不需要新索引。

**为什么不加唯一索引**：M1 无改表授权。若后续 M2 获授权，可加 `CREATE UNIQUE INDEX ... WHERE event_type='confirmation_consumed'` 作为第二道防线（防御性，非必需）。

### 2.7 票据生命周期图

```
                        ┌──────────────────┐
   计划生成完成          │ waiting_confirm  │
   ─────────────────▶   │  状态 + 签发 grant│
                        └────────┬─────────┘
                                 │
              ┌──────────────────┼──────────────────┐
              │                  │                  │
        用户点"确认"        用户点"拒绝"        超时(exp)
              │                  │                  │
              ▼                  ▼                  ▼
      ┌───────────────┐   ┌────────────┐   ┌──────────────┐
      │ ConfirmGate   │   │ 记 task_    │   │ 票据不可用    │
      │ .authorize()  │   │ rejected   │   │ 需重新生成计划│
      └───────┬───────┘   └────────────┘   └──────────────┘
              │
      ┌───────┴────────┐
      │                │
   ALLOW           DENY(7种)
      │                │
      ▼                ▼
 消费 jti        返回对应错误码
 + 状态转 RUNNING  不改变任何状态
 + 执行
```

**关键约束：`DENY` 时不得改变任何状态。** 否则会出现"确认失败但任务已转 RUNNING"的假执行。

---

## 3. 四入口统一收口

### 3.1 逐个入口的改造要求

| 入口 | 位置 | 改造 | 是否保留 |
|---|---|---|---|
| **E1** `/api/v5/chat` `action=confirm` | `v5_agent_api.py:152` | 请求体新增必填 `confirmation_grant`；缺失直接 400，**不得进入 `_get_agent()`** | **保留** |
| **E2** `/api/tasks/<id>/confirm` | `app.py:519-528` | 请求体或 `X-Confirmation-Grant` 头必填；缺失 400 | **保留**（V4 前端仍在用） |
| **E3** `/agent/v3/chat` `confirm=true` | `app.py:442 / :459` | `confirm=true` **不再作为授权依据**；改为必须携带 grant。若无法携带，则该路径**降级为"仅返回计划，不执行"** | **降级保留** |
| **E4** 聊天文本 ∈ `_YES` | `chat/agent.py:24, :100-104` | **移除授权语义**。命中 `_YES` 时只回复"如需执行请点击确认按钮"或"请提供确认凭据"，**不调用 `_execute_action(confirm=True)`** | **移除授权** |

### 3.2 E4 为什么必须移除而不是"加判断"

E4 的判定输入是**用户消息文本**。文本无法携带签名，因此：
- 要么 E4 完全无法安全化
- 要么 E4 变成"文本 + 单独一次票据请求"，那已经等价于 E1

所以 E4 的授权语义**没有可安全化的形态**，只能移除。

**但 UX 可以保留**：用户说"是"时，系统识别意图并**生成票据**返回给前端，由前端发起 E1。这样用户操作体验不变，授权走正规链路。

### 3.3 统一入口的伪代码形状

```python
# 所有四入口共用
decision = confirm_gate.authorize(
    grant_raw      = request_grant,          # 缺失 → None
    expected       = GrantExpectation(
        task_id     = task_id,
        plan_id     = plan.plan_id,
        plan_version= task.plan_version,
        step_id     = step_id,
        tool_id     = step.action,
        subject     = subject_of(request),   # "session:<sid>" 或 "local"
    ),
    task_status    = task.status,
)
if decision.denied:
    return error_response(decision.code, http=403)
# 至此才允许进入编排层
```

`subject_of(request)` **绝不能**直接用 `conversation_id`——M0 已确证它是客户端可控的。设计见 §6。

---

## 4. 路径根边界（M0-R-02）

### 4.1 现状与问题

```python
# project_tools.py:231-241
def _validate_input_path(self, p): 
    path = Path(p).expanduser().resolve()
    if not path.is_file(): raise ...
    if path.suffix.lower() not in _ALLOWED_INPUT_SUFFIXES: raise ...
    return path          # ← 没有任何根目录检查
```

对比同文件里另外两个校验：

| 函数 | 行号 | 是否限制根 | 实现 |
|---|---|---|---|
| `_validate_sample_id` | `:217` | **是**（正则 + `.`/`..` 排除） | 白名单字符 |
| `_sample_dir` | `:224-230` | **是** | `is_relative_to(output_root)` |
| `output_dir` 参数 | `:420-425` | **是** | `is_relative_to(output_root)` |
| **`_validate_input_path`** | `:231-241` | **否** | ⚠️ |

**不对称本身就是缺陷信号**：同一个类里三个路径都做了边界，只有读入路径没做。

### 4.2 设计：`PathPolicy`

```python
@dataclass(frozen=True)
class PathPolicy:
    read_roots:  tuple[Path, ...]   # 允许读取的根（全部 resolve 后）
    write_roots: tuple[Path, ...]   # 允许写入的根

    def check_read(self, p)  -> Path   # 越界抛 PathOutOfBounds
    def check_write(self, p) -> Path
```

**根的取值（全部由 `root_dir` 推导，禁止字面量）**：

| 类型 | 根 | 用途 |
|---|---|---|
| read | `<root>/output` | 已有病例与产物 |
| read | `<root>/data/processed/v5_uploads` | V5 上传文件 |
| read | `<root>/models` | 模型文件（只读） |
| write | `<root>/output` | 分割产物 |
| write | `<root>/output/_reports` | 报告 |
| write | `<root>/output/cut_preview` | 切割预览 |
| write | `<root>/data/processed/v5_uploads` | 上传 |

**明确不在列表里的**：`/`、`C:\`、用户主目录、`<root>` 本身（防止 `models` 之外任意读取）、系统临时目录。

### 4.3 三条必须实现的防御

| 攻击 | 防御 |
|---|---|
| `..\..\..\Windows\win.ini` | `resolve()` 后 `is_relative_to(root)` |
| `C:\RE.0\output\..\..\secret.obj` | 同上（`resolve()` 会消解 `..`） |
| 符号链接指向外部 | `resolve()` 会跟随符号链接，因此上述检查已覆盖 |

**注意**：`Path.resolve()` 在 Windows 上对不存在路径也做规范化（Python 3.6+ 默认 `strict=False`），所以"不存在的越界路径"同样会被拦下。

### 4.4 应用范围：不止 `run_segmentation`

`grep` 显示所有接受路径参数的工具都必须走 `PathPolicy`：

| 工具 | 参数 | 当前校验 |
|---|---|---|
| `run_segmentation` | `input_path` | ✗ 无根边界 |
| `run_segmentation` | `output_dir` | ✓ 有 |
| `render_sample` | `sample_id` | ✓ 有 |
| `check_mesh` | `input_path` | ✗ 需确认 |
| `get_metrics` / `get_sample_info` / `run_quality_control` | `sample_id` | ✓ 有 |

**设计规则：所有 `*_path` 类型参数一律经 `PathPolicy.check_read/write`，所有 `*_id` 类型参数一律经既有白名单正则。**

---

## 5. 上传网格校验（M0-R-03）

### 5.1 现状

```python
# v5_agent_api.py:254-264
record = files_store.add(
    ...
    validation_status="not_validated",
    validation_detail="上传登记成功；网格校验待分割/检查工具执行",
)
```

对照 V4：

```python
# app.py:381  /api/files  →  save_uploaded_file(...)
# context/upload.py   做真实网格解析（trimesh），失败即拒绝
```

**V5 新入口把 V4 的校验丢了。**

### 5.2 设计：三段式校验，与 V4 对齐

| 段 | 检查 | 失败码 | 时机 |
|---|---|---|---|
| S1 前置 | 后缀 ∈ {`.obj`,`.stl`,`.ply`}；大小 ≤ `RE0_MAX_UPLOAD_MB`（默认 200）；文件名不含路径分隔符 | `UNSUPPORTED_FORMAT` / `FILE_TOO_LARGE` | 保存前 |
| S2 落盘后 | 真实解析（复用 `context/upload.py`）；面片数 > 0；包围盒非退化；尺度在合理区间 | `MESH_INVALID` | 保存后、登记前 |
| S3 登记 | `validation_status ∈ {validated, rejected}`；`mesh_json` 写入解析摘要 | — | 登记时 |

**关键约束：`not_validated` 这个值必须从代码中消失。** 只要它还是合法值，就一定会有路径把未校验文件送进推理链。

### 5.3 允许的"延迟校验"及其边界

有些场景确实无法在上传时解析（超大文件、需要 GPU）。允许延迟，但必须满足：

1. `validation_status = "pending_deferred"`
2. **任何工具读取该文件前，必须先调用 `ensure_validated(file_id)`**
3. `ensure_validated` 内部做 S2，失败则抛 `MESH_INVALID`，工具不执行

这样"延迟"变成"推迟到真正需要时"，而不是"永不校验"。

---

## 6. 网络暴露与主体标识

### 6.1 现状

| 项 | 现状 | 证据 |
|---|---|---|
| 监听地址 | `0.0.0.0`（所有网卡） | `run.py:200`、`app.py:1339` |
| 认证 | **零** | `grep before_request\|Authorization\|login_required\|api_key src/server/` → 无命中 |
| 主体标识 | `conversation_id`（客户端可任意指定） | `v5_agent_api.py:101-102` |

### 6.2 设计：默认不开网络 + 开放必须带令牌

**分层默认值**：

| 场景 | 绑定 | 认证 | 说明 |
|---|---|---|---|
| **默认（本地单机）** | `127.0.0.1` | 无（但票据仍需 `sub="local"`） | 本机医学工作站的主要形态 |
| **显式开放**（`RE0_BIND=0.0.0.0`） | `0.0.0.0` | **必须**设 `RE0_API_TOKEN`；未设则**启动即失败** | 防止"不小心开到了局域网" |
| 未来多用户 | — | — | 不在本轮范围 |

**为什么默认 `127.0.0.1`**：这是个单机医学影像工作站。`0.0.0.0` 没有任何业务需求支撑，只增加了暴露面。改默认为本机是**零成本的巨大改进**。

### 6.3 主体标识（`sub`）的正确来源

**禁止**用 `conversation_id`。三个原因：
1. 客户端可任意指定（`v5_agent_api.py:101` 直接取 body 值）
2. 空字符串被特殊放行（`:117` `not in ("", session_id)`）
3. 它的语义是"会话"，不是"人"

**设计**：

```python
def subject_of(request) -> str:
    if token_enabled:                      # RE0_API_TOKEN 已设
        return "token:" + sha256(token)[:16]     # 令牌指纹，不存原值
    return "local"                                # 仅 127.0.0.1 可达成
```

`sub` 只用于**票据防跨主体盗用**，不用于多用户隔离。这是诚实的边界说明：**当前不是多用户系统，也不假装是**。

### 6.4 一个必须写进文档的负面结论

> **在没有认证的前提下，票据机制只能防"跨任务重放"和"跨步骤替换"，不能防"本机未授权用户"。**
>
> 也就是说：票据把攻击面从"局域网任何人"收缩到"能访问本机的人"，但**没有消除**。真正的消除需要身份认证，那是独立立项（决策 D03/D04 之外的新增项）。

**这句话必须出现在最终报告里**，否则会被误读为"安全问题已解决"。

---

## 7. 权限与副作用分级

### 7.1 现状：三个权限级，两个字段，零填写

```python
# protocol.py:34-37
class PermissionLevel(str, Enum):
    READ = "READ"
    SAFE_ACTION = "SAFE_ACTION"
    DANGEROUS = "DANGEROUS"
```

`ToolSpec` 有 `side_effects` 和 `dependencies` 字段（`registry.py:57-58`），但 **14 个工具全部未填写**（`grep side_effects= src/` → 零命中）。

### 7.2 设计：门禁由"副作用"决定，不由"人工标注"决定

**当前规则**（靠人记）：`requires_confirmation=True` → 需确认。14 个工具里只有 2 个标了。

**新规则**（靠声明推导）：

```
需票据  ⟺  side_effects 非空  或  requires_confirmation == True
```

这意味着 `side_effects` **必须填写**，且要以机器可读的格式：

| 值 | 含义 | 需票据 |
|---|---|---|
| `read:output` | 读产物 | 否 |
| `write:output` | 写产物目录 | **是** |
| `write:renders` | 写渲染图 | **是** |
| `write:reports` | 写报告 | **是** |
| `write:zip` | 写打包文件 | **是** |
| `exec:subprocess` | 起子进程 | **是** |
| `read:models` | 读模型权重 | 否 |

**按此规则重算 14 个工具**（设计与现状的差异）：

| 工具 | 现 `requires_confirmation` | 新判定 | 差异 |
|---|---|---|---|
| `list_samples` | False | 否（`read:output`） | — |
| `get_sample_info` | False | 否 | — |
| `get_metrics` | False | 否 | — |
| `get_render_summary` | False | 否 | — |
| `detect_jaw` | False | 否 | — |
| `check_mesh` | False | 否 | — |
| `explain_fdi` | False | 否 | — |
| `search_docs` | False | 否 | — |
| `run_quality_control` | False | 否（纯读产物） | — |
| `query_task_history` | False | 否 | — |
| `run_segmentation` | **True** | 是（`write:output`） | — |
| `render_sample` | **True** | 是（`write:renders`） | — |
| `prepare_report` | **False** | **是**（`write:reports`） | ⚠️ **漏标** |
| `export_report` | **False** | **是**（`write:zip`） | ⚠️ **漏标** |

**两个漏标工具**：`prepare_report`（`project_tools.py:196-199`）和 `export_report`（`:200-203`）都会写文件，但 `requires_confirmation=False`。

后果：它们可以被 `execute_plan` 无条件执行（`planner.py:333` `step_confirm = confirm`，`confirm=False` 时若 `requires_confirmation=False` 则直接执行）。

这是 M1 发现的**第五个缺陷**（记为 **D-5**），M0 未识别。

### 7.3 `DANGEROUS` 级的使用

`registry.register()` 在 `allow_dangerous=False` 时拒绝注册 `DANGEROUS` 工具（`registry.py:73-75`）。当前 14 个工具最高只到 `SAFE_ACTION`。

**设计**：`DANGEROUS` 保留给未来的删除/覆盖操作（如"删除病例"）。当前不放任何工具。若将来引入，需**同时**满足 `allow_dangerous=True` + 票据 + 二次确认，三重门禁。

---

## 8. 能力状态探测（M0-R-06 修正版）

### 8.1 现状与修正后的判断

见 §1.4。默认 `AVAILABLE` 是有文档依据的设计选择，不是疏漏。问题在于**没有运行期校验点**。

### 8.2 设计：`probe()` 契约

给 `ToolSpec` 增加可选字段（不改结构，只加默认值）：

```python
probe: Callable[[], ToolProbeResult] | None = None
```

`ToolProbeResult`：

| 字段 | 含义 |
|---|---|
| `status` | `ToolStatus` |
| `reason` | 人类可读原因 |
| `checked_at` | 探测时刻 |
| `ttl_s` | 本次探测有效期（默认 300s） |

### 8.3 探测什么

| 工具类型 | 探测项 |
|---|---|
| 读产物类 | `output/` 可读；`output/agent/agent.db` 表结构完整 |
| 分割类 | 模型文件存在且 sha256 与 manifest 记录一致；`torch`/`trimesh` 可 import；`output/` 可写 |
| 渲染类 | `pyvista` 可 import；显存/内存可用 |
| 报告类 | `output/_reports` 可写 |

### 8.4 缓存与失效

- 探测结果缓存 `ttl_s` 秒
- 工具执行失败且错误码属于 `DEPENDENCY_MISSING` / `TOOL_EXECUTION_FAILED` 时，**立即失效缓存**
- `/api/v5/health` 触发全量重探（受权保护，不得对外暴露）

### 8.5 与"不新增依赖"约束的兼容

`pyvista` / `torch` 的 import 是**已有依赖**的探测，不新增依赖。`import` 本身在首次调用后进 `sys.modules`，探测开销一次性。

---

## 9. 安全测试用例设计

### 9.1 正向（必须成功）

| ID | 场景 | 断言 |
|---|---|---|
| SP-01 | 合法票据确认 `run_segmentation` | 返回 200；工具 handler 被调用恰好 1 次；`task_events` 多 1 条 `confirmation_consumed` |
| SP-02 | 合法票据确认后，任务状态为 `RUNNING` | DB 状态一致 |
| SP-03 | 合法票据上送 `output/xxx/input.obj` | `PathPolicy` 通过 |
| SP-04 | 合法网格上传 | `validation_status == "validated"`；`mesh_json` 非空 |
| SP-05 | 只读工具（`list_samples`）无需票据 | 200 |

### 9.2 负向（必须拒绝，且 **handler 零调用**）

| ID | 场景 | 期望码 | 关键断言 |
|---|---|---|---|
| SN-01 | 无票据调 E1 | `CONFIRMATION_REQUIRED` | **`run_segmentation` handler 调用计数 = 0** |
| SN-02 | 无票据调 E2 | 同上 | 同上 |
| SN-03 | E3 `confirm=true` 无票据 | 同上 | 同上 |
| SN-04 | E4 发文本"是" | 不执行 | 同上 |
| SN-05 | 篡改 payload 的 `step_id` | `GRANT_FORGED` | 签名失效 |
| SN-06 | 篡改 `exp` 为未来 | `GRANT_FORGED` | 同上 |
| SN-07 | 过期票据（`exp` 已过，签名有效） | `GRANT_EXPIRED` | — |
| SN-08 | 同一票据提交两次 | 第二次 `GRANT_REPLAYED` | handler 总调用 = 1 |
| SN-09 | 用 taskA 票据确认 taskB | `GRANT_MISMATCH` | — |
| SN-10 | 用 step1 票据执行 step5 | `GRANT_MISMATCH` | **这是最关键的一条** |
| SN-11 | `plan_version` 已变（重规划后） | `GRANT_STALE_PLAN` | — |
| SN-12 | 会话 A 的票据在会话 B 使用 | `GRANT_WRONG_SUBJECT` | — |
| SN-13 | 任务状态为 `COMPLETED` 时确认 | `GRANT_STATE_INVALID` | — |
| SN-14 | `input_path = "C:\\Windows\\win.ini"` | `PATH_OUT_OF_BOUNDS` | handler 零调用 |
| SN-15 | `input_path = "../../../etc/passwd"` | 同上 | — |
| SN-16 | `input_path` 为指向外部的符号链接 | 同上 | — |
| SN-17 | 上传 `.obj` 后缀的纯文本 | `MESH_INVALID` | `validation_status != validated` |
| SN-18 | 上传 0 面片网格 | `MESH_INVALID` | — |
| SN-19 | 上传 500MB 文件 | `FILE_TOO_LARGE` | 不落盘 |
| SN-20 | 并发两线程提交同一票据 | 恰好 1 成功、1 `GRANT_REPLAYED` | `confirmation_consumed` 恰好 1 条 |

### 9.3 并发与竞态（专项）

| ID | 场景 | 断言 |
|---|---|---|
| SC-01 | 10 线程同时 POST 同一票据 | 成功次数 == 1；`confirmation_consumed` 记录数 == 1 |
| SC-02 | 票据消费与任务状态并发更新 | 不出现"已消费但状态未转"或"状态已转但未消费" |
| SC-03 | 进程重启后使用旧票据 | `GRANT_FORGED`（SECRET 已变） |

**SC-03 是有意设计**：验证"SECRET 不落盘"这一假设。若这条测试失败，说明 SECRET 被持久化了，需要重新评估。

### 9.4 测试不得使用弱断言

**禁止**：
- `assert "confirmation_required" in response.text`（只查文本存在）
- `assert response.status_code != 200`（未区分错误类型）

**必须**：
- 断言具体 `error_code`
- 断言 **handler 调用计数**（用 spy/mock）
- 断言 DB 中 `task_events` 的记录数变化

理由：M0 审计发现"隐藏按钮=安全"这类误判，根源就是只验证表象不验证实际调用。

---

## 10. 风险关闭标准

### 10.1 逐项关闭条件

| 风险 | 关闭标准（全部满足才算 CLOSED） |
|---|---|
| **M0-R-01**（无确认票据） | ① SN-01~SN-13 全绿 ② `grep -rn "confirm=True" src/` 只剩票据通过后的单一位置 ③ E4 的 `_execute_action(confirm=True)` 调用点已移除 ④ 4 个入口都有 `ConfirmGate.authorize` 调用 ⑤ SC-01~SC-03 全绿 |
| **M0-R-02**（路径无边界） | ① SN-14~SN-16 全绿 ② `grep -n "_validate_input_path" src/agent/tools/project_tools.py` 内部含 `is_relative_to` ③ 所有 `*_path` 参数经 `PathPolicy` ④ 无 `Path(...)` 直接用于打开文件且未经校验的位置 |
| **M0-R-03**（上传不校验） | ① SN-17~SN-19 全绿 ② `grep -rn "not_validated" src/` → 零命中 ③ `validation_status` 枚举只有 `validated` / `rejected` / `pending_deferred` ④ 所有工具读文件前调用 `ensure_validated` |
| **M0-R-06**（能力状态静态） | ① 14 个工具都有 `probe` ② 删除模型文件后 `/api/v5/capabilities` 返回 `UNAVAILABLE` ③ 缓存 TTL 生效（连续两次调用只有一次探测） |
| **D-5**（`prepare_report`/`export_report` 漏标） | ① 两者 `side_effects` 非空 ② 无票据调用被拒 |

### 10.2 不可关闭的部分（必须写进报告）

| 项 | 为什么不能关闭 | 需要什么 |
|---|---|---|
| 本机未授权用户可操作 | 无身份认证 | 独立立项（登录体系） |
| 传输明文 | 无 TLS | 部署层（反代） |
| `DANGEROUS` 工具运行时保护 | 当前无此类工具 | 有需求时设计 |

**这三项不得标为"已解决"，只能标 `ACCEPTED_RISK` 并写明理由。**

---

## 11. 实施顺序与依赖（供 m1_implementation_plan 引用）

```
Step A1  PathPolicy + 三处路径校验           ← 零依赖，可先做
Step A2  上传三段式校验 + ensure_validated    ← 依赖 A1（写入路径）
Step A3  ConfirmationGrant 签发/验签（纯函数）  ← 零依赖
Step A4  ConfirmGate.authorize + task_events 账本 ← 依赖 A3
Step A5  四入口接入 + E4 移除授权语义          ← 依赖 A4
Step A6  side_effects 填写 + 门禁规则切换      ← 依赖 A5
Step A7  probe() 契约 + 14 工具实现            ← 独立
Step A8  绑定地址默认值改 127.0.0.1 + 令牌     ← 独立
Step A9  安全测试全量（SP/SN/SC）              ← 依赖 A1~A8
```

**A1/A3/A7/A8 可完全并行**；A2 依赖 A1；A4 依赖 A3；A5 依赖 A4；A6 依赖 A5。

**A5 是唯一会改变现有 API 契约的步骤**（新增必填字段），需要在前端同步改造前先做好兼容期设计：
- 兼容期：`confirmation_grant` 缺失时返回 `409 CONFIRMATION_REQUIRED` + `grant_endpoint`
- 前端拿到后向 `POST /api/v5/confirmations` 申请票据（该端点本身也需要 `sub` 校验）
- 兼容期长度由实施阶段决定

---

## 12. 本设计的边界声明

1. **本设计不含任何实现代码。** 所有代码片段为示意，行号指向现状而非改动结果。
2. **本设计未修改任何文件。** 仅在 `research/agent_upgrade_v5/migration_m1/` 新建文档。
3. **本设计不构成实施授权。** 实施需按 §11 顺序、逐 Step 单独申请。
4. **§6.4 的负面结论必须原样进入最终报告**：票据把攻击面从"局域网任何人"收缩到"能访问本机的人"，但没有消除。
5. **§1.4 是对 M0 结论的修正**，M0 报告中"零探测=说谎"的表述过于绝对，M1 采用修正后的表述。

---

**WP-A 设计完成。等待与 WP-B/C/D 联合一致性核验。**
