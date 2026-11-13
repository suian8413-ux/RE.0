# 迁移风险登记表

**项目编号**：RE0-V5-MIGRATION-MASTER-001 / Phase M0
**文档编号**：M0-D06
**编制日期**：2026-11-08
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**来源**：计划书 §2.1/§5.3/§12 + `_source_audit/migration_m0/migration_risk_register.md`（26 项）+ `_source_audit/migration_m1_2/m1_2_security_gap_report.md`（26 项，含 P0×8）+ 本轮 M0 新增
**状态口径**：`OPEN` / `MITIGATED` / `ACCEPTED` / `CLOSED` / **`BLOCKED_BY_AUTHORIZATION`**

---

## 0. 分级与处置要求

| 级别 | 含义 | 处置要求 |
|---|---|---|
| **P0** | 已可被利用的安全缺陷，或使整个阶段无法验收的架构断裂 | **不得进入 M2 医学影像实施**，必须先有方案与授权 |
| **P1** | 导致功能验收失败、结果不可信、工期显著超支 | M1 必须给出处置方案 |
| **P2** | 影响体验或维护成本，不阻断阶段推进 | 可进 backlog |
| **P3** | 记录待办 | 无强制动作 |

所有 P0/P1 均附**源码证据位置**，不以推测填充。

---

## 1. ⚠️ 停止条件声明（计划书 §12.3 / §12.4）

> **用户已于 2026-11-08 裁定：P0 只登记上报、不越界修改；本轮仅推进不受影响的 M0。**

**触发条款**：

- §12.4「发现严重安全漏洞」→ 停止受影响的操作。
- §12.3「默认不得修改：`src/inference/predictor.py`、V4 旧三维前端、**V5 Agent 授权核心**、**Executor 安全机制**、**Tool Registry 权限机制**」。
- §12.3 末段「如果确实发现这些区域存在无法通过外围适配解决的问题：停止该项变更 → 提供源码证据 → 说明不修改会造成什么问题 → 提供最小变更方案 → **等待用户对该越界变更的单独授权**」。

**影响判定**：下节 8 项 P0 的修复方案（`_source_audit/migration_m1_2/m1_2_confirmation_architecture.md` D08）唯一汇合点是 **`ToolExecutor.execute`**，需改动 `executor_v5.py` / `registry.py` / `unified.py` / `app.py` 确认入口 —— 落在 §12.3 保护范围内。**本次「一次性授权」不覆盖该越界变更。**

**已采取的保护措施**：

1. 本轮全部操作在隔离 worktree `D:/RE.0_imaging_migration` / `feature/v5-imaging-migration` 内进行，**未触碰 `main`**。
2. 未修改任何源码、未连接生产 SQLite、未读写 `tasks.jsonl` / `plans/` / 正式 `output/`。
3. 已记录 5 个保护文件的 git blob 哈希（见 M0-D05 §6），供后续比对。
4. 主工作区 `docs/notes/v43_flask.log`（tracked modified）与全部未跟踪用户现场文件**原样保留**。

**建议方案（等待单独授权，不在本轮执行）**：按 D08「Grant HMAC 自包含 + `task_events` 账本」最小变更，在隔离 worktree 内先关闭 8 项 P0，再进入医学影像实施；或由用户明确指定「P0 保持 OPEN，M1/M2 仅在只读与前端范围内推进」的替代路径。

---

## 2. P0 —— 8 项（全部 `BLOCKED_BY_AUTHORIZATION`）

来源 `_source_audit/migration_m1_2/m1_2_security_gap_report.md` §1（P0 = A-1 A-2 A-4 A-5 B-1 B-2 B-3 B-7），证据等级均为 `CODE_CONFIRMED`。

