# D15 · sample_id 数据流完整审查

**文档编号**：D15
**所属工作包**：WP-E（任务系统与数据契约修订）
**对应计划书条款**：§8.2（sample_id 全链路核查）
**证据等级**：本文全部结论为 `CODE_CONFIRMED`，另有 §10 明确列出的 3 项 `STATICALLY_INFERRED`
**核验时间**：基线 `HEAD 83c2897`

---

## §0 结论摘要

计划书 §8.2 要求「**必须明确 sample_id、jaw 等参数在哪个执行节点生成、传递、校验和持久化**」，并特别声明「**不能只在 QC 步骤前硬编码补值**」。

核查结果是：

1. **`sample_id` 在全仓有且只有一个权威产地**：`src/agent/backends/segmentation.py:143-152`。它的定义是**分割产物目录的目录名**，不是输入文件名，也不是规划期凭空构造的字符串。代码注释已经写明了违约后果：

   > `# V4.3.1：自定义输出目录时，sample_id 必须与真实目录同名，`
   > `# 否则 manifest / get_sample_info / QC 会指向不存在的病例。`

   **这句话精确预言了 V5 当前的缺陷。**

2. **V4 有完整的执行期回填机制**（`planner.py:337-356`），覆盖 `detect_jaw → run_segmentation` 和 `run_segmentation → 6 个下游工具` 两条回填边。回填发生在**工具真实返回之后**，用的是**真实落盘目录名**，符合「不能硬编码补值」的要求。

3. **V5 完全没有任何回填**。`src/agent/v5/` 目录内 `sample_id` 出现 20 次，**无一次是把分割结果写回后续步骤**。`executor_v5.py` 全文 206 行，`sample_id` 零命中。

4. **V5 的缺陷不是「少一行赋值」，而是「规划期决定 + 无执行期修正」的结构性错配**：`planner_v5.py` 在**规划期**用 `unique_output_dir()` 算出了 `out_dir`，却把 `sample_id` 从 `intent.sample_id or context.sample_id` 取值——在「用户上传文件要求分割」这条最主流的路径上，**两者都是 `None`**。

5. **后果是可复现的确定性失败**：用户点「分割这个文件」→ 分割**确实成功、产物确实落盘、manifest 确实写好** → 紧随的 QC 步骤拿空 `sample_id` → `run_result_qc("")` 把 `sample_dir` 退化成 `root/output/` → 找不到 `manifest.json` → `Check("manifest", FAIL)` → `overall=FAIL` → V5 `_evaluate` 判失败 → 步骤失败 → 计划失败 → **用户看到「任务失败」，但磁盘上产物完整**。

6. **本轮新发现一条独立安全缺陷（编号 A-14）**：`run_quality_control` 是**全仓 8 个 `SampleArgs` 工具中唯一不校验 `sample_id` 的**。另外 7 个都经 `_sample_dir()`（正则 + `is_relative_to` + `is_dir`），只有它直接 `run_full_qc(args.sample_id, ...)`。这意味着 `sample_id="../.."` 会让 QC 去探测任意目录、读取任意 `manifest.json`。**这条与 V5 缺陷是同一行代码的两面**：空串直穿因为它不校验，穿越也直穿因为它不校验。

7. **`jaw` 的数据流是完整的，但只对 V4 完整**。V4 在 `planner.py:345-349` 把 `detect_jaw` 的结果回填到后续 `run_segmentation` 的 `jaw=="auto"` 参数；V5 的 `jaw` 恒为字面量 `"auto"`，靠 `SegmentationBackend` 内部自动判定——**这条路径本身能工作**（见 §7.3），但用户无法在执行前看到判定结果，也无法纠正。

---

## §1 sample_id 的权威定义

### 1.1 唯一产地

`src/agent/backends/segmentation.py:143-152`：

```python
default_sample_id = output_sample_name(input_path.name, jaw)
if req.output_dir:
    output_dir = Path(req.output_dir).expanduser().resolve()
    # V4.3.1：自定义输出目录时，sample_id 必须与真实目录同名，
    # 否则 manifest / get_sample_info / QC 会指向不存在的病例。
    sample_id = output_dir.name
else:
    output_dir = Path(OUTPUT_DIR) / default_sample_id
    sample_id = default_sample_id
```

**这是全仓唯一的 sample_id 定义点。** 两个分支都以「目录名」为准：

| 分支 | 触发条件 | output_dir | sample_id |
|---|---|---|---|
| 自定义 | `req.output_dir` 非空 | `Path(output_dir).resolve()` | `output_dir.name` |
| 默认 | `req.output_dir` 为空 | `OUTPUT_DIR / default_sample_id` | `default_sample_id` |

**注意两个分支的等价性**：默认分支的 `output_dir` 就是 `OUTPUT_DIR / default_sample_id`，所以 `output_dir.name == default_sample_id`。**两条路径下 `sample_id == output_dir.name` 恒成立。**

### 1.2 默认形态

`default_sample_id` 由 `predictor.output_sample_name(input_path.name, jaw)` 生成（`predictor.py:216-227`）：

```python
def output_sample_name(file_name: str, jaw: str | None = None) -> str:
    base = base_name_of(file_name)          # splitext(basename)[0] + 去掉 .obj/.stl/.ply/_lower/_upper
    if jaw == "upper":
        return f"{base}_upper"
    if jaw == "lower":
        return f"{base}_lower"
    return base
```

**形态特征**（与 D05 §5.3 的核验结论一致，此处复述以避免跨文档矛盾）：

| 属性 | 值 | 证据 |
|---|---|---|
| 是否含时间戳 | **否** | `output_sample_name` 无 `strftime` |
| 是否经过 `secure_filename` | **否** | 全仓 `secure_filename` 仅 `upload.py` 使用 |
| 是否可能含中文 | **是** | `base_name_of` 只做 `splitext` + 后缀 `replace` |
| 是否可能含分隔符 | **否** | `splitext(basename(...))` 已剥离路径 |
| 是否可能等于 `..` | **否** | `splitext("..")[0] == "."`，再追加 `_upper`/`_lower` 或保持 `"."` |
| 是否可能含 `..` 子串 | **是** | 如 `a..b.stl` → `a..b` |

### 1.3 自定义 output_dir 的形态

V5 走的是自定义分支。`planner_v5.py:79-83` 调用 `planner.unique_output_dir()`：

