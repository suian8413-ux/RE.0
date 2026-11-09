# M1.2 D11 · API 模块架构

**文档编号：** V5-M1.2-D11
**所属工作包：** WP-D
**决策依据：** `M1.1-N03`（有条件批准拆分 `v5_agent_api.py`）
**本文件性质：** 设计。M1.2 不实施。

---

## 0. 先回答一个问题：为什么必须拆

不是因为「343 行太长」。

**是因为 3 个互不相关的 Step 必须改同一个文件。**

| Step | 改什么 | 行号 | 归属批次 |
|---|---|---|---|
| `S-P0-3` | 上传三段式校验 | `:220-272` | P0 |
| `S-P0-7` | 确认入口接入 Grant | `:94-217` | P0 |
| `S-P1-2` | H11 `render-manifest` | 新增 | P1 |

**三个 Step 分属 P0 与 P1 两个批次，但它们必然撞在 `v5_agent_api.py` 这一个文件上。**

**后果**：
- 两个批次无法并行（文件锁）
- 每次改动都要 rebase
- 冲突解决时的误合并风险

**M1.1 已发现此问题（称为「`v5_agent_api.py` 被 5 个 Step 跨 3 批次修改」）。M1.2 精确核对后修正为 3 个 Step**——因为 `S-P0-6`（H08 端点）已被 `M1.1-N01` 裁定取消。

**取消 H08 已经消掉了一个冲突源。剩下 3 个。**

---

## 1. 现状盘点

### 1.1 文件结构

`src/server/v5_agent_api.py`，**343 行**。

| 区段 | 内容 | 行数 |
|---|---|---|
| `:1-22` | 模块 docstring + imports | 22 |
| `:23` | `_v5_state: dict = {}` 单例容器 | 1 |
| `:26-64` | 四个 getter | 39 |
| `:66-81` | `_err` / `_map_answer` | 16 |
| `:83-92` | `register_v5_blueprint` 开头 + 蓝图创建 | 10 |
| `:93-217` | **`/api/v5/chat`** | **125** |
| `:219-272` | `/api/v5/files` | 54 |
| `:274-330` | 5 条只读路由 | 57 |
| `:332-342` | 静态伺服 + 注册 | 11 |

**`/api/v5/chat` 一个路由占 36%。**

### 1.2 共享依赖矩阵

| 符号 | chat | files | sessions | messages | plans | capabilities | health | static |
|---|---|---|---|---|---|---|---|---|
| `_v5_state` | ✅ | ✅ | — | — | — | — | ✅ | ✅ |
| `_get_task_service` | ✅ | ✅ | — | — | ✅ | ✅ | ✅ | — |
| `_get_chats` | ✅ | — | ✅ | ✅ | — | — | — | — |
| `_get_agent` | ✅ | — | — | — | — | — | — | — |
| `_get_context` | ✅ | — | — | — | — | — | — | — |
| `_err` | ✅ | ✅ | — | — | ✅ | — | — | — |
| `_map_answer` | ✅ | — | — | — | — | — | — | — |
| `_UI_V5_DIR` | — | — | — | — | — | — | — | ✅ |

**读法**：
- `_get_task_service` 被 **5 条路由**依赖 → 它是拆分后最大的公共依赖
- `_get_agent` / `_get_context` / `_map_answer` 只被 1 条路由依赖 → 可随 chat 一起搬走
- `_v5_state` 被 4 条依赖 → 必须独立成模块

### 1.3 一个结构性事实

**所有路由都定义在 `register_v5_blueprint()` 函数内部。**

```python
def register_v5_blueprint(app, task_service_provider=None):
    root = ...
    _v5_state["root_dir"] = root
    bp = Blueprint("v5_agent", __name__)

    @bp.route("/api/v5/chat", methods=["POST"])
    def v5_chat():
        ...   # 闭包捕获 bp 和 _v5_state

    ...
    app.register_blueprint(bp)
```

**这导致**：
- 无法在模块顶部 import 后直接注册
- 拆分时必须把「闭包内定义」改为「模块级 `Blueprint` + 模块级函数」
- 这是 **M0 曾踩过的坑**：`grep "@v5_bp\.route"` 零命中，因为装饰器是 `@bp.route`

