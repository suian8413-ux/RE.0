# RE.0 全项目现状审计报告

- 审计日期：2026-12-13
- 审计性质：**只读审计**——未修改任何业务代码/配置/数据库，未执行 Git commit/push/reset/clean，未启动会产生写入的流程。
- 审计基线：`main` @ `1e270d34a67ab4f7e6d26c1bc0ddd7aa1a42607c`（归档提交）
- 状态标记口径：**PASS**＝有证据证明已完成且可运行；**PARTIAL**＝部分实现/有条件通过/默认关闭；**FAIL**＝明确失败或未达标；**NOT_VERIFIED**＝当前环境无法验证（如实标注，不折算为通过）。
- 证据原则：接口存在 ≠ 功能完成；文档自述 ≠ 实测；本报告优先采用代码位置、测试退出码、门禁 JSON 与真实运行日志。

---

## 1. 项目整体架构和技术栈

### 1.1 产品定位
README.md:1-11 定义 RE.0 为「牙齿 3D 分割与口腔修复规划系统」：对牙颌表面三角网格（OBJ/STL/PLY，非 CBCT 体数据）做 15 类（背景+每颌 14 颗 FDI 牙）体素分割（128³ 双通道：占据+凹度），概率传播回原始顶点并按牙切分导出 STL/GLB。之上打通缺牙识别→修复几何规划→全链路编排。

### 1.2 技术栈
| 层 | 技术 | 证据 |
|---|---|---|
| Web 后端 | Flask 3 应用工厂 + Blueprint | `src/server/app.py`（285 行，组合根）、`src/server/blueprints/`（6 蓝图） |
| 前端 | 原生 JS SPA（无框架）+ importmap 加载 three.js | `src/ui/v5/index.html`、`src/ui/v5/js/`（34 个 JS）、`src/ui/v5/pages/`（21 页） |
| 分割模型 | 3D U-Net（Focal+Tversky），PyTorch，上下颌各一份权重 | `src/train/`、`src/inference/`、`models/finetuned/*.pth`（各 ≈22MB） |
| 游戏/渲染 | three.js（本地 vendor） | `src/ui/v5/vendor/three/three.module.js` |
| 数据库 | SQLite（agent_context / artifact_registry，迁移 v1–v6） | `src/agent/persistence/`、`docs/architecture/RE0-CENTRAL-INTELLIGENCE-CURRENT-STATE.md:177` |
| 检索引擎 | BM25（自研）+ 规则路由 | `src/agent/rag/`、`src/agent/retrieval/` |
| Agent | V5（intent/planner/executor/authority/recovery）+ V4 编排并存 | `src/agent/v5/`、`src/agent/runtime/` |
| 多模态 | VLM（Qwen3-VL-4B NF4 / 2B 回退）、ASR（sherpa-onnx，独立进程） | `scripts/vlm_service.py`、`src/agent/vlm/`、`src/asr/service.py` |
| 看板娘 | RuiC-2D 外部渲染器（Node，端口 8797）+ ACP 控制协议 | `scripts/start_re0_workstation.bat:24-27`、`src/character/avatar/` |
| MCP | MCP Server（检索桥） | `src/agent/mcp_server/`、`src/agent/router/mcp_bridge.py` |

**依赖刻意分环境隔离**（README.md:73-87、requirements.txt）：主 `.venv`、VLM 专用 `D:\RE.0_vlm_spike\.venv`、渲染 `D:\RE.0_agent\.venv`。主服务不加载 transformers。

### 1.3 运行入口与调用链
- 入口 `run.py:155-230`：依赖自检 → 校验权重（默认不预载，首次请求加载）→ 拉起 VLM(8010) → `create_app()` → `app.run(0.0.0.0:8000)`。
- HTTP 路由：`src/server/blueprints/`（pages/segmentation/agent_chat/tasks/character/downloads）+ 专业蓝图（missing/restoration/chain/visualization/3d/asr/gpu），全部注册于 `src/server/app.py:198-251`。
- 前端默认入口：`src/server/ui_switch.py` 声明 `/` → `/v5/pages/overview.html`，但 `src/server/blueprints/pages.py:21` 实际重定向到 `/v5/pages/results.html`（**文档与实现不一致，见 §6**）。
- 分割主链：`POST /segment` → `segmentation.py` → `predictor.predict_single` → `load_model`(单例) → 体素化推理 → 后处理 → 按牙导出（`src/services/dental_chain.py` 可串联全链）。

