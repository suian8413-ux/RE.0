# M3-C Agent 工作流设计

- **计划编号**：RE0-V5-IMAGING-FULL-MIGRATION-002
- **阶段**：M3-C（Agent 完整调用链）
- **依据**：§5.1 意图理解 / §5.2 参数收集 / §5.3 工具选择 / §5.4 授权执行 / §5.5 场景验收
- **起始基线**：`5851eb5`（M3-B 完成）
- **执行日期**：2026-11-08

---

## 1. 设计目标与边界

M3-B 解决的是「工具能不能被安全调用」；M3-C 解决的是
「用户说一句自然语言，能不能正确走到一次被授权的真实执行，并把真实结果说清楚」。

| 要求 | 本阶段的落点 |
|---|---|
| Agent 能正确理解医学影像意图 | `src/agent/v5/intent.py`：12 类意图 + 9 条正则族 |
| 能正确引用文件 / 样本 | 上下文继承（`WorkspaceContext`）+ 三级路径解析 `_rel_to_root()` |
| 能正确收集参数 | 文本解析 `jaw` / `mode` / `export_kind`；缺失则澄清，不猜 |
| 能选择正确工具 | `CapabilityResolver` 别名 → 真实工具 ID；不可用则拒绝规划 |
| 能通过统一授权执行 | 全部经 `ToolExecutor.execute()` 单一门禁 + 服务端票据 |
| 能处理取消 / 失败 / 重复 | 取消 → `cancelled`；失败 → 明确错误码；重放 → 一次性消费 |
| 能反馈真实结果 | `_evaluate()` 逐步提取真实摘要 → `_summarize()` 中文还原 |
| 不会虚构成功 | 失败/空结果/未执行各有独立分支，无「默认成功」路径 |
| 不丢基础对话能力 | identity / chitchat / capability / knowledge 四条直答通道保持 |

**明确不做**：不在本阶段验证分割算法的医学正确性（`dental_semantics=NOT_VERIFIED`），
不在本阶段引入 LLM 推理（当前为规则分类，可解释、可测试、零幻觉风险）。

---

## 2. 调用链总览

```
用户文本
   │
   ├─ classify(text, root, context_files)        ← intent.py
   │     ├─ 直答类：identity / chitchat / capability / knowledge → 直接返回
   │     ├─ 参数不足（missing 非空） → clarification（说明缺什么）
   │     └─ 任务类（12 类） → 进入规划
   │
   ├─ V5Planner.build_plan(intent, context)      ← planner_v5.py
   │     ├─ 解析输入：intent.input_path → context.latest_file()
   │     ├─ 解析样本：intent.sample_id → context.sample_id → 上次分割输出目录
   │     ├─ 能力校验：resolver.is_usable(alias)，不可用 → PlanningError
   │     └─ 生成步骤 + 依赖 + 确认节点（由 ToolSpec.requires_confirmation 决定）
   │
   ├─ V5Executor.execute(plan, ctx, step_grants) ← executor_v5.py
   │     ├─ 逐步骤：取消检查 → 依赖检查 → 票据检查 → 统一调用
   │     ├─ needs_confirmation 且无票 → 暂停（waiting_confirmation）
   │     ├─ 授权被拒（无票/失效） → 回到待确认，不破坏计划
   │     └─ 评估：_evaluate(step, result) → ok / reason / summary
   │
   ├─ 结果回写
   │     ├─ _sync_plan：计划步骤状态回写
   │     ├─ _sync_context_sample：分割成功 → context.sample_id
   │     └─ _persist_task_state：任务落库（TaskService）
   │
   └─ 响应
         ├─ waiting_confirmation → _await_confirmation()（服务端签发票据）
         ├─ task_result → _summarize()（真实结果中文摘要）
         └─ authorization_denied / plan_rejected / clarification
```

关键约束：**唯一执行门禁**。`registry.call` / `UnifiedToolService.call` /
`V5Executor` / CLI / MCP 全部汇聚到 `ToolExecutor.execute()`，权限、确认票据、
超时、审计、输出契约校验都只此一处。

---

## 3. 意图层（intent.py）

### 3.1 意图清单

| 意图 | 触发语义 | 规划结果 |
|---|---|---|
| `identity` | 你是谁 / 自我介绍 | 直答 |
| `chitchat` | 你好 / hi | 直答 |
| `capability` | 有哪些工具 | 直答 + 能力清单 |
| `knowledge_query` | FDI / 文档 / 怎么用 | 直答（知识库） |
| `validate_input` | 校验 / 这个文件能用吗 | 单步 `validate_imaging_input` |
| `jaw_classify` | 判断上颌还是下颌 | 单步 `detect_jaw` |
| `segmentation` | 分割 / 分牙 | `segment`(确认) → `collect`(确认) → `qc` |
| `qc` | 质检 / 质量 | `inspect` → `qc` |
| `qc_report` | QC 报告 | 单步 `get_qc_report` |
| `imaging_collect` | 收集 / 登记 结果 | 单步 `collect_imaging_result`(确认) |
| `imaging_result` | 查看分割结果 / 视口 | `get_viewport_manifest` → `list_artifacts` |
| `artifact_query` | 有哪些产物 | 单步 `list_artifacts` |
| `task_status` | 任务状态 / 历史任务 | 单步 `query_task_history` |
| `export` | 导出产物 / 导出报告 | `export_artifacts`(确认) 或 `inspect`+`export_report` |
| `workflow` | 多个任务动词 | 组合链 |
| `clarification` | 无法安全归类 | 澄清（不编造） |

