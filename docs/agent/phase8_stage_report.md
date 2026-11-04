# 阶段八报告：整合部署（RAG 主链路 + 端到端冒烟 + 全量回归）

> 完成时间：2026-11-04 23:00 ｜ 执行人：AI 高级架构师 ｜ 依据：《RE.0 4B 专业 AI 助手升级总任务书 V2.0》（最后一阶段）

## 1. 本阶段目标

验证配置 C（RAG 注入）→ 组装端到端生产链路 → 全量回归 → 部署文档，将阶段一~七基建收拢为可用的专业 AI 助手。

## 2. 实际完成内容

- 配置 C 全量评测：事实题注入 BM25 top-3 片段，50 题完整对照；
- 生产链路 `scripts/agent_pipeline.py`：AgentRouter（阶段五）→ Skill/ToolRegistry（阶段三/一）→ RAG（阶段二）→ 4B 合成，含 ambiguous 附参考答案、`--no-vlm` 轻量模式、`--adapter` 可选 LoRA、`--confirm` 安全开关；
- 三条路径端到端冒烟全部通过（skill 0.1s / ambiguous+RAG 37s / retrieved+合成 51s）；
- 全量回归 **24/24 测试文件全部通过**；
- 部署文档 `docs/agent/deployment.md`。

## 3. 新增文件

| 文件 | 说明 |
|---|---|
| `scripts/agent_pipeline.py` | 端到端生产链路（REPL/单次查询） |
| `docs/notes/config_c_results.json` + `config_c_run.log` | 配置 C 逐题结果 |
| `docs/agent/deployment.md` | 部署文档（环境/用法/选型结论/安全边界） |
| `docs/agent/phase8_stage_report.md` | 本报告 |

## 4. 修改文件

- `evals/baseline/run_baseline.py`：新增 `--rag`（事实题 RAG 注入）与 sys.path 补全；评分逻辑未动（保证跨配置可比）；
- `scripts/agent_pipeline.py` 内部迭代修正：`StepRecord` 字段（step/ok/detail）。

## 5. 核心实现说明

- RAG 注入：`RagRetriever.search(q, top_k=3)`（BM25，索引过期自动重建），片段带 path/heading/lines 引用，提示词要求"仅依据片段回答 + 来源行"；
- 链路分支：ambiguous → 候选澄清 + RAG 参考；skill → 结构化步骤/证据输出；retrieved → 双通道检索 + 4B 合成；
- 环境补齐：spike venv 安装 mcp 2.3.0（链路依赖 MCPBridge）。

## 6. 测试与验证

- 端到端冒烟 3 例："模型能分割智齿吗？"（ambiguous → 正确给出不支持说明并引用 `docs/project_kb/04_fdi.md`）；"01343APK 的检测结果怎么样"（retrieved → 合成回答含样本颌位与输出位置）；"列出 output 目录下的病例"（skill completed）；
- 回归：逐文件运行 `tests/test_*.py` 24 个，全部通过。

## 7. 测试结果（核心结论：RAG 路线验证成功）

| 配置 | 事实 | 工具 | 证据 |
|---|---|---|---|
| A 裸 4B | 37.91% | 100% | 100% |
| B1 LoRA SFT（阶段七最佳） | 48.33% | 95% | 90% |
| **C 裸 4B + RAG** | **75.00%** | **100%** | **100%** |

- C 相对 A：**事实 +37.1pp**（11 题改善/2 题波动/7 题持平），工具与证据零回退；
- C 的失分全部为 BM25 召回未命中（F03/F08 检索到无关片段时模型**正确拒答**而非编造），另 F16 被评分器 forbid 子串误伤（"不是 CBCT"含"是 CBCT"，实际答对）——真实事实正确率约 77.5%；
- **最终选型：裸 4B + RAG 为主管道，LoRA 不上生产**；后续优化点在检索召回，不在训练。

## 8. 遗留问题

- 含具体 sample_id 的查询走检索回退而非工具直调（Router 消解表待扩充），回答可用但非最优；
- 受限执行工具（run_jaw_classifier 等 5 个）待权限模型授权；
- 评分器子串匹配噪声（保持口径一致性未修，已注明）；
- RAG 召回优化（top_k=5、查询改写、按 heading 分块）可作为后续增强项。

## 9. 风险与注意事项

- 生产链路依赖 spike venv 的 bitsandbytes/mcp；若换机需按 deployment.md §2 重建环境；
- SAFE_ACTION 需确认机制默认开启，勿在无人值守场景加 `--confirm`；
- RAG 索引自动重建依赖源文件 mtime，文档大改后首次查询会稍慢。

## 10. 与任务书的对照（八阶段全部完成）

| 阶段 | 交付 | 状态 |
|---|---|---|
| 一 只读审计 | D1~D15 缺陷清单与修复 | ✅ |
| 二 检索 | src/agent/retrieval/（零新依赖） | ✅ |
| 三 Skills | 8 个 Skill + 四态结果 | ✅ |
| 四 MCP | 官方 SDK 2.3.0，8 只读工具窄白名单 | ✅ |
| 五 Router | 三层分类 + AUTO_FILL + 消解表 | ✅ |
| 六 基线 | 配置 A：37.91/100/100 | ✅ |
| 七 SFT | B1/B2/B3 三轮迭代，结论指向 RAG | ✅ |
| 八 整合部署 | 配置 C 验证 + 生产链路 + 回归 24/24 | ✅ |

## 11. 后续建议（非任务书范围）

1. RAG 召回优化（预期事实 75% → 85%+）；
2. Router 消解表扩充（sample_id 直调工具）；
3. 受限工具权限模型（需您授权）；
4. SFT 若重启：数据 ≥300 条多角度复述 + 验证集早停，仅教风格/边界。

## 12. 是否建议进入下一阶段

**任务书八个阶段全部完成，无下一阶段。** 建议进入收尾：确认部署文档与生产链路满足您的日常使用需求后结项；上述 §11 增强项可作为新任务书另行规划。
