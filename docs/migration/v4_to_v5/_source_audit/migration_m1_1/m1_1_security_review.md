# M1.1 安全设计审查

- **文档编号**：`V5-M1.1-SEC-001`
- **被审对象**：`m1_security_remediation_design.md`（WP-A，718 行）
- **审查方式**：**回到真实代码逐行核验，不以 M1 文档自述为证据**
- **基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
- **日期**：2026-11-07
- **性质**：只读审查。**未修改任何代码。**

---

## 0. 结论摘要

M1 的安全设计**方向正确，但有 5 处实质缺陷，其中 2 处会使命中机制失效**。

| # | 发现 | 严重度 | M1 是否已识别 |
|---|---|---|---|
| **F-1** | `confirmation_token` **全仓零消费点**（不止 `execute_v5` 不读） | P0 | 部分（M1 只说了 `execute_v5`） |
| **F-2** | `confirm=True` 有 **5 处**真实调用，M1 只识别 2 处 → **入口清单不完整** | P0 | **否** |
| **F-3** | **H08 的防护无效**：`conversation_id` 无认证公开可读，`session_id` 校验形同虚设 | P0 | **否** |
| **F-4** | **E2 跨执行器绕过**：对 V5 任务调 E2，会用 **V4 `execute_plan`** 跑完整个计划 | P0 | 部分（M1 提了 D-7，未与 E2 关联） |
| **F-5** | **第二条路径无边界**：`skills/base.py:119-122` 对绝对路径直接放行 | P1 | **否**（M1 只发现 `project_tools.py`） |
| **F-6** | M1 内部矛盾：`§2.3 唯一签发点` 与 `H08 独立签发端点` 冲突 | P1 | **否** |
| **F-7** | 契约 §5 表格与 §6.3 测试仍引用**已取消的 H18** | P2 | 否（一致性矩阵称"已闭环"） |
| **F-8** | **V4 路由级任意文件复制 + 任意位置写入**：`POST /api/download-to-desktop` 的 `sample_name`/`tooth_name` 无校验，`os.path.join` 不防穿越 | **P0** | **否**（M1 未审 V4 路由的安全属性） |

**一句话**：M1 的票据设计是对的，但它把票据**签发在一个任何人都能合法调用的端点上**，没发现**第三条到达工具层的路径**，也**没有审查 V4 路由层的路径安全**——而那一层有一个现成的任意文件复制漏洞。

---

## 1. 事实层：代码核验结果

以下每条都在本轮重新执行过命令，不引用 M1 的结论。

### 1.1 `confirmation_token` 的真实存在范围

```bash
$ grep -rn "confirmation_token" src/
src/agent/tools/protocol.py:160:    confirmation_token: str | None = None
src/agent/tools/unified.py:105:            confirmation_token=request.confirmation_token))
```

**只有 2 处：1 处声明 + 1 处透传。零消费点。**

| 结论 | 证据 |
|---|---|
| M1 说「`executor.py:131-151` 零 `confirmation_token` 读取」 | ✅ 正确，但**不完整** |
| 实际情况 | **整个 `src/` 没有任何代码读取这个字段的值**。`unified.py:105` 只是把它原样复制进新的 `ToolCallRequest`，没有任何一方使用 |
| 性质 | 这不是「某层忘了校验」，是**这个字段从引入起就从未接入任何逻辑** |

**对 M1 的修正**：M1 表述为「D-1 缺陷在 `execute_v5`」，实际是**全局性未接线**。修复点仍然只有一处（`execute_v5`），但**不能因此认为其他层"已校验"**——它们连字段都没碰过。

### 1.2 `confirm=True` 的全部真实调用点

```bash
$ grep -rn "confirm\s*=\s*True" src/ --include=*.py
src/agent/chat/agent.py:104:      text, self._execute_action(action, confirm=True))
src/agent/runtime/service.py:152:  task_id, lambda: self._run(task_id, confirm=True))
src/agent/runtime/service.py:168:  task_id, lambda: self._run(task_id, confirm=True))
src/agent/router/dispatcher.py:101:    confirm=True, params=params)
src/agent/v5/executor_v5.py:109:    confirm=True))  # 确认门禁已在计划层满足
```

