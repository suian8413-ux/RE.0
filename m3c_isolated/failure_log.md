# M3-C 失败与缺陷记录（failure_log）

范围：M3-C（Agent 完整调用链）执行期间真实出现的问题。
原则：**只记录真实发生过的失败**，包含根因、修复方式与回归证据；
测试自身写错的预期同样记录（不得把「改断言」伪装成「已修复」）。

基线：`5851eb5`（M3-B 提交）→ 本轮修复后待提交
隔离区：`m3c_isolated/`（不触生产库、不触真实病例）

---

## F-M3C-01 会话标识缺失时抛未捕获异常（P0）

**现象**：`V5Agent.handle()` 在调用方未传 `session_id` 时，签发票据阶段抛出
`GrantError: conversation_id 必须由服务端提供且非空`，异常一路冒到调用栈顶。

**根因**：`handle()` / `replan_and_execute()` 的 `session_id` 默认值为 `""`，
未回落到 `WorkspaceContext.conversation_id`；`authorization.issue()` 对空会话
严格校验并抛异常，而 Agent 层没有兜住。

**影响**：任何未显式传会话的调用（脚本、CLI、测试、某些内部路径）在触发
「需要确认」时会得到 500 级异常，而不是结构化的拒绝答复。

**修复**（`src/agent/v5/agent_core.py`）：
1. 三处入口统一 `session_id = session_id or context.conversation_id or ""`；
2. 抽出 `_await_confirmation()`，对 `GrantError` 捕获后返回
   `authorization_denied` 结构化答复（说明「未执行」），不再抛异常。

**证据**：`m3c_isolated/logs/tests.log` S3-7 / S3b-4（均正常签发）。

---

## F-M3C-02 伪造票据把计划步骤钉成 failed，形成确认流程拒绝服务（P0）

**现象**：对等待确认的计划出示伪造票据后：
1. 返回 `task_result`（而非拒绝语义）；
2. 步骤状态被置为 `failed`；
3. 之后**合法用户持真票确认时被拒**——「未找到唯一的等待确认步骤」。

**根因**：`V5Executor.execute()` 把所有 `verdict.ok == False` 一律按
「任务失败」处理（`step.status = "failed"` + `report.status = "failed"`）。
但票据校验失败意味着**工具根本没有执行**，属于「授权未通过」，不是任务失败。

**影响**：一次错误/过期/攻击性的票据请求即可永久破坏该计划，合法用户被锁死。
属可用性安全问题（低门槛 DoS）。

**修复**（`src/agent/v5/executor_v5.py`）：
新增分支——当 `error_code` 为 `confirmation_required` / `authorization_denied`
时：步骤回到 `needs_confirmation`、报告转 `waiting_confirmation`、写入
`failures[].authorization = true` 保留证据，**不推进不破坏**。
注意 `ToolCallResult.error_code` 是**大写**协议值，比较前统一 `.lower()`。

**证据**：`m3c_isolated/logs/tests.log` S7-4 / S7-5 / S7-6 / S7-7。

---

## F-M3C-03 多确认计划永远无法推进（P0）

**现象**：分割链（`segment` → `collect` 两次确认）首次确认必然失败：
「未找到唯一的等待确认步骤，票据绑定不明确」。

**根因**：`_prepare_grants()` 假设「全局只有一个 needs_confirmation 步骤」
（`len(waiting) != 1` 直接返回空授权）。M3-C 引入 collect 步骤后，计划里
同时存在两个待确认步骤，该假设失效。

**修复**：
1. `GrantAuthority.inspect(token)`：新增**只读**查询（不消费、不改状态、
   不写审计、只返回 `public_view`），用于取得票据自身绑定的 `step_id`；
2. `_prepare_grants()` 改为「以票据绑定为准 + 校验该步骤确在待确认列表」，
   不再要求全局唯一；
3. `confirm_and_continue()` 在「票有效但前序步骤未确认」时按执行顺序推进到
   下一个确认点并签发新票（`waiting_confirmation`），而不是报 `authorization_denied`。

**证据**：`m3c_isolated/logs/tests.log` S3b-1 ~ S3b-6。

---

## F-M3C-04 「这个文件能用吗」不识别为输入校验（P2）

**现象**：上传文件后说「这个文件能用吗」，返回澄清而非校验。

**根因**：`_VALIDATE_PAT` 只覆盖「能不能用 / 是否可用」，未覆盖「能用吗 / 可用吗」。

**修复**：正则补充 `能用吗|可用吗|可以用吗|能否使用|合不合格|能不能读`。

**证据**：S1-3 / S1-4 / S1-5。

---

## F-M3C-05 「属于上颌还是下颌」不识别为颌位判断（P2）

**现象**：连续对话中「那它属于上颌还是下颌」返回澄清。

