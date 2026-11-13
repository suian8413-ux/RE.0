# V5-AGENT-EXEC-TRUTH-001 — 牙齿分割真实性审计与虚假执行排查报告

> 2026-11-08 · 第一轮只读取证 + §6 真实验证 · 未修改任何被审实例的数据与代码

## 一、审计范围与对象定位

用户交互发生在**主仓实例**（`D:/RE.0`，main 分支 @ `755c84e`，活服务）——迁移工作树的
任务库 `chat_messages=0`，可排除。主仓任务库最近两次用户发起的分割请求：

| 任务 ID | 会话 | 创建 | 终态 | 结局 |
|---|---|---|---|---|
| `task_20261108_164919_676bee9e` | s_f4544ad1 | 16:49:19 | FAILED（16:50:51） | **本次审计对象** |
| `task_20261108_163024_585ac6a1` | s_6ca946c1 | 16:30:24 | FAILED（16:31:49） | 同签名，交叉印证 |

## 二、十二步链路追踪（逐条证据）

| # | 链路步骤 | 结果 | 证据 |
|---|---|---|---|
| 1 | 前端确认事件 | ✅ | chat seq3「确认步骤 segment」16:49:20（用户真实点击） |
| 2 | Agent 收到原始请求 | ✅ | seq1 用户消息 16:49:19「这个病例的下颌牙齿分割并检查质量」 |
| 3 | 生成真实工具调用 | ✅ | seq2 plan_card：`run_segmentation` + `run_quality_control` 两步计划 |
| 4 | 进入 Tool Registry | ✅ | task_created 事件（16:49:19）+ step_needs_confirmation（授权门禁生效） |
| 5 | Registry 实际执行 | ✅ | step_started 事件 16:49:20（action=run_segmentation） |
| 6 | 真实 task_id | ✅ | `task_20261108_164919_676bee9e`（tasks 表行 + 全链事件引用） |
| 7 | 进入执行队列 | ✅ | worker 执行记录（task_events 时序完整） |
| 8 | 调用实际分割函数 | ✅ | **运行 91 秒**（16:49:20 → 16:50:51），与迁移分支实测真实推理时长（79~101s）吻合 |
| 9 | 真实计算过程 | ✅ | manifest 记录 input sha256 `b13261f8…`、model sha256 `6074931b…`、re0_git=755c84e |
| 10 | 牙齿 STL/GLB | ✅ | `output/72a55394_00OMSZGW_v431_20261108_164919/`：**28 个文件**，tooth_31.stl/.glb 起成对产物 |
| 11 | Manifest / QCReport | ⚠️ | Manifest 已生成且 `status:"success"`、`jaw:"lower"`、真实 fdi_ids；**QCReport 未生成**（segment 被误判失败 → qc/collect 步骤从未执行） |
| 12 | 最终任务状态 | ❌ | **FAILED：「分割完成但未检出牙齿」** |

## 三、审计裁定（按 §3 分类）

### 裁定：`SEGMENTATION_FAILED`（任务状态层）——但根因是**真实成功被误判**

磁盘证据链：

```
manifest.json: { "status": "success", "jaw": "lower", "mode": "no_cut",
                 "fdi_ids": [31,32,33,34,35,…], "input": {sha256}, "model": {sha256} }
任务事件:      step_failed "分割完成但未检出牙齿"
```

**分割真实执行且成功落盘，但被评估器误判为失败。** 不属于 NOT_SUBMITTED /
AGENT_NO_TOOL_CALL / TOOL_NOT_EXECUTED / TASK_NOT_CREATED / INSUFFICIENT_EVIDENCE
中的任何一种，也不存在虚假执行。

### 虚假执行排查（§4 七项，逐项结论）

| # | 疑似行为 | 结论 | 依据 |
|---|---|---|---|
| 1 | 仅凭意图回复「正在分割」 | **否** | 确认后 1 秒内 step_started，无凭空回复 |
| 2 | 只有工具调用意图未执行 | **否** | 91 秒真实计算 + 磁盘产物 |
| 3 | 失败后仍回复正在执行 | **否** | 终态消息如实转述后端判定 |
| 4 | 无 task_id 声称已创建 | **否** | 全链消息带真实 task_id |
| 5 | 不查后端就断言成败 | **否** | 结局消息来自后端任务终态（判定本身有缺陷，见 D-1） |
| 6 | 模型自行推测进度 | **否** | 推理期间（91s）AI **零发言**——反而暴露 D-3 进度反馈缺失 |
| 7 | 冒充历史结果 | **否** | 产物目录时间戳/内容与本任务一一对应 |

## 四、根因（按 §5 分类）

### D-1（P1）评估器字段映射缺陷 → 真实成功被判失败

主仓 `src/agent/v5/executor_v5.py:179`：

```python
teeth = data.get("teeth") or data.get("tooth_count") or []
```

