# RE0-V5-UNIFIED-INTEGRATION-001 最终验收报告

> 分支：`feature/v5-unified-integration-001`（D:\RE.0_unified，worktree）
> 基线：fusion b14f8c7 → +perf 4e702eb（Stage1 @ 2479801）→ +central 5ba16e7（Stage2 @ 3050d80）→ brain 路径归一修复（ad6df52）→ E2E 证据（a5844ef / 9c0e4786）
> 日期：2026-11-13　|　裁定：**ENGINEERING_PASS**（附 W1 性能警告与三项登记的既有问题）

---

## 1. Git 分支与提交拓扑（现场核实）

```
main (ccbb13e) ──────────────────────────────────────────┐ 全部包含于 fusion
755c84e (ui-glass-v2 tip) ──┬── central_intel (51 提交 → 5ba16e7)  [仅本地]
                            └── … → ae9e22e (morphicons tip) ─┬── perf (8 提交 → 4e702eb)  [仅本地]
                                                              └── fusion (11 提交 → b14f8c7) [与 origin 一致]

unified: b14f8c7 ── Stage1(2479801) ── Stage2(3050d80) ── fix(ad6df52) ── evidence(a5844ef, 9c0e4786)
```

- 三条源分支 HEAD 与任务书报告一致；三个源 worktree 均干净（无未提交工作被覆盖）。
- `D:\RE.0` 主工作树存在其他 Agent 的 13 个未提交修改（liquid.css 等）——**原样保留，未触碰**。
- 所有集成在独立 worktree `D:\RE.0_unified` 完成；未合并 main、未 push、未部署。

## 2. 集成前后架构

**集成前（三条独立线）**
- perf 线：原生 SPA（router.js fetch+DOMParser 换 #main、shell.js 七入口、viewport.js Three.js 生命周期、page_transition 圆幕）
- central 线：V5Brain（Qwen3-VL-4B @127.0.0.1:8010）+ 24 工具 Registry + 决策 JSON Runtime 校验 + GrantAuthority（M3-A/M4-A）+ SQLite 持久化 + recovery
- fusion 线：CharacterRuntime/ICharacterAdapter、状态词表单源（state_vocab）、事件协议 v2、G3 共享轮询、G4 凭据恢复、V5 默认入口 + V4 回退、RE0-MODEL-PRIORITY

**集成后（统一链路）**
```
用户 → SPA 统一入口（overview/workbench/character/missing/restoration…16 页）
     → V5Brain 中央决策（RE0_AGENT_BRAIN=off|auto|on；决策 JSON contract 校验）
     → V5Agent（grant_provider 接缝）→ Agent Runtime（M3-A 票据授权）
     → Tool Registry（24 工具；缺牙真实七态；修复/CBCT NOT_IMPLEMENTED）
     → 真实执行（自研分割模型 / 几何证据引擎 / path_guard 隔离）
     → 结果观察 → brain.decide_next → 动态下一步
     → 前端（任务状态 / Character Dock / 产物查看 / 真实报告）
```

## 3. 冲突解决与文件修改清单

16 个冲突文件，解决策略：

| 文件 | 策略 |
|---|---|
| runtime/service.py | 并集：central 实例ID/授权守卫 + fusion G2 phase_hint |
| executor_v5.py | central 评估器（牙数三来源/判颌置信/QC 结构化明细）+ fusion `_backfill_sample_id` 关键修复 |
| agent_core.py | central Brain 决策流 + fusion phase_hint 编排 + 确认期 RUNNING 进度同步 |
| planner.py / qc.py / store.py / segmentation.py | **以 central 版为基底重建** + fusion 的 RE0_DATA_ROOT 数据隔离移植（自动合并曾静默丢失 central 的 M4-A path_guard 与 M4-A/M6 grant 注入体系，已发现并修复） |
| app.py | central 版 + fusion 的 V5 默认入口 / V4 回退（/v4、/health、ui_switch）/ phase_hint / 数据根 |
| v5_agent_api.py | central chat 契约（confirm_step 降权为绑定比对）+ fusion G4 恢复 + capabilities 词表双键名兼容 + tool_labels |
| 前端 5 文件 | perf SPA 版本为基底；central missing/restoration 页并入 SPA（rail/topbar 外壳 + 五段样式链 + mountShell + 导航注册）；api_client 取并集 |
| 授权内核 | 统一采用 central GrantAuthority（B005-R02 账本的严格超集：参数摘要绑定/principal/实例ID/审计/撤销）；fusion ConfirmationLedger 按设计退役 |

