# M1 实施计划

- **文档编号**：`m1_implementation_plan`
- **关联**：依赖图更新（P0~P6）、风险更新（31 项）、API 契约
- **基线**：`main@83c28979`
- **本文件性质**：**实施计划，不构成实施授权**

---

## 0. 总原则

### 0.1 五条硬规则

| # | 规则 |
|---|---|
| 1 | **每个 Step 单独申请授权。** 一个 Step 一批，不打包 |
| 2 | **每个 Step 必须有可执行的验证命令**，不能是"看起来对" |
| 3 | **每个 Step 完成后必须核验生产四文件哈希不变** |
| 4 | **任何 Step 不得修改受保护文件**（`predictor.py` / `teeth_viewer_web.html` / 生产 DB / `tasks.jsonl` / `plans/`） |
| 5 | **测试必须能失败。** 每个新测试都要有负向对照证明它不是恒真 |

### 0.2 状态等级

| 等级 | 含义 | 本计划能给出的最高等级 |
|---|---|---|
| IMPLEMENTED | 代码写完 | Step 完成 |
| UNIT_TESTED | 单测通过 | Step 完成 + 测试通过 |
| INTEGRATED | 进入真实调用链 | 需要端到端验证 |
| ACCEPTED | 完整功能验收 | **M1 不产生任何 ACCEPTED** |

---

## 1. 阶段总表

| 阶段 | 内容 | Step 数 | 前置 | 授权单位 |
|---|---|---|---|---|
| **P0** | 安全门禁 | 9 | 无 | 逐 Step |
| **P1** | 三维基础设施 | 7 | **S-P1-0（vendor 授权）** | 逐 Step |
| **P2** | 数据契约 | 4 | 无 | 逐 Step |
| **P3** | 医学功能接线 | 4 | P0 + P1 + P2 | 逐 Step |
| **P4** | 工作台整合 | 3 | P3 | 逐 Step |
| **P5** | 快速分割 | 3 | P0 + P4 | 逐 Step |
| **P6** | 全量回归 | 1 | P0~P5 | 一次 |

**合计 31 个 Step。**

---

## 2. P0 安全门禁（9 Step）

### S-P0-1｜`PathPolicy` 模块

| 项 | 内容 |
|---|---|
| 新增 | `src/agent/security/path_policy.py` |
| 改动 | 无（纯新增） |
| 内容 | `PathPolicy` dataclass + `check_read` / `check_write` + `PathOutOfBounds` 异常 |
| 验证 | 单元测试：`C:\Windows\win.ini`、`../../etc/passwd`、符号链接、`..` 消解 |
| 风险 | 无（新增模块，未被调用） |
| 回滚 | 删文件 |

### S-P0-2｜三处路径校验接入

| 项 | 内容 |
|---|---|
| 改动 | `project_tools.py`：`_validate_input_path`（`:231`）、`_run_segmentation` 的 `output_dir`（`:420`）、`check_mesh` 的 `input_path` |
| 验证 | ① `SN-14~SN-16` 通过 ② `grep -n "is_relative_to" project_tools.py` 出现 ≥3 次 |
| 风险 | **中**：`ProfileToolbox` 被 V4 与 V5 共用，改它影响两条链 |
| 缓解 | 先跑 V4 侧回归（`tests/test_v431_*.py`），确认不破坏 |
| 回滚 | `git revert` |

### S-P0-3｜上传三段式校验

| 项 | 内容 |
|---|---|
| 改动 | `v5_agent_api.py:254-264` 改为调用 `context/upload.py:save_uploaded_file`；`FileStore.add` 的 `validation_status` 不再接受 `not_validated` |
| 验证 | `SN-17~SN-19`；`grep -rn "not_validated" src/` → 零命中 |
| 风险 | 中：上传变慢（要真解析） |
| 缓解 | 200MB 上限 + 解析超时 30s |
| 回滚 | `git revert` |

### S-P0-4｜`ConfirmationGrant` 签发与验签