```python
def unique_output_dir(input_path: str | Path,
                      root_dir: str | Path) -> str:
    """为聊天/Agent 分割生成唯一目录，绝不覆盖 output/<sample_id>。"""
    base = Path(input_path).stem
    for suffix in ("_lower", "_upper"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_root = Path(root_dir) / "output"
    candidate = out_root / f"{base}_v431_{stamp}"
    index = 1
    while candidate.exists():
        candidate = out_root / f"{base}_v431_{stamp}_{index}"
        index += 1
    return str(candidate)
```

**形态**：`<input_stem>_v431_<YYYYMMDD_HHMMSS>`，冲突时追加 `_1`、`_2`……

**关键性质（本轮核验）**：

| 性质 | 结论 | 证据 |
|---|---|---|
| 是否 mkdir | **否** | 函数体内无 `mkdir`，只 `exists()` 探测 |
| 规划期调用一次是否确定为最终目录 | **不一定** | 两次规划若跨秒则 stamp 不同；同秒则 `exists()` 均为假，返回**相同**路径 |
| 是否可能含中文 | **是**（`input_path.stem` 原样保留） | 无字符过滤 |
| 是否会与已有目录冲突 | 探测式避让，但**非原子** | `exists()` 与后续 `mkdir` 之间存在 TOCTOU 窗口 |

> **这一性质直接决定修复方案的选择**（见 §8）：不能在规划期把 `Path(out_dir).name` 写死进 `qc.args.sample_id`，因为①两次规划可能得到不同目录；②重规划（`replan`）会重新调用 `unique_output_dir`，而 `plan_version` 递增时旧计划可能仍在执行。必须在**执行期用工具真实返回值回填**。

### 1.4 谁消费 sample_id

全仓 8 个工具的入参模型是 `SampleArgs`（`sample_id: str`），其中 7 个经 `_sample_dir()` 校验：

| 工具 | 校验点 | 行号 | 是否校验 |
|---|---|---|---|
| `get_sample_info` | `_sample_dir` | `:283` | ✅ |
| `get_metrics` | `_sample_dir` | `:305` | ✅ |
| `get_render_summary` | `_sample_dir` | `:333` | ✅ |
| `run_quality_control` | **无** | `:347-350` | ❌ **A-14** |
| `render_sample` | `_sample_dir` | `:488` | ✅ |
| `prepare_report` | `_sample_dir` | `:515` | ✅ |
| `export_report` | `_sample_dir` | `:544` | ✅ |
| （`_run_segmentation` 内部） | `_prepare_report(SampleArgs(sample_id=Path(output_dir).name))` | `:443` | ✅（自证） |

**`:443` 这一行是 sample_id 定义的代码内自证**：分割工具自己在生成报告时，用的就是 `Path(output_dir).name`。V5 缺的正是这一行等价逻辑。

---

## §2 完整数据流七环节

计划书要求审查七个环节，逐项核验如下。

### 2.1 环节一：输入文件

**产生方式**（两条路径，互不交叉）：

| 路径 | 入口 | 落盘位置 | 文件名 |
|---|---|---|---|
| V4 上传 | `/api/upload` → `save_uploaded_file` | `uploads/<uuid>/` | `secure_filename(原名)` |
| V4 直传分割 | `/api/segment` → `_accept_mesh_upload` | 临时文件 | 原始 `filename` |
| V5 上传 | `/v5/files/upload` → `save_uploaded_file` | `uploads/<uuid>/` | `secure_filename(原名)` |

**关键事实**：`secure_filename` 会清洗文件名，但 **sample_id 不由上传文件名直接决定**，而是由 `output_sample_name(input_path.name)` 二次加工。因此 `secure_filename` 的清洗效果 **不会传递到 sample_id**。

### 2.2 环节二：sample_id 生成

**唯一节点**：`SegmentationBackend.run()` 内部（`segmentation.py:143-152`）。

**注意时机的精确性**：sample_id 不是「规划时生成」，而是「**分割真正开始执行时生成**」。在此之前，`output_dir` 与 `sample_id` 都只是候选值。

**持久化位置**：

| 载体 | 字段 | 写入者 | 行号 |
|---|---|---|---|
| `output/<sample_id>/manifest.json` | `sample_id` | `SegmentationBackend` | `:220-221`（构造）、`:240-251`（原子写） |
| `SegmentationResult` | `sample_id` | 同上 | `:255` |
| 工具返回 `payload` | `sample_id` | `result.model_dump()` | `project_tools.py:436` |
| 计划步骤 `step.result` | 同上 | V4 `:339` / V5 `:125` | — |

**manifest 原子写**（`segmentation.py:240-251`）：

```python
manifest_path = output_dir / "manifest.json"
temporary_path = output_dir / "manifest.json.tmp"
with open(temporary_path, "w", encoding="utf-8") as file:
    file.write(json.dumps(manifest.model_dump(mode="json"), ...))
os.replace(temporary_path, manifest_path)
```

**这是全仓唯一写 manifest 的地方**，且是原子写。因此**「manifest 存在」是「分割成功」的可靠证据**——这正是 QC 的判定基础，也是 `service._verify()` 的判定基础。

### 2.3 环节三：分割结果

`run_segmentation` 返回的 payload（`SegmentationResult.model_dump()`）字段：

```
status, sample_id, jaw, mode, output_dir, fdi_ids, warnings,
manifest_path, detected, teeth（V4.3.1 追加）, report（成功时追加）
```

**`report` 字段的追加逻辑**（`project_tools.py:438-453`）：

```python
if payload.get("status") == "success" and output_dir:
    try:
        report = self._prepare_report(SampleArgs(sample_id=Path(output_dir).name))
        ...
        payload["report"] = {...}
    except ToolExecutionError as exc:
        payload["report_error"] = f"{exc.code}: {exc.message}"
```

**这是关键证据**：分割工具**自己在成功路径上就已经把 `Path(output_dir).name` 当 sample_id 用了一次**，并且这次调用走的是完整的 `_sample_dir()` 校验。也就是说 —— **分割完成后，`output/<sample_id>/` 目录、`manifest.json`、`agent/metrics.json`、`agent/render_summary.json` 全部已经就绪**。

**这彻底排除了「QC 失败是因为产物没生成」这个解释**。QC 失败唯一的原因就是它拿到了错误的 `sample_id`。

### 2.4 环节四：jaw 回填

**V4 实现**（`planner.py:345-349`）：

```python
if step.action == "detect_jaw" and data.get("jaw"):
    for later in plan.steps:
        if later.action == "run_segmentation" and \
                str(later.args.get("jaw", "auto")) == "auto":
            later.args["jaw"] = data["jaw"]
```

- 触发：`detect_jaw` 成功且返回非空 `jaw`
- 目标：后续所有 `run_segmentation` 且 `jaw` 为 `"auto"` 的步骤
- 条件：不覆盖已有显式值（`== "auto"` 才改）
- **时机：执行期，工具真实返回之后**