---

## 2. M1.2 §7.3 的建议分类为什么不成立

M1.2 建议「优先考虑：任务与计划接口 / 确认与授权接口 / 病例与产物接口」，并明确「不得预先假设上述三个模块一定是最佳结构」。

**本轮的核查结论：这三类里有两类是空的。**

| 建议分类 | 实际端点 | 是否成立 |
|---|---|---|
| **任务与计划接口** | `/api/v5/plans/<id>`、`/api/v5/sessions` | ✅ 成立，但**只有 2 条只读路由，不是改动的热点** |
| **确认与授权接口** | **无** | ❌ **H08 取消后不存在独立的确认端点**。确认走 `/api/v5/chat` 的 `action=confirm` 分支（`:14x`），属于 chat 的一部分 |
| **病例与产物接口** | **无** | ❌ V5 尚无 cases/artifacts 端点（`grep "cases\|artifacts" v5_agent_api.py` 零命中）。H11 `render-manifest` 是 P1 才新增 |

**结论：按业务职责分类，得到的是「输入 / 历史 / 系统」三类，而不是建议的三类。**

---

## 3. 本设计的拆分原则

### 原则：按「Step 的文件所有权」划分，而非按业务名词

**理由**：拆分的目的是「消除文件冲突」。冲突的单位是**文件**，不是业务概念。所以划分依据必须是「哪个 Step 会写这个文件」。

**检验标准**：拆分完成后，**没有任何两个 Step 需要修改同一个文件**（除非它们本身就有依赖关系、必须串行）。

### 按此原则推导出的划分

| 文件 | 独占它的 Step | 内容 |
|---|---|---|
| `v5_state.py` | **无**（基础设施，一次建好） | `_v5_state`、四个 getter、`_err` |
| `v5_chat_api.py` | `S-P0-7` | `/api/v5/chat`（含确认分支） |
| `v5_files_api.py` | `S-P0-3` | `/api/v5/files` |
| `v5_history_api.py` | **无** | sessions / messages / plans |
| `v5_system_api.py` | **无** | capabilities / health / static |
| `v5_render_api.py` | `S-P1-2` | H11 `render-manifest`（新建） |
| `v5_case_api.py` | `S-P2-4` / `S-P3-3`（未来） | 病例与产物端点（**预留，暂不创建**） |
| `v5_blueprint.py` | **无** | 注册器，聚合上述全部 |

**7 个文件（1 个预留），冲突归零。**

### 为什么 `_v5_state.py` 单独成文件

它被 4 个模块依赖。如果放在 `v5_chat_api.py` 里，其余模块都要 `from .v5_chat_api import _v5_state`——**形成「为拿一个变量而 import 一个路由模块」的反向依赖**，且会让 `v5_chat_api` 成为事实上的核心，任何改动都影响全局。

### 为什么 `v5_history_api.py` 和 `v5_system_api.py` 不合并

它们没有 Step 会改，理论上可以合成一个。但：

- `v5_history_api` 依赖 `_get_chats` + `_get_task_service`
- `v5_system_api` 依赖 `_get_task_service` + `_UI_V5_DIR`

**依赖集不同，且未来「会话历史」可能扩展（分页、搜索），「系统状态」可能扩展（GPU 检测）。合并会让未来的改动重新产生耦合。**

**但也不拆得更细**：`sessions` 和 `messages` 都是 `ChatStore` 的读操作，放在一起合理；`capabilities` 和 `health` 都是系统状态，放在一起合理。

---

## 4. 模块职责（逐个）

### 4.1 `v5_state.py`（新建，约 70 行）

**只做**：
- `_v5_state: dict` 单例
- `init_state(root_dir, task_service_provider)` — 由注册器调用
- `get_task_service()` / `get_chats()` / `get_agent()` / `get_context(session_id)`
- `err(code, message, http, detail=None)`

**不做**：
- ❌ 任何 `@bp.route`
- ❌ 任何蓝图
- ❌ 任何业务逻辑