集成适配：
- 全库剥离 `?v=perf1` 缓存参数（SPA 同文档模块图单例语义：shell 防重挂载/registerCleanup/characterState 共享）
- test 守卫对齐：SPA-2 导入风格、IA-24 语义反转（缺牙页已存在并入导航）、P1/P3/P4/L6/L9 计数 14→16 页 13→15 项
- test_agent_chat confirmation_flow：对齐 M3-A fail-closed 契约（布尔授权废除）
- test_char_full_chain L11c：P3 白名单对齐演进协议（三基础字段 + working 行可选 tool）

## 4. API 与数据契约变更

- `/api/v5/capabilities`：`states` 同时下发复数/单数键名（tasks/plans/task/plan）+ `tool_labels` 中文名映射（G2）
- `/api/v5/chat`：confirm 走 `action:"confirm"` + `confirmation_token`（服务端票据唯一授权）；`confirm_step` 仅作绑定比对输入
- `/api/v5/character`：新增 `phase_hint`（G2 PLANNING 态表达）
- 前端 api_client 新增：`confirmTask`、`sampleArtifacts`、`taskArtifacts`、`artifact`、`sampleQc`、`sampleMissing`、`viewportManifest`
- brain 计划构建（`_plan_from_proposals`）：新增 `_normalize_path_args`——path/input_path 在 Runtime 校验层相对化（根外路径原样保留由执行器 fail-closed 拒绝，不放宽安全边界）
- 数据契约无破坏性变更：state_vocab 两侧同 blob、src/character 两侧同 blob、DB schema 未改

## 5. 真实测试记录

| 套件 | 结果 |
|---|---|
| mjs 守卫（credential 17 + finalization 15 + ia_navigation 33 + liquid_fusion 20 + motion 21） | **106/106 PASS** |
| Python 核心套件（brain 18 + agent_core 11 + planner 11 + char_chain 24 + qc 15 + executor 27 + model_priority 12 + state_vocab 17 + task_store + case_context + central_intel_tools + recovery 等） | **全过**（见 §8 三个既有失败） |
| HTTP E2E（tests/e2e_central_intel.py，真实服务器 + brain=auto） | **13/13 PASS**（场景 A 只读不越界 / B 缺牙确认流+真实七态+智齿如实 UNSUPPORTED / C 修复未接入诚实 / D 不存在样本如实失败 / G 无票拒绝） |
| 浏览器 E2E（browser_use，7 项） | **7/7 PASS**（SPA 无刷新切换 / 深链 / 缺牙页 / 修复页 NOT_IMPLEMENTED / V4 回退 / 后退） |
| GrantAuthority 实证 | 签发✓ 首次消费✓ 重放拒绝✓ 参数篡改拒绝✓ 跨计划拒绝✓ |

## 6. 端到端场景裁定（任务书 §7）

- **场景 A 真实分割**：PASS——v5 会话：4B 规划 → 确认 → 真实自研分割模型 62s/14 牙/29 产物/QC 如实 WARNING；未用外部模型替换
- **场景 B 真实缺牙**：PASS——E2E B：服务端票据签发 → 真实七态（≥14 功能牙、智齿如实 UNSUPPORTED 不伪装 MISSING）
- **场景 C 组合工作流**：PASS——v6 会话：分割 3/3 后多轮续推「检查缺牙并整理报告」→ 4B 理解上下文（无需重报路径）→ 动态规划 b1 missing_tooth_analysis + b2 export_report → 逐步授权 → 真实报告 ZIP 导出。非硬编码流水线（brain 分段规划 + 观察续推）
- **场景 D 授权与恢复**：PASS——无授权拒绝✓ 授权后执行✓ 重放拒绝✓ 拒绝后票据未消费✓ replan 保留已成功步骤不重复执行✓ recovery 启动重签票（test_v431_recovery PASS）
- **场景 E 模型异常**：PASS——VLM 中途离线实证：诚实规则回退（不编造），恢复后多轮续推成功；brain 不可用/JSON 非法/未注册工具 drop_step 由 18 项 brain 引擎回归覆盖；off 模式全测试套件默认运行（历史行为兼容）
- **场景 F 前端连续操作**：PASS——浏览器 7/7（SPA 切换/深链/刷新恢复路径/后退/V4 回退/缺牙修复页状态）