**V5 实现**：**无**。`planner_v5.py:84` 硬编码 `"jaw": "auto"`，且无任何回填代码。

**V5 是否因此失败？不失败。** 理由：`SegmentationBackend` 在 `jaw == "auto"` 时会自行判定（`segmentation.py:139-141` 附近的 `auto_info`），判定结果写进 `manifest.jaw` 和 `result.jaw`。所以**功能上能跑通**。

**但存在可观测性缺口**：用户在确认对话框里看到的是「上/下颌：自动」，看不到判定结果；判定错误的唯一纠正途径是重跑并显式指定——而 V5 的 `planner_v5` 没有「指定 jaw 重跑」的入口（`planner_v5.py:70-73` 的 `jaw` 步骤只传 `input_path`，不传 jaw 参数）。这一缺口记入 D18 待裁定。

### 2.5 环节五：QC 输入

`run_quality_control` 工具（`project_tools.py:347-350`）：

```python
def _run_quality_control(self, args: SampleArgs) -> dict[str, Any]:
    """V3.0 阶段四：程序化质检（B 结果/C 输出/D 任务三类）。"""
    from src.agent.qc import run_full_qc
    return run_full_qc(args.sample_id, self.root_dir)
```

**这里没有 `_sample_dir()` 调用。** 这是 A-14 的根源，也是 V5 空串得以直穿的通道。

`run_full_qc`（`qc.py:234-246`）：

```python
def run_full_qc(sample_id, root_dir, input_path=None) -> dict:
    reports = [run_result_qc(sample_id, root_dir),
               run_output_qc(sample_id, root_dir),
               run_task_qc(sample_id, root_dir)]
    if input_path:
        reports.insert(0, run_input_qc(input_path, root_dir))
    overall = min((r.overall for r in reports),
                  key=lambda s: _OVERALL_ORDER.get(s, 2))
    return {"sample_id": sample_id, "overall": overall, ...}
```

三个子检查**全部**用 `Path(root_dir) / "output" / sample_id` 构造路径，全部**无校验**：

| 子检查 | 行号 | 路径构造 | 空串时退化为 |
|---|---|---|---|
| `run_result_qc` | `:113` | `Path(root_dir) / "output" / sample_id` | `root/output/` |
| `run_output_qc` | `:179` | 同上 | `root/output/` |
| `run_task_qc` | `:211` | 同上 | `root/output/` |

### 2.6 环节六：manifest 定位

`_manifest()`（`qc.py:53-60`）：

```python
def _manifest(sample_dir: Path) -> dict | None:
    p = sample_dir / "manifest.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
```

**空串时**：`sample_dir = root/output/`，`p = root/output/manifest.json`。

**这个文件存在吗？** 需要确认 `output/` 根目录下是否有 `manifest.json`。**结论：不会有**。理由：所有 manifest 都由 `SegmentationBackend` 写在 `output_dir` 内，而 `output_dir` 恒为 `OUTPUT_DIR / <sample_id>` 或自定义子目录，**从不是 `OUTPUT_DIR` 本身**。唯一的例外是「用户把 output_dir 传成 `output/` 根」——但这会被 `_run_segmentation` 的 `is_relative_to(self.output_root)` 检查放行（`root/output` 确实在 `root/output` 下），理论上可能。**这是 A-14 的一个附带风险，记入 §6.4。**

### 2.7 环节七：产物索引与任务结果同步

**V4 产物索引**：`record_task()` 把 `sample_ids` 和 `output_paths` 写进 `tasks.jsonl`（`taskstore.py:38-68`）。

**注意**：`output_paths` 字段的内容是 `sample_id` 列表，**不是路径**（`taskstore.py:62-65`）。字段命名与内容不符，属 D16 登记的契约缺陷。

**V4 任务结果同步**：`service._run_inner`（`service.py:239-244`）：

```python
self.tasks.update(task_id, status=status,
                  plan=plan.to_dict(), error=error)
try:
    save_plan(plan, self.root)
except OSError:
    pass
```

`plan.to_dict()` 里含 `step.result`，而 `step.result` 含完整 payload（包括 `sample_id`、`output_dir`、`teeth`）。**所以 V4 的任务结果同步是完整的。**

**V5 任务结果同步**：`agent_core._sync_plan`（`agent_core.py:251-261`）：

```python
for step in plan.steps:
    for rec in report.steps:
        if rec["step_id"] == step.step_id:
            step.status = rec["status"]
            if rec["status"] == "failed":
                step.error = rec.get("reason", "")
if report.status == "completed":
    plan.status = "completed"
elif ...
```

**只同步 `status` 和 `error` 两个字段。** `report.steps` 中已有的 `tool_id`、`duration_ms`、`summary`、`error_code` **全部丢弃**，`step.result`（V5 执行器里已赋值 `step.result = result.data`，见 `executor_v5.py:122`）**不进入 `plan.to_dict()` 的同步路径**。

> 需要澄清一个易犯的错误：`executor_v5.py:122` 确实写了 `step.result = result.data`，所以内存中的 `plan` 对象**有** result。但 `_sync_plan` 是在**另一个环节**（`agent_core`）用 `report` 反向覆盖 `plan`，覆盖时不碰 `result`。因此 `result` 是否出现在最终持久化里，取决于 `agent_core` 在哪一步调用 `_sync_plan` 以及随后是否 `to_dict()` 落库。**这是 §10 第 1 项 `STATICALLY_INFERRED` 的由来。**

---

## §3 V4 回填机制详录

`planner.py:337-356`，完整引用：

```python
tool_result = registry.call(step.action, args, confirm=step_confirm)
if tool_result.ok:
    step.status = "succeeded"
    step.result = tool_result.data
    _emit(on_event, step, "step_succeeded", step.description)
    data = tool_result.data if isinstance(tool_result.data, dict) else {}
    # ── 回填边 1：jaw ──
    if step.action == "detect_jaw" and data.get("jaw"):
        for later in plan.steps:
            if later.action == "run_segmentation" and \
                    str(later.args.get("jaw", "auto")) == "auto":
                later.args["jaw"] = data["jaw"]
    # ── 回填边 2：sample_id ──
    if step.action == "run_segmentation":
        output_dir = data.get("output_dir")
        # 自定义输出目录时以真实目录名为准（与 backend 一致）
        sample_id = (Path(output_dir).name if output_dir
                     else data.get("sample_id") or "")
        if sample_id:
            data["sample_id"] = sample_id
        for later in plan.steps:
            if later.action in (
                    "get_sample_info", "run_quality_control",
                    "get_metrics", "get_render_summary",
                    "prepare_report", "export_report") \
                    and not later.args.get("sample_id") \
                    and sample_id:
                later.args["sample_id"] = sample_id
```