| 项 | 内容 |
|---|---|
| 新增 | `src/agent/security/grant.py` |
| 内容 | `issue()` / `verify_signature()` / `decode()`；SECRET 进程内生成 |
| 验证 | 单元测试：正常验签、篡改 payload、篡改 exp、过期、SECRET 变更 |
| 风险 | 无（新增模块） |
| 注意 | SECRET 必须 `secrets.token_bytes(32)`，**不得从环境变量或文件读取**（否则跨重启有效，违反 SC-03 设计） |

### S-P0-5｜`ConfirmGate.authorize`

| 项 | 内容 |
|---|---|
| 新增 | `src/agent/security/confirm_gate.py` |
| 内容 | 七项检查 + `task_events` 账本（`BEGIN IMMEDIATE` 原子查重+写入） |
| 验证 | `SN-05~SN-13`、`SC-01~SC-03` |
| 风险 | **高**：新增写 `task_events` 的路径，可能影响事件流读取方 |
| 缓解 | 新 `event_type='confirmation_consumed'`，现有读取方按 `event_type` 过滤的不受影响；需 `grep` 确认 |
| 回滚 | 删模块 + 去掉调用 |

### S-P0-6｜H08 票据签发端点

| 项 | 内容 |
|---|---|
| 改动 | `v5_agent_api.py` 新增路由 |
| 验证 | 正常签发、`session_id` 与任务 `conversation_id` 不符 → 403 |
| 风险 | 中：这是新的攻击面（能拿票） |
| 缓解 | `sub` 校验在端点内完成（WP-B §1.6.1） |

### S-P0-7｜四入口接入 + E4 移除授权

| 项 | 内容 |
|---|---|
| 改动 | ①`v5_agent_api.py:152` ②`app.py:519-528` ③`app.py:442/459/494` ④**`chat/agent.py:100-104` 移除 `_execute_action(confirm=True)`** |
| 验证 | `SN-01~SN-04`，每项都断言 **handler 调用计数 == 0** |
| 风险 | **高**：E4 改动会改变 V4 聊天体验（说"是"不再执行） |
| 缓解 | 保留 UX：说"是"时返回"请点击确认"，或自动生成票据返回 |
| 回滚 | `git revert`（但 E4 的安全属性不能回滚，需重新评估） |

### S-P0-8｜`side_effects` 填写 + 门禁规则切换

| 项 | 内容 |
|---|---|
| 改动 | `project_tools.py` 14 个 `ToolSpec` 补 `side_effects`；`executor.py` 改为按规则判定 |
| 验证 | T13/T14 无票据被拒（R-27 关闭） |
| 风险 | **高**：T13/T14 从"无需确认"变"需票据"，可能有代码直接调 `registry.call(confirm=False)` |
| 缓解 | **实施前必须 `grep -rn "prepare_report\|export_report" src/ tests/` 全量扫描调用点** |
| 回滚 | 逐工具回退 `requires_confirmation` |

### S-P0-9｜绑定地址 + 可选令牌

| 项 | 内容 |
|---|---|
| 改动 | `run.py:200`、`app.py:1339`：默认 `127.0.0.1`；`RE0_BIND=0.0.0.0` 且无 `RE0_API_TOKEN` 时启动失败 |
| 验证 | ①默认只能本机访问 ②设 `RE0_BIND` 无 token → 启动报错退出 |
| 风险 | **中**：若有外部脚本依赖 `0.0.0.0` 会失效 |
| 缓解 | 文档写明如何开启 |

---

## 3. P1 三维基础设施（7 Step）

### S-P1-0｜🔒 three.js vendor（**授权闸门**）

