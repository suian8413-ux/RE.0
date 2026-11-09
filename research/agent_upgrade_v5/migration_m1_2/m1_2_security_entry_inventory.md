# M1.2 D01 · 全执行入口清单

**文档编号：** V5-M1.2-D01
**所属工作包：** WP-A（全入口安全补充核查）
**基线：** `main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**证据等级：** 除标注外均为 `CODE_CONFIRMED`（源码直接证明）
**核查方式：** 全仓穷举，非关键词抽样

---

## 0. 本轮核查对「范围」的修正

M1 与 M1.1 的入口清查都只覆盖了 `src/`。本轮核查发现项目实际有 **四个 Python 根**，`src/` 只是其中一个：

```
D:/RE.0/
├── src/         103 个 .py   ← M1/M1.1 只查了这里
├── scripts/      24 个 .py   ← 含 V4 真正的执行管道
├── tests/        36 个 .py
├── evals/        13 个 .py
├── .venv-1/     709 个 .py   ← 第二个虚拟环境，M1.1 环境方案未提及
├── api/         空目录
└── frontend/    空目录
```

**直接影响**：`scripts/agent_pipeline.py` 是 V4 `/agent/v3/chat` 的**真实执行者**，它实例化了 `AgentRouter` 并注入了 `confirm_callback`。M1.1 因范围遗漏得出「`AgentRouter` 是死代码」「`TaskService.start()` 零调用点」两项错误结论（详见 §5）。

**核查口径修正**：后续所有「全仓」均指排除 `.venv`、`.venv-1`、`node_modules`、`.git` 的 176 个 `.py`（`src` 103 + `scripts` 24 + `tests` 36 + `evals` 13）。

---

## 1. 入口总览

**结论：能够触发工具执行或文件写入的入口共 14 个，分为 5 类。**

| 类 | 数量 | 是否有授权校验 | 是否在 M1 清单内 |
|---|---|---|---|
| HTTP 路由（直接触发） | 8 | 无 | 部分 |
| HTTP 路由（间接触发） | 3 | 无 | 否 |
| 进程内服务方法 | 2 | 布尔标志 | 部分 |
| 非 HTTP 传输（MCP stdio） | 3 | 无 | **否（M1 完全未提及）** |
| 本地 CLI | 2 | 命令行参数 | **否** |

---

## 2. HTTP 入口全表（`src/server/app.py`，24 条路由）

`CODE_CONFIRMED`。全表无一条设置认证装饰器；`grep -rn "login_required|@auth|Authorization|api_key|token_required" src/server/*.py` → **零命中**。

### 2.1 可触发工具执行或写文件的入口（11 条）

| # | 路由 | 行号 | 方法 | 到达执行层的路径 | 授权校验 | 外部可控参数 |
|---|---|---|---|---|---|---|
| H-1 | `/agent/chat` | `:254` | POST | `ChatAgent.respond` → `chat/agent.py:104` `_execute_action(confirm=True)` → `:450` `registry.call` | **文本 ∈ `_YES`** | `message`、`file`、`session_id` |
| H-2 | `/agent/v3/chat` | `:426` | POST | `AssistantPipeline.answer` → `router.route(confirm=...)` → `task_service.start(confirm=...)` → `execute_plan(confirm=True)` | **`confirm` 表单字段** | `message`、`confirm`、`action`、`file`、`file_id` |
| H-3 | `/api/tasks/<id>/confirm` | `:519` | POST | `TaskService.confirm` → `service.py:168` `_run(confirm=True)` → `execute_plan(confirm=True)` | **仅检查 `status == WAITING_FOR_CONFIRMATION`** | URL 中的 `task_id` |
| H-4 | `/segment` | `:763` | POST | `predict_single` 直调 `inference/predictor`，**不经 registry** | 无 | `file`、`jaw_type` |
| H-5 | `/segment-enhanced` | `:872` | POST | `predict_single_enhanced` 直调 | 无 | `file`、`jaw_type`、`assume_crown` |
| H-6 | `/preprocess-view` | `:1045` | POST | `_accept_mesh_upload` → `preprocess_mesh`（**写临时目录**） | 无 | `file`、`jaw_type`、`cut` |
| H-7 | `/cut-preview` | `:1148` | POST | `_accept_mesh_upload` → 切割 + 写 OUTPUT | 无 | `file`、`jaw_type` |
| H-8 | `/api/download-to-desktop` | `:1253` | POST | `shutil.copy2` **任意源 → 任意目标** | **无** | `sample_name`、`tooth_name` |
| H-9 | `/api/download-all-to-desktop` | `:1280` | POST | `os.listdir` + `shutil.copy2` | **无** | `sample_name` |
| H-10 | `/api/files/<file_id>` | `:416` | GET | 读文件元数据 + 可能返回内容 | 无 | URL 中 `file_id` |
| H-11 | `/api/teeth/<sample_name>` | `:996` | GET | 读 `output/<sample>/manifest` | 无 | URL 中 `sample_name` |

### 2.2 只读 / 信息暴露入口（13 条）

| # | 路由 | 行号 | 泄露内容 | 严重度 |
|---|---|---|---|---|
| H-12 | `/api/tasks` | `:636` | **全部任务列表**（含 `task_id`、`conversation_id`、`status`） | **P1：E2/E3 攻击链的起点** |
| H-13 | `/api/tasks/<task_id>` | `:510` | 单个任务全部字段，含 `conversation_id`（`service.py:274`） | **P1** |
| H-14 | `/api/tasks/<task_id>/events` | `:539` | 任务事件流（步骤、错误详情） | P2 |
| H-15 | `/api/samples` | `:972` | 全部病例目录名 | P2 |
| H-16 | `/api/qc/<sample_id>` | `:572` | QC 报告 | P2 |
| H-17 | `/output/<path:filepath>` | `:1233` | **任意产物文件**（`send_from_directory`，Flask 内置防穿越） | P2（设计如此） |
| H-18 | `/api/files` | `:386` | 上传并登记文件 | P1（写盘） |
| H-19 | `/api/identity` | `:333` | 助手身份配置 | P3 |
| H-20 | `/api/mcp/status` | `:583` | MCP 连接状态 | P3 |
| H-21 | `/agent/vlm/status` | `:694` | VLM 可用性 | P3 |
| H-22 | `/api/tasks/<id>/cancel` | `:530` | 取消任务 | P2（可被滥用为 DoS） |
| H-23 | `/`、`/viewer` | `:744`、`:750` | 静态页面 | — |
| H-24 | `/api/files/<file_id>` | `:416` | 见 H-10 | — |

> **注**：H-18 `/api/files` 与 H-10 `/api/files/<file_id>` 是同一资源的上传与读取，为对齐 M0 的 25 条计数差异，此处按 24 条实测列出。M0 报告称 25 条，实测 24 条 `@app.route`，差异需在 D04 登记。

---

## 3. HTTP 入口全表（`src/server/v5_agent_api.py`，8 组路由）

装饰器全部写在 `register_v5_blueprint()` 函数内部，因此 `grep "@v5_bp\.route"` 零命中——这是 M0 曾遇到的坑，此处按 `@bp.route` 检索。

| # | 路由 | 行号 | 可达执行层 | 授权校验 | 备注 |
|---|---|---|---|---|---|
| V-1 | `/api/v5/chat` | `:94` | `V5Agent.answer` → `V5Executor.execute` → `unified.call` → `executor.execute_v5` | **`confirm_step` 字符串相等** | E1 |
| V-2 | `/api/v5/files` | `:220` | 写 `data/processed/v5_uploads/<session>/` | 无 | `session_id` 过滤允许 `.`，见 D03 |
| V-3 | `/api/v5/sessions` | `:275` | 读 `ChatStore` | 无 | 泄露全部会话 |
| V-4 | `/api/v5/sessions/<sid>/messages` | `:280` | 读消息 | 无 | — |
| V-5 | `/api/v5/plans/<plan_id>` | `:292` | 读计划（含绝对路径） | 无 | 见 D03 |
| V-6 | `/api/v5/capabilities` | `:304` | 读能力清单 | 无 | — |
| V-7 | `/api/v5/health` | `:311` | — | 无 | — |
| V-8 | `/v5/`、`/v5`、`/v5/<path:filename>` | `:333-342` | 静态前端 | 无 | 3 个装饰器 |

**合计路由装饰器：24 + 10 = 34**，与 `grep -c` 实测一致。

---

## 4. 非 HTTP 入口（M1 与 M1.1 均未覆盖）

### 4.1 MCP Server（`src/agent/mcp_server/server.py`）

**这是一整套独立的工具暴露面，共 11 个工具。**

| 工具 | 类型 | 底层调用 | 是否经过 confirm | 风险 |
|---|---|---|---|---|
| `list_project_files` | 只读 | `retrieval.list_files`（过 `guard`） | 不适用 | 低 |
| `search_project_code` | 只读 | `retrieval.search_code`（过 `guard`） | 不适用 | 低 |
| `read_project_file` | 只读 | `retrieval.read_lines`（过 `guard`） | 不适用 | **低（`guard` 是安全的）** |
| `get_file_outline` | 只读 | `retrieval.outline`（过 `guard`） | 不适用 | 低 |
| `get_git_status` | 只读 | `subprocess`（固定参数、`shell=False`、20s 超时） | 不适用 | 低 |
| `get_git_diff` | 只读 | 同上 | 不适用 | 低 |
| `read_training_metrics` | 只读 | 窄白名单 `output/<case>/agent/metrics.json` | 不适用 | 低 |
| `list_model_checkpoints` | 只读 | `models/**/*.pth` 元数据 | 不适用 | 低 |
| **`run_jaw_classifier`** | **执行** | `_call_tool` → `registry.call("detect_jaw", ...)` | **不传 confirm** | **中** |
| **`prepare_sample_report`** | **执行（写文件）** | `_call_tool` → `registry.call("prepare_report", ...)` | **不传 confirm** | **中** |
| **`export_sample_report`** | **执行（写文件）** | `_call_tool` → `registry.call("export_report", ...)` | **不传 confirm** | **中** |

**关键代码**（`server.py:243-251`）：

```python
def _call_tool(root: Path, name: str, arguments: dict[str, Any]):
    tb = _toolbox_for(root)
    result = tb.registry.call(name, arguments)   # ← 无 confirm 参数
