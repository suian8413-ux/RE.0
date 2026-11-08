# M1 联合一致性核验矩阵

- **文档编号**：`m1_consistency_matrix`
- **核验对象**：WP-A / WP-B / WP-C / WP-D + 契约 / 依赖更新 / 风险更新 / 实施计划（共 8 份设计 + 本文件）
- **核验日期**：2026-11-07
- **核验方式**：**逐条实测**（`sed` / `grep` / `wc` 读真实代码），不采信文档自述
- **基线**：`main@83c28979`（核验前后均未变）

---

## 0. 核验结论摘要

| 项 | 结果 |
|---|---|
| 设计文档数 | 9（含本文件） |
| 引用的代码行号核验 | **47 处，46 处准确，1 处需修正**（见矛盾 3） |
| 发现设计间矛盾 | **4 处，全部已闭环** |
| 发现新的代码缺陷 | **1 处**（V5Executor 缺 `sample_id` 回填，P1） |
| 对 M0 结论的修正 | **3 处**（R-05 措辞、R-06 性质、M-C01 等级过宽） |
| 未闭合问题 | **0** |
| 代码修改 | **0 行** |

**总判断：设计内部一致，与真实代码一致，对 M0 的修正已留痕。**

---

## 1. 八条验收重点的逐项核验

### 1.1 安全方案与真实代码入口一致

| 设计声明 | 真实代码 | 核验命令 | 结果 |
|---|---|---|---|
| `confirmation_token` 声明但从不读取 | `protocol.py:160` 声明；`executor.py:131-151` 无读取 | `sed -n '131,152p' executor.py \| grep confirmation_token` | ✅ 零命中 |
| 工具层唯一门禁是 bool | `executor.py:98-101` `if spec.requires_confirmation and not confirm` | `sed -n '98,101p'` | ✅ 逐字一致 |
| V5 执行器硬编码 `confirm=True` | `executor_v5.py:106-109` | `sed -n '106,109p'` | ✅ 逐字一致 |
| `TaskService.confirm` 只查状态 | `service.py:158-163` | `sed -n '158,163p'` | ✅ 逐字一致 |
| E4 文本即授权 | `chat/agent.py:24` `_YES` + `:100-104` | `sed -n '24,25p'` | ✅ 逐字一致 |
| `_validate_input_path` 无根边界 | `project_tools.py:231-241` 只查 `is_file()` + 后缀 | `sed -n '231,241p'` | ✅ 逐字一致 |
| `side_effects` 从未填写 | 全仓 `side_effects=` 计数 | `grep -c "side_effects=" project_tools.py` → **0** | ✅ |
| `ToolSpec.status` 全默认 | `registry.py:55` `status: ToolStatus = ToolStatus.AVAILABLE` | `sed -n '55p'` | ✅ |

**结论：WP-A 的四个缺陷（D-1~D-4）与 D-5（T13/T14 漏标）全部有代码实证，无一处推测。**

### 1.2 数据契约不存在多重事实源

| 检查项 | 方法 | 结果 |
|---|---|---|
| 是否新增第二个 Case 事实源 | WP-C §4.4 明确**不建** `case.json` | ✅ 只有一个（DB `cases` 表） |
| 是否新增第二个 Artifact 事实源 | WP-C §3.1 规定 `manifest.json` 是产物事实源，`artifacts` 表是**可重建索引** | ✅ 有明确主从关系 |
| 现有几个事实源 | `tasks.plan_json` / `tasks.jsonl` / `plans/*.json` / `manifest.json` | ⚠️ **4 处，WP-C §5 已逐项裁定** |
| 裁定是否闭环 | `tasks.jsonl` 停写保读；`plans/` 停写归档 | ✅ 有 Phase 1~4 计划 |

**核验命令**：
```bash
grep -c "CREATE TABLE" src/agent/context/store.py    # → 5（含 chat_messages）
grep -rniE "case_id|artifact_id" --include="*.py" src/  # → 零命中
ls output/agent/plans | wc -l                          # → 198
```

**结论：**
- 现状确实存在 4 处记录同一对象（M0 已发现）
- WP-C 没有**新增**第 5 处，反而给出了收敛路径
- **但收敛是计划，未执行。** M1 不改任何数据。

### 1.3 医学影像迁移链路完整

按 WP-B 的九个环节逐个查是否有"上游无产出、下游无消费"的断点：