| 项 | 内容 |
|---|---|
| 性质 | **外部资源引入，必须单独授权** |
| 下载 | `unpkg.com/three@0.160.0/build/three.module.js`（~1.2MB）<br>`unpkg.com/three@0.160.0/examples/jsm/controls/TrackballControls.js`（~20KB）<br>`unpkg.com/three@0.160.0/examples/jsm/loaders/STLLoader.js`（~12KB） |
| 落盘 | `src/ui/v5/vendor/three/` |
| 必须做 | ①保留 `LICENSE`（MIT）②记录三个文件的 sha256 到 `vendor/three/CHECKSUMS.txt` ③测试中断言 sha256 |
| 验证 | ①文件存在 ②`sha256sum -c CHECKSUMS.txt` 通过 ③离线打开空白页无 404 |
| 风险 | 低（静态资源） |
| **不授权的后果** | **P1 全部阻塞，M2 无法启动** |

### S-P1-1｜`V5Viewport` 骨架

| 项 | 内容 |
|---|---|
| 新增 | `src/ui/v5/js/viewport/{scene,loader,material,selection,controls,lifecycle}.js` |
| 改动 | `workbench.html` importmap 改本地；`<div id="viewport">` 内容替换 |
| 验证 | 空场景渲染，60fps，无 console 错误 |
| 风险 | 中：替换现有视口 DOM 可能破坏布局 |
| 缓解 | 保留 `.wb-viewport` 容器，只换内部 |

### S-P1-2｜H11 `render-manifest` 端点

| 项 | 内容 |
|---|---|
| 新增 | `v5_agent_api.py` 路由 |
| 依赖 | **P2 的 C1（cases 表）** |
| 验证 | ①返回字段完整 ②`stl_url` 不含绝对路径（正则 `[A-Z]:\\` 零命中） |
| 风险 | 低 |

### S-P1-3｜`ModelLoader` STL 加载 + 分色

| 项 | 内容 |
|---|---|
| 验证 | `scene.children` 中 mesh 数 == `fdi_ids` 长度；颜色按 FDI 区分 |
| 风险 | 中：14 个 STL 并发加载可能卡顿 |
| 缓解 | 并发限 4，其余排队；显示进度 |

### S-P1-4｜`SelectionMgr` Raycaster

| 项 | 内容 |
|---|---|
| 验证 | 点击命中正确 mesh；高亮可逆 |
| 风险 | 低 |

### S-P1-5｜`ViewControl`

| 项 | 内容 |
|---|---|
| 验证 | 重置/缩放/截图/线框/自动旋转/全屏/方位立方体 7 项各有真实动作 |
| 注意 | **"测量"按钮显示"未实现"**，不放假按钮 |

### S-P1-6｜`Lifecycle` dispose

| 项 | 内容 |
|---|---|
| 验证 | 连续 20 次加载/卸载后 `renderer.info.memory.geometries` 回基线 |
| 风险 | 中：dispose 不彻底会导致内存泄漏 |
| 验证工具 | `renderer.info` + `performance.memory`（Chrome） |

---

## 4. P2 数据契约（4 Step）

### S-P2-1｜`cases` 表 + `SampleStore`

| 项 | 内容 |
|---|---|
| 改动 | `store.py:_SCHEMA` 加 `cases` 表（`CREATE TABLE IF NOT EXISTS`） |
| 验证 | ①重复初始化幂等 ②`PRAGMA table_info(cases)` 字段正确 |
| 风险 | **中**：改 `_BaseStore` 的 schema 会影响 `FileStore` / `TaskStore` / `ChatStore` 三个子类 |
| 缓解 | `CREATE TABLE IF NOT EXISTS` 对已有库无副作用 |
| 回滚 | 表可保留（不影响旧代码） |

### S-P2-2｜`artifacts` 表 + 回填脚本

| 项 | 内容 |
|---|---|
| 验证 | ①回填后 `COUNT(*)` == `find output -name "tooth_*.stl" \| wc -l` ②重复执行不产生重复行 |
| 风险 | 中：回填可能扫到非产物目录 |
| 缓解 | 只处理有 `manifest.json` 的目录 |

### S-P2-3｜`tasks.case_id`

| 项 | 内容 |
|---|---|
| 改动 | `ALTER TABLE tasks ADD COLUMN case_id TEXT NOT NULL DEFAULT ''` |
| 验证 | ①幂等 ②现有 38 条任务不报错 ③`grep case_id store.py` 出现 |
| 风险 | 低（新增列带默认值） |

