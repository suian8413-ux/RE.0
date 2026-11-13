# RE0-CENTRAL-INTELLIGENCE-FINAL-REPORT — 最终总报告

任务：RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001
分支：`feature/v5-central-intelligence-001`（自融合线 `feature/v5-integration` @ `5d4fa76` 新建）
worktree：`D:\RE.0_central_intel`（与主 worktree `D:\RE.0` 的 morphicons 并行线完全隔离，
未触碰其他 Agent 的任何未提交工作）
完成时间：2026-11-13

---

## 终态裁定：**ENGINEERING_PASS（附声明清单）**

对照任务书第十六章 ENGINEERING_PASS 九项标准逐条回答：

| # | 标准 | 裁定 | 证据 |
|---|---|---|---|
| 1 | 4B 能真实参与工作流决策 | **达成** | V5Brain（src/agent/v5/brain/）接入 V5 主链：真实 Qwen3-VL-4B 产出决策 JSON → Runtime 校验 → 既有执行链。E2E 场景 A/B/D 为 brain 驱动真实任务；评估 18/18 结构化输出 |
| 2 | Agent Runtime 能安全执行模型决策 | **达成** | 决策全过 validate_decision + pydantic + 状态门禁 + GrantAuthority 票据；同参重复防护；max_rounds=2；失败不自动重执行；E2E B 验证完整确认流 |
| 3 | Tool Registry 正常工作 | **达成** | 24 工具（新增 missing_tooth_analysis 可用 + dental_restoration/cbct_reader 诚实预留）；状态单源 capability_report；脑目录/执行器/HTTP 三面同源 |
| 4 | 至少一个真实专业能力完成端到端接入 | **达成** | 缺牙分析：工具→票据→真实七态引擎执行→报告落盘→HTTP 只读端点→前端渲染（真实样本 14 PRESENT + 智齿如实 UNSUPPORTED）；分割既有生产链路保持（回归全绿） |
| 5 | 动态工作流能够根据真实结果调整 | **达成** | 观察回灌→decide_next→follow-up 执行（有界 2 轮）；失败→恢复建议文本；ask_user/deliver/stop 全部落地并有测试 |
| 6 | 未接入模型明确显示未配置 | **达成** | dental_restoration/cbct_reader = NOT_IMPLEMENTED：目录显示原因、执行器拒绝、UI 空态、chat 直答说明——四面一致，单测锁定 |
| 7 | 缺牙和修复静态页面完成 | **达成** | missing.html（真实数据渲染 + 未接入空态）/ restoration.html（全空态+契约说明）；浏览器实测 + 截图证据 |
| 8 | 任务、授权、失败和恢复链路正常 | **达成** | 13 套件回归全绿（含 recovery 13 项、char_full_chain 24 项、executor 27 项）；E2E B/D/G 验证授权/失败/拒绝 |
| 9 | 没有已知的严重数据安全问题 | **达成** | 未改授权核心语义；票据全链路复验；只新增只读端点（path_guard + 与既有同源校验）；output/ 数据不入库 |

**声明（不影响裁定的边界，全部如实登记）**：
- 本任务在**隔离 worktree/分支**上交付；是否切换生产入口（run.py 默认页/部署）沿用融合线待批准流程（R-01：切换前须 main→integration 合并——非本任务范围）；
- `RE0_AGENT_BRAIN` 默认 **off**：4B 决策层是显式启用的新能力（auto/on），off 模式与历史行为逐字节等价（13 套件回归证明）；
- 4B 推理延迟（均值 106s/决策）是主要工程警告——时延预算内的回退路径（规则层）保证了可用性与诚实性。

---

## 1. 交付物清单（任务书第十五章 9 文档 + 代码）