### 1.4 模块职责矩阵
| 模块 | 职责 | 状态 |
|---|---|---|
| `src/preprocess/` | 网格加载、归一化、牙冠域切割、体素化、凹度 | PASS |
| `src/inference/` | 推理、后处理、标签传播、网格质量 | PASS |
| `src/missing/` | 七态缺牙证据决策（R0–R8/R5T） | PASS |
| `src/restoration/` | 虚拟冠位/碰撞/咬合/术式匹配 | PASS |
| `src/services/dental_chain.py` | 全链路编排 + 分段计时 | PASS（性能未达标） |
| `src/agent/`（V4+V5） | 意图/规划/工具/授权/恢复 | PARTIAL（双状态机） |
| `src/character/` + avatar | 数字人表现层 + 4B 角色决策 | PARTIAL（外部渲染依赖） |
| `src/imaging/` | 影像适配/QC/FDI/产物访问 | PASS |
| `src/gpu/` | GPU 资源治理只读 API | PASS |
| `src/asr/` | 本地语音识别 | PARTIAL（依赖外部服务/模型） |
| `m2_isolated`～`m4a_isolated` | 安全/隔离测试历史归档 | 归档资产（非运行时） |

---

## 2. 各模块实际完成度及证据

### 2.1 AI 中央模型与推理服务 — PARTIAL
- 分割模型（生产主力）：**PASS**。真实 22MB×2 权重，`src/inference/predictor.py` 全链无桩，`docs/...CURRENT-STATE.md:148-150` 认定「真实、可用」。
- 中央智能决策（4B 参与 V5 决策）：**PARTIAL**。`src/agent/v5/brain/engine.py:85-95` 明确 `RE0_AGENT_BRAIN` **默认 `off`**（等价历史纯规则行为），启用需显式 `auto|on`；`src/agent/v5/agent_core.py:194,283,307` 条件接入。终审 `RE0-CENTRAL-INTELLIGENCE-FINAL-REPORT.md:11` 为 ENGINEERING_PASS，但 W3（会话上下文内存态，重启丢失）、W7（多轮对话记忆未注入 4B，`chat/memory.py` 的 `recent()` 零调用）未关闭。实测数据：6 场景 18 轮+复测，结构化 21/21、语义 21/21、高风险拦截 3/3（FINAL-REPORT:75）。

### 2.2 Agent 意图/规划/工具/自主执行 — PARTIAL
- 工具调用：**PASS**。`src/agent/tools/` 注册 21 个真实工具（CURRENT-STATE:114-116），pydantic 校验→状态门禁→票据门禁→超时→契约校验→审计（`src/agent/tools/executor.py:93-222`）。
- 授权/确认：**PASS（会话级）**。`src/agent/v5/authorization.py` 服务端签发不可预测 grant，SHA-256 参数摘要绑定、TTL/撤销/单次消费；但文件明确声明**无真实用户身份认证**，principal 仅 session 派生。
- 任务恢复：**PASS**。`src/agent/v5/recovery.py:172-258` + `src/agent/runtime/service.py:58-97` 重启把僵死任务标 INTERRUPTED 待人工处理，不盲目重跑。
- 规划：**PARTIAL**。V5Planner 模板计划+replan（CURRENT-STATE:79），`planner.py:12` 自述「确定性模板，不做自由规划」。
- 缺口：双状态机（V4 READY/WAITING_FOR_INPUT vs V5 CREATED）+ 第三份 API 拼写漂移（G10）；V5 chat 无取消、cancel 端点状态与线程脱钩（G12）；确认凭据内存态刷新即丢失（G4）。