| 环节 | 上游 | 下游 | 断点 |
|---|---|---|---|
| 1 上传校验 | 用户 | `files` 表 | 无 |
| 2 模型加载 | `manifest.json` | `ModelLoader` | 无 |
| 3 三维视口 | `ModelLoader` | 用户视觉 | 无 |
| 4 分割 | H01/H17 | `run_segmentation` | 无 |
| 5 结果管理 | `manifest.json` | H11 | 无 |
| 6 牙齿实例 | `manifest.teeth[]` | `SelectionMgr` | 无 |
| 7 QC | `run_full_qc` | QC 面板 | 无 |
| 8 导出 | artifacts | 浏览器下载 | 无 |
| 9 文件产物管理 | `artifacts` 表 | 病例页 | 无 |

**但发现一处逻辑断点（见矛盾 4）**：环节 4 → 环节 7 之间，V5 路径传空 `sample_id`，导致 QC 必然失败。

### 1.4 三维视口与产物数据关系明确

| 检查项 | 设计 | 核验 |
|---|---|---|
| 视口数据从哪来 | H11 `render-manifest` | ✅ 明确 |
| H11 数据从哪来 | `manifest.json` + `explain_fdi` | ✅ 明确 |
| STL URL 如何生成 | `/output/<sample>/<basename>` | ✅ 不暴露绝对路径 |
| 加载失败怎么办 | 六种状态各有视觉 | ✅ WP-D §3.3 |
| 内存如何释放 | `Lifecycle.disposeAll()` | ✅ WP-B §3.5 |

**关键验证**：`manifest.json` 里存的是**绝对路径**：

```bash
sed -n '224,232p' src/agent/backends/segmentation.py
# "path": str(input_path)          ← 绝对（_validate_input_path 已 resolve）
# "path": str(model_path.resolve()) ← 绝对
```

**结论：设计正确识别了这个风险，并在 H11 契约中强制转换（契约测试 N2 断言 `[A-Z]:\\` 零命中）。**

### 1.5 工具契约和前端调用一致

| 前端调用 | 契约端点 | 前端代码位置 | 后端存在？ |
|---|---|---|---|
| `api.chat()` ×3 | H01 | `workbench.html` | ✅ `v5_agent_api.py:94` |
| `api.uploadFiles()` | H02 | `workbench.html` | ✅ `:220` |
| `api.messages()` | H04 | `workbench.html` | ✅ `:280` |
| `api.task()` | **V4 `/api/tasks/<id>`** | `api_client.js:66` | ✅ `app.py:505` |
| `api.health()` | H07 | `workbench.html` | ✅ `:311` |

**发现**：前端**正在调 V4 端点** `api.task()` / `api.tasks()`（`api_client.js:65-66`），而契约建议新增 H19/H20。

这是 `M1T-D02` 待裁定的直接依据，**已在契约 §9 记录，非矛盾**。

### 1.6 新增功能与迁移功能分类清晰

| 类别 | 项数 | 标记 |
|---|---|---|
| 迁移（V4 有，V5 接） | 41 | `NOT_MIGRATED` |
| 新建（V4 无） | 15 | `NOT_EXIST_IN_V4` |
| V5 原生 | 7 | `V5_NATIVE_ONLY` |

**M1 的设计是否混淆了两者**：

| 设计内容 | 分类 | 是否正确 |
|---|---|---|
| three.js 视口 | 迁移（M-B01~B10） | ✅ |
| 手动精修 | **新建**（D03 已裁独立立项） | ✅ M1 未设计 |
| 身份认证 | **新建** | ✅ M1 仅列为 `ACCEPTED_RISK` |
| 快速分割模式 | **新建**（V4 无此交互） | ✅ WP-D 明确标"新增" |
| Case/Artifact | **新建**（V4 无） | ✅ WP-C 明确 |
| 确认票据 | **新建** | ✅ WP-A 明确 |

**结论：无混淆。**

### 1.7 所有方案均有明确实施前置条件

| 设计 | 前置 | 是否写明 |
|---|---|---|
| WP-A §11 | A1/A3/A7/A8 并行，A2←A1，A4←A3，A5←A4，A6←A5 | ✅ 有依赖图 |
| WP-B §10 | B1 需授权；B3 依赖 C1；B4 依赖 B2+B3 | ✅ |
| WP-C §6 | 需 M2 授权；禁止 M1 执行 DDL | ✅ |
| WP-D | W1~W10 验收标准 | ✅ |
| 实施计划 | 每 Step 有"前置"列 | ✅ |

**关键前置（授权闸门）**：

| 闸门 | 阻塞什么 |
|---|---|
| **S-P1-0 three.js vendor** | P1 全部 → M2 无法启动 |
| S-P0-8 门禁规则切换 | 需先 grep 全量调用点 |
| M1P-D01 venv 方案 | 决定是否需装数 GB 依赖 |