**5 处。M1 只提到了 2 处（`chat/agent.py:104` 和 `executor_v5.py:109`）。**

| # | 位置 | 可达性 | 是否真实授权伪造 |
|---|---|---|---|
| 1 | `chat/agent.py:104` | **HTTP**（`/agent/v3/chat`，文本命中 `_YES`） | **是**（M1 的 E4） |
| 2 | `service.py:152` | **不可达**：`TaskService.start()` 全仓零调用点（见 §1.3） | 否（死代码） |
| 3 | `service.py:168` | **HTTP**（`/api/tasks/<id>/confirm`，无认证） | **是**（M1 的 E2） |
| 4 | `dispatcher.py:101` | **取决于 `confirm_callback` 的来源** | **待定，见 §1.4** |
| 5 | `executor_v5.py:109` | 计划执行链内部 | **是**（M1 已识别） |

**结论：真实有效的伪造点是 3 个（#1 #3 #5）+ 1 个待定（#4），不是 M1 说的 2 个。**

### 1.3 `TaskService.start()` 是死代码（M1 未指出）

```bash
$ grep -rn "\.start\(" src/ --include=*.py
src/agent/tools/protocol.py:84:    worker.start()
src/agent/retrieval/search.py:99:  "column": match.start() + 1
```

**`TaskService.start()`（`service.py:137-156`）没有任何调用点。**

V5 走的是另一条路：

```
v5_agent_api.py:152  action=confirm → agent_core.confirm_and_continue()
                └─ agent_core.py:182  service.create_task()   ← 只创建，不执行
```

| 影响 | 判断 |
|---|---|
| `service.py:147-152` 的 `start(confirm=True)` 分支 | **不可达**，不构成攻击面 |
| 但 `service.py:168`（`confirm()` 内）**可达** | 因为 V5 也会写 `WAITING_FOR_CONFIRMATION`（`agent_core.py:162`） |
| M1 说「V4 路径在 `_PLAN_TO_TASK` 映射为 WAITING 时签发」 | **该路径是死的**，M1 在一个不存在的执行路径上设计签发点 |

**这是 M1 §2.3 的一处事实错误**：它说「V4 路径（`TaskService.start()` 同步执行到第一个 SAFE_ACTION，`service.py:155`）」会签发票据——但这条路径从不执行。

### 1.4 `dispatcher.run_skill` 是**第二套**独立确认机制（M1 完全未提）

```
router.py:483-486   run_skill(..., confirm_callback=self.confirm_callback)
  → dispatcher.py:93-102   若 callback 批准 → ctx.confirm = True
  → skills/base.py:111     ctx.registry.call(name, args, confirm=ctx.confirm)
  → executor.py:98         ┌─────────────────────────────┐
                           │ if requires_confirmation     │
                           │    and not confirm: 拒绝     │  ← confirm=True，放行
                           └─────────────────────────────┘
```

**这条链与 `ToolCallRequest` 完全无关**，`confirmation_token` 连字段都不经过。

**关键问题**：`confirm_callback` 由谁注入？本轮**未能确定**。

```bash
$ grep -rn "confirm_callback" src/ --include=*.py
src/agent/router/router.py:163, :168, :420, :439, :483, :486
src/agent/planner.py:257, :335, :336
```

`router.py:163` 是构造参数，但**没有找到 HTTP 层传入它的位置**。

| 状态 | 说明 |
|---|---|
| **代码证实** | `run_skill` 一旦拿到返回 True 的 callback，就能以 `confirm=True` 执行 SAFE_ACTION 工具 |
| **未证实** | 当前是否有 HTTP 路径注入了这样一个 callback |
| **M1.1 判断** | **必须列为待验证项**。不能因为"没找到"就断言"不存在"——`router.py:483` 的调用点存在，说明设计意图是有人会传 |

**修正 M1 的入口模型**：不是 4 个入口，而是**「2 套互不相关的确认机制 × 若干触发点」**：

| 机制 | 载体 | 触发点 | 是否读 token |
|---|---|---|---|
| **机制 A：工具布尔** | `ToolCallRequest.confirm` | E1(E1 内部) / E2 / E4 / `executor_v5` / `run_skill` | 否 |
| **机制 B：Skill 上下文** | `SkillContext.confirm` | `dispatcher.run_skill` → `base.py:111` | 不经过 |