| 编号 | 漏洞 | 源码证据 | 影响 | 处置（需单独授权） |
|---|---|---|---|---|
| **P0-01** (A-1) | `download-all-to-desktop` 任意写 | `src/server/app.py:1280-1308`，`sample_name` 同时拼入源与目标路径；`os.makedirs` + `shutil.copy2` 循环；仅 `isdir` 判断，`../..` 也是目录 | 无认证网络可达，任意目录枚举 + 任意位置建目录写文件 | S-P0-2b：`_safe_join` + 根约束 |
| **P0-02** (A-2) | `TaskService.start(confirm=True)` 由 HTTP 直接驱动 | `scripts/agent_pipeline.py:128-131` → `src/agent/runtime/service.py:147-152`；上游 `POST /agent/v3/chat` `confirm=true`（`app.py:426/442`） | 任务创建即 `RUNNING`，**完全绕过 `WAITING_FOR_CONFIRMATION`**；审计日志还会写成「创建时已确认」看似合法 | S-P0-7：`confirm=true` 改为 `find_waiting` |
| **P0-03** (A-4) | `_YES` 高频词充当授权凭据 | `src/agent/chat/agent.py:24` `_YES={"y","yes","是","好","可以","执行","确认","ok","嗯"}`、`:99-104` → `_execute_action(action, confirm=True)` | 用户单独回复「好」「可以」即可触发 `run_segmentation`（写文件、25s+）。精确判定：全串相等而非子串，可利用性低于表面，但设计错误成立 | S-P0-7：移除自然语言授权语义 |
| **P0-04** (A-5) | `step_id` 为 5 元素固定词表，可枚举 | `src/agent/v5/executor_v5.py:79` `confirm_step != step.step_id`；词表 `planner_v5.py:66,70,82,89,94,103`（`inspect/jaw/segment/qc/export`） | 不需读响应，5 次请求即可构造确认 | S-P0-7：票据绑定，禁用可枚举凭据 |
| **P0-05** (B-1) | `confirmation_token` 零生成 / 零校验 / 零消费 | 全仓仅 2 处：`src/agent/tools/protocol.py:160`（字段声明）、`src/agent/tools/unified.py:105`（原样透传） | 确认机制形同虚设；四个入口裸奔 | S-P0-7：Grant 统一签发与校验 |
| **P0-06** (B-2) | `executor_v5.py:109` 硬编码 `confirm=True` | 源码直接确认 | 执行器内部绕过确认判定 | S-P0-5/S-P0-7 |
| **P0-07** (B-3) | E2 `/api/tasks/<id>/confirm` 让 V5 任务被 V4 `execute_plan` 跑完 | `app.py:519`；`step.action` 是真实工具名（D-3 修正：确定会执行而非崩溃） | 跨体系确认路径可执行工具 | S-P0-7 |
| **P0-08** (B-7) | `download-to-desktop` 任意文件复制 | `src/server/app.py:1253-1267`；与 P0-01 是同模式两次复制粘贴（`:1267` vs `:1291/1296`） | 任意文件读 + 复制到桌面 | S-P0-2b：两条一起修 |

### 2.1 P0 放大链（M0 审计结论 R-01/R-02/R-03）

| 编号 | 组合缺陷 | 证据 |
|---|---|---|
| R-01 | 确认票据从未存在 + 四个入口（`/api/v5/chat` `action=confirm`、`/api/tasks/<id>/confirm`、`/agent/v3/chat` `confirm:true`、聊天回「是/确认/ok」） | `v5_agent_api.py:152`、`app.py:519`、`app.py:426`、`chat/agent.py:24` |
| R-02 | `_validate_input_path` 只校验「存在 + 后缀」，**无根目录约束**；对比 `_validate_sample_id`(`:217`) 与 `output_dir`(`:420-425`) 均有 `output_root` 限制 —— **不对称** | `src/agent/tools/project_tools.py:231-241`（本轮 `sed -n '225,245p'` 复核确认） |
| R-03 | V5 上传 `validation_status="not_validated"` 直达推理入口 | `src/server/v5_agent_api.py:261`（本轮复核确认） |

**叠加后果**：服务监听 `0.0.0.0:8000`（`run.py:200`、`app.py:1339`），认证面零（`grep before_request/Authorization/login_required` 零命中）→ **局域网内无认证即可触发工具执行，并让工具读取任意路径文件送入推理**。

> 单看任一项是「中」，三项叠加构成 P0。**按单项评分再汇总的风险评估方法在这里失效**（M0 审计「结论 5」）。

---

## 3. P1 —— 主要项（11 项）

