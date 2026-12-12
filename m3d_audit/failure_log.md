# M3-D 缺陷与审计记录

范围：M3-D（R-1~R-6 专项复核）。原则同 M3-C：只记真实发生的问题，
测试自身的缺陷同样记录。

基线：`a7c44ac`（M3-C 提交）
审计脚本：`m3d_audit/run_all.py`（50 项断言）

---

## F-M3D-01 同一确认点可被消费两次（P1，已修）

**现象**：对同一 `(plan_id, plan_version, step_id)` 连续签发两张票据，
**两张都能被 `consume()` 成功**：

```
g1 consumed: True
g2 consumed: True
g1 again   : False     ← 单张票本身不能重放，但同一步骤拿到两张票即可执行两次
```

**根因**：`GrantAuthority.issue()` 每次新建 entry，从不检查该确认点是否
已有未消费的票据。

**影响**：
- 用户误点两次「确认」，或前端重发确认请求 → 同一高风险动作执行两次；
- `run_segmentation` 会跑两遍（约 900s×2，且产物目录冲突）；
- `export_artifacts` 会落两个 zip；
- 对任何「确认一次只该做一次」的语义都是破坏。

**修复**（`src/agent/v5/authorization.py::issue`）：
签发新票时，把同 `(plan_id, plan_version, step_id)` 的未消费旧票标记
`revoked`，并记审计 `revoke / superseded_by_reissue`。
不同步骤、不同 `plan_version` 互不影响。

**验证**：R4-1 ~ R4-8、R5-1（16 线程并发消费恰好 1 次成功）。

**语义权衡**：这意味着「只有最新一次签发的票有效」。前端若并发拿多张票，
只有最后一张能用——这正是想要的：一个确认点同时只有一个待决动作。

---

## F-M3D-02 write 标签但无需确认的两个 V4 工具（P1，定级待 M6）

**盘点结果**（判据 `'write' in tags`）：

| 工具 | 权限 | 需确认 | 结论 |
|---|---|---|---|
| `export_report` | SAFE_ACTION | ❌ | **缺口** |
| `prepare_report` | SAFE_ACTION | ❌ | **缺口** |
| `run_segmentation` | SAFE_ACTION | ✅ | 合规 |
| `render_sample` | SAFE_ACTION | ✅ | 合规 |
| `collect_imaging_result` | SAFE_ACTION | ✅ | 合规 |
| `export_artifacts` | SAFE_ACTION | ✅ | 合规 |

医学影像域 7 个工具 **100% 合规**（R2-3）；缺口全部在 V4 既有工具。

**行为验证**（R2-5）：`export_report` 确实可以被**无票据**调用成功——
不是文档笔误，是真实缺口。

**为什么不立即修**：
1. 两者写入受控目录（`output/<sample>/agent/reports/`），`sample_id`
   经 `_SAMPLE_ID_RE` 校验，路径不可越界；
2. 加 `requires_confirmation=True` 会让 V4 **CLI 路径**直接不可用——
   CLI 无票据机制（M3-A 后裸 `confirm=True` 已被拒），需要与 CLI 适配
   一并做；
3. 该适配属于 M6 的「双账本合并 + 入口统一」范围（§9.2）。

**M6 修复补丁方案**（待执行）：

```python
# src/agent/tools/project_tools.py
ToolSpec(..., requires_confirmation=True,   # export_report / prepare_report
         tags=["report", "write"], ...)
```
并在 M6 的 CLI 适配里为交互式命令提供「打印参数 → 用户 y/N → 服务端签票」
的最小流程。

**风险等级**：P1（有副作用但受控、可逆、路径安全）。

---

## F-M3D-03 产物记录非法时报 `path_escape`，误导为「用户传了恶意路径」（P3，已修）

**现象**：产物库被污染（`rel_path = "../../../etc/passwd"`）后，
`get_artifact` / `export_artifacts` 返回 `path_escape`，消息为
「拒绝上跳路径：../../../etc/passwd」，看起来像用户输入了攻击 payload。

**根因**：`rel` 来自数据库记录而非用户参数，但错误码沿用了用户输入路径的
`path_escape`。

**影响**：排障方向错误（会去查前端入参，而真正问题是库里的脏数据）。