**关键设计**：`err()` 的签名从 `_err` 改名（去掉下划线），因为要跨模块使用。**这是唯一允许的 API 变更。**

### 4.2 `v5_chat_api.py`（从现状搬 125 行，`S-P0-7` 修改）

**内容**：`/api/v5/chat` 一个路由 + `_map_answer` 辅助函数。

**为什么 125 行不拆**：这 125 行里有 60 行是 `action` 分支的 if/elif 链，**逻辑上不可分割**（共享 `data`、`message`、`session_id` 等局部变量）。强行拆成「消息处理」+「确认处理」两个函数，会引入 12 个参数传递。

**`S-P0-7` 的改动集中在这个文件**，`:14x` 的 `action=confirm` 分支。

### 4.3 `v5_files_api.py`（搬 54 行，`S-P0-3` 修改）

**内容**：`/api/v5/files` 上传路由。

**`S-P0-3` 的改动**：
- `session_id` 的字符过滤（D04 A-8）
- `validation_status="not_validated"` 改为真实校验结果（D04 A-9）

**这个文件只有上传，语义单一，54 行可读。**

### 4.4 `v5_history_api.py`（搬 30 行）

**内容**：`/api/v5/sessions`、`/api/v5/sessions/<sid>/messages`、`/api/v5/plans/<plan_id>`。

**注意**：`/api/v5/plans/<plan_id>` 的实现是 O(n) 遍历（`tasks.list(limit=200)` 后逐个比对 `plan_id`）。**这是一个性能问题，但不属于本次范围**，只在文档中登记。

### 4.5 `v5_system_api.py`（搬 40 行）

**内容**：`/api/v5/capabilities`、`/api/v5/health`、`/v5/`、`/v5`、`/v5/<path>`。

**注意**：静态伺服（3 个装饰器）放在这里，因为它与业务无关。

**`_UI_V5_DIR` 的归属**：目前定义在 `v5_agent_api.py` 顶部。拆分后应移到 `v5_state.py` 或 `v5_system_api.py`。**建议 `v5_system_api.py`**，因为它只被静态路由用。

### 4.6 `v5_render_api.py`（`S-P1-2` 新建）

**内容**：H11 `render-manifest`。

**M1.2 不再描述 H11 的细节**（属于 M1 WP-B §3.6），只说它落在哪个文件。

**关键**：这个文件在 P0 阶段**不创建**，由 `S-P1-2` 创建。**它必须从一开始就通过 `v5_state` 拿依赖，而不是 `from .v5_chat_api import ...`。**

### 4.7 `v5_blueprint.py`（新建，约 40 行）

```python
def register_v5_blueprint(app, task_service_provider=None) -> None:
    root = ...
    init_state(root, task_service_provider)
    for module in (chat_api, files_api, history_api, system_api,
                   render_api, case_api):     # 后者按需存在
        if module is not None:
            app.register_blueprint(module.bp)
```

**保留这个函数名与签名**，因为 `app.py:114` 已经 `from src.server.v5_agent_api import register_v5_blueprint`。

**兼容策略**：`v5_agent_api.py` **保留为一个薄转发层**：

```python
# src/server/v5_agent_api.py（改造后，约 10 行）
"""兼容层：实现已拆分到 v5_*_api.py；此文件仅保留导入路径。"""
from src.server.v5_blueprint import register_v5_blueprint
__all__ = ["register_v5_blueprint"]
```

**这样 `app.py:114` 一行都不用改。**

**这是关键决策**：拆分不得修改 `app.py` 的 import。否则 `S-P0-*` 会与 `app.py` 的其他改动冲突——**又制造一个新冲突**。

---

## 5. 授权中间层的位置

M1.2 §7.2 要求「确定授权中间层位置」。

### 5.1 不能放在 API 层

**理由**：D08 §1 P-1 已定「门禁下沉到唯一汇合点」。如果放在 API 层，就是「每个路由一个检查」——**这正是 M1.1 批评过的模式**。

### 5.2 API 层的职责边界

API 层**只做三件事**：

