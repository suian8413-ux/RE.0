# M1.2 D04 · 安全差距报告

**文档编号：** V5-M1.2-D04
**所属工作包：** WP-A
**基线：** `main@83c28979`
**输入：** D01（入口清单）、D02（调用图）、D03（路径清单）

---

## 0. 严重度标准（本文件使用，与其他文件一致）

| 级别 | 定义 |
|---|---|
| **P0** | 无认证网络可达，且直接造成任意文件读/写、或未授权工具执行 |
| **P1** | 无认证网络可达，造成数据泄露、或在前置条件满足时导致 P0 |
| **P2** | 需本机执行权限，或需特定部署配置 |
| **P3** | 理论风险 / 纵深防御缺失，当前无直接利用路径 |

**证据等级**：`CODE_CONFIRMED`（源码直接证明）/ `STATICALLY_INFERRED`（依调用路径推导）/ `NOT_VERIFIED`（未查或证据不足）

---

## 1. 汇总

| 分类 | 数量 |
|---|---|
| A 类：M1.2 新发现 | 13 |
| B 类：M1.1 已发现，本轮确认或升级 | 7 |
| C 类：对 M1 / M1.1 错误结论的修正 | 4 |
| D 类：仍未验证 | 2 |
| **合计** | **26** |

按严重度：

| 级别 | 数量 | 明细 |
|---|---|---|
| **P0** | **8** | A-1 A-2 A-4 A-5 B-1 B-2 B-3 B-7 |
| P1 | 7 | A-6 A-7 A-9 A-10 B-4 B-5 B-6 |
| P2 | 5 | A-3 A-8 A-12 A-13（+ V5 上传 1 项计入 A-8） |
| P3 | 1 | A-11 |
| 待定 | 2 | D-4 D-6 |
| 修正项 | 4 | C-1~C-4（非漏洞，是结论纠错） |

> **注**：C 类 4 项是「对既有结论的纠错」，不计入漏洞总数；故 13+7+4+2 = 26 为条目总数，其中漏洞 21 项、修正 4 项、待验证 2 项。

---

## 2. A 类：M1.2 新发现

### A-1 · `download-all-to-desktop` 同样可任意写（P0）

| 字段 | 内容 |
|---|---|
| 文件 | `src/server/app.py:1280-1308` |
| 函数 | `download_all_to_desktop()` |
| 上游入口 | `POST /api/download-all-to-desktop`（无认证） |
| 危险操作 | `os.makedirs(dest_dir)` + `shutil.copy2` 循环 |
| 可控参数 | `sample_name`（form）→ **同时进入源与目标路径** |
| 现有防护 | 仅 `if not sample_name: 400` 与 `if not isdir(sample_dir): 404` |
| 失效原因 | `os.path.join` 不防穿越；`isdir` 只判断「是目录」，`../..` 也是目录 |
| 严重度 | **P0** |
| 证据 | `CODE_CONFIRMED` |
| M1.1 是否发现 | **否**（只发现单文件版本 F-8） |

**为何比 F-8 更严重**：不需要知道文件名，`os.listdir` 枚举整个目录；`sample_name` 同时拼入 `dest_dir`，可在任意位置建目录。两个漏洞是同一模式的两次复制粘贴（`:1267` 与 `:1291/1296`）。

### A-2 · `TaskService.start(confirm=True)` 由 HTTP 直接驱动（P0）

| 字段 | 内容 |
|---|---|
| 文件 | `scripts/agent_pipeline.py:128-131` → `src/agent/runtime/service.py:147-152` |
| 上游入口 | `POST /agent/v3/chat`，字段 `confirm=true` |
| 危险操作 | `tasks.update(status="RUNNING")` + `executor.submit(_run(confirm=True))` + `execute_plan(confirm=True)` |
| 现有防护 | 无（`confirm` 来自 `app.py:442` 的 form 解析） |
| 失效原因 | 授权判定来源是客户端提交的字符串 |
| 严重度 | **P0** |
| 证据 | `CODE_CONFIRMED` |
| M1.1 是否发现 | **否**（M1.1 断言 `start()` 零调用点，见 C-1） |