```

**传输方式**：`main()` → `build_server().run()`，注释明确写「默认 stdio 传输」（`:322`）。stdio 意味着由本地 MCP 客户端 spawn 子进程，**不监听网络端口**。

**威胁模型定位**：能调用它的人必须已能在本机执行命令。因此严重度不是 P0，而是 **P2**。但它的存在证明一件事：

> **工具层 `registry.call` 本身是一条没有授权概念的公共入口。** 任何持有 registry 的代码都可以直接调工具，`requires_confirmation` 只能靠调用方自觉传 `confirm=True`。

### 4.2 本地 CLI 入口

| 入口 | 文件:行号 | 参数 | 说明 |
|---|---|---|---|
| 工具直调 CLI | `src/agent/tools/project_tools.py:590-607` | `tool`、`--args`、`--confirm` | `if __name__ == "__main__"` 块，`--confirm` 是显式开关 |
| 检索 CLI | `src/agent/retrieval/cli.py` | — | 只读，过 `guard` |
| Agent CLI | `src/agent/cli.py:149` | `--confirm` | `registry.call(args.tool, payload, confirm=args.confirm)` |

三者都需要本机 shell 权限，威胁模型同 §4.1。

### 4.3 独立 HTTP 服务（不在 Flask 体系内）

**`scripts/vlm_service.py`**：`ThreadingHTTPServer`，默认 `--host 127.0.0.1`（`:187`），默认端口 8010（`:188`）。

- 默认绑定回环地址 → **不构成局域网暴露**
- `--host` 可被运维改成 `0.0.0.0`，但这是启动参数而非代码缺陷
- 该服务只做 VLM 推理，不接触工具注册表

**登记为入口，但判定为 P3（运维配置风险）**。

---

## 5. 对 M1.1 两项结论的修正

### 5.1 「`TaskService.start()` 全仓零调用点」— 错误

**M1.1 原文**：
> `TaskService.start()` **全仓零调用点**——这可能导致整个 `TaskService` 是死代码。

**实测**：

```
$ grep -rn "task_service\.start" --include=*.py .（排除 venv）
scripts/agent_pipeline.py:129:            task = task_service.start(
```

**只有 1 处，但它存在，而且是生产路径。**

`agent_pipeline.py:128-131`：
```python
if result.status == "planned" and task_service is not None:
    task = task_service.start(
        result.plan_obj, conversation_id=conversation_id,
        file_id=file_id, confirm=confirm)          # ← confirm 直接来自 HTTP
```

**影响**：M1.1 因此判定「E2 是唯一能跳过确认的服务方法」，实际 `start()` 提供了**第二条**：HTTP 传 `confirm=true` → `start(confirm=True)` → `service.py:147-152` 直接 `RUNNING` + 后台执行，**连 `WAITING_FOR_CONFIRMATION` 状态都不经过**。

### 5.2 「`AgentRouter` 是死代码」— 错误

**M1.1 隐含结论**（基于「`TaskService.start` 零调用」+ `AgentRouter` 仅在测试中出现）：
> Skill 层在生产中不可达，`confirm_callback` 注入风险可降级。

**实测**：

```
$ grep -rn "AgentRouter(" scripts/
scripts/agent_pipeline.py:45:        self.router = AgentRouter(
                                ROOT, tool_registry=self.toolbox.registry,
                                confirm_callback=self._confirm)
```

**`AgentRouter` 是活的**，且注入了 `confirm_callback`。整条链：

```
POST /agent/v3/chat
  → app.py:87   _get_v3_pipeline()  → AssistantPipeline(enable_vlm=True)
  → app.py:491  pipeline.answer(message, confirm=form.confirm, task_service=...)
  → agent_pipeline.py:115  self.router.route(query, params, confirm=confirm, defer_plan=True)
  → router.py:483  run_skill(..., confirm=confirm, confirm_callback=self.confirm_callback)
  → dispatcher.py:91-102
```

**但注入的 `_confirm` 是 fail-closed 的**（`agent_pipeline.py:56-68`）：

```python
@staticmethod
def _confirm(skill_name: str, params: dict) -> bool:
    if not sys.stdin.isatty():
        print(f"  [确认] 非交互环境，拒绝执行 {skill_name}；...")
        return False
    ans = input(...)
    return ans in ("y", "yes")
```

Web 服务进程的 `stdin` 不是 tty → 恒返回 `False` → `dispatcher.py:95-98` 返回 `status="cancelled"`。

**所以 Skill 层的 `confirm_callback` 不是漏洞，而是一个正确的 fail-closed 实现。** 这是 M1.2 的**正面发现**之一。

**但**它同时意味着：`confirm_callback` 分支在生产中**永不批准**，而 HTTP 的 `confirm=true` 分支会**直接绕过它**（见 D02 §3）。两者并存的结果是「确认机制在真实调用中被跳过，而不是被使用」。

---

## 6. 入口 × 授权机制矩阵

| 入口 | 授权机制 | 机制的可信来源 | 可绕过方式 | 证据等级 |
|---|---|---|---|---|
| H-1 `/agent/chat` | 聊天文本 ∈ `_YES` | **用户文本**（可伪造） | 直接发 "是" | `CODE_CONFIRMED` |
| H-2 `/agent/v3/chat` | form `confirm` | **客户端** | `confirm=true` | `CODE_CONFIRMED` |
| H-3 `/api/tasks/<id>/confirm` | 任务状态 | 服务端，但 `task_id` 可从 H-12 枚举 | 枚举 + 调用 | `CODE_CONFIRMED` |
| H-4~H-7 | 无 | — | 直接调用 | `CODE_CONFIRMED` |
| H-8/H-9 | 无 | — | 直接调用 | `CODE_CONFIRMED` |
| V-1 `/api/v5/chat` | `confirm_step` 字符串相等 | **客户端**（固定 5 词表） | 猜 `segment` | `CODE_CONFIRMED` |
| V-2 上传 | 无 | — | 直接上传 | `CODE_CONFIRMED` |
| MCP 3 个 exec 工具 | 无 | — | 本机调用 | `CODE_CONFIRMED` |
| CLI | 命令行开关 | 本机 | — | `CODE_CONFIRMED` |
| `confirm_callback`（Skill） | `sys.stdin.isatty()` | **进程环境** | **不可伪造（fail-closed）** | `CODE_CONFIRMED` |

**唯一不可绕过的机制是 fail-closed 的那个，而它恰好是最少被走到的路径。**

---

## 7. 未纳入本清单的路径及理由

| 路径 | 理由 |
|---|---|
| `tests/` 中的一切调用 | 测试代码，不构成生产入口 |
| `evals/` 中的一切调用 | 离线评测，需手工执行 |
| `scripts/` 下除 `agent_pipeline.py`、`vlm_service.py` 外的 22 个脚本 | 一次性数据/训练/诊断脚本，不注册服务，不接收网络输入 |
| `.venv-1/` 709 个文件 | 第三方依赖 |
| `api/`、`frontend/` | 空目录，`CODE_CONFIRMED` |

---

## 8. 本清单的局限

1. **全部为静态核查**。本阶段禁止启动服务与发送攻击请求，所有攻击链标注为 `STATICALLY_INFERRED` 而非 `RUNTIME_REPRODUCED`。
2. **未验证 Flask 的默认路由行为**（如 `strict_slashes`、`OPTIONS` 自动响应），不影响授权结论。
3. **未穷举第三方库暴露的端点**（Werkzeug debugger、Flask 静态文件）。`run.py:200` 与 `app.py:1339` 使用 `app.run(host="0.0.0.0")`，若 `debug=True` 则 Werkzeug 调试器会成为额外入口——**此项需在 D04 中列为待验证**。
4. **未评估 `scripts/vlm_service.py` 的内部 Handler 是否存在路径/命令注入**（超出入口清单范围，D03 只覆盖文件路径类）。

---

## 9. 一句话结论

**能触发高风险操作的入口有 14 个；其中 13 个的授权机制可被外部输入绕过，唯一不可绕过的是一个在 Web 环境下恒返回拒绝的终端输入回调。**