**根因**：`_JAW_PAT` 只认「判断/识别/分类」。

**修复**：补充 `(属于|哪个|哪种|还是).*(上颌|下颌)` 与
`(上颌|下颌).*(还是|属于|哪个|吗)`；
同时增加排除——若同时命中分割请求动词（如「用 cut 模式分割，这是下颌」），
优先走分割（那是在给参数，不是要单独判断颌位）。

**证据**：S2-6、S4-2。

---

## F-M3C-06 查询病例牙数被复述为「分割出 N 颗牙」（P1，虚构结果）

**现象**：执行 `get_sample_info`（只读查询已有病例）后，摘要输出
「分割出 2 颗牙」——把「查询」说成「新分割」。

**根因**：`_evaluate()` 给 `get_sample_info` 用了与 `run_segmentation`
相同的 `tooth_count` 键，`_summarize()` 按 key 判定语义，导致误判。

**修复**：`get_sample_info` 的摘要键改为 `sample_teeth`，`_summarize()`
新增分支输出「病例含 N 颗牙」（与「分割出 N 颗牙」区分）。

**证据**：S8 场景重规划输出的摘要文案（不再出现「分割出」）。

---

## F-M3C-07 QC 未通过时失败原因为 `None`（P1，反馈不完整）

**现象**：`run_quality_control` 返回 FAIL 时，摘要为「QC 未通过：None」。

**根因**：`_evaluate()` 取 `data.get("failures")`，但 `run_full_qc()`
返回结构与字段是 `reports[].checks[].{name,status,detail}`，没有 `failures` 键。

**修复**：从四类报告里筛选 `status == "FAIL"` 的检查项，拼成
`qc_type/check_name：detail`（最多 4 条）；无明细时明确写
「四类 QC 报告未给出失败明细」，不静默。

**证据**：S10-9 / S10-10（真实输出
`QC 未通过（FAIL）：output/agent/renders/：缺失`）。

---

## F-M3C-08 重规划只改目标文案、不修改执行参数（P1）

**现象**：`replan_and_execute(new_goal="用 no_cut 模式分割这个文件")` 之后，
`segment.args.mode` 仍是 `cut`——用户改的参数没有生效。

**根因**：`V5Planner.replan()` 只替换 `goal` 文本并保留原步骤 `args`。

**影响**：用户以为改了模式，实际按旧参数执行（若继续确认会产出错误结果）。

**修复**：`replan()` 在有 `new_goal` 且能重新分类出**同一意图**时，用新意图
重建计划（参数按新文本真实解析），再把「`action` 与 `args` 完全一致且已成功」
的步骤状态并回（不重复已完成动作）。分类失败或参数不足时退回原保留逻辑。

**证据**：S8-2 / S8-4（`cut` → `no_cut`）、S8-5（版本 1 → 2）。

---

## F-M3C-09 重规划后拿不到新票据，用户卡在确认死角（P1）

**现象**：重规划使旧票据被 `revoke_plan()` 失效后，`replan_and_execute()`
仍直接返回 `task_result`，用户看到「需要确认票据」的失败消息，且没有新票可用。

**修复**：`replan_and_execute()` 在 `report.status == "waiting_confirmation"`
时走统一的 `_await_confirmation()` 签发绑定**新计划/新版本**的票据。

**证据**：S8-3 / S8-6（重规划后重新进入待确认并拿到票）、S8-7（旧票被拒）。

---

## F-M3C-10 同一秒内重复导出误报失败（P2）

**现象**：连续两次「导出 m3c_ok 的产物」，第二次失败：
`export_exists 导出文件已存在，拒绝覆盖 artifacts_20261108_123057.zip`。

**根因**：自动命名用秒级时间戳 `artifacts_%Y%m%d_%H%M%S`，同秒内重复导出撞名；
覆盖保护（正确行为）直接报错。

**修复**（`src/agent/tools/imaging_tools.py`）：
- 用户**显式指定** `dest_name` 时仍严格拒绝覆盖（尊重用户意图）；
- 自动命名冲突时自增序号 `_2`、`_3`…（上限 99），既不覆盖已有文件，
  也不让一次正常请求白跑。导出本身声明为 `non_idempotent`，产生新文件是正确语义。

**证据**：S7-7（同秒第二次导出成功）。

---

## F-M3C-11 「收集…分割结果」被判为查询而非登记（P2）

**现象**：「收集 m3c_broken 的分割结果」被分类为 `imaging_result`
（走 manifest + artifacts 只读查询），而用户意图是登记产物。

**根因**：缺少 collect 动作的意图；`_RESULT_PAT` 抢占了「分割结果」。