**两套机制之间没有共享的校验点。** 收口必须同时覆盖两套。

### 1.5 路径无边界点有两处，不是一处

| # | 位置 | 实现 | 边界检查 |
|---|---|---|---|
| 1 | `project_tools.py:231-241` `_validate_input_path` | `is_file()` + 后缀白名单 | **无** |
| 2 | `skills/base.py:119-122` `_resolve_input` | `p if p.is_absolute() else (ctx.root_dir / p)` | **无**（绝对路径直接返回） |

**对照组（证明这是遗漏而非设计）**：

| 函数 | 位置 | 有无边界 |
|---|---|---|
| `_validate_sample_id` | `project_tools.py:204-209` | 有（正则 + `.`/`..` 排除） |
| `_sample_dir` | `project_tools.py:211-220` | **有**（`is_relative_to(output_root)`） |
| `_validate_input_path` | `project_tools.py:231-241` | **无** |

**同一个类里，两个函数有边界、一个没有。** 这不是"统一缺边界"，是**遗漏**。M1 的 `PathPolicy` 设计正确，但**覆盖范围必须加上 `skills/base.py`**，否则改完 `project_tools.py` 仍有一条路直通任意文件。

### 1.6 T13/T14 的 `requires_confirmation=False` 已确认

```python
# project_tools.py:192-202
add(ToolSpec("prepare_report", ...,
    PermissionLevel.SAFE_ACTION, SampleArgs, self._prepare_report,
    requires_confirmation=False, timeout_s=300,
    tags=["report", "render", "write"]))       # ← tags 里写着 "write"
add(ToolSpec("export_report", ...,
    PermissionLevel.SAFE_ACTION, ExportReportArgs,
    self._export_report, requires_confirmation=False,
    timeout_s=120, tags=["report", "write"]))  # ← 同样写着 "write"
```

**`tags` 已经标注了写操作，`requires_confirmation` 却是 False。** 这是声明内部自相矛盾，不是"设计选择"。

### 1.7 V4 路由层的路径穿越（M1 完全未审查的一层）

M1 的 `PathPolicy` 只针对**工具层**（`project_tools.py`）。但 **V4 的 25 条 HTTP 路由是另一条独立通道**，它们不经过任何 `ToolSpec`，也不经过 `_validate_input_path`。

核验中发现一个**现成的漏洞**：

```python
# src/server/app.py:1253-1277
@app.route("/api/download-to-desktop", methods=["POST"])
def download_to_desktop():
    sample_name = request.form.get("sample_name", "")     # ← 无校验
    tooth_name  = request.form.get("tooth_name", "")      # ← 无校验
    if not sample_name or not tooth_name:
        return jsonify({"code": 1, "msg": "缺少参数"}), 400

    src_path = os.path.join(OUTPUT_DIR, sample_name, tooth_name)   # ← 不防穿越
    if not os.path.exists(src_path):
        return jsonify({"code": 1, "msg": f"文件不存在: {tooth_name}"}), 404

    desktop  = _get_desktop_path()
    dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)   # ← 同样不防
    os.makedirs(dest_dir, exist_ok=True)                            # ← 任意位置建目录
    dest_path = os.path.join(dest_dir, tooth_name)                  # ← 任意位置写文件
    shutil.copy2(src_path, dest_path)                               # ← 复制
    return jsonify({"code": 0, ...})
```

**为什么这是 P0**：

| 要素 | 状态 |
|---|---|
| 认证 | **零**（同全仓） |
| 输入校验 | **零**（只检查非空） |
| `os.path.join` 的穿越防护 | **无**。`os.path.join("a", "../b")` → `"a/../b"`，`os.path.exists` 和 `copy2` 都会解析到 `a` 之外 |
| 可达后果 | **任意文件 → 复制到任意位置**（`makedirs` 与 `dest_path` 都受 `sample_name`/`tooth_name` 控制） |

**同文件 `app.py:1280-1308` 的 `download_all_to_desktop` 同样问题**：`sample_dir = os.path.join(OUTPUT_DIR, sample_name)`，无校验，`os.listdir` + `copy2` 全目录复制。

**对照组：`/output/<path>` 是安全的**