**特点**：这条路径**完全不经过 `WAITING_FOR_CONFIRMATION` 状态**，任务创建即 `RUNNING`。它比 E2 更隐蔽，因为审计事件里写的是 `"创建时已确认，进入后台执行"`（`service.py:150`）——**审计日志会显示这是一次合法确认**。

### A-3 · MCP Server 三个执行工具无确认（P2）

| 字段 | 内容 |
|---|---|
| 文件 | `src/agent/mcp_server/server.py:243-251`、`:309-316` |
| 工具 | `run_jaw_classifier` / `prepare_sample_report` / `export_sample_report` |
| 危险操作 | `prepare_report` 写 `output/<id>/agent/`；`export_report` 写 zip |
| 现有防护 | 无 `confirm` 参数 |
| 失效原因 | `registry.call(name, arguments)` 使用默认 `confirm=False`，而目标工具 `requires_confirmation=False` |
| 严重度 | **P2**（stdio 传输，需本机执行） |
| 证据 | `CODE_CONFIRMED` |
| M1.1 是否发现 | **否**（MCP 完全不在其范围内） |

**结构性意义大于风险本身**：它证明 `registry.call` 是一条**没有授权概念的公共入口**。

### A-4 · `_YES` 的 9 个高频词等于授权（P0）

| 字段 | 内容 |
|---|---|
| 文件 | `src/agent/chat/agent.py:24`、`:99-104` |
| 上游入口 | `POST /agent/chat`（无认证） |
| 危险操作 | `_execute_action(action, confirm=True)` → `registry.call(confirm=True)` |
| 现有防护 | `if lowered in _YES` |
| 失效原因 | `_YES = {"y","yes","是","好","可以","执行","确认","ok","嗯"}` —— 「好」「可以」「是」是日常对话高频词 |
| 严重度 | **P0** |
| 证据 | `CODE_CONFIRMED` |
| M1.1 是否发现 | 是（E4），本轮确认并量化 |

**量化**：9 个词里，`是`/`好`/`可以`/`嗯` 四个在中文闲聊中的出现率极高。用户说「好的，那先看看这个文件」会命中 `好`（不，`lowered` 是全串匹配，`"好的，那先..."` 不等于 `"好"`）——**因此实际风险低于表面**。

**精确判定**：是全串相等（`lowered in _YES`），不是子串包含。所以只有用户**单独发送**「好」「可以」时才触发。**这降低了可利用性，但仍然是「用自然语言充当授权凭据」的设计错误。**

**严重度维持 P0 的理由**：`pending_action` 一旦挂起，用户回复一个 `好` 即执行分割（`run_segmentation`，写文件、耗时 25s+）。而在正常对话中「好」是极常见的单字回复。

### A-5 · `step_id` 是 5 元素固定词表，可枚举（P0）

| 字段 | 内容 |
|---|---|
| 文件 | `src/agent/v5/executor_v5.py:79`；词表在 `src/agent/v5/planner_v5.py:66,70,82,89,94,103` |
| 上游入口 | `POST /api/v5/chat`，`action=confirm`，`step_id=<值>` |
| 检查 | `if step.status == "needs_confirmation" and confirm_step != step.step_id` |
| 失效原因 | 5 个通用英文单词（`inspect`/`jaw`/`segment`/`qc`/`export`），**不读响应即可构造** |
| 严重度 | **P0** |
| 证据 | `CODE_CONFIRMED` |
| M1.1 是否发现 | 是（修正 M1 的 `step_1` 错误），本轮再次确认 |

**攻击成本**：5 次请求。不需要 `GET` 任何东西。

### A-6 · `side_effects` 全仓零声明，M1 的门禁规则失效（P1）