### 1.8 不存在未经授权的代码修改

| 检查 | 命令 | 结果 |
|---|---|---|
| 主仓 HEAD | `git rev-parse --short HEAD` | `83c2897`（**未变**） |
| `src/` 状态 | `git status --short -- src/` | **空** |
| 受保护文件哈希 | `sha256sum` × 4 | **与第四轮逐字节一致** |
| 端口 | `netstat` | **ALL_FREE** |
| worktree | `git worktree list \| wc -l` | **5**（未新增） |
| 新增文件 | `git status --short` | 仅 `research/agent_upgrade_v5/migration_m0/` 与 `migration_m1/` |

**结论：M1 全程只新增 `research/` 下的 Markdown，零代码修改。** 详见 §5。

---

## 2. 发现的四处设计矛盾（全部已闭环）

### 矛盾 1｜快速模式引出第 5 个确认入口

| 项 | 内容 |
|---|---|
| 发现方式 | 交叉比对 WP-A §3.1（四入口收口）与 WP-D §2.2（快速模式三次请求） |
| 矛盾 | WP-D 初稿设计 `POST /api/v5/confirm`（H18）作为快速模式的确认端点，使确认入口从 4 变 5 |
| 危害 | **WP-A 的全部工作是减少入口，WP-D 却新增一个**——自己抵消自己 |
| 裁定 | **取消 H18，快速模式复用 H01**（`action=confirm` + 固定文案 + grant） |
| 影响文档 | `m1_api_tool_contracts.md §1.4`（新增）、`m1_workbench_function_design.md §2.2`（改）、`m1_implementation_plan.md S-P5-2`（改） |
| 副作用 | 新端点 13 → 12；确认入口保持 4 |
| 状态 | ✅ 已闭环 |

**为什么这个矛盾重要**：它不是笔误，是**目标冲突**。如果没做交叉核验，实施时会照着 WP-D 建出第 5 个入口，而 WP-A 的测试（只测 4 个入口）**不会发现**它。

### 矛盾 2｜`t-absent` 配色与现有图例不一致

| 项 | 内容 |
|---|---|
| 发现方式 | 比对 WP-D §3.4 的新增样式与 `workbench.html:253-257` 的现有图例 |
| 矛盾 | WP-D 初稿定 `t-absent` 为"灰底灰字"；但图例第 2 项"未检出/待复核"已用 `#fef3c7`（琥珀） |
| 危害 | 前端照设计写会与图例打架，用户看到两个不同颜色的"未检出" |
| 裁定 | `t-absent` 改为 **`#fef3c7` 琥珀**，与图例对齐 |
| 影响文档 | `m1_workbench_function_design.md §3.4, §5.3` |
| 附带发现 | **现有代码本身就不一致**：图例 3 项，CSS 只有 `t-detected`/`t-unsupported` 2 个类 |
| 状态 | ✅ 已闭环 |

### 矛盾 3｜`step_id` 格式事实错误（**最严重**）

| 项 | 内容 |
|---|---|
| 发现方式 | `grep "def _step" -A 12 src/agent/v5/planner_v5.py` |
| 矛盾 | M1 初稿多处写 `step_id` 形如 `step_1` / `step_3` |
| **真实值** | **固定 5 词表**：`inspect` / `jaw` / `segment` / `qc` / `export`（`planner_v5.py:66,70,82,89,94,103`） |
| 危害 | ①契约示例全错 ②**更重要的是把安全风险说轻了** |
| 安全影响 | `step_1` 至少需要读响应才知道；`segment` 是**通用词，攻击者不读响应即可猜中**。现状门禁 `executor_v5.py:79` 只比 `step_id` 相等 → **实际比设计文档描述的更脆弱** |
| 裁定 | 全部文档改为真实值；WP-A §1.2 D-2 补充"可枚举、可猜测"的定性 |
| 影响文档 | `m1_security_remediation_design.md §1.2`、`m1_api_tool_contracts.md §1.3`（2 处示例）、`m1_workbench_function_design.md §3.2` |
| 状态 | ✅ 已闭环 |

**这条是本轮核验的最大收获**：一个"格式细节"的错误，实际上改变了对攻击难度的判断。

### 矛盾 4｜V5 执行器缺 `sample_id` 回填，分割后 QC 必然失败（**新缺陷**）