### 2.3 牙科医学算法与专业工具 — PASS
- 缺牙：`src/missing/engine.py` 八规则 R0–R8 + R5T 游离端门控，七态决策（PASS，几何证据引擎 v1；**无 trained 缺牙模型**，诚实边界 README.md:69-71）。
- 修复：`src/restoration/geometry.py` `plan_restorations()` 真实几何规划（冠位/朝向/尺寸、椭球符号距离碰撞检测、咬合间隙、术式匹配），`src/restoration/service.py` 服务层。当前 main 已实装（早期 `CURRENT-STATE.md:165-167`「修复零实现」的结论已过期，以当前代码为准）。
- 网格质量：`src/inference/mesh_quality.py` 退化面/孤立碎片/颈缘平滑（README.md:63 标 VERIFIED，颈缘 −39%）。

### 2.4 病例管理、医学影像、数据处理 — PARTIAL
- 影像适配/QC/FDI/只读访问：`src/imaging/` 完整（PASS）。
- 病例管理：**PARTIAL**。**无 case 实体，sample 即病例**；数据散在 4 处（agent_context.db / artifact_registry.sqlite3 / output/<sample_id>/ / 遗留 tasks.jsonl），RAG 不索引病例业务数据（CURRENT-STATE.md:175-183）。
- **CBCT/DICOM/NIfTI 读取：FAIL（不存在）**。全库 grep 零命中，输入仅网格（CURRENT-STATE.md:169-173）——这是与「完整口腔产品」预期的重大缺口。

### 2.5 多模态（文本/图像/语音） — PARTIAL
- VLM 图像/文本：**PASS**。`src/agent/vlm/`（router/client/http_client/evaluator/responder），模型数字被确定性指标硬校验（`vlm/validators.py`），工具调用为 prompt 约束的 JSON-in-content（非原生 Function Calling，`05_limitations.md:59-60`）。热服务 4B 决策 ~4.2s、冷启动 16–27s（AVATAR-REPORT:75）。
- ASR 语音：**PARTIAL**。本地 sherpa-onnx 独立服务（8021），需 `D:\RE.0_asr` 外部部署+模型；未部署时自动跳过（`start_re0_workstation.bat:30-46`）。已修 ASR 麦克风会话泄漏（`P3_CHANGELOG.md:19`）。
- TTS/口型：AVATAR-REPORT M4 标 PASS（7/7，诚实标注「节拍近似，非音素同步」）。

### 2.6 看板娘 / Agent 灵动岛 / 工作台交互 — PARTIAL
**重点：看板娘打开后不显示问题（本次只记录，未修复）**

真实状态：**当前是否仍存在＝NOT_VERIFIED；代码层已知缺陷已修，但运行依赖仓库外渲染器，服务未启动时必然空白。**

三层根因（证据 `docs/p2_optimization/P2_TEST_RESULTS.md:147-167`）：
1. 8944 死页 tab（历史运维事件，需导航回 8000）。
2. **8797 渲染器进程死亡**（node 进程消失 → iframe/chip 无渲染源）。渲染器位于**仓库外** `D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\control-poc\ruic2d-lab\server.mjs`（+ `bridge-preload.mjs`），由 `scripts/start_re0_workstation.bat:24-27` 以 `node --import ./bridge-preload.mjs server.mjs` 拉起。
3. **真代码缺陷（存量）**：`shell.js` 仅在「点击展开」路径设置 `frame.src`，localStorage 记忆展开态时刷新/新标签/切页回来 layer 显示但 iframe 空 src → 必然空白。

代码修复现状（**PASS 已落地**）：`src/ui/v5/js/shell.js:176-187`（`syncCharExpandedVisibility` 补齐懒加载）、`:190-247`（展开探活 `probeBridgeHealth()`，8797 不可达时 8s 气泡提示，读 `__charDiagLastBridge`）。`character.html:54` 的 char-stage 已嵌入 iframe（`RE0-AI-AVATAR-CHARSTAGE-EMBED-PROPOSAL.md` 仍标「提案未应用」，**文档已过时，以代码为准**）。

