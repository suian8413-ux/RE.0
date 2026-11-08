# M3-B1 ToolSpec 契约（§4.3 十二项）

- **阶段**：M3-B1
- **基线**：`af42dcf`（M3-A 交付）
- **涉及文件**：`src/agent/tools/registry.py`、`src/agent/tools/executor.py`
- **变更性质**：仅新增**带默认值**的可选字段与只读方法，不改既有字段语义、不改 `specs()` 冻结输出

---

## 1. 十二项契约映射

§4.3 列出 12 项要求。实测结果：**5 项原已具备、4 项语义等价、3 项真实缺失（本轮补齐）**。

| # | §4.3 要求 | 实现位置 | 状态 | 说明 |
|---|---|---|---|---|
| 1 | `tool_id` | `ToolSpec.tool_id`（property）+ `capability_report()` | **等价** | 值恒等于 `name`；不新增同义存储字段，避免双事实源 |
| 2 | `name` | `ToolSpec.name` | 已具备 | 注册表主键 |
| 3 | `description` | `ToolSpec.description` | 已具备 | — |
| 4 | `input_schema` | `ToolSpec.input_schema()` → `arguments_model.model_json_schema()` | **等价** | 由 pydantic 模型派生，`specs()` 中已有 `arguments_schema` |
| 5 | `output_schema` | `ToolSpec.output_schema: dict \| None` | **本轮补齐** | JSON Schema 子集；声明后由执行器强制校验 |
| 6 | `requires_confirmation` | `ToolSpec.requires_confirmation` | 已具备 | — |
| 7 | `risk_level` | `ToolSpec.risk_level`（property）→ `permission.value` | **等价** | `READ` / `SAFE_ACTION` / `DANGEROUS` 三档；不引入第二套风险枚举 |
| 8 | `permission_tags` | `ToolSpec.tags` + `permission` | **等价** | 标签为业务域（imaging/qc/export），权限为档位 |
| 9 | `timeout` | `ToolSpec.timeout_s` | 已具备 | 秒；`None` 表示不限 |
| 10 | `idempotency` | `ToolSpec.idempotency: str` | **本轮补齐** | 枚举 `pure` / `idempotent` / `non_idempotent` / `unknown`，非法值 `__post_init__` 直接抛错 |
| 11 | `audit_metadata` | `ToolSpec.audit_metadata: dict` | **本轮补齐** | 静态审计元信息（`domain` / `module` / `data_class`） |
| 12 | `version` | `ToolSpec.version` | 已具备 | 默认 `1.0.0` |

### 为什么不新增 12 个全新字段

`ToolSpec` 的 4 项（`tool_id` / `input_schema` / `risk_level` / `permission_tags`）已有等价物。再存一份会导致：

- 两处可能不一致（例如 `risk_level=DANGEROUS` 但 `permission=READ`）；
- 14 个既有 V4 注册需要重复填 4 个冗余字段；
- `specs()` 冻结契约面临扩容压力，影响 VLM Router / system prompt 消费者。

因此采用 **property 派生 + 只读方法**，单一事实源仍是 `name / permission / tags / arguments_model`。

---

## 2. 机器可读契约输出

新增 `ToolSpec.schema_contract()`，输出 16 个键：

```
tool_id, name, description, version, status, status_reason,
input_schema, output_schema, requires_confirmation, risk_level,
permission_tags, timeout_s, idempotency, side_effects,
dependencies, audit_metadata
```

注册表侧新增三个方法（**不改 `specs()` / `capability_report()`**）：

| 方法 | 用途 |
|---|---|
| `contract_report()` | 全部工具的契约列表 |
| `contract_of(name)` | 单个工具契约 |
| `contracts_complete(domain=None)` | 完备性自检，返回 `(bool, problems)` |

`contracts_complete` 的判定规则：

1. 未声明 `idempotency`（值为 `unknown`）→ 问题；
2. `requires_confirmation=True` 但无 `output_schema` → 问题；
3. `requires_confirmation=True` 且 `idempotency="pure"` → 问题（有副作用却声称纯函数）。

`domain` 参数按 `audit_metadata["domain"]` 收窄范围。

---

## 3. 输出契约强制校验（执行器侧）

`ToolExecutor.execute()` 在 handler 成功返回后：

```python
output_schema = getattr(spec, "output_schema", None)
if output_schema:
    violations = _check_json_schema(data, output_schema, "$")
    if violations:
        return finish(False, error=ToolError(
            code="output_contract_violation", …))
return finish(True, data=data)
```

校验器 `_check_json_schema` 支持 JSON Schema 子集：`type`（含类型数组）、`required`、`properties`、`items`。

**语义**：声明了输出契约的工具，一旦返回结构不符，结果是 `ok=False / output_contract_violation`，**不会被当作成功向上返回**。

**影响面**：只有显式声明 `output_schema` 的工具被校验。14 个 V4 工具均未声明，行为零变化。

---

## 4. 医学影像工具的契约实例

| 工具 | risk_level | requires_confirmation | idempotency | timeout_s | output_schema |
|---|---|---|---|---|---|
| `validate_imaging_input` | READ | ✗ | pure | 120 | ✅ |
| `collect_imaging_result` | SAFE_ACTION | ✅ | idempotent | 300 | ✅ |
| `list_artifacts` | READ | ✗ | pure | 60 | ✅ |
| `get_artifact` | READ | ✗ | pure | 60 | ✅ |
| `get_qc_report` | READ | ✗ | pure | 60 | ✅ |
| `get_viewport_manifest` | READ | ✗ | pure | 60 | ✅ |
| `export_artifacts` | SAFE_ACTION | ✅ | non_idempotent | 300 | ✅ |

`contracts_complete(domain="medical_imaging")` → `(True, [])`（实测，见 `M3B_SECURITY_TEST_REPORT.md` T1）。

---

## 5. 既有工具的影响评估

| 检查项 | 结果 |
|---|---|
| `specs()` 返回键集合 | 未变：`{name, description, permission, requires_confirmation, arguments_schema, tags}` |
| 14 个 V4 工具注册代码 | 零改动（`project_tools.py` 自 `83c2897` 起 blob 未变） |
| `ToolRegistry.call()` 位置参数 | 未变：`(name, arguments=None, confirm=False)` |
| `ToolRegistry.call()` 新增参数 | 仅关键字 `confirmation_token` / `grant_context`，默认 `None` |
| 执行器错误码 | 新增 `output_contract_violation`，其余不变 |

### 遗留差距（如实登记，不在本轮强行补齐）

14 个 V4 工具的 `idempotency` 仍为 `unknown`，`run_segmentation` / `render_sample` 无 `output_schema`。

- 不补齐的理由：改 `project_tools.py` 会改变已登记的保护文件哈希，破坏前三阶段「V4 工具声明零改动」的证据链；且 `run_segmentation` 的输出结构复杂，贸然声明 schema 可能误伤既有链路。
- 处置：登记为 `R-M3B-06`，由 M3-D §6.2 决策（是否补声明 / 是否加 schema）。
- 影响：`contracts_complete()` 不带 `domain` 时返回 False，这是**事实**，不隐藏。

---

## 6. 结论

- §4.3 十二项：**12/12 全部可机器读取**（5 已具备 + 4 等价 + 3 本轮补齐）。
- `specs()` 冻结契约**未变**，M1/M2/M3-A 全量回归零退化（46/46、8/8、16/16、7/7、4/4）。
- 输出契约从「文档声明」升级为「执行时强制」，不符合即失败。