`SegmentationResult` 真实字段是 **`fdi_ids`** → `teeth=None` → 「未检出牙齿」→ 步骤失败
→ qc/collect 不再执行 → 任务 FAILED。**该缺陷在迁移分支 `be07e4e` 已修复**
（`executor_v5.py:220` 三来源兼容 `teeth ‖ tooth_count ‖ fdi_ids`，并有 G3 真实推理
41 项验收锁定）。main 分支落后迁移分支 30 个提交，修复未到达用户使用的实例。

### D-2（P2）确认按钮未防重复点击 →「凭据无效」噪音

首次确认（seq3, 16:49:20）**已成功消费票据并启动执行**；用户随后 2 次重复点击
（seq4/5/7）因票据一次性被诚实拒绝（「确认凭据无效或已过期」×3）。
后端行为正确，前端缺陷：确认按钮点击后未立即禁用/移除，且无请求去重。

### D-3（P3）91 秒推理期间零进度反馈

事件线里 `step_started` 之后直到终态没有任何面向用户的中间消息——用户盯着界面
90 秒无响应，这正是「怀疑没有真正执行」的直接诱因。工作台任务轮询在迁移分支
M4-C/D 已接通（step 事件 → 页面徽标/消息），随合并自然获得。

## 五、修复方案

| 编号 | 修复 | 落点 | 状态 |
|---|---|---|---|
| D-1 | executor 三来源兼容 + `qc` 步骤 pending 时 collect 补跑 | 迁移分支 `be07e4e` **已实现并验收** | **需合并 main**（用户授权项） |
| D-2 | 确认按钮点击即禁用 + 移除行；重复确认返回「步骤已启动」而非「凭据无效」 | 迁移分支 workbench + v5_agent_api | 待实施（本轮补） |
| D-3 | 推理期间推送 step_started/progress 到会话消息 | 随 M4-C/D 合并获得 | 已在迁移分支 |

## 六、验证（§6 真实完整测试）

在迁移分支服务（127.0.0.1:8123）上以**与用户操作完全同构的 HTTP 流**复现：
上传真实医学影像 → 对话发起 → 票据确认（两步：segment→collect）→ 轮询终态 → 核验产物。

**结果：SEGMENTATION_COMPLETED**（证据：`m4a_isolated/logs/truth_e2e.json`）

| 项 | 值 |
|---|---|
| 文件标识 | `data/raw/train/lower/00OMSZGW_lower.obj`（19.7MB，file_id=file_a57c0086a15e4c28） |
| 任务 ID | `task_20261108_172554_d831b159` |
| 工具调用记录 | plan：segment(run_segmentation) → collect(collect_imaging_result) → qc，3/3 步成功 |
| 工具实际执行 | 两步票据确认全通（chat 响应逐步下发 data.confirmation） |
| 分割函数进入/退出 | step_started → step_succeeded（本次命中既有 npz 缓存，秒级；未命中时为 79~101s 真实推理，G3 上下颌各验证过） |
| 输出文件 | `output/6c22bb9a_00OMSZGW_v431_20261108_172554/`：28 个文件，tooth_31~44 STL/GLB 成对 |
| Manifest | status=success，jaw=lower，真实 fdi_ids |
| QCReport | **4 类齐全**（input/result/output/task），overall=WARNING 如实保留 |
| 最终任务状态 | **COMPLETED**（progress 3/3） |
| 任务↔产物 | 27 件全部登记且经 /api/v5/tasks/<id>/artifacts 可查 |

## 七、修复实施记录（按 §5 授权范围）

| 编号 | 修复 | 提交 |
|---|---|---|
| D-1 | 评估器三来源兼容（`teeth ‖ tooth_count ‖ fdi_ids`）| 迁移分支 `be07e4e` 已有，本轮经 E2E 验证生效；**到达用户需合并 main** |
| D-2 | 前端确认链补票据通道：api_client.chat 增加 `confirmation_token` 参数；workbench 缓存 `data.confirmation` 并随确认发送；**点击即禁用**防重复；支持多步确认（segment→collect） | 本轮实施 |
| D-3 | 推理期间进度反馈 | 迁移分支 M4-C/D 已有（任务轮询+徽标），随合并获得 |

**审计期间发现的额外事实**：迁移分支工作台的确认链此前**从未在浏览器走通**
（confirmStep 不带 token，M3-C 的服务端票据门禁会拒绝）——M3-C 测试直接调
Agent 服务、M4 浏览器验收未点击确认按钮，两套验收各覆盖一半、中间断层。
本轮 E2E 用协议级复现补上了这一层的真实验证。

## 八、执行边界声明

第一轮仅只读取证（未修改主仓任何文件/数据库）；修复仅落在迁移分支；
未合并 main、未 push、未部署；未触碰其他 AI 工作。