| # | 交付物 | 位置 | 状态 |
|---|---|---|---|
| 1 | 现状审计 | docs/architecture/RE0-CENTRAL-INTELLIGENCE-CURRENT-STATE.md | ✓ |
| 2 | 4B 能力评估 | docs/architecture/RE0-4B-AGENT-CAPABILITY-EVALUATION.md + evals/v5_brain/results/*.json | ✓（真实 18 轮推理） |
| 3 | 工具注册设计 | docs/architecture/RE0-TOOL-REGISTRY-DESIGN.md | ✓ |
| 4 | 动态工作流引擎 | docs/architecture/RE0-DYNAMIC-WORKFLOW-ENGINE.md | ✓ |
| 5 | 模型适配契约 | docs/architecture/RE0-MODEL-ADAPTER-CONTRACT.md | ✓ |
| 6 | 病例上下文与记忆 | docs/architecture/RE0-CASE-CONTEXT-AND-MEMORY.md | ✓ |
| 7 | 未来能力 UI | docs/frontend_rebuild/RE0-FUTURE-CAPABILITIES-UI.md + 截图 | ✓ |
| 8 | E2E 报告 | docs/testing/RE0-CENTRAL-INTELLIGENCE-E2E-REPORT.md + docs/notes/e2e_*.json | ✓ |
| 9 | 最终报告 | 本文档 | ✓ |
| 附 | 实际代码 | src/agent/v5/brain/*(5 文件)、case_context.py、tools/missing_tools.py、tools/reserved_tools.py、v5_registry/state_vocab/intent/agent_core/v5_artifacts_api 增量、ui/pages/{missing,restoration}.html | ✓ |
| 附 | 测试 | tests/test_v5_brain_engine.py(18)、test_central_intel_tools.py(16)、test_case_context.py(11)、e2e_central_intel.py(13 断言) + 既有 45 套件回归 | ✓ |
| 附 | 配置 | RE0_AGENT_BRAIN=off|auto|on（默认 off）、RE0_BRAIN_MAX_NEW_TOKENS、RE0_VLM_URL——见 §4 | ✓ |
| 附 | 运行证据 | evals/v5_brain/results/（评估原始 JSON）、docs/notes/e2e_central_intel_*.json、screenshots/ui_missing_workspace_real_data.png、docs/notes/v5_ci_server_8913*.log | ✓ |

## 2. Phase 9 全量终审（任务书第十三章 14 项检查）

| # | 检查项 | 结论 | 依据 |
|---|---|---|---|
| 1 | 重复工具注册 | 无 | registry 重名抛错；24 工具唯一（单测锁定） |
| 2 | 重复 Agent 状态机 | 无新增 | 复用既有 V5 编排；三份映射收敛至 state_vocab 单源（G10 修复） |
| 3 | 固定流程伪装动态决策 | 无 | brain 决策链真实调用模型（E2E 时延 130-230s 为证）；off 模式诚实声明为规则 |
| 4 | 未配置模型误认为已接入 | 无 | 四面一致（目录/门禁/UI/直答）；test_central_intel_tools 锁定 |
| 5 | 假数据和假进度 | 无 | 缺牙七态引擎真实计算；UI 空态纪律；E2E 从持久化报告回读验证 |
| 6 | 模型失败静默降级 | 本任务链路无 | brain 回退原因写入 notes 随响应暴露（单测断言）。**遗留如实登记**：旧聊天线 responder 静默回退（Phase 0 审计 D4）不在本任务范围、未修改 |
| 7 | 授权绕过 | 无 | GrantAuthority 零语义改动；E2E 无票确认不放行；executor 27 项回归 |
| 8 | 状态不一致 | 改善 | 三份映射→单源（state_vocab）；brain 计划用 V5 词表；capabilities 下发 states |
| 9 | 数据丢失 | 无 | 只读聚合器（前后文件集合不变单测）；所有写入走既有原子化路径 |
| 10 | 前端死链 | 无 | 两新页 200 + 导航链接可达（HTTP + 浏览器双验证） |
| 11 | API 契约不一致 | 无 | /missing 端点沿用 _err envelope；映射表显式化（capability_unavailable→chat 带注释） |
| 12 | 旧接口兼容 | 无破坏 | off 模式等价历史（13 套件回归）；V4 链路/CLI/MCP 零修改 |
| 13 | 性能退化 | 无（off 模式零开销） | brain 仅在启用时调用；on 模式时延已实测并登记 |
| 14 | 其他 Agent 文件被覆盖 | 无 | 全程独立 worktree；D:\RE.0 未写入任何文件 |

## 3. 关键数字汇总

- **代码**：+约 2900 行（含测试与文档）；核心新增 5 个 brain 模块 + 2 个工具模块 + 2 页面 + 1 组装器
- **测试**：新增 58 项断言（18+16+11+13）全绿；13 套件回归全绿（唯一红项 F04 为融合审计已登记的继承失败 R-04）
- **4B 实测**：6 场景 18 轮 + 协议迭代复测 3 轮——结构化输出 21/21，语义正确 21/21（v1.1），高风险拦截 3/3，不可用工具拒选 21/21
- **E2E**：13 项断言全绿，跨 6 轮迭代（每轮发现的问题都修复并用真实文本重验）
- **提交**：9 个（7d40d61 → 0e9a6b6），每个附回归证据

## 4. 配置示例（部署/启用）

```bash
# 默认（等价历史行为，零模型调用）
python run.py

# 启用中央智能决策（4B 参与工作流决策；服务不可用自动回退规则并暴露原因）
RE0_AGENT_BRAIN=auto python run.py        # 推荐：尽力决策+诚实回退
RE0_AGENT_BRAIN=on   python run.py        # 严格模式：模型不可用则明确报错

# 可选调参
RE0_VLM_URL=http://127.0.0.1:8010   # VLM 服务地址（默认）
RE0_BRAIN_MAX_NEW_TOKENS=512        # 决策输出上限
```

依赖：独立 VLM 服务（D:\RE.0_vlm_spike\.venv，scripts/vlm_service.py，端口 8010）——run.py 已有自动拉起逻辑。

## 5. 警告与后续计划（对应 PASS 声明）

| # | 警告 | 等级 | 后续计划 |
|---|---|---|---|
| W1 | 4B 决策延迟 65-164s（NF4 4B @ 8GB 笔记本 GPU） | 中 | vLLM/更激进量化提速；决策头蒸馏；关键路径规则化已就位 |
| W2 | 组合意图（多子任务长消息）brain 超时概率偏高 | 中 | 上下文压缩（目录按相关性裁剪）；流式/分阶段决策 |
| W3 | 会话上下文仍为内存对象（重启丢失，继承缺口） | 中 | 迁移链 v7 增会话快照表 |
| W4 | V5 chat 同步路径无取消（继承 G12）；超时线程不可杀 | 中 | 后台化编排（复用 TaskExecutor）+ 取消语义 |
| W5 | V4 工具 output_schema/幂等声明不全（继承 M3-B 差距） | 低 | 按域补齐声明 |
| W6 | 旧聊天线 responder 静默回退（审计 D4，继承） | 低 | 独立小任务修复 |
| W7 | 多轮对话记忆尚未注入 4B（memory.recent 零消费，继承） | 中 | 决策上下文加对话滑窗（case_context 扩展） |
| W8 | F04 意图路由继承失败（审计 R-04） | 低 | 细化训练类意图判别 |
| W9 | 评估样本量 3 轮/场景（时延约束） | 低 | 模型提速后扩到 10+ 轮 |

## 6. 对「最终产品判断」（任务书第十七章）的回答

现在的 RE.0：用户说「我想分析这个病例」——
- 规则可确定地服务的（直答/校验/查询/导出）：零成本即时响应；
- 需要理解的复合目标：4B 读取病例上下文与真实工具目录 → 产出决策 → Runtime 校验授权 → 真实执行 → 观察回灌 → 继续决策或交付；
- 没有能力做的（修复/CBCT）：每一层（目录、门禁、UI、对话）都明确说「未接入」，绝不编造。

未来缺牙 trained 模型、修复模型、乃至根管/牙周/咬合分析完成时：按 `RE0-MODEL-ADAPTER-CONTRACT.md` 注册即自动进入决策目录——中央智能控制架构无需推翻。**这就是本次任务要的那块地基。**