```python
# src/server/app.py:1233-1236
@app.route("/output/<path:filepath>")
def serve_output(filepath):
    return send_from_directory(OUTPUT_DIR, filepath)     # ← Flask 内置 safe_join
```

`send_from_directory` 会拒绝 `..`。**所以问题不在"V4 全都烂"，而在"V4 有一半用了安全 API、一半用了 `os.path.join`"**——这与 `project_tools.py` 里 `_sample_dir`（有边界）vs `_validate_input_path`（无边界）是**同一种病**：**同一个代码库里，安全写法与不安全写法并存**。

**M1.1 结论**：

1. **M1 的 PathPolicy 必须扩展到 HTTP 路由层**，否则改完工具层，攻击者从 V4 端点照样能读任意文件。
2. 这条不在 M1 的 `v4_feature_inventory.md` 的"安全属性"维度里——**M0/M1 盘点 V4 25 条路由时只记了"有无副作用"，没记"输入是否受约束"**。这是盘点维度的缺口。
3. 修复不能只改这两处。必须**审计全部 25 条路由中所有接收路径/文件名的参数**。

**核验命令**（M1.1 建议写进实施 Step 的验收）：

```bash
# 找出所有可能构成路径的 HTTP 入参
grep -n "request\.\(form\|args\|json\)\.get" src/server/app.py | \
  grep -iE "path|file|name|dir|sample|tooth"
```

对每一个命中，确认其去向是 `send_from_directory`（安全）还是 `os.path.join` / `open` / `Path()`（需校验）。

---

## 2. M1 的实质缺陷

### F-3｜H08 的防护无效（最严重）

M1 为 H08 设计的唯一防线是（契约 §1.3 H08）：

> `session_id` 必须与任务的 `conversation_id` 一致，否则 `403 GRANT_WRONG_SUBJECT`。

**这条防线不成立**，因为 `conversation_id` 是无认证公开可读的：

```python
# service.py:266-284  payload()
return {
    "task_id": task_id,
    ...
    "conversation_id": task.get("conversation_id", ""),   # ← 第 274 行
    ...
}
```

```python
# app.py:510-516
@app.route("/api/tasks/<task_id>")      # ← 无任何认证装饰器
def api_task_detail(task_id: str):
    payload = _get_task_service().payload(task_id)   # ← 直接返回上面的 payload
```

**完整攻击链（3 步，全部无认证）**：

```
① GET /api/tasks                        → 列出全部 task_id
② GET /api/tasks/<task_id>              → 读出 conversation_id（:274）
③ POST /api/v5/confirmations
   {task_id, step_id, session_id=<上一步拿到的 conversation_id>}
                                        → 校验通过，拿到合法 grant
④ POST /api/v5/chat  action=confirm + grant  → 执行
```

**M1 自己的 §6.1 就写了「主体标识 `conversation_id`（客户端可任意指定）」，但又把它当作 H08 的防线。这是同一份文档里的自我否定。**

**M1.1 裁定：H08 应当取消**（理由见 §3）。

### F-4｜E2 让 V5 任务被 V4 执行器跑完

```
POST /api/tasks/<task_id>/confirm            （无认证）
  → service.py:158  confirm()
     唯一检查：task["status"] != "WAITING_FOR_CONFIRMATION"     ← 通过
  → service.py:167  executor.submit(task_id, lambda: self._run(task_id, confirm=True))
  → service.py:221  execute_plan(plan, ..., confirm=confirm, resume=True, ...)
                    └── 这是 V4 的 planner.execute_plan，不是 V5Executor
                    └── planner.py:333  step_confirm = confirm    ← True
                    └── planner.py:337  registry.call(action, args, confirm=True)
```

**后果**：

| 后果 | 说明 |
|---|---|
| **绕过 V5 的 `confirm_step` 机制** | `executor_v5.py:79` 的检查根本不在这条路径上 |
| **以 V4 语义执行 V5 计划** | V4 有 `sample_id` 回填（`planner.py:350-364`），V5 没有——**这条路径反而"修好"了 M1-R-32**，但代价是用了错误的执行器 |
| **`save_plan()` 写盘** | `service.py:240`，任务会在 `plans/` 下留下快照（M1 要求"停写"的位置） |
| **`_verify(plan)` 二次判定** | `service.py:231`，可能把已完成任务改成 FAILED |