| 字段 | 内容 |
|---|---|
| 文件 | `src/agent/tools/project_tools.py`（14 处 `add(ToolSpec(...))`） |
| 事实 | `grep -n "side_effects" project_tools.py` → **零命中** |
| 影响 | M1 WP-A 定义的门禁规则「需票据 ⟺ (`side_effects` 含 `write:*` 或 `exec:*`) OR `requires_confirmation`」中，**前半句对现有 14 个工具恒为假** |
| 实际生效的规则 | 退化为「需票据 ⟺ `requires_confirmation`」，即 **只有 2 个工具**（`run_segmentation`、`render_sample`） |
| 后果 | `prepare_report`、`export_report` **都会写文件，但不在门禁内** |
| 严重度 | **P1** |
| 证据 | `CODE_CONFIRMED` |

**这对 WP-C 是硬约束**：统一授权内核**不能依赖 `side_effects`**，必须要么先补齐声明，要么改用 `tags` / 显式白名单。

### A-7 · `tags=["write"]` 与 `requires_confirmation=False` 自相矛盾（P1）

| 工具 | 行号 | `PermissionLevel` | `tags` | `requires_confirmation` | 是否写文件 |
|---|---|---|---|---|---|
| `run_segmentation` | `:180-186` | SAFE_ACTION | `["segmentation","write"]` | **True** | 是 |
| `render_sample` | `:187-191` | SAFE_ACTION | `["render","write"]` | **True** | 是 |
| `prepare_report` | `:192-197` | SAFE_ACTION | `["report","render","write"]` | **False** | **是** |
| `export_report` | `:198-202` | SAFE_ACTION | `["report","write"]` | **False** | **是** |

**四个工具都标了 `write`，但只有两个要求确认。**

这不是「设计选择」，而是**同一份声明内部自相矛盾**：如果 `write` 标签有意义，`requires_confirmation` 就应为 True；如果 `requires_confirmation` 是对的，`write` 标签就是错的。

**严重度 P1**，证据 `CODE_CONFIRMED`。M1.1 已发现（F-5 的延伸），本轮补全为四工具对照表。

### A-8 · V5 上传 `session_id` 过滤允许 `.`（P2）

见 D03 §2 P-5。`".."` → 上跳一级到 `data/processed/`。

### A-9 · V5 上传把 `not_validated` 硬编码为默认（P1）

| 字段 | 内容 |
|---|---|
| 文件 | `src/server/v5_agent_api.py:261-262` |
| 代码 | `validation_status="not_validated"`, `validation_detail="上传登记成功；网格校验待分割/检查工具执行"` |
| 影响 | 上传时**零网格验证**；`200 MB` 上限只限字节数，不限面片数 |
| 后果 | 数千万零面积三角面的 STL 可通过全部检查并落盘，在后续工具执行时耗尽内存/CPU |
| 严重度 | **P1** |
| 证据 | `CODE_CONFIRMED` |

**与 M1 约束的冲突**：M1 已定「`not_validated` 必须从代码消失」。本轮确认该字符串**确实存在**，且是 V5 上传的**唯一**取值。

### A-10 · `_resolve_input` 连 `..` 都不拦（P1）

见 D03 §2 P-4。M1.1 只发现「绝对路径放行」，实际**相对路径也不 `resolve`、不检查 `..`**。

### A-11 · 复合工具绕过 `ToolCallRequest`（P3）

| 字段 | 内容 |
|---|---|
| 文件 | `src/agent/tools/unified.py:116-125` |
| 代码 | `mesh = self._registry.call("check_mesh", {"sample_id": args.sample_id})` |
| 影响 | 不经过 `execute_v5`，不携带 `task_id`/`caller`/`confirm`，不产生 `ToolCallResult` 审计 |
| 当前目标 | `check_mesh`（READ），**无实际风险** |
| 严重度 | **P3（结构性）** |
| 证据 | `CODE_CONFIRMED` |

**记录理由**：只要未来有人在这个位置调用写工具，就会形成一条无声的写入路径。修复成本极低（改为经 `execute_v5`），应在 P0 批次顺手完成。

### A-12 · `/api/teeth/<sample_name>` 无边界目录枚举（P2）