**修复**：新增 `COLLECT` 意图与 `_COLLECT_PAT`（收集/登记/采集/归档 + 结果/产物/分割），
置于 `_ARTIFACT_PAT` / `_RESULT_PAT` 之前；`Intent.is_task` 加入 `COLLECT`；
`V5Planner` 新增 COLLECT 分支（单步 `collect_imaging_result`，需确认）。

**证据**：S10-1 / S10-2。

---

## F-M3C-12 「导出不存在的病例」提示不精确（P3）

**现象**：「导出 nope_999 的产物」返回「信息不足：sample_id 或输入文件」，
用户会误以为自己没给名字。

**修复**：新增 `_suspected_sample_hint()`——文本里像病例名但 `output/` 下不存在时，
明确回「未找到病例 nope_999（output/ 下没有该目录）」。

**证据**：S5-5 / S5-6。

---

## F-M3C-13 用户显式点名的病例未进入上下文（P2）

**现象**：先「查看分割结果 m3c_ok」成功，再只说「查看分割结果」→ 被拒
（`plan_rejected`），上下文没有记住刚操作过的病例。

**根因**：`context.sample_id` 只在 `run_segmentation` 成功时由
`_sync_context_sample()` 写入，只读查询不写。

**修复**：`handle()` 在任务分支入口，若 `intent.sample_id` 非空则写入
`context.sample_id`（用户显式声明的关注对象，属于确定性事实，非猜测）。

**证据**：C-11。

---

## 测试自身的预期错误（同样记录，不含糊）

### F-M3C-T01 断言把权限枚举写成小写（测试错）

`S6-3` 用 `spec.permission.value == "safe_action"`，实际枚举值是
`"SAFE_ACTION"`。修复：断言改 `.lower()` 比较，**不放宽**原有安全要求。

### F-M3C-T02 断言语义混淆「关注样本」与「产物登记」（测试错）

`S10-6` 原断言要求失败后 `context.sample_id is None`。但修复 F-M3C-13 后，
用户显式点名的样本会被记录——这是**便于重试**的合理行为，与「虚构成功」无关。

真正要防的是「失败样本被登记成已有产物」。修复：拆成两条断言——
`S10-6` 校验关注样本被记住（可追溯），
`S10-7` 校验 `context.artifacts` **不含**该样本（没有伪造产物）。
安全强度不变，语义更准确。

---

## F-M3C-14 伪造票据的尝试不进审计日志（P1，审计缺口）

**现象**：`confirm_and_continue(token="forged")` 被正确拒绝，但
`authority.audit_log()` 里只有 `issue` 与 `consume`，**没有任何 reject 记录**。

**根因**：票据在 `_prepare_grants()` 阶段就被 `inspect()` 判定无效并提前返回，
根本走不到 `ToolExecutor → consume()`。而 `inspect()` 被刻意设计为「不消费、
不改状态、不写审计」（避免只读查询污染日志），于是攻击尝试完全不留痕。

**影响**：安全审计看不到「有人在猜/伪造票据」，事后无法回溯。

**修复**：
1. `GrantAuthority.reject(token, reason)`：新增审计写入方法（不消费、不改状态，
   票据只记前 6 位）；
2. `_prepare_grants()` 在两处失败点显式调用：
   - 票据无效/过期/已消费 → `unbindable:unknown_expired_or_consumed`
   - 绑定步骤不在待确认列表 → `unbindable:step_not_waiting:<step_id>`

**证据**：S7-4b / S7-4c；真实日志：

```
issue   | qmGqlO | plan=... v1 step=export_artifacts tool=export_artifacts
reject  | bad-to | unbindable:unknown_expired_or_consumed
consume | qmGqlO | plan=... step=export_artifacts tool=export_artifacts
reject  | qmGqlO | unbindable:unknown_expired_or_consumed
```

---

## 本轮未修但已登记的风险

| 编号 | 内容 | 等级 | 处理计划 |
|---|---|---|---|
| R-M3C-01 | 规划期生成 `output_dir`，同一秒内两次规划会得到同名目录；先规划 A 再规划 B 可能指向同一目录（未执行时目录未创建） | 中 | M4 引入样本号分配器；执行前二次校验目录归属 |
| R-M3C-02 | `run_segmentation` 的真实长时执行（900s）未在 M3-C 覆盖：本阶段只验证「票据放行后确实进入工具执行」，不验证分割算法 | 中 | M5-A/M5-B 用真实牙颌样本验证 |
| R-M3C-03 | V4 14 个工具仍无 `idempotency` 声明（沿用 M3-B 的 R-M3B-06） | 中 | M6 统一补齐 |
| R-M3B-09 | `project_tools._validate_input_path()` 不校验路径在项目根内（可读任意 `.obj/.stl/.ply`） | 中高 | M6 与路径隔离统一整改 |