### S-P2-4｜lazy migration（`output/` 补建 Case）

| 项 | 内容 |
|---|---|
| 验证 | 首次访问 `GET /api/v5/cases` 时，`output/` 下每个有效目录都补出 Case |
| 风险 | 中：若 `output/` 有大量非产物目录会补出垃圾 Case |
| 缓解 | 只处理含 `manifest.json` 的目录 |

---

## 5. P3 医学功能接线（4 Step）

### S-P3-1｜分割异步化

| 项 | 内容 |
|---|---|
| 改动 | `agent_core.py:93` `executor.execute()` → `task_service.executor.submit()`；响应立即返回 `task_id` |
| 新增 | H19/H20 端点 |
| 验证 | 25s 分割任务，前端 5s 内拿到 `task_id`，轮询看到进度 |
| 风险 | **高**：改动核心执行链 |
| 缓解 | `TaskExecutor(max_workers=1)` 已存在（`service.py:41`），复用 |
| 前置 | **P0 完成**（票据就绪） |

### S-P3-2｜牙位图谱数据化（关闭 R-05）

| 项 | 内容 |
|---|---|
| 改动 | `workbench.html:456-469` `renderTeeth()` 接受 `fdiIds` 参数；新增 `t-absent` 样式 |
| 验证 | ①无数据时零 `t-detected` ②有数据时按 `fdi_ids` 染色 |
| 风险 | 低 |

### S-P3-3｜QC 面板

| 项 | 内容 |
|---|---|
| 改动 | `workbench.html` QC 区渲染真实 `/api/qc/<sample>` |
| 验证 | 四态正确 + `note` 常驻 |
| 风险 | 低 |

### S-P3-4｜导出三通道

| 项 | 内容 |
|---|---|
| 新增 | H13/H14/H15 |
| 验证 | 浏览器能下载，不写服务器桌面 |
| 风险 | 中：`Content-Disposition` 中文文件名需 URL 编码 |

---

## 6. P4 工作台整合（3 Step）

| Step | 内容 | 验证 |
|---|---|---|
| S-P4-1 | 任务区显示真实 steps + `duration_ms` 持久化 | 步骤状态与实际一致 |
| S-P4-2 | 六区域三态规范落地 | 每区域空/加载/失败都有视觉 |
| S-P4-3 | 病例管理页 `cases.html` | 病例数 == `output/` 目录数 |

---

## 7. P5 快速分割（3 Step）

| Step | 内容 | 验证 |
|---|---|---|
| S-P5-1 | H17 建计划端点 | 返回 `plan` + `next` |
| S-P5-2 | 快速模式确认（**复用 H01**，带票据；不新建端点） | 无票据 → 403；确认入口总数仍为 4 |
| S-P5-3 | 快速模式 UI（`?mode=quick`） | 一次点击完成三次请求 |

---

## 8. P6 全量回归（1 Step）

| 项 | 内容 |
|---|---|
| 范围 | P0~P5 全部测试 + V4 既有测试 |
| 验证 | ①全绿 ②负向对照全部失败 ③生产四文件哈希不变 |
| 产出 | 回归报告 + 状态等级表 |

---

## 9. 隔离测试环境要求（决策 §3.3 的十项）

**M1 可设计，但创建/启动/执行需单独授权。** 若申请，必须提交以下十项：