### 3.1 逐项分析

| 要素 | 实现 | 评价 |
|---|---|---|
| 取值来源 | `Path(output_dir).name`，**优先于** `data["sample_id"]` | ✅ 与 `segmentation.py:150` 的 `sample_id = output_dir.name` 完全一致 |
| 兜底 | `output_dir` 为空时退回 `data["sample_id"]` | ✅ 覆盖「后端未返回 output_dir」的异常情况 |
| 回写 `data` | `data["sample_id"] = sample_id` | ✅ 让 UI 拿到的 payload 也带正确值 |
| 回填目标 | 6 个下游工具，**硬编码列表** | ⚠️ 声明式缺失：新工具需手工加列表 |
| 覆盖策略 | `not later.args.get("sample_id")` —— **不覆盖显式值** | ✅ 正确：用户显式指定优先 |
| 空值保护 | `and sample_id` | ✅ 避免把空串回填出去 |
| 时机 | 执行期，工具返回后 | ✅ 符合「不能硬编码补值」 |
| 作用域 | 只回填 `plan.steps` 中**尚未执行**的 | ✅ 已执行步骤不受影响 |

### 3.2 该机制的一个真实缺陷

**回填只在 `tool_result.ok` 分支内**。如果 `run_segmentation` 返回 `ok=False` 但**实际已落盘部分产物**（例如分割完成后在写 manifest 时抛异常），`sample_id` 不会被回填。

**这是否可能？** `segmentation.py:251` 的 `os.replace` 在写 manifest 之后，若 `os.replace` 抛异常，则 `output_dir` 已 `mkdir`、`tooth_*.stl` 已写出、`manifest.json.tmp` 已写但未 rename → 工具抛异常 → `ok=False` → 不回填 → 下游 QC 拿空值。

**影响**：这是「**部分产物已生成但任务失败**」场景的一个具体实例（计划书 §8.1 第 7 项要求覆盖）。该场景下真正的正确处理是「标记 `PARTIAL` 而非 `FAILED`」，但当前架构无此状态。**记入 D14 与 D18。**

### 3.3 回填的可靠性边界

回填成立的前提是 `plan.steps` 是**同一批可变对象**。核查：

- `TaskPlan.from_dict()` 是否深拷贝 `args`？需确认，否则回填可能与反序列化共享引用。

**核验结果**：`planner_v5.py:88` 的 `depends_on=["segment"]` 和 `planner.py:352` 的 `later.args["sample_id"] = sample_id` 都依赖 `PlanStep.args` 是可变 dict。V4 的 `TaskPlan.from_dict` 在 `planner.py` 内，反序列化时创建新 dict，因此每次 `_run_inner` 从数据库读出的 `plan` 是**新对象**，回填只影响本次执行。✅

---

## §4 V5 缺失点精确定位

### 4.1 `executor_v5.py` 全文核查

| 检查项 | 结果 | 证据 |
|---|---|---|
| `sample_id` 出现次数 | **0** | `grep -c sample_id src/agent/v5/executor_v5.py` → 0 |
| `jaw` 出现次数 | **0** | 同上 |
| 是否有回填逻辑 | **无** | 全文 206 行无 `later.args` 写法 |
| 是否写 `step.result` | **有**，`:122` `step.result = result.data` | ✅ |
| 是否传 `dict(step.args)` | **是**，`:110` | ⚠️ **拷贝语义**，工具内部改动不回流 |
| 失败处理 | `:145` `return report`（失败即停） | 后续步骤不执行 |
| 确认处理 | `:109` `confirm=True` 硬编码 | 已列为 D04 B-1 |

**`:110` 的 `dict(step.args)` 拷贝语义是一个必须点明的细节**：即使未来在 `ProjectToolbox._run_segmentation` 内部修改 `args.sample_id`，也不会回流到 `step.args`。因此回填**必须在 executor 层做**，不能指望工具层。

### 4.2 `planner_v5.py` 的取值链

```python
sample = intent.sample_id or context.sample_id          # :58
input_path = intent.input_path or context.latest_file() # :59
```

**五种意图下 `sample` 与 `input_path` 的实际组合**：

| 用户说法 | `intent.sample_id` | `context.sample_id` | `sample` | `input_path` | 生成步骤 |
|---|---|---|---|---|---|
| 「分割这个文件」（刚上传） | None | None | **None** | 有 | `segment` + `qc` |
| 「分割这个文件」（曾分割过） | None | 上次 sample_id | 旧值 | 有 | `segment` + `qc` |
| 「检查 XXX 的质量」 | `XXX` | — | `XXX` | 无 | `qc` |
| 「分割并检查质量」 | None | None | **None** | 有 | `segment` + `qc` |
| 「导出报告」（刚分割完） | None | 有 | 有 | 无 | `export` |

**第一行和第四行是失败路径**：`sample` 为 `None`。

### 4.3 空值的真实流向

`planner_v5.py:88-91`：

```python
if sample or out_dir:
    steps.append(self._step("qc", "qc",
                            {"sample_id": sample or ""},
                            "分割结果质量检查",
                            depends_on=["segment"]))
```

**注意 `if sample or out_dir` 这个条件**：`out_dir` 在 `input_path` 存在时**必然非空**（`unique_output_dir` 恒返回字符串）。所以只要用户传了文件，`qc` 步骤**必然被创建**，且 `sample_id` 必然是 `""`。

**这就是缺陷的精确形状**：条件判断用了 `sample or out_dir`（正确，知道 out_dir 能代表病例），但参数填入只用了 `sample or ""`（错误，没有用 out_dir）。**判断与赋值使用了不同的数据源。**

对照 `export` 步骤（`:104-107`）：

```python
if kind in (EXPORT, WORKFLOW) and (sample or steps):
    steps.append(self._step("export", "export",
                            {"sample_id": sample or ""}, ...))
```

同样的问题：条件用 `sample or steps`，赋值用 `sample or ""`。

### 4.4 为什么「规划期填入 `Path(out_dir).name`」不够

一个看起来最简的修复是：把 `{"sample_id": sample or ""}` 改成 `{"sample_id": sample or Path(out_dir).name}`。**这在本轮核验中被否决**，三个理由：

1. **`unique_output_dir` 非幂等**：`stamp` 精确到秒，`exists()` 探测。若两次 `plan()` 调用跨秒，得到不同目录名 → 规划期算出的 `sample_id` 与执行期实际目录不符 → **缺陷从「必然失败」变成「偶发失败」，更难排查**。