**关键风险**：看板娘渲染依赖 3 个外部进程（Flask 8000 + RuiC-2D 8797 + VLM 8010，ASR 8021 可选）。审计时刻 `netstat` 显示 8797/8000/8010 **均未监听**（只读审计未启动任何服务），外部渲染目录 `D:\RuiC2D_ABTEST\...` 存在且日志显示曾正常启动。因此在仅启动 Flask、未启动 8797 的部署下，「打开看板娘不显示」会复现为空白 iframe。这是**架构级单点依赖**，非单纯前端 bug。

- 灵动岛：**PARTIAL**。`src/ui/v5/js/agent_island.js` + `css/island.css`，守卫 20 PASS / 1 FAIL（DI-2 shell 最小接线断言）。
- 工作台/统一空间：**PARTIAL**。workbench.html 已是「左结果右对话」，但 Character 仅旁路 widget + 独立页，任务步骤/工具/授权与角色无同屏联动（G7，高）。
- IA 导航守卫 32 PASS / 1 FAIL（IA-13 active id 稳定）。

### 2.7 前后端 API 与业务工作流 — PARTIAL
- 医学业务链（分割→缺牙→修复→碰撞）端到端已实现（PASS 功能）。
- API 演进遗留：三代聊天 API 并存 `/agent/chat`（V1）、`/agent/v3/chat`（V4.3.1）、`/api/v5/chat`（V5），V5 前端仅用后者（G6）。
- 前端 21 页中守卫 `test_ui_finalization` 期望 19 页，实际 21 → 口径漂移（3 FAIL）。

### 2.8 权限、安全、审计、恢复 — PARTIAL
- 授权确认内核：**PASS**（会话级，见 §2.2）。
- 审计：`src/agent/io/audit.py` 轻量审计日志，授权每次签发/放行/拒绝/撤销入账本。
- **无真实用户认证 + 默认 `0.0.0.0:8000`：`FAIL（生产部署门槛）`**。`KNOWN_LIMITATIONS.md:1` 与 `authorization.py` 头部均明确声明；生产前须绑定 127.0.0.1/反代鉴权。
- B005-R03 V4 confirm 布尔直通：方案已备、未实施（KNOWN_LIMITATIONS #2，NOT_VERIFIED/待授权）。

---

## 3. 已实现 / 部分实现 / 未实现 功能清单

| 功能 | 状态 | 关键证据 |
|---|---|---|
| 3D U-Net 牙颌分割（上下颌） | ✅ PASS | `src/inference/`，权重就位，全链无桩 |
| 单牙导出+网格质量 | ✅ PASS | `src/inference/mesh_quality.py`，颈缘 −39% |
| 缺牙七态几何证据决策 | ✅ PASS | `src/missing/engine.py` R0–R8/R5T |
| 修复几何规划（冠位/碰撞/咬合） | ✅ PASS | `src/restoration/geometry.py` |
| 全链编排+分段计时 | ✅ PASS（性能 FAIL） | `src/services/dental_chain.py` |
| 工具调用 + 服务端授权票据 | ✅ PASS | `src/agent/tools/executor.py`、`v5/authorization.py` |
| 任务重启恢复（INTERRUPTED） | ✅ PASS | `src/agent/v5/recovery.py` |
| 影像 QC / FDI / 只读访问 | ✅ PASS | `src/imaging/` |
| 4B 中央智能决策层 | ⚠️ PARTIAL（默认 off） | `brain/engine.py:85-95`，W3/W7 未关 |
| 看板娘（RuiC-2D） | ⚠️ PARTIAL（外部依赖） | `shell.js:176-247`，8797 单点 |
| 灵动岛 | ⚠️ PARTIAL | 20/21 守卫 |
| 多轮对话记忆注入 4B | ❌ FAIL（未实现） | W7，`memory.recent()` 零调用 |
| 会话上下文持久化 | ❌ FAIL（未实现） | W3，内存态重启丢失 |
| CBCT/DICOM/NIfTI 读取 | ❌ FAIL（不存在） | 全库零命中 |
| 真实用户身份认证 | ❌ FAIL（不存在） | KNOWN_LIMITATIONS #1 |
| trained 缺牙识别模型 | ❌ FAIL（不存在） | 仅规则几何引擎 |
| 根管/牙周/咬合分析 | ❌ FAIL（未实现） | 无对应模块/契约 |
| 临床诊断输出 | ⛔ 明确排除 | README.md:69-71「不构成临床诊断」 |
| 原生 Function Calling | ❌ FAIL（刻意不用） | JSON-in-content 替代 |