1. **参数形状校验**（是不是 JSON、字段在不在、类型对不对）
2. **把请求翻译成一次域调用**（`service.confirm(task_id)`）
3. **把域结果翻译成 HTTP 响应**

**不做**：授权判定、路径校验、业务规则。

### 5.3 授权层的物理位置

```
API 层（v5_*_api.py）
   ↓ 调用
域层（V5Agent / TaskService）
   ↓ 内部签发 Grant（唯一两处）
执行器层（ToolExecutor.execute）
   ↓ ConfirmGate.verify ← 唯一校验点
工具层（spec.handler）
```

**`v5_*_api.py` 里不出现 `grant` 这个词。** 这是可检验的约束：

```bash
grep -rn "grant" src/server/v5_*_api.py | wc -l    # 必须为 0
```

**这条断言比任何设计说明都强**：如果 API 层出现了 grant，说明授权逻辑泄漏到了不该在的地方。

### 5.4 一个例外需要说明

`/api/v5/chat` 的 `action=confirm` 分支需要**传递** `step_id` 和 `fingerprint`。这两个不是 grant，是「确认意图」的表达。它们进入 `V5Agent.confirm_and_continue()`，由那里签发 Grant。

**所以 API 层传递的是「意图」，不是「凭据」。** 这个区分必须写进代码注释，否则后来者会顺手把 grant 也传进来。

---

## 6. 异常处理归属

M1.2 §7.2 要求「确定异常处理归属」。

### 6.1 现状

`v5_agent_api.py` 用 `_err()` 直接返回 JSON，**没有全局 errorhandler**（`grep errorhandler` 在 `app.py` 和 `v5_agent_api.py` 都零命中）。

`/api/v5/chat` 有一个 `try/except Exception` → `_err("INTERNAL_ERROR", ...)`（`:179`）。

### 6.2 拆分后的归属

| 层 | 职责 | 实现 |
|---|---|---|
| **API 层** | 只捕获**自己参数校验**的异常 | 显式 `if` 判断，不用 try |
| **域层** | 抛出**带 code 的域异常** | `ValueError` → 需要改为 `DomainError(code, message)` |
| **执行器层** | 捕获所有工具异常，转为 `ToolError` | 已有（`executor.py:109-124`） |
| **全局** | 兜底，返回 JSON 而非 HTML | **新增** `@app.errorhandler(Exception)` |

**「新增全局 errorhandler」是一个跨文件的改动**，会改 `app.py`。**它必须独立成一个 Step，不能塞进 API 拆分。**

**记为 `S-P0-10`（新增，见 D19）。**

### 6.3 为什么必须加全局 errorhandler

**已核验事实**（D06 §5）：`app.py` 无 errorhandler → 未捕获异常返回 **HTML** 500 页。

**后果**：所有 V5 前端 `fetch(...).then(r => r.json())` 会抛 `SyntaxError`，用户看到「保存失败: Unexpected token '<'」。

**这不是安全问题，是可用性问题，但它会让安全测试的失败信息变得不可读。**

---

## 7. 依赖注入方式

M1.2 §7.2 要求「确定依赖注入方式」。

### 7.1 现状

`_v5_state` 是模块级 dict，`register_v5_blueprint` 写入，各路由读取。**这是「全局单例 + 初始化函数」模式。**

### 7.2 拆分后保持不变

**理由**：改成真正的 DI（参数传递）需要改每个路由签名，且 Flask 的蓝图不支持构造注入。**收益低、风险高。**

**但要加一条约束**：`_v5_state` **只能通过 `v5_state.py` 的 getter 访问**，不允许任何模块直接写 `_v5_state[...]`。

**可检验**：

```bash
grep -rn "_v5_state\[" src/server/v5_*_api.py | wc -l    # 必须为 0
grep -rn "_v5_state" src/server/v5_state.py | wc -l      # 只允许在这里
```

**唯一的例外**：`init_state()` 内部。

### 7.3 测试注入

拆分后，测试可以 `init_state(tmp_root, fake_provider)`，无需构造 Flask app。**这比现状好**——现状必须先 `register_v5_blueprint(app)` 才能测。

---

## 8. 新旧路由映射