2. **重规划场景**：`agent_core` 的重规划会重新 `plan()`，`plan_version` 递增。若旧版本的 `segment` 步骤已执行并落盘到目录 A，新版本规划出目录 B，则 `qc.args.sample_id` 指向 B 而产物在 A。

3. **与 V4 的语义不一致**：V4 明确选择「以**真实**目录名为准」（`planner.py:348` 注释：`自定义输出目录时以真实目录名为准（与 backend 一致）`）。规划期预填会引入第二套真值来源，违反「manifest 是唯一事实」的原则。

**结论：必须做执行期回填。** 具体设计见 §8。

---

## §5 失败链精确复现

### 5.1 逐步推导（全部 `CODE_CONFIRMED`）

```
① 用户上传 scan.obj，说「分割这个文件」
    → intent.sample_id = None, context.sample_id = None
    → planner_v5:58  sample = None
    → planner_v5:59  input_path = <upload path>

② planner_v5:79-83
    out_dir = "D:/RE.0/output/scan_v431_20260214_103000"   （目录尚不存在）

③ planner_v5:85-89  生成 segment 步骤
    args = {input_path: <path>, jaw: "auto", output_dir: <out_dir>}
    needs_confirm = True

④ planner_v5:88-91  生成 qc 步骤（因为 out_dir 非空）
    args = {sample_id: ""}          ← ★ 缺陷注入点
    depends_on = ["segment"]

⑤ 用户点「确认执行」→ executor_v5.execute(plan, context, confirm_step="segment")

⑥ segment 步骤：
    executor_v5:110  _unified.call(ToolCallRequest(..., confirm=True))
    → ProjectToolbox._run_segmentation
    → output_dir 存在且为空 → 不触发 output_exists
    → predict_single(...) 真实分割
    → manifest 原子写 output/scan_v431_20260214_103000/manifest.json
    → _prepare_report(SampleArgs(sample_id=Path(output_dir).name))  ← 成功
    → 返回 payload: {status:"success", sample_id:"scan_v431_20260214_103000",
                     output_dir:<out_dir>, teeth:[...], report:{...}}

⑦ executor_v5:120  verdict = _evaluate(step="segment", result)
    → data["status"]=="success"，teeth 非空 → {"ok": True, ...}
    → step.status = "succeeded"，step.result = payload
    → ★ 无 sample_id 回填 → qc.args.sample_id 仍为 ""

⑧ qc 步骤：
    depends_on=["segment"]，segment 已 succeeded → 依赖通过
    executor_v5:110  args = {"sample_id": ""}
    → _unified.call → ProjectToolbox._run_quality_control
    → run_full_qc("", root_dir)                       ← ★ 无校验，空串直穿

⑨ qc.py:234-246
    reports = [run_result_qc("", root), run_output_qc("", root), run_task_qc("", root)]
    → 三者 sample_dir 全部 = root/output/             ← ★ 退化

⑩ run_result_qc:113-123
    manifest = _manifest(root/output/)  → None        （output/ 根下无 manifest.json）
    → Check("manifest", FAIL, "manifest 缺失，无法对照预期牙位")
    → return report.finalize()   → overall = FAIL

⑪ run_output_qc:179-190
    checks 含 ("output_dir", root/output/.is_dir()) → True（PASS）
    但 ("manifest.json", root/output/manifest.json.is_file()) → False（FAIL）
    → overall = FAIL

⑫ run_task_qc:211-216
    manifest = None → Check("task_record", FAIL)
    → overall = FAIL

⑬ run_full_qc 返回 {"sample_id": "", "overall": "FAIL", ...}

⑭ executor_v5:180-185  _evaluate(step="qc", ...)
    verdict = data.get("overall") → "FAIL"
    → return {"ok": False, "reason": "QC 未通过：<failures>"}
    → step.status = "failed"
    → report.status = "failed"
    → executor_v5:145  return report                  ← ★ 失败即停，export 不执行

⑮ agent_core._sync_plan
    plan.status = "failed"
    → 用户看到「任务失败」
```

### 5.2 真实影响

| 维度 | 实际发生 | 用户感知 |
|---|---|---|
| 分割 | ✅ **成功** | 无感知（因为被后续失败掩盖） |
| 产物落盘 | ✅ `tooth_*.stl`、`tooth_*.glb` 完整 | 无感知 |
| manifest | ✅ 已原子写入 | 无感知 |
| metrics / renders | ✅ 已由 `_run_segmentation` 内的 `_prepare_report` 生成 | 无感知 |
| QC | ❌ 查的是 `output/` 根目录 | **「任务失败」** |
| export | ❌ 未执行（失败即停） | 无法下载报告 |

**这是「假失败」**：磁盘上一切正常，只有状态是错的。危害在于：

1. 用户会**重复执行**分割（`unique_output_dir` 会生成新目录），堆积垃圾产物；
2. 用户会**不信任系统**（明明看到牙齿出来了却说失败）；
3. 后续「导出报告」无法通过 V5 完成（因为 export 依赖 qc 成功）；
4. `tasks.jsonl` 和 SQLite 里都记成 failed，**历史统计被污染**。

### 5.3 与 M1-R-32 的关系

M1.1 报告中该问题编号为 `M1-R-32`，描述为「V5 缺 sample_id 回填」。**本轮核验把描述精确化为三点**：

| M1.1 表述 | 本轮核验结论 |
|---|---|
| 「缺 sample_id 回填」 | ✅ 成立，且**回填位置必须在 executor 层**（因 `dict(step.args)` 拷贝语义） |
| 「导致 QC 无法定位产物」 | ✅ 成立，但更精确的是「**QC 定位到 `output/` 根目录**」，不是「定位失败」 |
| （未提及） | ➕ **新增**：`run_quality_control` 无 `_sample_dir` 校验（A-14），是空串直穿的**前置条件**。若该校验存在，失败会提前到工具层并返回 `invalid_sample_id`，而不是跑到 QC 里产生一堆 FAIL check |

**这第三点很重要**：它意味着修复应当**同时**做两件事 —— 补回填（治本）+ 补校验（防御）。只做回填，A-14 的越界问题仍在；只做校验，用户会看到 `invalid_sample_id` 而不是正常工作。

---

## §6 新发现 A-14：`run_quality_control` 零校验

### 6.1 缺陷本体

**等级**：P1（原 P0 候选，因不构成任意文件读取而降级，理由见 §6.3）