**修复**（`src/agent/tools/imaging_tools.py`）：
两处改为 `artifact_record_invalid`，消息明确写「登记路径非法（数据不一致）」。
`validate_imaging_input` 等**用户输入**路径仍保留 `path_escape`（语义正确）。

**验证**：R6-2 / R6-2b / R6-3。

---

## F-M3D-T01 M3-A 的 T1 断言与 R-4 新语义冲突（测试需适配）

**现象**：修完 R-4 后，M3-A 回归出现 `T1 票据生命周期 :: 正常消费 断言失败`。

**根因**：T1 的写法是

```python
a = issue(auth)
b = issue(auth)          # 同一确认点再签发
ok(consume(auth, a.token) is not None, "正常消费")   # ← a 已被 supersede
```

`b` 的签发让 `a` 失效，`a` 自然不能消费。这是**新语义的正确结果**。

**修复**（`m3_security/run_all.py`）：把第二张票改用另一个确认点
（`step_id="step-2"`），仍然验证「票据不可预测」（`a.token != b.token`），
不放宽任何安全要求。

---

## F-M3D-T02 M3-D 的 R6-6 因「无票」而假通过（测试缺陷，已修）

**现象**：R6-6 遍历 5 个非法导出名，逻辑是

```python
r = call("export_artifacts", {...})   # 未带票据
if not r.ok: continue                 # ← 因「无票」被拒也走了这条
check("非法导出名一律被拒", True)
```

无论参数是否合法，`export_artifacts` 都会因 `CONFIRMATION_REQUIRED` 而失败，
所以断言恒真——**这是假通过**。

**修复**：新增 `call_granted()` 助手带合法票据调用，并断言**具体错误码**
（`INVALID_DEST_NAME` 或参数模型层的 `INVALID_ARGUMENTS`），排除「无票」干扰。
真实结果：

```
../evil   → INVALID_DEST_NAME
a/b       → INVALID_DEST_NAME
.hidden   → INVALID_DEST_NAME
x*200     → INVALID_ARGUMENTS   （参数模型先拦长度）
with space→ INVALID_DEST_NAME
```

---

## F-M3D-T03 污染记录导致测试相互干扰（测试缺陷，已修）

**现象**：R6-6 / R6-7 全部返回 `ARTIFACT_RECORD_INVALID`，原因是 R6-2/3/5
插入的毒记录残留在库里——`export_artifacts` 遍历样本全部产物时会撞上它。

**根因**：测试之间没有隔离；这也顺带证明了一个产品行为：
**一条脏记录会让整个样本导出失败**（安全上正确，不导出未验证文件）。

**修复**：新增 `_clean_poison()`，每个污染用例后清理，并加断言
`R6-5b 污染记录已清理（测试之间隔离）`。

---

## R-5 多进程原子性：结论与限制

| 项 | 结论 |
|---|---|
| 同进程多线程并发消费同一票 | ✅ 恰好 1 次成功（`RLock` 保护，R5-1） |
| 另一进程消费本进程签发的票 | ✅ 失败（`_SERVER_SECRET` 进程级随机，R5-2） |
| 进程内账本单例 | ✅ 同一实例（R5-3） |
| 跨进程共享账本 | ❌ **不支持**。账本为进程内内存结构，不落盘 |

**结论**：单进程部署安全；**多 worker / 多实例部署下，票据无法跨进程共享**，
会出现「A 进程签发、B 进程拒绝」的问题。

**这不是本阶段的缺陷，而是架构限制**，已在 M6 方案中登记：
若未来采用多 worker，需把票据账本外置（Redis / SQLite with TTL），
且必须保留「一次性消费」的原子性（`UPDATE ... WHERE consumed=0` 的影响行数）。
当前部署为单进程 Flask，风险可控。

---

## 本轮变更清单

| 文件 | 变更 | 关联 |
|---|---|---|
| `src/agent/v5/authorization.py` | `issue()` 增加 supersede 逻辑 | F-M3D-01 |
| `src/agent/tools/imaging_tools.py` | 两处错误码改 `artifact_record_invalid` | F-M3D-03 |
| `m3_security/run_all.py` | T1 第二张票改用另一确认点 | F-M3D-T01 |
| `m3d_audit/run_all.py` | 新增 50 项 R-1~R-6 审计；修 3 处测试缺陷 | 本阶段 |