见 D12（`m1_2_api_route_mapping.md`）。本节只给结构：

**34 个路由装饰器中，10 个属于 V5。拆分后文件归属：**

| 文件 | 装饰器数 | 路由 |
|---|---|---|
| `v5_chat_api.py` | 1 | `/api/v5/chat` |
| `v5_files_api.py` | 1 | `/api/v5/files` |
| `v5_history_api.py` | 3 | `/sessions`、`/messages`、`/plans/<id>` |
| `v5_system_api.py` | 5 | `/capabilities`、`/health`、`/v5/`、`/v5`、`/v5/<path>` |
| `v5_render_api.py` | 0（P1 新建） | — |
| **合计** | **10** | 与现状一致 |

---

## 9. 验收要求（对照 M1.2 §7.4）

| # | 要求 | 如何验证 |
|---|---|---|
| 1 | 旧 API 行为无变化 | 拆分前后对 10 个路由各发一次相同请求，响应体逐字节比对（除时间戳） |
| 2 | 路由注册无遗漏 | `app.url_map` 的路由集合，拆分前后 `set()` 相等 |
| 3 | 无重复路由 | `len(app.url_map.iter_rules())` 不变 |
| 4 | 依赖注入一致 | `init_state` 只被 `v5_blueprint.py` 调用（`grep` 断言） |
| 5 | 授权检查未被拆分绕过 | `grep -rn "grant" src/server/v5_*_api.py` == 0 |
| 6 | 错误处理语义一致 | 每个路由的 400/404/500 响应体格式不变 |
| 7 | P0/P1/P2 冲突消除 | D13 的文件冲突矩阵 |

**第 1 项的「逐字节比对」是本拆分唯一的真实验收**。静态检查「路由都在」不能证明行为不变。

---

## 10. 拆分本身的成本

**必须诚实说明**：拆分是一个**纯重构**，不修复任何漏洞。

| 项 | 估计 |
|---|---|
| 新增文件 | 6 个（1 个预留不建） |
| 搬移代码 | 约 250 行 |
| 新增代码 | 约 110 行（state 70 + blueprint 40） |
| 净增行数 | 约 +110 |
| 修改 `app.py` | **0 行**（靠兼容层） |
| 修改前端 | **0 行** |
| 风险 | 路由未注册 / 蓝图名冲突 / 闭包变量丢失 |

**风险点：`Blueprint("v5_agent", __name__)` 的名字必须唯一。** 拆成 5 个蓝图后，需要 5 个不同名字。若重名，Flask 会抛 `ValueError: The name 'v5_agent' is already registered`。

**验收断言**：`len({bp.name for bp in app.blueprints.values()}) == len(app.blueprints)`。

---

## 11. 未验证项（本轮已全部消解）

| # | 项 | 核验结果 |
|---|---|---|
| 1 | `_UI_V5_DIR` 的确切定义位置 | **`v5_agent_api.py:18`**，只被 `:336`、`:340`（静态路由）使用 → **搬到 `v5_system_api.py`** |
| 2 | `_map_answer` 是否被其他模块使用 | **否**。只在 `:71` 定义、`:183` 使用（同一路由内）→ **随 `v5_chat_api.py` 搬走** |
| 3 | `app.py` 的 import 是否只有 `register_v5_blueprint` | **是**。`grep -rn "v5_agent_api" src/ tests/` → 仅 `app.py:114` 一处 → **兼容层足够，`app.py` 零改动** |
| 4 | 是否存在测试直接 import `_v5_state` | **否**。`tests/` 对 `v5_agent_api` 零引用 → **拆分不破坏测试** |

**四项全部有利**：`_v5_state` 没有被测试直接依赖，`app.py` 只有一处 import，两个辅助符号都只在本文件内使用。**这意味着「加一个 10 行兼容层、零改 `app.py`」的方案成立。**

---

## 12. 一句话结论

**拆分的依据不是「343 行太长」，也不是「业务分三类」，而是「三个 Step 抢一个文件」——所以划分单元是 Step 的文件所有权，验收标准是「拆分后没有任何两个 Step 需要改同一个文件」。**