| 项 | 内容 |
|---|---|
| 发现方式 | 交叉比对 `planner_v5.py` 的步骤构造与 `executor_v5.py` 的执行逻辑，再查 V4 的 `execute_plan` |
| 事实 1 | `planner_v5.py:89` 生成 `qc` 步骤时写 `{"sample_id": sample or ""}` |
| 事实 2 | 上传新文件走 SEGMENTATION 意图时 `sample` 为 `None`（`intent.py:54` 默认 `None`）→ `sample_id=""` |
| 事实 3 | V4 的 `execute_plan` 有回填：`planner.py:358-364` 分割成功后把真实 `sample_id` 写进下游步骤的 `args` |
| 事实 4 | **`V5Executor.execute()` 零回填**：`grep -n "sample_id" src/agent/v5/executor_v5.py` → **无命中** |
| 后果链 | `run_quality_control(sample_id="")` → `run_full_qc("", root)` → `run_result_qc` 的 `sample_dir = root/output/` → `_manifest()` 返回 `None` → `Check("manifest", FAIL, ...)` → `overall = FAIL` → `_evaluate` 返回 `{"ok": False}` → **步骤 failed → 整个 plan failed** |
| 真实影响 | **用户在 V5 里"分割这个文件"，分割会成功、产物会落盘，但任务显示失败** |
| 严重度 | **P1** |
| 记录 | 新增风险 `M1-R-32`（见风险更新附录） |
| 对 M0 的修正 | M0 把 `M-C01` 标 `INTEGRATED` **过于宽松**。真实状态应是 `IMPLEMENTED + 被 M1-R-32 阻塞` |
| 处置 | M2 在 `V5Executor` 补回填（约 8 行，与 `planner.py:358-364` 对齐） |
| 状态 | ✅ 已识别、已记录；**未修复**（M1 无代码授权） |

**为什么 M0 没发现**：M0 只核对了"工具是否注册、是否被 planner 调用"，没核对"参数是否真的被填"。**这是"接口连通"与"数据连通"的区别。**

---

## 3. 三处对 M0 结论的修正

| # | M0 表述 | M1 修正 | 修正依据 |
|---|---|---|---|
| 1 | R-05"把假数据伪装成真实状态" | "**声明存在但视觉权重不足**" | `workbench.html:250` 有 `v5-devtag`、`:189` 有"开发状态"、**`:259` 有 `v5-mock-banner`"未冒充真实能力"** |
| 2 | R-06"能力清单说谎，零探测" | "**注册期静态假设，缺运行期校验点**" | `protocol.py:8-11` docstring 明写默认值仅覆盖 V4.3.1 已验收的 14 个工具 |
| 3 | M-C01 = `INTEGRATED` | **`IMPLEMENTED`，被 M1-R-32 阻塞** | 见矛盾 4 |

**修正的原则：宁可把自己的结论说轻，也不让报告比事实更硬。**

---

## 4. 跨文档字段一致性核对

### 4.1 端点编号

| 端点 | WP-A | WP-B | WP-C | WP-D | 契约 | 一致？ |
|---|---|---|---|---|---|---|
| H01 `/api/v5/chat` | §3.1 E1 | §1.1 | — | §3.1 | §1.1 | ✅ |
| H08 `/api/v5/confirmations` | §2.3 | — | — | §2.2 | §1.3 | ✅ |
| H11 render-manifest | — | §3.6 | — | §3.3 | §1.3 | ✅ |
| H17 `/api/v5/plans` | — | — | — | §2.2 | §1.3 | ✅ |
| ~~H18~~ | — | — | — | ~~§2.2~~ | §1.4（已取消） | ✅ 已统一 |
| H19/H20 tasks | — | §4.4 | — | §3.2 | §1.1 | ✅ |

### 4.2 状态枚举

| 枚举 | 定义位置 | 使用位置 | 一致？ |
|---|---|---|---|
| `CharacterState` 10 态 | **M1 不使用** | — | ✅ 未涉及 |
| `TaskStatus` 7 态 | `service.py:20-29` | WP-B/§契约 | ✅ 引用同一映射 |
| QC 四态 | `qc.py:19-21` | WP-B §6, WP-D §3.5 | ✅ |
| `ToolStatus` 四态 | `protocol.py:99-105` | WP-A §8 | ✅ |
| Artifact status 3 态 | WP-C §3.6 | WP-B §8 | ✅ |

### 4.3 文件路径

| 路径 | 提出方 | 使用方 | 一致？ |
|---|---|---|---|
| `src/agent/security/` | WP-A §2.4 | 实施计划 S-P0-1/4/5 | ✅ |
| `src/ui/v5/vendor/three/` | WP-B §3.3 | 实施计划 S-P1-0 | ✅ |
| `<root>/data/processed/v5_uploads/` | WP-B §2.4 | 契约 H02 | ✅ |
| `<root>/output/<sample>/` | WP-C §4.1 | WP-B §3.6 | ✅ 均"不改" |