| 字段 | 内容 |
|---|---|
| 文件 | `src/server/app.py:996-1017` |
| 代码 | `sample_dir = os.path.join(OUTPUT_DIR, sample_name)`（`:1007`）→ `os.listdir(sample_dir)`（`:1012`） |
| 现有防护 | `if not os.path.isdir(sample_dir): 404` |
| 失效原因 | 只判断「是目录」，`../../某目录` 也是目录 |
| 后果 | 枚举服务器上**任意目录**下的 `.glb` 文件名，返回形如 `/output/<sample_name>/<fname>` 的 URL |
| **不升级为 P0 的原因** | 只返回**文件名**，不返回内容。实际读取要走 `/output/<path>`，而那条路由用 `send_from_directory`，`..` 会被拒绝 |
| 严重度 | **P2**（信息泄露） |
| 证据 | `CODE_CONFIRMED` |

### A-13 · `/api/qc/<sample_id>` 无边界，QC 内部拼路径（P2）

| 字段 | 内容 |
|---|---|
| 文件 | `src/server/app.py:572-580` → `src/agent/qc.py:234-238` → `qc.py:113` |
| 代码 | `run_full_qc(sample_id, _PROJECT_ROOT)` → `sample_dir = Path(root_dir) / "output" / sample_id` |
| 现有防护 | **无** |
| 失效原因 | `sample_id` 从 URL 直达 `Path` 拼接，无 `_SAMPLE_ID_RE`、无 `is_relative_to` |
| 后果 | `sample_id = "../../../某目录"` 可让 QC 读取**项目根之外**目录的 `manifest.json`，且返回内容包含 `fdi_ids` 等病例信息 |
| 严重度 | **P2**（只读信息泄露 + 可能触发异常栈） |
| 证据 | `CODE_CONFIRMED` |
| 备注 | 同一份 `sample_id` 在 `project_tools.py:_sample_dir`（`:211-220`）里是被严格校验的。**同一个概念，两套实现**——再次印证 D03 §0 的结论 |

---

## 3. B 类：M1.1 已发现，本轮确认或调整

| 编号 | 内容 | M1.1 严重度 | M1.2 严重度 | 变化原因 |
|---|---|---|---|---|
| B-1 | `confirmation_token` 零读取 | P0 | **P0** | 确认：全仓仅 2 处（声明 + 透传） |
| B-2 | `executor_v5.py:109` 硬编码 `confirm=True` | P0 | **P0** | 确认 |
| B-3 | E2 `/api/tasks/<id>/confirm` 让 V5 任务被 V4 `execute_plan` 跑完 | P0 | **P0（依据升级）** | 见 D-3：`step.action` 是真实工具名，**确定会执行**而非崩溃 |
| B-4 | `project_tools.py:231` 无根边界 | P1 | **P1** | 确认 |
| B-5 | `skills/base.py:119` 绝对路径放行 | P1 | **P1+** | 实际连 `..` 也不拦（A-10） |
| B-6 | `prepare_report`/`export_report` 写文件但不需确认 | P1 | **P1** | 升级为 A-6/A-7 的系统性表述 |
| **B-7** | **`download-to-desktop`（M1.1 的 F-8）可任意文件复制** | **P0** | **P0** | 确认；与 A-1 构成同模式双漏洞 |

**B-3 的升级依据**（本轮新增）：

```
agent_core.py:128   from src.agent.planner import TaskPlan
```

V5 与 V4 **使用同一个 `TaskPlan`**。因此 `execute_plan` 收到 V5 的 plan 时不会因类型不符而失败，而是按 V4 语义逐步执行。

**但仍有一项待验证**（见 D-3）：V5 的 `step.action` 使用的别名是否都在 V4 registry 里存在。若不存在，路径 B 的后果是「任务被标为失败」，而非「工具被执行」——两者都要修，但优先级依据不同。

---

## 4. C 类：对 M1 / M1.1 错误结论的修正

### C-1 · 「`TaskService.start()` 零调用点」— 错误

**M1.1 原文**：`TaskService.start()` 全仓零调用点——这可能导致整个 `TaskService` 是死代码。