---

## 4. 当前主要 Bug 和稳定性风险

| # | 问题 | 状态 | 证据 |
|---|---|---|---|
| B1 | `test_full_chain` 失败：`KeyError: confirmation_token` + Windows 临时目录占用竞态（WinError 32/267） | **FAIL（本轮复现）** | 审计轮 pytest `test_char_full_chain.py::test_full_chain`，与归档轮一致，非本轮新增 |
| B2 | 看板娘 8797 渲染器进程死亡 → 空白；存量懒加载缺陷已修但外部单点仍在 | **PARTIAL** | `P2_TEST_RESULTS.md:153-163`、`shell.js:176-247` |
| B3 | 状态映射四处重复+拼写不一致（`WAITING_CONFIRMATION` vs `WAITING_FOR_CONFIRMATION`） | **FAIL（遗留 G1）** | `RE0-FUSION-AUDIT-001.md` G1 |
| B4 | V5 chat cancel 端点状态与线程脱钩（库写 CANCELLED 而线程仍在跑） | **FAIL（G12）** | `CURRENT-STATE.md:102` |
| B5 | emit 事件无 event_id，dedup 退化为内容哈希，同秒同内容可能误去重 | PARTIAL（G5） | `event_protocol.py:145-163` |
| B6 | Python 服务（Flask/VLM/ASR）无预警集体终止 2 次 | PARTIAL（根因已定位） | `P3_CHANGELOG.md:43-45`、`P3_RISK_REGISTER.md` R11：Qt6Core.dll 第三方注入 python.exe 触发 0xc0000005，非 RE.0 代码缺陷；已改日志重定向+可恢复 |
| B7 | ASR 麦克风会话泄漏 | PASS（已修） | `P3_CHANGELOG.md:19` |
| B8 | 统一工作空间未成形（G7） | FAIL（高） | `RE0-FUSION-AUDIT-001.md` G7 |
| B9 | 默认 UI 入口文档/实现不一致（overview vs results） | PARTIAL（低） | `ui_switch.py:10` vs `pages.py:21` |

---

## 5. 性能现状及缺失的测试基线

### 5.1 已有实测数据（诚实引用）
| 指标 | 实测 | 目标 | 结论 | 来源 |
|---|---|---|---|---|
| 孤立碎片 / 退化面 | 0 / 0 | 0 / 0 | ✅ TARGET_MET | `gate_latest.json` metrics |
| 缺牙 F1（严格 MISSING） | **0.8837** | ≥0.98 | ❌ NOT_MET | `gate_latest.json` verdict |
| 修复体邻牙穿模率 | 0% | 0% | ✅ TARGET_MET | `gate_latest.json` |
| 全链路耗时 | **6900.37 ms** | ≤2500 ms | ❌ NOT_MET | `gate_latest.json` |
| 含 3D U-Net 端到端 | ≈11.7 s | ≤2500 ms | ❌ NOT_MET | README.md:190 |
| 缺牙分析均值/最大 | 295.2 / 1074 ms | — | 参考 | gate 报告 |
| 4B 角色决策（热/冷） | ~4.2 s / 16–27 s | — | 参考 | AVATAR-REPORT:75 |
| 桥 RTT p95 / FPS | 47 ms / 34.8 FPS | ≤150 ms / ≥30 | ✅ | AVATAR-REPORT M7 |
| 连续浸泡 | 10 min 646 命令 0 错误 | 2h | ⚠️ 降级 | AVATAR-REPORT:76 |