| 项 | 内容 |
|---|---|
| 位置 | `src/agent/tools/project_tools.py:347-350` |
| 现象 | 8 个 `SampleArgs` 工具中唯一不经 `_sample_dir()` 的一个 |
| 对比 | `get_sample_info`（`:283`）、`get_metrics`（`:305`）、`get_render_summary`（`:333`）、`render_sample`（`:488`）、`prepare_report`（`:515`）、`export_report`（`:544`）全部经 `_sample_dir()` |
| 触发条件 | 任意可调用 `run_quality_control` 的入口（V4 `/agent/chat`、V4 `/agent/v3/chat`、V5 `/v5/chat`、MCP `run_quality_control`、CLI） |
| 传入非法值 | `""`、`"../.."`、`"../../output/某病例"`、`"/abs/path"`、`"C:/Windows"` |

### 6.2 三类后果

**（a）空串退化**
`sample_id=""` → `sample_dir = root/output/` → QC 在 `output/` 根目录下找 `manifest.json`、`tooth_*.stl`。**结果恒为 FAIL**，且 `run_output_qc` 会 `iterdir`/`is_dir` 探测 `output/` 根下的 `agent/` 等目录。这是 §5 失败链的必经环节。

**（b）目录穿越探测**
`sample_id="../../"` → `Path(root)/"output"/"../../"` 经 `Path.__truediv__` 拼接后是 `root/output/../../`，`.is_dir()` 会解析到 `root` 的父目录。具体后果：

| 子检查 | 穿越后行为 |
|---|---|
| `run_result_qc` | `sample_dir.glob("tooth_*.stl")` → **列举目标目录下所有 `tooth_*.stl`** |
| `run_output_qc` | `is_dir()` 探测 5 个固定子路径 → **布尔型目录探测** |
| `run_task_qc` | `_manifest()` 读 `<目标>/manifest.json` → **读取任意 manifest.json 并解析 `fdi_ids`/`status`** |

**（c）绝对路径覆盖**
`sample_id="C:/Windows"` → 在 Windows 上 `Path("D:/RE.0") / "output" / "C:/Windows"` → **`Path` 的 `/` 运算符遇到绝对路径会丢弃前缀**（与 `os.path.join` 同语义）。→ `sample_dir = C:/Windows`。

### 6.3 定级为 P1 而非 P0 的理由

| 判据 | 结论 |
|---|---|
| 是否可读任意文件内容 | ❌ 只能读名为 `manifest.json` 的文件，且只取 `fdi_ids`/`status`/`mode` 等字段进 `Check.detail` |
| 是否可写 | ❌ 全只读 |
| 是否可执行 | ❌ |
| 是否可列举目录 | ✅ `glob("tooth_*.stl")` + `is_dir()` × 5，可做**存在性探测** |
| 是否无认证可达 | ✅ 所有入口均无认证 |

**结论**：构成「**未授权的目录探测 + 特定文件名读取**」，不构成「任意文件读写」。按 D04 §0 的严重度标准（P0 = 直接造成任意文件读写或未授权工具执行），定 **P1**。

> **但必须说明**：如果将来 `run_output_qc` 扩展到读取更多文件，或 QC 报告新增「evidence 原文」字段，这条缺陷会立刻升级为 P0。修复不应因定级 P1 而推迟。

### 6.4 附带风险：把 output/ 根当作合法病例

`_run_segmentation` 的 `output_dir` 校验（`:420-425`）：

```python
if args.output_dir:
    output_dir = Path(args.output_dir).expanduser().resolve()
    if not output_dir.is_relative_to(self.output_root):
        raise ToolExecutionError("invalid_output_dir", ...)
```

`self.output_root.is_relative_to(self.output_root) == True` → **`output_dir="output/"` 根目录被放行**。

此时 `sample_id = output_dir.name = "output"`，产物直接铺在 `output/` 根下，`manifest.json` 写到 `output/manifest.json`。后果：
- `list_samples` 会把 `output` 当成一个病例（因为 `output/output/` 不存在，可能反而不出现）
- `run_result_qc("")` 恰好能命中这个 manifest → **QC 意外 PASS**
- 与 `predictor` 的默认输出路径语义冲突

**这条不是 A-14 的一部分，是 A-14 的放大条件。** 修复 `sample_id` 校验后自然缓解。记入 D18 待裁定是否需要额外禁止 `output_dir == output_root`。

---

## §7 jaw 数据流

### 7.1 生产

| 路径 | 产生方式 | 证据 |
|---|---|---|
| 用户显式指定 | `planner.py` 的 `RunSegmentationArgs.jaw` | `project_tools.py:44-52` 区域 |
| `detect_jaw` 回填（V4） | `planner.py:345-349` | ✅ |
| 后端自动判定 | `segmentation.py:139-141` `auto_info` | ✅ |

### 7.2 传递

`SegmentationRequest.jaw` → `SegmentationBackend.run()` → `manifest.jaw` + `result.jaw` → `payload["jaw"]`。

### 7.3 V5 的 jaw 能否正常工作

**能。** 理由：V5 传 `"auto"`，`SegmentationBackend` 内部调用分类器判定，结果写进 `manifest` 和 `payload`。V5 的 `_evaluate` 对 `run_segmentation` 不检查 jaw，因此不影响成功判定。

**但有三处可观测性/可控性缺口**：

1. **确认对话框不显示判定结果**：用户确认时看到「上/下颌：自动」，执行后 `payload.jaw` 有真实值，但 `_sync_plan` 不把 `summary` 同步进 plan → **前端拿不到 jaw**。
2. **无法指定 jaw 重跑**：`planner_v5.py:70-73` 的 `jaw` 步骤只传 `input_path`，若用户说「这是上颌」，`intent.py` 是否有解析？需核验——见 §10 第 2 项。
3. **判定错误无法纠正**：`manifest.jaw` 一旦写定，唯一的修复途径是覆盖重跑（`overwrite=True`），而 V5 不暴露这个参数。

### 7.4 jaw 与 sample_id 的耦合

**这是一个必须点明的陷阱**：当 `output_dir` 为空（默认分支）时，`default_sample_id = output_sample_name(input_path.name, jaw)`，**jaw 参与 sample_id 的生成**（追加 `_upper`/`_lower`）。

但在 `output_dir` 非空（V5 走的分支）时，`sample_id = output_dir.name`，**jaw 不参与**。

**后果**：如果 V5 将来改成不传 `output_dir`，sample_id 形态会从 `<stem>_v431_<stamp>` 变成 `<stem>_upper`，**且 jaw 在 sample_id 生成之前必须已确定**——而 V5 的 jaw 是 `"auto"`，此时 `output_sample_name(name, "auto")` 走 `return base`（不加后缀）。**这会导致同一文件的上颌和下颌分割产物落到同一个 sample_id** → 后者覆盖前者。