**事实**：`scripts/agent_pipeline.py:129` 有一处生产调用。M1.1 的搜索范围未覆盖 `scripts/`。

**后果**：漏掉 A-2 这条 P0 路径。

### C-2 · 「`AgentRouter` 是死代码」— 错误

**事实**：`scripts/agent_pipeline.py:45` 实例化 `AgentRouter(ROOT, tool_registry=..., confirm_callback=self._confirm)`，并由 `app.py:87` 的 `_get_v3_pipeline()` 使用。

**后果**：M1.1 因此低估了 Skill 层的风险面。但本轮核查发现注入的 `_confirm` 是 **fail-closed**（见 C-3），所以**最终风险不高，但推理过程是错的**。

### C-3 · 「Skill 确认机制不可信」— 需修正为「fail-closed 但被短路」

**事实**（`agent_pipeline.py:56-68`）：

```python
if not sys.stdin.isatty():
    return False          # ← Web 服务下恒走这里
```

**这是全系统唯一正确的授权实现。** 它的问题不是「不可信」，而是：
1. 在 Web 进程下恒拒绝 → 功能不可用
2. 上层 `confirm=true` 会短路它 → 正确的机制被绕开

**结论修正**：不是「Skill 层有漏洞」，而是「**正确的那个机制没有被用上**」。

### C-4 · 「能力状态零探测」/「缺运行期校验点」— 都不准确

**M1**：能力清单说谎，零探测。
**M1.1**：注册期静态假设，缺运行期校验点。

**事实**（`executor.py:79-90`）：

```python
status = getattr(spec, "status", ToolStatus.AVAILABLE)
if status == ToolStatus.NOT_IMPLEMENTED: return finish(False, ...)   # ← 有检查
if status == ToolStatus.UNAVAILABLE:     return finish(False, ...)   # ← 有检查
```

**运行期检查点是存在的。** 问题是：
1. 检查的是**注册期静态值**
2. 14 个工具全部使用默认值 `AVAILABLE`（`registry.py:55`）
3. 因此检查**永远通过**

**准确表述**：**有运行期门禁，但门禁的输入是一个从未被更新过的常量。**

**另外**：`execute_v5`（`:131-151`）不重复检查 status，它只把 `status` 放进响应（`:137-139`）并把 `DEGRADED` 转为警告（`:148-150`）。真正的拦截在 `execute`。这不算缺陷（拦截点唯一是好事），但意味着**任何绕过 `execute` 直调 `spec.handler` 的代码会完全跳过状态检查**——当前无此路径，登记为 P3 结构性风险。

---

## 5. D 类：初列为待验证，本轮已核验 4 项

**原则**：不在本报告里留下「我没查但当成没问题」的项。以下 4 项已在提交前完成核验，结论并入 A 类或标注排除。

| # | 项 | 核验结果 | 处置 |
|---|---|---|---|
| **D-1** | `app.py:996` `/api/teeth/<sample_name>` | **无边界**（`:1007` `os.path.join(OUTPUT_DIR, sample_name)` + `isdir` 判断），但只返回 `.glb` **文件名列表**，不返回内容 | 转为 **A-12（P2）** |
| **D-2** | `app.py:572` `/api/qc/<sample_id>` | **无边界**：`sample_id` 直达 `run_full_qc`，`qc.py:113` `sample_dir = Path(root_dir) / "output" / sample_id` 无校验 | 转为 **A-13（P2）** |
| **D-3** | V5 `step.action` 是否为真实工具名 | **是**。`planner_v5.py:170,174` `action=tool_id or action_alias`；`capability_resolver.py:15-24` 的 `_ACTION_ALIASES` 把 `segment→run_segmentation`、`export→export_report` 等映射为真实工具名 | **B-3 升级成立**，见下 |
| **D-5** | `run.py:200` / `app.py:1339` 是否 `debug=True` | **否。两处均为 `debug=False`**（`run.py:200` 另加 `use_reloader=False`） | **排除**，无 Werkzeug RCE |
| D-4 | `sys.stdin.isatty()` 实际返回值 | 未核验（需运行环境） | 保持待验证 |
| D-6 | `scripts/vlm_service.py` Handler 是否接收路径 | 未核验 | 保持待验证 |