**M1 在依赖图里提了「D-7 双任务执行路径」，但没有把它和 E2 串起来**。这是 M1 分析粒度的缺口：识别了结构冲突，没有推导出攻击链。

**M1.1 判断**：这使「四个入口收口」这个目标本身不充分——**因为 V5 任务的确认可以被一个 V4 端点在 V4 执行器上完成**。收口必须包含「禁止 E2 处理 V5 任务」。

### F-6｜M1 内部矛盾：唯一签发点 vs H08

| 位置 | 说法 |
|---|---|
| WP-A §2.3 | 「**只有一处**签发：`V5Agent.handle()` 在构造出 `waiting_confirmation` 结果时签发，写入响应 `data.confirmation_grant`」 |
| 契约 §1.3 H08 | 「`POST /api/v5/confirmations` **签发**确认票据（WP-A §2.3 的唯一签发点）」 |

**两者不可能同时成立**：

- 若 grant 随 `waiting_confirmation` 响应附带 → **H08 是多余的**，且是一个新的攻击面
- 若 H08 是签发点 → §2.3 的「只有一处」不成立，且**签发动作与等待状态分离**（M1 自己在 §2.3 说「分开写就必然出现"有等待状态但没有票据"的窗口」）

**M1 的两句话互相打脸，且一致性矩阵没有发现。**

### F-7｜H18 残留未清理

M1 的 `m1_api_tool_contracts.md §1.4` 明确「H18 已取消，合并入 H01」，一致性矩阵也把它列为「已闭环」。但同一份文件里还有两处 H18 残留：

| 位置 | 内容 |
|---|---|
| §5 前后端一致性核验表 | `\| 快速模式确认 \| **H18** \| 待建 \| ❌ 新增 \|` |
| §6.3 负向契约测试 N1 | 「不带票据调 **H18** → 403」 |

**「已闭环」的判定过宽**——只改了主叙述，没扫残余。

---

## 3. 对 M1 设计的裁定建议

### 3.1 取消 H08，grant 随响应附带

**理由**：

1. **§2.3 的原始设计更好**：签发点 = 产生等待状态的点，天然不产生"有状态无票据"的窗口。
2. **H08 无法安全化**：它的输入（`task_id` / `step_id` / `session_id`）全部可从无认证端点获得。**没有任何服务端状态能让它区分"发起任务的人"和"另一个读到了 task_id 的人"**——因为根本没有"人"的概念。
3. **取消 H08 后，端点总数从 44 降到 43**，攻击面减少一个。
4. **前端体验不变**：`waiting_confirmation` 响应里已经有 `data` 字段可放 grant，前端直接从响应里取。

**改造后的流程**：

```
POST /api/v5/chat  (无 action)
  → 200 { type: "plan", plan: {...}, next: {
        action: "confirm",
        step_id: "segment",
        grant: "eyJ2IjoxLC...",        ← 直接给
        expires_in_s: 300
      }}

POST /api/v5/chat  { action: "confirm", grant: "eyJ2IjoxLC..." }
  → ConfirmGate.authorize(grant, expected) → 执行
```

**注意**：`grant` 随响应附带后，**它仍然可以被同机的其他进程读到**（如果它们能读 HTTP 流量或数据库）。但这是 `ACCEPTED_RISK`（无认证）的固有部分，不是 H08 能解决的。

**与 M1 的差异**：M1 认为「签发端点本身也是攻击面」（对），但选择**给这个攻击面加一道无效的锁**；M1.1 认为应当**直接删掉这个攻击面**。

### 3.2 票据七项检查的有效性重估

M1 列了七项检查。逐项评估在**默认部署（`127.0.0.1`，无 token）**下的实际防护力：

| 序 | 检查 | 默认部署下有效？ | 说明 |
|---|---|---|---|
| 1 | 签名有效 | ✅ **有效** | 这是票据的核心价值：不能伪造 |
| 2 | `exp` 未过 | ✅ **有效** | 时间窗约束 |
| 3 | `jti` 未被消费 | ✅ **有效** | 防重放 |
| 4 | 五元组绑定全等 | ✅ **有效** | 防跨任务/跨步骤/跨版本 |
| 5 | `sub` 与当前会话一致 | ❌ **no-op** | `sub` 恒为 `"local"`（§6.3），比较结果恒真 |
| 6 | 任务状态 ∈ {WAITING} | ⚠️ **弱** | 状态本身可由 E2 改写 |
| 7 | `plan_version` 相等 | ✅ **有效** | 防陈旧计划 |