**门禁终审：`ai_iteration_dental/reports/gate_latest.json` verdict = `FAIL`**（evaluated_at 2026-12-10），硬失败两项：`target_miss:missing_f1=0.8837<0.98`、`target_miss:full_chain_ms=6900.37>2500.0`。

### 5.2 缺失基线（明确标记 NOT_MEASURED，不编造）
- **多任务并发 / 长时间高负载**：无系统性基线。仅有 Avatar 10 分钟浸泡（0 错误）；2 小时目标未执行。
- **内存泄漏**：除 ASR 单点修复外，无全系统长时内存曲线。
- **多用户并发**：无认证、无并发压测数据（NOT_VERIFIED）。
- **VLM 主 chat 链路延迟**：实测 67–110s（AVATAR-REPORT M9 记录「与历史一致」），但未纳入门禁目标。
- **4B 中央智能 on 模式端到端时延**：W1 记为「决策耗时较长」，未给数值基线。
- **GPU 治理**：有 M1 性能基线 / M9 对比文档（`docs/gpu-governance/`），但未与全链性能对齐。

---

## 6. 架构冗余与技术债务清单

| # | 债务 | 证据 | 影响 | 精简可行性（仅评估） |
|---|---|---|---|---|
| D1 | 双状态机 + 三份状态映射（V4/V5/API 拼写漂移） | `CURRENT-STATE.md:106-108`、G1/G10 | 按状态串判断的代码易踩不一致 | 中：收敛到 V5 词表，保留 V4 兼容路径 |
| D2 | 三代聊天 API 并存 | G6，`agent_chat.py:84,216`、`v5_agent_api.py:361` | 维护面大，V4 退役决策悬置 | 中（产品决策） |
| D3 | SSE + 三处轮询双轨（2.2s/2s） | G3 | 事件延迟最高 2.5s，冗余负载 | 中：统一到 SSE |
| D4 | 三个 registry（执行/能力聚合/上传面） | `CURRENT-STATE.md:140-144` | 名义重复，实际互补（无冲突） | 低：文档澄清即可，勿强行合并 |
| D5 | 确认凭据进程内存态 | G4 | 刷新失去待确认计划可恢复性 | 中：持久化 grant/计划快照 |
| D6 | `shell.js` 1028 行单文件 | `wc -l` | 前端外壳职责过重 | 中：按组件拆分 |
| D7 | `ai_iteration_dental/old_versions/` 12+ 基线快照 | 992 tracked 文件 | 仓库体积/审计噪声 | 低：归档资产，建议独立仓库或 release 包 |
| D8 | three.module.js 3 份拷贝 | `find` 结果 | 上游 vendor 重复 | 低：`old_versions` 随 D7 处理 |
| D9 | 23 个 linked worktrees + 25 feature 分支 | `git worktree list` | 本地状态复杂，新人难上手 | 中：合并后清理已并入分支（**本次不动**） |
| D10 | 默认 UI 入口文档/实现不一致 | `ui_switch.py:10` vs `pages.py:21` | 误导 | 低：一处对齐 |
| D11 | 看板娘外部渲染器在仓库外 | `start_re0_workstation.bat:24` | 部署不可自包含、单点失败 | 高：纳入受控部署/容器化 |
| D12 | 数据散落 4 处、无 case 实体 | `CURRENT-STATE.md:177` | 病例功能难以成形 | 高：明确 case 聚合器 |

**注**：`m2_isolated`～`m4a_isolated`、`RE0_LAYER_*_FROZEN`、experiments/reports/output（合计 >2.6GB，disk 文件 1.6 万+）均已正确 `.gitignore`，非运行时代码，不构成代码债务，但属**仓库外资产治理**问题。

---

## 7. 测试结果及历史失败记录