### 3.2 分类顺序（特异性优先）

顺序本身就是设计：越具体、越容易误吞的规则越靠前。

```
task_status → export(artifacts > report) → qc_report → qc(强质量词) →
validate → collect → jaw → inspect → artifact_query → imaging_result →
segmentation → workflow → clarification
```

三处「反直觉但必要」的细节：

1. **`qc_report` 必须先于 `qc`**：否则「QC 报告」被当成即时质检。
2. **`qc` 需要强质量词豁免**：「检查病例 m3c_ok 的信息」属于 `model_inspect`，
   但「检查病例的质量」属于 `qc`。判据：命中 `质检|质量|qc|核查` 即 QC。
3. **`jaw` 需要被分割请求排除**：「用 cut 模式分割，这是下颌」是在给分割参数，
   不是要单独判断颌位——若被 jaw 抢走，分割就永远拿不到 `mode`。

### 3.3 参数解析（不猜）

| 参数 | 解析规则 | 缺省 |
|---|---|---|
| `jaw` | 下颌/下牙/lower → `lower`；上颌 → `upper`；自动/auto → `auto` | `auto` |
| `mode` | 不切割/no_cut → `no_cut`；切割/cut → `cut`；自动 → `auto` | `auto` |
| `export_kind` | 产物/artifact/单牙 → `artifacts`；否则 `report` | `report` |
| `sample_id` | 文本中命中 `output/<name>` 目录名 | `context.sample_id` |

未在文本中明确指定时，**一律用安全的 `auto` 默认值**，而不是按猜测填一个
具体颌位——猜错会导致分割在错误颌位上执行。

### 3.4 路径解析（三级）

`_rel_to_root(path, root_dir)`：

1. 绝对路径且在 root 内 → 转相对；
2. `root_dir/<path>` 存在 → 直接用；
3. `repo_root/<path>` 存在 → 用（兼容「工作目录是仓库根」的调用习惯）。

解析失败即 `PlanningError`，并说明「文件校验需要位于项目根目录内的输入文件」。

---

## 4. 规划层（planner_v5.py）

### 4.1 确认节点由工具契约决定，不由文案决定

```python
def _step(self, step_id, action_alias, args, description,
          needs_confirm=False, depends_on=None):
    state = self._resolver.resolve_action(action_alias)
    confirm = needs_confirm or bool(state.get("requires_confirmation"))
```

即：只要 ToolSpec 声明 `requires_confirmation=True`，规划出的步骤必然是
`needs_confirmation`。文案写不写「需确认」不影响安全性。

### 4.2 分割链的三步结构

```
segment (run_segmentation, 确认)  ← 900s 长任务，必须先确认
   ↓ depends_on
collect (collect_imaging_result, 确认)  ← 写产物库 + 生成视口 manifest
   ↓ depends_on
qc (run_quality_control, 只读)
```

为什么 `collect` 也要单独确认：它有副作用（写产物库、写
`output/<sample>/agent/viewport_manifest.json`），且参数（`sample_id`）来自
分割结果而非用户输入——不能借用 `segment` 的票据代替（票据绑定 tool_id 与
arguments_digest，跨工具复用必然失败）。

### 4.3 重规划（`replan`）

三件事必须同时成立：

1. `plan_version + 1`，`plan_id` 重新分配，旧版本进 `plan_history`；
2. 已 `succeeded` 且 `(action, args)` 等价的步骤保留状态，不重复执行；
3. **目标里显式改变了执行参数时，必须按新目标重建计划**——
   只改 `goal` 文案会让「改成 no_cut 模式」仍然按 `cut` 执行（见 F-M3C-08）。

第 3 点是 M3-C 修复的真实缺陷：原实现只替换文案。

---

## 5. 执行层（executor_v5.py）

### 5.1 单步执行的状态机

```
pending ──(依赖未满足)──► skipped
   │
   ├──(needs_confirmation 且无票)──► 暂停，返回 waiting_confirmation
   │
   ├──(running → 工具成功)──► succeeded
   │
   ├──(running → 授权被拒)──► needs_confirmation（回到待确认，不破坏计划）
   │
   └──(running → 工具失败)──► failed（失败即停，后续留待重规划）
```