**M1 的七项里，5 项有效，1 项在默认部署下恒真，1 项可被旁路。**

**必须写进文档的精确表述**（比 M1 §6.4 更细）：

> 票据机制在默认部署下提供的是**「不可伪造 + 不可重放 + 不可跨任务使用」**，**不提供**「确认者身份保证」。第 5 项（主体绑定）在无 token 部署下是 no-op，不构成防护。

M1 的 §6.4 说的是对的，但没有指出**第 5 项检查本身是空的**。这是需要补的。

### 3.3 PathPolicy 的覆盖范围必须扩大（三层，不是一层）

M1 的 §4 只针对 `project_tools.py`。M1.1 要求扩展为**三类入口全覆盖**：

| 类 | 位置 | 参数形态 | 当前状态 |
|---|---|---|---|
| 工具层 | `project_tools.py:231` `_validate_input_path` | `input_path` | **无边界** |
| **Skill 层** | `skills/base.py:119-122` `_resolve_input` | `input_path` | **无边界** |
| **HTTP 路由层** | `app.py:1267` `download_to_desktop` / `:1291` `download_all_to_desktop` | `sample_name`、`tooth_name` | **无边界，可复制任意文件** |

**再加一条排除项**：

| 类型 | 位置 | 说明 |
|---|---|---|
| 已安全 | `app.py:1233` `serve_output` | `send_from_directory` 已防穿越，**不需要改，不要动它** |

**验收断言（三条）**：

```bash
# ① 全仓 Path 构造点清点
grep -rn "Path(\|os\.path\.join" src/ --include=*.py

# ② 每个 HTTP 路径入参的去向
grep -n "request\.\(form\|args\|json\)\.get" src/server/app.py | grep -iE "path|file|name|dir"

# ③ 穿越测试（必须全部返回 403/404，不得返回文件内容）
curl -X POST localhost:8000/api/download-to-desktop \
     -d "sample_name=../../..&tooth_name=Windows/win.ini"
curl "localhost:8000/output/../../etc/passwd"
curl -X POST localhost:8000/api/v5/files -F "file=@x.stl;filename=../../evil.stl"
```

**每一个由外部字符串构造 `Path` 或 `os.path.join` 的位置都必须经过 `PathPolicy`**，或在代码注释中写明"上游已校验"。**不允许"看起来没问题"就跳过。**

### 3.4 收口必须覆盖两套机制

M1 的「四入口收口」不够。M1.1 要求：

| 机制 | 收口动作 |
|---|---|
| 工具布尔（`confirm`） | 在 `execute_v5` 内**强制**校验 grant；`confirm` 降级为"仅用于 UI 提示"，不参与授权判定 |
| Skill 上下文（`ctx.confirm`） | `base.py:111` 改为传 `confirmation_token`，或在 `dispatcher.run_skill` 内做一次 `ConfirmGate.authorize` |

**并且必须明确禁止**：`dispatcher.run_skill` 的 `confirm_callback` 不得由 HTTP 请求体直接构造。**若无法证明当前没有这样的注入，必须默认它存在并加防护。**

---

## 4. 对 M1 安全设计的分项评价