### 7.1 本轮只读测试（2026-12-13，环境：项目 `.venv` Python 3.11.3 / pytest 9.2.0 / Node v22）
- **pytest：438 收集，437 PASS / 1 FAIL**（退出码 1）。失败项 `tests/test_char_full_chain.py::test_full_chain`（Windows 临时目录占用竞态，见 B1）。与 1 小时前归档轮结果**完全一致 → 非本轮新增失败**。
- **Node 守卫（12 个 `.mjs`）：205 PASS / 5 FAIL**，9 个脚本全绿：
  - `test_dynamic_island.mjs` 20/1（DI-2）
  - `test_ui_finalization.mjs` 12/3（P1/P3/P5，页面数 21 vs 期望 19）
  - `test_v5_ia_navigation.mjs` 32/1（IA-13）
  - 全绿：`test_asr_modal_fill`(5)、`test_bc_interaction`(19)、`test_character_stability`(22)、`test_p3_workflow_ux`(19)、`test_p6_dental_visualization`(11)、`test_p7_guards`(7)、`test_ui_credential_flow`(17)、`test_v5_liquid_fusion`(20)、`test_v5_motion`(21)。

### 7.2 历史失败 / 遗留（区分口径）
- **历史失败（已在文档中登记，非本轮引入）**：P0 看板娘三层根因（`P2_TEST_RESULTS.md`）、双 Python 服务崩溃（B6，外部 DLL 注入）、缺牙 F1 与全链耗时未达标（门禁 FAIL）。
- **环境问题**：pytest 失败含 WinError 32/267（Windows 文件占用）与 test_ui_finalization 页面数漂移——属测试/环境口径，非核心医学算法错误。
- **未验证（NOT_VERIFIED）**：看板娘真实浏览器显示（需启动 8797+8000，本次只审计不启动）；B005-R03 V4 迁移；完整医学上传闭环（IAB 限制）；多用户并发。
- **测试范围**：pytest 收集限定 `tests/`（`pytest.ini`），避免把 `docs/.../serve_test.py` 证据脚本误收（README/ini 有说明）。

### 7.3 安全与隐私
- 全量 blob + 工作区扫描：0 硬编码密钥/Token/私钥、0 `.env`、0 患者 PII、0 患者影像入库；`data/raw|annotations|processed`（disk 20GB）均被 `.gitignore` 排除（详见 `RE0-GITHUB-ARCHIVE-2026-12-13-REPORT.md` §3）。
- **授权/确认**：服务端 grant 票据（SHA-256 绑定+TTL+单次消费），测试 `test_ui_credential_flow.mjs` 17/17、`test_workflow_authorization_p2.py` 通过。
- **未用真实患者数据做未经授权测试**：本轮仅运行现有只读/合成夹具测试，未触碰 `data/raw`。

---

## 8. Git 工作区和 GitHub 归档准备情况

| 项 | 值/结论 | 状态 |
|---|---|---|
| 当前分支 / HEAD | `main` @ `1e270d34a67ab4f7e6d26c1bc0ddd7aa1a42607c` | PASS |
| 远程（`git ls-remote`，只读） | `refs/heads/main` = `1e270d3`，`refs/tags/archive-2026-12-13` = `1c9b0bd`，与本地一致 | PASS |
| ahead/behind | 0 / 0 | PASS |
| 工作区 | 干净（无已修改/已暂存）；4 个未跟踪文件 | PASS |
| 未跟踪文件 | `C盘清理报告_第一批/第二三批_2026-12-13.md`、`C盘空间审计报告_2026-12-13.md`、`re0_push_plan.json` —— 个人机器日志/临时脚本产物，**不应上传** | 明确排除 |
| 本地 Tag | `archive-2026-12-13`、`pre-kanban-fix-20261212` | PASS |
| 应归档未纳入的有效成果 | **无**。源码/文档/测试/研究均已入库；20GB 原始数据与生成产物按设计不入库 | PASS |
| 远程仓库 | `https://github.com/suian8413-ux/RE.0`（默认分支 main） | — |