**当前 V5 不受影响**（因为恒传 `output_dir`），但这是 `S-P1-x` 若改动输出目录策略时的**强制约束**。记入 D19 的 Step 前置条件。

---

## §8 修复设计

### 8.1 设计原则

| 原则 | 内容 | 依据 |
|---|---|---|
| P-1 | 回填**必须在执行期**，用工具真实返回值 | §4.4 三条理由 |
| P-2 | 唯一真值来源是 `payload["output_dir"]` 或 `payload["sample_id"]`，**不自己算** | `segmentation.py:150` |
| P-3 | 回填**在 executor 层**，不在工具层 | `executor_v5.py:110` `dict(step.args)` 拷贝语义 |
| P-4 | **不覆盖**已显式指定的 `sample_id` | 与 `planner.py:353` 一致 |
| P-5 | 校验与回填**同时做**，互为防御 | §5.3 第三点 |
| P-6 | 回填规则**声明化**，不用工具名硬编码列表 | 见 §8.4 |

### 8.2 回填实现（executor_v5 层）

在 `executor_v5.execute()` 的 `if verdict["ok"]:` 分支内、`step.status = "succeeded"` 之后插入：

```python
# ── 回填：分割产出的真实 sample_id 与 jaw ──
self._backfill(plan, step, result.data if isinstance(result.data, dict) else {})
```

`_backfill` 实现（约 26 行）：

```python
@staticmethod
def _backfill(plan, step, data: dict[str, Any]) -> None:
    """把真实执行的产出回填给尚未执行的后续步骤。

    唯一真值来源：工具返回的 payload。不自己推算目录名。
    """
    if step.action == "run_segmentation":
        output_dir = data.get("output_dir")
        # 与 segmentation.py:150 一致：自定义 output_dir 时以目录名为准
        sample_id = (Path(output_dir).name if output_dir
                     else data.get("sample_id") or "")
        if sample_id:
            data["sample_id"] = sample_id
            for later in plan.steps:
                if later.status in ("succeeded", "failed", "skipped"):
                    continue                     # 只回填未执行的
                if later.action in SAMPLE_CONSUMING_TOOLS \
                        and not later.args.get("sample_id"):
                    later.args["sample_id"] = sample_id
        jaw = data.get("jaw")
        if jaw:
            for later in plan.steps:
                if later.action == "run_segmentation" \
                        and str(later.args.get("jaw", "auto")) == "auto":
                    later.args["jaw"] = jaw
```

### 8.3 与 V4 实现的三处差异（有意为之）

| 项 | V4（`planner.py:337-356`） | V5（本设计） | 理由 |
|---|---|---|---|
| 作用域判断 | 无（V4 顺序执行，天然只看后续） | **显式跳过已终态步骤** | V5 有重规划和 `succeeded` 跳过，可能回填到不该改的步骤 |
| 规则表示 | 硬编码 6 元素元组 | **模块级常量 `SAMPLE_CONSUMING_TOOLS`** | 可被测试断言，避免漏加 |
| jaw 回填 | 有 | **有**（V4 有而 V5 无，补齐） | 语义对齐 |

`SAMPLE_CONSUMING_TOOLS` 定义：

```python
SAMPLE_CONSUMING_TOOLS = frozenset({
    "get_sample_info", "run_quality_control", "get_metrics",
    "get_render_summary", "prepare_report", "export_report",
    "render_sample",          # V5 新增：V4 列表里没有
})
```

> **注意 `render_sample` 的加入**：V4 的列表（`planner.py:351-353`）**没有** `render_sample`。这是一个 V4 的小缺陷——如果 V4 计划里有 `detect_jaw → run_segmentation → render_sample`，`render_sample` 拿不到 sample_id。V5 侧补齐。**这条要不要回填到 V4 属「V4 冻结」范围外，记入 D18。**

### 8.4 A-14 修复（独立 Step）

`project_tools.py:347-350` 改为：

```python
def _run_quality_control(self, args: SampleArgs) -> dict[str, Any]:
    """V3.0 阶段四：程序化质检（B 结果/C 输出/D 任务三类）。"""
    from src.agent.qc import run_full_qc
    self._sample_dir(args.sample_id)          # ← 新增：复用既有校验
    return run_full_qc(args.sample_id, self.root_dir)
```

**为什么用 `_sample_dir()` 而不新写校验**：`_sample_dir` 已包含四层检查（正则 `_SAMPLE_ID_RE`、`.`/`..` 冗余拒绝、`is_relative_to(output_root)`、`is_dir()`），且是既有 7 个工具的统一入口。**新增第二套校验会导致「8 个工具里两套写法」**，正是 D03 批评的现状。

**行为变化**（必须登记到验收用例）：

| 输入 | 修改前 | 修改后 |
|---|---|---|
| 合法存在的 sample_id | QC 正常 | QC 正常（**无变化**） |
| `""` | QC FAIL（一堆 check 失败） | `invalid_sample_id` 工具错误 |
| `"../.."` | 探测越界目录 | `invalid_sample_id` |
| `"不存在但合法的 id"` | QC FAIL（`output_dir` 检查失败） | `sample_not_found` 工具错误 |
| `"output"`（output 根被当病例） | 若根有 manifest 则 PASS | 若 `output/output/` 不存在 → `sample_not_found` |

> **第四行是行为改进但可能影响现有调用方**：V4 前端若有「对未分割的病例查 QC」的入口，原来返回 FAIL 报告（含详细 check），改后返回工具错误（无详细 check）。**这是 UX 退化风险，需在 `S-P1-x` 的验收用例中显式覆盖。** 若不可接受，替代方案是「校验后仍返回 FAIL 报告，但 check 名为 `invalid_sample_id`」——这需要改 `qc.py`，改动面更大，**不推荐**。

---

## §9 验收用例（SM 组，8 条）

> **⚠️ 编号权威声明**：本节 8 条 **替代** D10 §5 的同号用例（SM-01~SM-08）。
>
> D10 §5 的 8 条是在 WP-C 阶段（尚未核查 sample_id 全链路）写的，断言较粗（如「任务 `COMPLETED`」）。本节在完成 §1~§8 的核查后**重新定义为更精确的断言**（如「`qc.args.sample_id` 等于 `segment.result.sample_id`」）。
>
> **两者不可并存**：D10 §5 的同号用例作废，以本表为准。D19 与 D21 对 SM 组的引用均指向本表。