「授权被拒」独立成一支是 M3-C 的核心修复（F-M3C-02）：票据无效意味着
**工具没有执行**，把它当任务失败会让一次错误票据永久破坏合法用户的计划。

### 5.2 评估器 `_evaluate`

按 `step.action` 分派，每个工具独立判定「什么才算成功」：

| 工具 | 成功判据 | 失败判据 |
|---|---|---|
| `validate_imaging_input` | 返回真实顶点/面数 | 工具报错 |
| `detect_jaw` | 带回 `jaw` 结论 | 无结论 |
| `run_segmentation` | `status=success` 且牙数 > 0 | 状态非 success / 0 颗牙 |
| `collect_imaging_result` | 登记产物数 > 0 | 0 产物 |
| `run_quality_control` | `overall != FAIL` | FAIL（并列出具体失败项） |
| `get_viewport_manifest` | 返回对象数（0 是真实空结果） | 文件缺失 |
| `list_artifacts` | 返回 count/total | 工具报错 |
| `get_qc_report` | 原样带出 overall（FAIL 不得包装成 PASS） | 工具报错 |
| `export_artifacts` | 打包数 > 0 | 0 产物 |
| `get_sample_info` | 返回 `sample_teeth`（≠ 分割出的牙数） | 工具报错 |

**「0 个对象」不是失败**：查询类工具返回空结果是真实事实，不能当错误，
但也不能包装成「有结果」。摘要如实写 0。

### 5.3 摘要器 `_summarize`

只做「把 summary 翻成中文」，不做二次判断。六类分支：

- `jaw` → 「颌位判断：下颌（置信度 0.99）」
- `tooth_count` → 「分割出 N 颗牙」
- `sample_teeth` → 「病例含 N 颗牙」（**与上一条严格区分**，见 F-M3C-06）
- `artifact_count` → 「登记产物 N 个（三维对象 M 个，QC X）」
- `zip_rel_path` → 「导出 N 个产物到 output/_exports/xxx.zip」
- `report_path` → 「报告已导出到 …」

失败走独立分支：`任务未完成：<真实原因>`，绝不出现「已完成」字样。

---

## 6. 上下文层（agent_core.py + context.py）

| 字段 | 写入时机 | 用途 |
|---|---|---|
| `files` | 上传时 `attach_file` | 「这个文件」指代解析 |
| `sample_id` | ① 用户显式点名；② 分割成功回写 | 「查看结果」不再要求重复报名字 |
| `current_plan` | 每次规划 / 执行后 | 确认、重规划、取消的锚点 |
| `plan_history` | `set_plan` 时旧版本入栈 | 审计与回溯（不丢失历史） |
| `results` / `artifacts` | 每步成功后 | 「刚才那个」指代解析 |
| `current_task_id` | `_ensure_task` | 任务落库锚点 |

**隔离**：`WorkspaceContext` 每个实例只属于一个 `conversation_id`；
不同会话不共享样本、计划、产物。测试 C-10 验证。

---

## 7. 授权流（详见 M3C_AUTHORIZATION_FLOW_REPORT.md）

一句话：**票据由服务端签发、绑定到唯一步骤、一次性消费、失败不破坏计划**。

```
规划出 needs_confirmation
   → _await_confirmation() 签发票据
     （绑 principal / conversation / plan_id / plan_version /
        step_id / tool_id / arguments_digest / task_id）
   → 客户端原样出示
   → _prepare_grants() 用 authority.inspect(token) 取回绑定 step_id
     校验该步骤确在待确认列表 → {step_id: token}
   → ToolExecutor.execute() 调 authority.consume() 全字段比对 + 一次性消费
   → 不匹配 → authorization_denied（步骤回到待确认）
```

---

## 8. 与 M3-B 的接口边界

| M3-B 交付 | M3-C 如何消费 | 是否改动 M3-B 契约 |
|---|---|---|
| 7 个影像工具 ToolSpec | 通过 `build_v5_registry()` 装配 | 否 |
| 12 项契约字段 | 用于确认节点判定、幂等声明 | 否 |
| `output_schema` 强制 | 由 Executor 透明执行 | 否（仅修导出命名冲突） |
| 统一 Executor 门禁 | Agent 只出示票据，不绕过 | 否 |

M3-C 对工具层唯一的改动是 `export_artifacts` 的命名冲突策略
（F-M3C-10）：自动命名冲突时自增序号，显式 `dest_name` 仍严格拒绝覆盖。

---

## 9. 已知边界（不在本阶段闭合）

| 编号 | 内容 | 处理阶段 |
|---|---|---|
| R-M3C-01 | 规划期生成 `output_dir`，同秒两次规划可能同名 | M4 样本号分配器 |
| R-M3C-02 | 分割算法医学正确性未验证 | M5-A/M5-B |
| R-M3C-03 | V4 14 工具无 `idempotency` 声明 | M6 |
| R-M3B-09 | V4 输入路径不校验项目根约束 | M6 |