| # | 项目 | 示例 |
|---|---|---|
| 1 | Worktree 路径 | `D:\RE.0_m2_impl`（**不复用 `_impl` / `_g1`**） |
| 2 | 分支名 | `feature/v5-m2-medical` |
| 3 | 基线 commit | `83c28979` 或 M2 实施时的 main HEAD |
| 4 | 虚拟环境路径 | `D:\RE.0_m2_impl\.venv`（**新建，不复用主仓**） |
| 5 | 数据库路径 | `D:\RE.0_m2_impl\output\agent\agent_context.db`（**隔离**） |
| 6 | 输出路径 | `D:\RE.0_m2_impl\output\`（**隔离**） |
| 7 | 端口 | `8041`（避开 8000/8021/8031/8032） |
| 8 | 运行入口 | `D:\RE.0_m2_impl\run.py` |
| 9 | 生产隔离证明 | `sys.path` 不含 `D:\RE.0`；`output/` 不在主仓；启动后主仓四文件哈希不变 |
| 10 | 测试数据来源 | 真实样本 `00OMSZGW`，或合成小网格 |

### 9.1 关于虚拟环境的特殊说明

M0 已核实：**主仓 `.venv` 无 `RE.0` 路径污染**，且无 pytest。

决策 D06 要求"独立虚拟环境"。但新建 venv 需要装依赖（`torch` 等，数 GB），这是"安装依赖"——需要单独授权。

**两个方案**：

| 方案 | 优点 | 缺点 |
|---|---|---|
| A. 新建独立 venv | 完全隔离 | 需重装全部依赖（可能数 GB / 数十分钟） |
| B. 复用主仓 `.venv` + 严格 `sys.path` 检查 | 零安装 | 不完全"独立" |

**建议 B**，理由：M0 已实测主仓 `.venv` 无路径污染；且测试隔离的核心是"数据隔离"不是"解释器隔离"。若 G1 的路径不变量（`sys.path` 不含主仓）成立，B 与 A 的安全性等价。

**这条需裁定（M1P-D01）。**

---

## 10. 停止条件

每个 Step 完成后必须停下来报告，除非用户预先批准"连续执行 N 个 Step"。

**强制停止（无论是否批准连续执行）**：

| 条件 | 动作 |
|---|---|
| 生产四文件哈希变化 | **立即停止**，回滚，报告 |
| 测试出现非预期失败 | 停止，不"跳过" |
| 发现设计文档与代码矛盾 | 停止，报告矛盾点 |
| 需要超出已授权文件范围的改动 | 停止，申请 |
| 需要安装依赖 | 停止，申请 |
| 需要启动服务 | 停止，申请 |

---

## 11. 授权申请模板（供后续使用）

```markdown
## 实施授权申请：S-Px-y <名称>

**范围**
- 新增文件：<路径>
- 修改文件：<路径:行号>
- 明确不改：<受保护文件列表>

**验证方式**
- 测试命令：<完整命令>
- 预期输出：<通过的用例数>
- 负向对照：<证明测试能失败的方式>

**风险**
- <主要风险>
- <缓解措施>

**生产保护**
- 执行前后核验四文件哈希
- 不启动服务 / 不连生产 DB / 不装依赖（按实际情况）

**回滚方式**
- <git revert / 删文件>
```

---

## 12. 本文件的边界

1. **不构成授权。** 31 个 Step 每一个都要单独申请。
2. **工期未估。** 依赖图更新里的天数是相对量级，不是承诺。
3. **§9 的隔离环境是要求，不是已批准。**
4. **P1 的第一个 Step（S-P1-0）是授权闸门**，不批则 M2 无法开始。

---

## 13. 三个待裁定项

| 编号 | 事项 | 选项 | 影响 |
|---|---|---|---|
| **M1P-D01** | 测试用 venv：新建还是复用主仓 | ①复用 + 路径检查（建议）②新建独立 | 决定是否需要装数 GB 依赖 |
| **M1P-D02** | 是否批准"连续执行多个 Step" | ①逐 Step 停 ②批准 P0 连续 ③批准整阶段 | 影响迭代速度 |
| **M1P-D03** | 首个实施批次 | ①P0 全部（安全先行，建议）②P0+P1 并行 ③P1 优先（先看得见） | 决定 M2 的第一周产出 |

**M1P-D03 需要你明确**：选①则前两周用户看不到任何界面变化（全在修安全）；选③则能最快看到三维效果，但安全债继续累积。**这两条路都合理，取决于你更在意"先能用"还是"先安全"。**

---

**实施计划完成。**