结论：归档已完成且远程一致（详见 `RE0-GITHUB-ARCHIVE-2026-12-13-REPORT.md`）。本次审计**只读**，未执行任何 Git 写操作。

---

## 9. 下一阶段开发优先级（依据本报告，不代表已开始）

**P0 — 产品可用性与安全门槛**
1. 引入真实用户认证并把 `0.0.0.0:8000` 收口到 127.0.0.1/反代鉴权（B/§2.8，生产硬门槛）。
2. 收敛双状态机与三份状态映射到 V5 词表（D1/G1/G10），修 V5 chat cancel 状态脱钩（B4）。
3. 看板娘外部渲染器受控部署/纳入版本化启动，消除 8797 单点（D11/B2）；验证打开即显示。

**P1 — 核心指标达标**
4. 缺牙 F1 0.8837→≥0.98：补 trained 模型或提升骨证据/覆盖判定，处理保守 FN（门禁 FAIL）。
5. 全链 6900ms→≤2500ms：优化 3D U-Net 推理（模型加载/体素化/后处理分段瓶颈，证据 gate 报告）。

**P2 — 产品完整度**
6. 病例（case）实体与跨四源聚合器（D12），会话上下文持久化（W3）。
7. 多轮对话记忆注入 4B（W7）；默认启用中央智能的决策质量与延迟基线。
8. 统一工作空间：Character 与任务/工具/授权同屏联动（G7）。

**P3 — 工程治理**
9. SSE 统一事件通道（G3）、grant 持久化（G4）、event_id（G5）。
10. 前端外壳 `shell.js` 拆分、UI 入口口径对齐（D6/D10）；评估 `old_versions`/worktrees 的独立归档（D7/D9）。

---

## 10. 完整产品目标与当前状态之间的差距

以「完整 RE.0 产品」＝可靠、可部署、临床辅助闭环（分割→缺牙→修复→病例→智能交互）＋安全可运营 为参照：

| 维度 | 目标 | 当前 | 差距 |
|---|---|---|---|
| 医学闭环 | 分割/缺牙/修复/QC 全链可用且达标 | 功能闭环已通，F1/耗时未达标 | **性能与精度** |
| 影像输入 | 网格 + CBCT/DICOM | 仅网格，CBCT 零实现 | **重大能力缺口** |
| 病例体系 | 一等 case 实体、持久上下文 | sample 即病例、4 源散落、内存态 | **结构性缺口** |
| 中央智能 | 4B 稳定参与决策、多轮记忆 | 默认 off、记忆未注入、会话丢失 | **PARTIAL→生产级** |
| 交互 | 统一工作台 + 稳定看板娘 + 灵动岛 | 旁路组件、外部渲染单点、守卫 5 FAIL | **体验与稳定性** |
| 安全 | 真实认证、最小暴露面 | 无认证、0.0.0.0、会话级授权 | **生产硬门槛** |
| 测试 | 全绿 + 性能基线 + 长稳数据 | 437/438、Node 205/210、门禁 FAIL、多并发无基线 | **质量与基线** |
| 部署 | 自包含、可复现 | 3–4 个外部进程/venv + 仓库外渲染器 | **可运维性** |

**总体判断**：RE.0 目前处于「**医学算法主链已真实落地并入库，智能/交互/病例/安全仍是工程半成品**」的阶段。它是**功能验证级（engineering prototype）**而非**可生产交付级产品**：核心分割与几何规划扎实、诚实边界清楚；但缺临床影像输入、无用户认证、关键指标未达标、看板娘依赖外部进程、中央智能默认关闭。达到完整产品需完成 §9 的 P0/P1（安全门槛+指标达标）与 P2 的病例/记忆/统一工作台。

---

### 审计纪律声明
本次审计全程只读：未修改业务代码/配置/数据库，未删除或清理文件，未执行 Git commit/push/reset/clean，未启动会写入真实数据的流程；发现的问题仅记录未修复；所有无法在当前环境验证的项均标记 NOT_VERIFIED/NOT_MEASURED，未编造数据。