| 编号 | 风险 | 证据 | 影响 | 处置 | 归属 |
|---|---|---|---|---|---|
| **P1-01** (R-04) | 三维能力集体缺席，医学功能「看不见结果」 | V5 前端零 three.js 运行时依赖；`workbench.html:183-196` 视口占位；`renderTeeth()` `:456-469` 硬编码 16 格全绿 | 分割真实执行、产物真实落盘，但界面显示不出一颗牙；V4 10 项成熟三维能力 V5 接入 **0 项** | M1 总闸：`M-B14 → M-B01 → M-B07` | M1 |
| **P1-02** (R-05) | 牙位图谱把「无病例」渲染成「全部检出」 | `workbench.html:456-469` `else d.className='tooth t-detected'`；页面加载即执行（`:497`） | 用户误以为系统已识别其病例；违反计划书 §3.4 原则 4「不允许前端自行伪造任务成功状态」 | 改空态或加显著「示意图」标注（< 10 行） | **M1 前** |
| **P1-03** (R-06) | 能力清单说「14 工具全部可用」，零探测 | `registry.py:55` `status: ToolStatus = AVAILABLE`；`grep -rn "status=ToolStatus" src/` = **0**（本轮复核） | 模型损坏/依赖缺失/GPU 不可用时仍报可用；违反 `capability_resolver.py` 自身 docstring | 实现 `probe()` 或注册时显式声明 | M3 |
| **P1-04** (R-07) | 双计划事实源导致状态漂移 | 内存 `context.current_plan`（`context.py`）vs DB `tasks.plan`（`agent_core.py:206`）双写 | V4 确认只更新 DB，V5 内存不动 → 用户再点确认重复执行 | D-2 裁定 `tasks.plan` 为唯一源 | M1 |
| **P1-05** (R-08) | 双状态通道 + 超时不匹配 | V5 无 SSE 端点 / `EventSource` = 0；2000ms 轮询；`DEFAULT_TIMEOUT=15000` vs 分割 25.2s；900s 工具 > SSE 600s deadline | 真实分割默认必失败 | D-1 单一通道 + 超时分层 | M1 |
| **P1-06** (R-09) | three.js 走 unpkg CDN | V4 前端外链；结项 §8 列为未完成项 | 离线白屏、版本漂移 | 固定 0.160.0 本地化 | M1 |
| **P1-07** (A-6) | `side_effects` 全仓零声明 | `grep -n "side_effects" project_tools.py` 零命中 | 统一授权内核不能依赖该字段；门禁退化为只看 `requires_confirmation`（仅 2 个工具） | 补声明或改用 `tags`/白名单 | M3 |
| **P1-08** (A-7) | `tags=["write"]` 与 `requires_confirmation=False` 自相矛盾 | `project_tools.py:192-202`：`prepare_report`/`export_report` 标 write 但无需确认 | 写文件操作不在门禁内 | 统一声明 | M3 |
| **P1-09** (A-9) | V5 上传 `not_validated` 硬编码为唯一取值 | `v5_agent_api.py:261-262`；200MB 上限只限字节不限面片数 | 数千万零面积三角面 STL 可通过全部检查并落盘，工具执行时耗尽内存/CPU | 复用 `save_uploaded_file` | M2 |
| **P1-10** (A-10) | `_resolve_input` 连 `..` 都不拦 | `skills/base.py:119` 绝对路径放行；相对路径不 `resolve` | 路径穿越 | 路径策略统一 | M2 |
| **P1-11** (C-11) | **统一业务对象缺 3 实体** | 本轮实测仅 5 张表；无 `class Artifact` / `class QCReport` / `ToolCall` | 违反计划书 §3.4 原则 3/5/6（产物无业务记录、记录无文件校验、双事实源） | M2 最小适配补 `artifacts` 元数据登记 | M2 |

---

## 4. 本轮 M0 新增风险（计划书自身执行层）

| 编号 | 风险 | 级别 | 证据 | 处置 |
|---|---|---|---|---|
| **M0-N01** | **阶段编号冲突**：已有 47 份文档用 `M0/M1/M1.1/M1.2/M2`（M2 = 安全修复+实施），本计划书用 `M0–M5`（M2 = 医学影像核心迁移） | **P1** | `_source_audit/migration_m1_2/m1_2_final_report.md` 状态「停止于用户授权门禁，未进入 M2」；`m2_authorization_request.md` 申请 `D:/RE.0_m2_impl` + `feature/v5-m2-medical` | 本轮已在 `migration_execution_plan.md` §1 建立**显式编号对齐表**；用户裁定采用新 worktree `D:/RE.0_imaging_migration` + `feature/v5-imaging-migration`，旧链路保持只读证据，不并行开工 | 已缓解 |
| **M0-N02** | **已有 47 份文档 `RUNTIME_CONFIRMED = 0`** | **P1** | `m1_2_final_report.md §4.1`：`CODE_CONFIRMED` ≈186 项(91%)、`STATICALLY_INFERRED` ≈16(8%)、`RUNTIME_CONFIRMED` **0 项(0%)** | 所有结论标为静态审计；M2/M5 须在隔离环境重新取得运行时证据，不得把静态推导当验收结果 | 已登记 |
| **M0-N03** | **44 项待裁定决策**未闭环 | **P1** | `m1_2_decision_register.md`：A 组 9 / B 组 30 / 暂缓 5；A-1 `tasks.jsonl` 停写、A-4 `S-P0-0` 纯重构、A-9 批量下载修复范围 | 归入 M1/M2 门禁；本轮不擅自裁定（涉及生产数据语义与保护范围） | OPEN |
| **M0-N04** | **V4 路由数字 25 被四代文档沿用** | P2 | 本轮实测 24（`static_folder=None`）；M0 清单 R11/R25 重复 | 已在 M0-D01/M0-D04 纠正并声明「一律采用 24」 | **CLOSED** |
| **M0-N05** | 用户现场文件保护 | P1 | `docs/notes/v43_flask.log`(M)、`.workbuddy/memory/*.md`、8 份 v431 日志、`docs/companion/`、`research/agent_upgrade_v5/` 约 30 个未跟踪目录；另有 **5 个已存在 worktree** | 已识别并原样保留；本轮未执行 `reset --hard` / `clean -fd` / 任何删除 | 已缓解 |
| **M0-N06** | 隔离 worktree 的 venv 回落与 `RE0_OUTPUT_DIR` 覆盖不全 | P1 | `run.py:_project_venv_python()` 回落 `D:\RE.0\.venv`；`m1_2_isolated_environment_plan.md` D20 标「缺 2 项材料」 | M2 启动前产出隔离证明（独立库/独立输出/独立样本/独立端口） | OPEN |
| **M0-N07** | `ToolSpec` 契约缺 `tool_id` / `output_schema` | P2 | `registry.py:43-58`（本轮实测） | M3 门禁裁定补字段（触及保护范围）或声明偏离 | OPEN |
| **M0-N08** | 真实 GPU 分割端到端未验证 | P1 | `autonomous_execution_status.md` 标 `UNVERIFIED`；仓库无 CBCT，测试样本为三角网格 | M2 用隔离样本真实跑；不可用时如实 `NOT_EVALUATED`，**不得 Mock** | OPEN |
| **M0-N09** | 21 个实施 Step 尚未获得执行授权 | P1 | `m1_2_implementation_plan.md` D19（21 Step × 15 字段，106 条断言） | 归入 M1/M2 门禁；本轮未执行任何 Step | OPEN |