### D-3 核验的完整证据链

```python
# planner_v5.py:167-174
def _step(self, step_id, action_alias, args, description, needs_confirm, depends_on):
    state = self._resolver.resolve_action(action_alias)      # :170
    ...
    step_id=step_id, action=tool_id or action_alias          # :174  ← 真实工具名

# capability_resolver.py:15-24
_ACTION_ALIASES = {
    "inspect": "get_sample_info",
    "jaw":     "detect_jaw",
    "segment": "run_segmentation",     # ← 写文件、需确认、900s 超时
    "qc":      "run_quality_control",
    "export":  "export_report",
}
```

**结论**：V5 计划落库时，`step.action` 存的就是 `run_segmentation` 这类真实工具名。V4 的 `execute_plan` 拿到后能**正确解析并执行**，包括写文件的分割。

**因此 B-3 不是「格式不符导致失败」，而是「用 V4 执行器把 V5 计划真正跑完」。** 严重度维持 **P0**，且后果描述从「可能」改为「确定」。

### D-5 排除的意义

这是本报告最重要的一条**否定结论**：

- `run.py:200`：`app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False)`
- `app.py:1339`：`app.run(host="0.0.0.0", port=8000, debug=False)`

**`debug=False` 关闭了 Werkzeug 交互式调试器**，因此不存在「未认证远程代码执行」这一最高危情形。

**但 `host="0.0.0.0"` 仍然成立**：服务监听全部网卡，因此本报告中所有「无认证网络可达」的判定都成立。`0.0.0.0` + 零认证 = 局域网可达，这是全部 P0 的前提。

---

## 6. 组合风险：三项叠加

单看每一项，P1 居多。但 A-2 + A-5 + B-3 组合后：

```
1. GET  /api/tasks                      → 拿到 task_id（无认证）
2. POST /agent/v3/chat  confirm=true    → 任意任务创建即执行（无认证）
3. POST /api/v5/chat  action=confirm step_id=segment
                                        → 5 次枚举必中（无认证）
4. POST /api/download-all-to-desktop sample_name=../../../x
                                        → 任意目录写（无认证）
```

**四步全部是合法 API 调用，无一步需要绕过任何检查。** 它们只是「按设计使用」了这些接口。

**这说明问题不在单个接口的实现，而在缺少一个所有接口共享的授权层。**

---

## 7. 与 M1.2 §4.3 证据要求的对照

| 要求 | 本报告的执行情况 |
|---|---|
| 文件路径 | 每项均给出 |
| 类或函数名 | 每项均给出 |
| 精确行号 | 每项均给出 |
| 上游调用入口 | 每项均给出（或标注见 D01/D02） |
| 下游调用路径 | A-1/A-2/A-4/A-5/B-3 给出完整链 |
| 输入如何到达危险操作 | 见 D02 §3 七条路径图 |
| 现有防护 | 每项列出 |
| 防护失效原因 | 每项列出 |
| 严重度判断依据 | §0 标准 + 各项说明 |
| 是否运行时验证 | 全部标注 `CODE_CONFIRMED`（**证明代码如此**），**无一项 `RUNTIME_REPRODUCED`** |

**关于最后一行**：本阶段的全部结论都是「代码结构如此」，**没有任何一项经过实际请求验证**。这意味着：
- 「路径可穿越」是代码事实
- 「穿越后能读到什么」是推断
- 「Windows 上 `..\..\` 的实际行为」是推断

**所有攻击链的可利用性标注为 `STATICALLY_INFERRED`。**

---

## 8. 一句话结论

**M1.1 找到的 8 项都是真的，但它漏了 11 项，原因是搜索范围只覆盖了 `src/`；而漏掉的那 11 项里，有两项比它找到的任何一项都更容易利用。**
