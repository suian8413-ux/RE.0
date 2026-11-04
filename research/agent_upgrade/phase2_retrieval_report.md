# 阶段二报告：完善项目知识检索系统（V3.0）

> 完成时间：2026-11-05 00:35 ｜ 基准：`f45e21b` 之后 ｜ 依据：《进化总任务书 V3.0》§八 阶段二

## 1. 阶段目标

建立项目知识地图（12 篇，代码优先、可追溯）；补齐检索缺口；修复 F5（历史数字区分）；产出检索测试集与能力评估报告。

## 2. 实际完成内容

- **项目知识地图 12 篇**（`docs/agent/project_map/`）：project_overview / directory_structure / architecture / data_pipeline / model_registry / api_and_tools / segmentation_workflow / quality_control / task_lifecycle / permissions / test_and_metrics / known_issues。每篇标注基准 commit，事实全部来自今晚实测与真实 `ls`/metrics 核对；
- **F5 修复（权威数字锚定）**：`model_registry.md` 登记判颌分类器当前评估记录（`models/agent/jaw_classifier_metrics.json`：val accuracy=1.0，240 样本），并显式警示文档中 99.58% 等历史数字漂移——检索"分类器准确率"时权威来源排名第一（实测见 §5）；
- **检索系统缺口修复**：发现并修复 `iter_source_files` 整目录排除 `docs/agent/` 导致知识地图不入索引的缺陷（豁免 `project_map/`）——索引 364 → **421 文档**；
- **同义词扩展表扩充**：+注册表/算法 2 组（累计 16 组）；
- **检索测试集 15 题** + runner（纯检索层评测，无 VLM）。

## 3. 新增文件

`docs/agent/project_map/`（12 篇）、`evals/v3_stage2/{testset_retrieval.json, run_retrieval_eval.py}`、`docs/notes/v3_stage2_retrieval_results.json`、本报告。

## 4. 修改文件

- `src/agent/rag/ingest.py`：源文件遍历豁免 `project_map/`（3 行，注释说明）；
- `src/agent/rag/retriever.py`：`_SYNONYMS` +2 组。
- 均属阶段二"完善检索系统"授权范围；`tests/test_agent_rag.py` 4/4 通过确认无破坏。

## 5. 检索能力评估（15 题实测）

| 维度 | 得分 |
|---|---|
| 文件定位 file_locate | 4/5（80%） |
| 项目事实 facts | 5/5（100%） |
| 知识地图 map | 5/5（100%） |
| **总体（top5 召回）** | **14/15 = 93.33%** |

- F5 验证：R10"当前上下颌分类器的准确率"→ `model_registry.md` **rank 1**，权威数字（1.0 + 漂移警示）优先于历史数字；
- 残差：R02"注册表代码在哪"（top5 未命中 gold，词形差异），后续可加 symbol 级检索；
- 索引自动失效验证：修复前 project_map 新文件不触发 stale（缺陷），修复后正确触发重建。

## 6. 任务书条款对照

| 条款 | 状态 |
|---|---|
| 项目知识地图 12 篇 | ✅ |
| 文件检索/代码搜索/文件读取/结构提取/训练指标查询 | ✅（既有，已验证） |
| 模型权重信息查询 | ✅（MCP checkpoints + model_registry.md） |
| 历史任务查询 | ⚠️ 按条款"如果项目已有相应数据源"——无统一记录系统，已如实登记（task_lifecycle.md），建设属阶段五 |
| 来源证据 | ✅（path/heading/lines 贯穿） |
| 代码与文档不一致以代码为准并记录差异 | ✅（known_issues.md D3/D6/D7/D9 + model_registry 漂移警示） |

## 7. 遗留问题与风险

- R02 类词形差异残差（1/15）；
- 知识地图需随代码演进维护（建议：阶段八整合时把"更新 project_map"纳入流程）；
- `docs/agent/` 其余过程文档仍不入索引（设计如此，防历史缺陷描述污染问答）。

## 8. 测试命令与结果

- 检索评测：`evals/v3_stage2/run_retrieval_eval.py` → 93.33%
- RAG 回归：`tests/test_agent_rag.py` → 4/4
- 全量回归：25 文件（见提交前执行，25/25）

## 9. 是否建议继续

**当前阶段已完成，是否批准进入下一阶段（阶段三：建设任务规划与 Agent Router 增强）？**

说明：Agent Router 基础（三层分类/sample 直调/权限拦截）已在 V2.0 与修复批次就位，阶段三的重点将是任务书要求的**跨 Skill 任务计划 Schema + 多步骤执行状态处理 + 多步任务测试集**（对应审计 T01 缺口）。