---

## 5. 明确不修 / 范围外（需用户知悉）

| 项 | 为何不修 | 依据 |
|---|---|---|
| 无认证 → 本机未授权用户可访问 | **票据机制不能替代身份认证** | `m1_2_final_report.md §2.5`、D08 §6 |
| Grant 无法防「攻击者自建任务自确认」 | 无认证前提下的固有限制 | D08 §7 R-2 |
| 取消粒度只能到步骤之间（分割同步阻塞 15 分钟） | 复杂度高 | D14 §4.2 |
| 单 worker 全局串行 / GPU 争用 | 多 worker 会更慢 | D14 §6 |
| `INTERRUPTED` 无续跑入口 | M2 时间不够 | D18 A-6 |
| 手动精修 6 项、身份认证、患者档案、Character System / 桌宠 | **V4 从未具备或计划书 §2.3 明确排除** | M0-D01 §4、计划书 §2.3 |

---

## 6. 风险与阶段门禁对应

| 阶段 | 必须关闭 / 裁定的风险 | 当前状态 |
|---|---|---|
| **M0（本轮）** | Gate 0 基线、功能/API/依赖映射、风险登记、无伪装 | ✅ 完成（见 `m0_acceptance_report.md`） |
| **M1** | P1-01/02/04/05/06（三维总闸、假数据、双事实源、单一通道、CDN）、D-1~D-6 裁定 | ⏸ 待推进 |
| **M2** | **8 项 P0 全部** + P1-09/10/11 + M0-N06/N08；隔离证明 | 🔴 **BLOCKED_BY_AUTHORIZATION** |
| **M3** | P1-03/07/08 + M0-N07；ToolSpec 契约与权限映射 | ⏸ 待推进 |
| **M4** | 刷新恢复、任务/产物联动、长任务状态一致性 | ⏸ 待推进 |
| **M5** | M0-N02（运行时证据）、可靠性测试、对抗审查 | ⏸ 待推进 |

---

## 7. 状态汇总

| 级别 | 数量 | OPEN / 阻断 | CLOSED |
|---|---:|---:|---:|
| P0 | **8** | 8（`BLOCKED_BY_AUTHORIZATION`） | 0 |
| P1 | 11（主项）+ 6（M0 新增） | 17 | 0 |
| P2 | 5（安全报告）+ 2（M0 新增） | 6 | 1 |
| P3 | 1 | 1 | 0 |
| 待验证 / 修正项 | 2 + 4（C 类纠错） | 2 | — |

> **P0/P1 均未关闭，这是诚实状态，不是遗漏。** 计划书 §16 要求「所有 P0/P1 阻断问题关闭」才能宣布迁移完成；本阶段为 M0，远未到该判定点。

---

**结论**：计划书 §12.4「发现严重安全漏洞」的停止条件**已触发并已上报**。8 项 P0 有 `CODE_CONFIRMED` 级源码证据、明确影响与最小变更方案，但修复触及 §12.3 保护的 Executor / Tool Registry 授权核心，**需用户单独授权**。本轮遵守「不要因为一个局部问题而放弃其他安全且独立的工作」，完成了不受该阻断影响的 M0 全部交付物。