| M1 设计项 | 评价 | 理由 |
|---|---|---|
| HMAC 自包含票据结构 | ✅ **采纳** | 无状态、可验签、不落盘，适合单机场景 |
| SECRET 进程内生成、重启全失效 | ✅ **采纳** | 有意的取舍，且已写明理由 |
| 单次消费复用 `task_events` 作账本 | ✅ **采纳** | 零新表；`BEGIN IMMEDIATE` 保证原子性正确 |
| 七项检查顺序不可调换 | ✅ **采纳** | 侧信道论证成立 |
| 四入口收口 | ⚠️ **需扩展** | 只覆盖 4 个，实际有 5 处 `confirm=True` + 1 套独立机制 |
| E4 移除授权语义 | ✅ **采纳** | 「文本无法携带签名」的论证成立，且是唯一诚实的选择 |
| E2 视为一个入口 | ❌ **需升级** | E2 不只是"一个入口"，它是**跨执行器的旁路**（F-4） |
| H08 独立签发端点 | ❌ **取消** | F-3 / F-6；它是新的攻击面且防线无效 |
| `sub` 从 token 指纹 / `"local"` 派生 | ⚠️ **采纳但降级** | 设计正确，但必须明说"默认部署下第 5 项检查是 no-op" |
| `PathPolicy` 由 `root_dir` 推导 | ✅ **采纳** | 禁止字面量是正确的工程约束 |
| 上传三段式 S1/S2/S3 | ✅ **采纳** | 与 V4 语义对齐；`not_validated` 必须消失 |
| 默认绑定 `127.0.0.1` | ✅ **采纳** | 零成本改进 |
| `side_effects` + 唯一门禁规则 | ✅ **采纳** | `需票据 ⟺ write:*/exec:* OR requires_confirmation` 清晰可测 |
| T13/T14 收紧为需票据 | ✅ **采纳** | D-5 修复正确 |

---

## 5. 修正后的安全实施顺序

M1 的 `A1~A9` 顺序基本正确，但**缺少对新发现的处理**。修正为：

| 序 | 工作 | 变更 |
|---|---|---|
| A0 | **验证 `dispatcher.run_skill` 的 `confirm_callback` 是否可从 HTTP 注入** | **新增，必须先做**（决定 F-4 之外还有没有第五条路） |
| **A0'** | **修复 `download_to_desktop` / `download_all_to_desktop` 的路径穿越** | **新增**（F-8 是现成的 P0，且修复成本极低：两行 `PathPolicy` 调用） |
| A1 | `PathPolicy` 模块 | 不变 |
| A2 | 路径校验接入**三处**（`project_tools.py` / `skills/base.py` / `app.py` 两个下载端点） | **扩大范围**（F-5、F-8） |
| A3 | 上传三段式 | 不变 |
| A4 | `ConfirmationGrant` 签发与验签 | 不变 |
| A5 | `ConfirmGate.authorize` | 不变 |
| ~~A6~~ | ~~H08 票据签发端点~~ | **取消**（F-3） |
| A6' | grant 随 `waiting_confirmation` 响应附带 | **替代 A6** |
| A7 | 四入口接入 + E4 移除授权 + **E2 拒绝处理 V5 任务** | **扩大范围**（F-4） |
| A8 | `side_effects` 填写 + 门禁规则切换 | 不变 |
| A9 | 绑定地址 + 可选令牌 | 不变 |

**A0 必须在 A4 之前完成**：如果 `confirm_callback` 可从 HTTP 注入，那么票据机制只堵住了 3 条路，第 4 条仍然敞开，整个改造的验收结论会失效。

---

## 6. 本文件不能证明的事

1. **没运行任何测试。** 所有攻击链是**静态推导**，未实际发 HTTP 请求验证。
2. **`confirm_callback` 的注入源未定位。** §1.4 已标注为待验证项，不能当作"不存在"。
3. **未穷举所有 `registry.call()` 调用点。** 本轮只核验了 `confirm=True` 的显式传递；若某处传 `confirm=<变量>`，需单独检查。
4. **V4 25 条路由是否全部经过 PathPolicy**——未逐条核验。M1 的 PathPolicy 只作用于工具层，V4 路由直接读文件的（如 `/output/<path>` 静态服务）**不受约束**。
5. **上传层的真实落盘路径未核验。** 三段式设计需要知道文件先写到哪里，本轮未读该段代码。

---

## 7. 给实施阶段的三条硬约束

1. **任何安全 Step 的验收，必须包含「handler 调用计数 == 0」的断言**。只断言"返回 403"不够——403 可能是校验后返回，也可能是校验前返回但 handler 已被调用。
2. **`confirm` 布尔不得保留任何授权语义**。若它仍能单独让工具执行，票据机制就是可选的。
3. **每个安全 Step 完成后，必须重新跑一遍 `grep -rn "confirm=True" src/`，计数不得增加。**

---

**安全设计审查完成。结论：M1 方向正确，H08 应取消，入口模型需从「四入口」改为「两套机制」，路径策略需覆盖三处。**
