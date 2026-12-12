# INTRAORAL_SEGMENTATION_MIGRATION_REPORT.md — 迁移执行报告

> 结论先行:**未执行生产迁移**——按任务书 §十一.4「所有候选均未达到生产准入门槛时不得强行替换」。已完成的迁移准备工作全部就绪且行为验证通过。

## 1. 已完成

| 项 | 状态 | 证据 |
|---|---|---|
| 7 份选型报告核验(P0) | ✅ 关键发现全部独立复核(SHA-256 三方一致/链路分叉/no_cut 触发/拓扑统计/守卫逻辑),2 处口径微差已记录 | `_p0_verify/`+p0_verify_stats.py 输出 |
| 统一基准(P1) | ✅ 38 例分层(76 颌)+官方口径评测库+防炸护栏 | `D:\RE0_SEG_BENCHMARK\`(cases.csv/eval_lib/tin_official_eval/eval_harness) |
| 基线全量实测 | ✅ 152 次零失败,两条件完整数字 | results/baseline/(逐例 JSON+metrics 汇总) |
| TIN 运行时攻坚 | ⚠️ 打通到 GPU 前向(4 项版本偏移逐项击破),语义头未达 | run_tin.py+shim+logs_tin_smoke.txt |
| 适配层框架 | ✅ 行为验证 9/9+守卫 19/19 | 工作树 D:\RE.0_seg_adapter |
| 许可终审 | ✅ NC-ND 三重证据+issue #8 实时状态 | LICENSE_FINAL_CHECK |

## 2. 未执行(及原因)

| 项 | 原因 |
|---|---|
| 生产模型替换 | 无候选通过许可硬门槛(§十一.4 不得强行替换) |
| TIN 适配器实现 | 前置=TIN 准入(ckpt 匹配+许可);避免为未达标候选写死实现 |
| 影子对比/灰度/生产切换 | 依赖替换决策 |
| git commit/push | 任务书 §九 禁止;工作树保留待审 |

## 3. 当前生产状态(如实)

- legacy 模型继续按现状运行(未扩大使用范围;未删除/覆盖/重训);
- **合规风险已代码化**:许可白名单默认拒绝 legacy 商用路由——但注意:主树生产代码未接入该白名单(工作树未合并),**当前生产上 legacy 的商用状态维持原样**,该合规决策需管理层裁决(udini 授权/换数据/换模型三选一);
- 建议**立即无争议落地**(不依赖换模型):将工作树的 QC 质量门+no_annotation 透传合并入生产(与 qc.py 其他 AI 修改协调后)。

## 4. 版本与可复现

- 基准环境:RE.0 venv(torch 2.11.0+cu128)+新增运行时包(清单见 LICENSE_FINAL_CHECK §3)
- 全部命令/日志:logs_baseline.txt、logs_tin_smoke.txt、_p0_verify/
- 未删任何原始数据/权重/历史产物