按 D10 §0 三条硬规则（断言真实副作用、每条能失败、不用「代码存在」当通过条件）。

| 编号 | 场景 | 构造 | 断言（必须精确） |
|---|---|---|---|
| SM-01 | V5 单文件分割 + QC 全链路 | 上传 `scan.obj` → 「分割并检查质量」→ 确认 | ① `output/<真实目录>/manifest.json` 存在；② plan 最终状态 `completed`；③ **`qc` 步骤 `args.sample_id` 等于 `segment` 步骤 `result.sample_id`**；④ `qc` 步骤 `result.overall` ∈ {PASS, WARNING} |
| SM-02 | 回填不覆盖显式值 | 计划含 `qc` 步骤且 `args.sample_id="explicit_a"`，`segment` 产出 `sample_b` | `qc.args.sample_id == "explicit_a"`（**未被改写**） |
| SM-03 | 回填只影响未执行步骤 | 计划 `segment → qc → export`，执行到 `qc` 失败 | `export.args.sample_id` 已被回填；`qc.args.sample_id` 已是回填值 |
| SM-04 | jaw 回填 | `detect_jaw` 返回 `jaw="upper"`，`segment.args.jaw=="auto"` | `segment.args.jaw == "upper"`；若 `segment.args.jaw=="lower"` 则**保持** `"lower"` |
| SM-05 | 空 sample_id 被拒（A-14） | 直接调 `run_quality_control` 且 `sample_id=""` | 抛 `ToolExecutionError`，`code == "invalid_sample_id"`；**且未产生任何 QC 报告对象** |
| SM-06 | 穿越被拒（A-14） | `sample_id="../../"` | `code == "invalid_sample_id"`；**且 `qc.run_result_qc` 未被调用**（用 monkeypatch 计数） |
| SM-07 | 不存在的病例（A-14 行为变化） | `sample_id="nonexist_123"`（合法字符集） | `code == "sample_not_found"`；**不是** `overall=FAIL` 的报告 |
| SM-08 | output 根不可当病例（A-14 附带） | `sample_id="output"` 且 `output/output/` 不存在 | `code == "sample_not_found"` |

**SM-05/06 的「必须失败」验证**：修改前这两条会**通过**（不抛异常），因此它们是有效的回归断言。修改后抛异常才算过。

**SM-01 的第 ③ 项是本轮最重要的断言**：它直接锁死「回填值必须等于真实产出」，而不是「回填了某个非空值」。若只断言「非空」，一个错误的回填（例如规划期预填 `Path(out_dir).name`）也能通过。

---

## §10 未验证项

| 编号 | 内容 | 等级 | 为何未验证 | 影响 |
|---|---|---|---|---|
| U-1 | `_sync_plan` 之后 `step.result` 是否真的进入持久化 | `STATICALLY_INFERRED` | 需读 `agent_core` 的完整调用序列与 `save` 路径，本轮只读了 `_sync_plan` 本身（`:251-261`） | 若 result 未持久化，则 SM-01 的 ③④ 断言需改为读 `ExecutionReport` 而非 plan |
| U-2 | `intent.py` 是否解析「这是上颌」这类显式 jaw 指令 | `STATICALLY_INFERRED` | 只看到 `_JAW_PAT`（`:45`）用于意图分类（`JAW_CLASSIFY`），未见抽取 jaw 值的逻辑 | 影响 §7.3 第 2 项缺口的严重度 |
| U-3 | `output/` 根目录当前是否真的没有 `manifest.json` | `STATICALLY_INFERRED` | **禁止连接/枚举生产数据目录做实证**（M1.2 §13.2 禁令） | 若恰好存在，§5 第 ⑩ 步的结论变成「QC 可能意外 PASS」，失败链形状改变 |

**三项均不影响 §5 的失败链主体结论**：即使 U-3 反向成立（根目录恰好有 manifest），`fdi_ids` 也不可能与该次分割的牙位匹配 → `tooth_count` 检查仍 FAIL。**U-3 只影响「失败原因的具体措辞」，不影响「必然失败」。**

---

## §11 与计划书 §8.2 八项要求的逐项对照

| §8.2 要求 | 本文覆盖 | 结论 |
|---|---|---|
| 输入文件 | §2.1 | ✅ 三入口，`secure_filename` 不传递到 sample_id |
| sample_id 生成 | §1、§2.2 | ✅ 唯一产地 `segmentation.py:143-152` |
| 分割结果 | §2.3 | ✅ 10+ 字段，分割工具内已自证 sample_id 语义 |
| jaw 回填 | §7、§8.2 | ✅ V4 有、V5 无、需补齐；含 jaw 参与 sample_id 的陷阱 |
| QC 输入 | §2.5、§6 | ✅ 发现 A-14：唯一无校验的工具 |
| manifest 定位 | §2.6 | ✅ 原子写，`exists` 即「分割成功」的可靠证据 |
| 产物索引 | §2.7 | ✅ `tasks.jsonl` 的 `output_paths` 字段名与内容不符（D16 详述） |
| 任务结果同步 | §2.7 | ✅ V4 完整、V5 只同步 2 字段 |
| **「不能只在 QC 步骤前硬编码补值」** | §4.4、§8.1 | ✅ 三个理由否决规划期预填，必须执行期回填 |
| **「必须明确…在哪个执行节点生成、传递、校验、持久化」** | 全文 | ✅ 生成=`segmentation.py:150`；传递=payload→step.result→回填；校验=7 个工具 `_sample_dir`（缺 1）；持久化=manifest + SQLite plan_json + JSONL |

---

## §12 本文档引入的待裁定项

| 编号 | 事项 | 建议 | 归属 |
|---|---|---|---|
| D15-01 | `render_sample` 是否加入 V4 的回填列表 | **仅 V5 加，V4 不动**（V4 冻结） | D18 |
| D15-02 | A-14 修复后「不存在的病例」返回 `sample_not_found` 而非 FAIL 报告，是否可接受 | 可接受；若前端依赖 FAIL 报告需另议 | D18 |
| D15-03 | 是否禁止 `output_dir == output_root`（§6.4 附带风险） | 建议禁止，作为 A-14 的补充断言 | D18 |
| D15-04 | V5 是否需要「显式指定 jaw」的入口 | 建议 M3 再议，M2 不做 | D18 |
| D15-05 | 「部分产物已生成但任务失败」是否引入 `PARTIAL` 状态（§3.2） | 建议 M3，M2 只在 D14 里把该场景定义为 `FAILED` + 保留产物 | D18 / D14 |

---

**文档结束。本文件全部代码引用均基于基线 `HEAD 83c2897`，未修改任何生产源码。**