## 7. W1-W9 处理情况

| # | 状态 |
|---|---|
| W1 决策延迟 | **警告保留**：本机实测 brain 决策 65-149s（NF4 4B @ RTX 5060 Laptop；evals 平均 148.7s）。关键路径规则回退已实证可用。未做虚假优化 |
| W2 超时 | 前端 CONFIRM_TIMEOUT 25min / brain client timeout 180s，实测 25s 分割轮内决策未触顶 |
| W3 会话上下文 | VLM 在线时多轮续推成功（v6 会话：无需重复路径）；VLM 离线时规则回退的上下文利用较弱（规则规划器不读历史样本）——登记为改进项 |
| W4 长任务恢复 | recovery.py 启动重签票 + TaskStore 事件重演（resync）测试通过 |
| W5 重复执行 | replan 保留已成功步骤（agent_core 测试）+ 票据单次消费（GrantAuthority 实证） |
| W6 模型不可用回退 | 实证：离线→诚实澄清/规则规划，原因随响应暴露（brain_unavailable notes） |
| W7 前端轮询 | G3 共享轮询保留（2s 单请求多订阅）；/api/v5/character 透出 phase_hint |
| W8 并发隔离 | 会话上下文按 conversation_id 隔离（WorkspaceContext 实例/会话） |
| W9 工具超时 | 工具级 timeout 字段 + 线程不可杀已知限制（文档保留） |

## 8. 登记的既有问题（非合并引入，两源线均复现）

1. `test_intent_routing.py` F04：知识查询被分类进需输入的 skill → blocked 无 fallback 说明（不编造语义保持，路由分类质量问题）
2. `test_mcp_server.py` / `test_mcp_status.py`：缺可选依赖包 `mcp`（需 `pip install mcp`，或正式依赖声明）
3. `/api/mcp/status` 500：同因缺 `mcp` 包（资源中心页面该卡片降级显示）

另：VLM 服务为外部进程（D:\RE.0_vlm_spike\.venv + scripts/vlm_service.py），本次实测中曾自行离线——生产运行建议由 run.py 自动拉起（RE0_VLM_AUTOSTART=1）。

## 9. 最终启动方式

```powershell
# 1) 启动 4B 中央决策服务（独立 venv，CUDA）
& D:\RE.0_vlm_spike\.venv\Scripts\python.exe D:\RE.0_unified\scripts\vlm_service.py `
    --port 8010 --model D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct

# 2) 启动统一工作站（8913 测试口 / 默认 8124 开发口）
cd D:\RE.0_unified
$env:RE0_AGENT_BRAIN='auto'   # off=纯规则 auto=尽力决策+诚实回退 on=严格模式
python scripts/dev_server.py  # RE0_DEV_PORT 可改端口

# 3) 访问
# V5 工作站:  http://127.0.0.1:8913/            （默认接管 → /v5/pages/overview.html）
# V4 回退:   http://127.0.0.1:8913/v4
```

## 10. 回滚方案

- 集成分支独立于所有源分支，源 worktree（RE.0_perf / RE.0_central_intel / RE.0_fusion）与主工作树未动
- 回滚到任一源线：直接切回对应 worktree 即可；或 `git worktree remove D:\RE.0_unified` + `git branch -D feature/v5-unified-integration-001`
- 集成分支内可回滚点：2479801（仅 SPA）/ 3050d80（含 Brain）/ ad6df52（路径归一修复后）

## 11. 正式合并建议（由用户决定）

```powershell
# 推荐顺序：unified 吸收了全部三线，直接作为 V5 主线
git checkout feature/v5-unified-integration-001   # 在主 worktree
# 验证后：
git checkout main; git merge --no-ff feature/v5-unified-integration-001
# push 前建议先在真实 GPU 环境复跑：python tests/e2e_central_intel.py
```

## 12. 未完成事项

- W1 延迟优化（vLLM/量化/蒸馏）——按 central 线 W1 计划后续推进
- F04 路由分类质量、mcp 可选依赖声明
- Safari 真机 / 高刷环境帧率观感（沿用前次登记）

---

**最终裁定：ENGINEERING_PASS**
统一工作站可运行、可验证：SPA 统一入口 + 4B 中央智能决策 + 24 工具 Registry + 一次性票据授权 + 真实分割/缺牙/报告全链，测试环境与生产数据完全隔离（独立 worktree 数据根 + RE0_DATA_ROOT 支持）。