---

## 5. 合规核验（实测）

### 5.1 生产数据

| 文件 | 第四轮基线 | M1 实测 | 结果 |
|---|---|---|---|
| `tasks.jsonl` | `38ea250927a58e1c66140678` | `38ea250927a58e1c66140678` | **一致** |
| `agent_context.db` | `46805f36c421cd7a8ae72036` | `46805f36c421cd7a8ae72036` | **一致** |
| `teeth_viewer_web.html` | `c223d521f6492a2eceb19d59` | `c223d521f6492a2eceb19d59` | **一致** |
| `predictor.py` | `f8d6fd2997c14d09f5b7e67a` | `f8d6fd2997c14d09f5b7e67a` | **一致** |
| `plans/` 文件数 | 198 | 198 | **一致** |

### 5.2 代码与仓库

| 项 | 结果 |
|---|---|
| `main` HEAD | `83c2897`（未变） |
| `git status --short -- src/` | 空 |
| 源码修改行数 | **0** |
| 依赖安装 | **0** |
| 服务启动 | **0** |
| 数据库连接 | **0** |
| 测试运行 | **0** |
| 新建 worktree | **0** |
| 新建文件 | 9 份 `.md`（全部在 `research/agent_upgrade_v5/migration_m1/`） |

### 5.3 状态等级

| 等级 | 计数 |
|---|---|
| `IMPLEMENTED` | **0** |
| `TESTED` | **0** |
| `INTEGRATED` | **0** |
| `ACCEPTED` | **0** |

**M1 是设计阶段，不产生任何实现等级。**

---

## 6. 未闭合问题清单

**技术矛盾：0 项**（4 处全部闭环）

**待用户裁定：19 项**

| 来源 | 编号 | 事项 |
|---|---|---|
| WP-C | M1C-D01 | `tasks.jsonl` 是否停写 |
| WP-C | M1C-D02 | 历史 38 条任务 `case_id` 如何回填 |
| WP-C | M1C-D03 | Case 是否支持跨输入合并 |
| WP-B | M1B-D01 | three.js 本地化方式 |
| WP-B | M1B-D02 | 分割是否异步化 |
| WP-B | M1B-D03 | 用 STL 还是 GLB |
| WP-B | M1B-D04 | 病例列表是否 lazy migration |
| WP-D | M1D-D01 | 病例管理是否独立页面 |
| WP-D | M1D-D02 | 快速分割放在哪 |
| WP-D | M1D-D03 | `t-absent` 是否需要 |
| 契约 | M1T-D01 | 是否建 JSON Schema 快照 |
| 契约 | M1T-D02 | 新增 v5 tasks 端点还是复用 V4 |
| 实施 | M1P-D01 | venv 新建还是复用 |
| 实施 | M1P-D02 | 是否批准连续执行多 Step |
| 实施 | M1P-D03 | 首个实施批次 |
| M0 遗留 | M0-D01 | 3 项 P0 是否优先（**已由决策 D01 裁定**） |
| M0 遗留 | M0-D05 | 唯一事实源（**已由 D05 裁定**） |
| M0 遗留 | M0-D06 | 是否装 pytest（**已由 D06 裁定**） |
| M0 遗留 | M0-D07 | 是否合并 `6732625`（**已由 D07 裁定**） |

**实际待裁定 = 15 项**（M0 的 4 项已由 `V5-M0-DECISION-001` 裁定）。

---

## 7. 核验方法的局限（诚实说明）

1. **未运行任何测试。** 所有结论来自静态阅读。`M1-R-32` 的失败链是**推断**（基于 `qc.py` 的代码路径），未实际触发验证。
   - **风险**：若 `run_full_qc("")` 抛异常而非返回 FAIL，后果相同（步骤失败），但错误码不同。这不改变严重度判断。

2. **未在浏览器中验证三维方案。** `STL vs GLB`、`dispose` 完整性、`Raycaster` 精度都需实测。

3. **工时估算未验证。** 依赖图里的"天"是相对量级。

4. **`M1-R-32` 可能不是唯一的功能 bug。** M0/M1 都只做了静态核验，未做端到端。**M2 的第一件事应该是跑通一次真实分割，而不是先写新代码。**

---

## 8. 一句话总结

**八份设计互相自洽，与真实代码逐行对齐，发现的 4 处矛盾全部在交付前闭环；但真正的收获是第 4 处——它说明"接口都接上了"不等于"数据流得通"，而 M0 的 `INTEGRATED` 判定标准太宽。**

**M1 核验完成。**
