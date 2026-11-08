# CHAR_MIGRATION_AUDIT.md — 迁移成果全面审查（Phase 1/2）

> CHAR-AUTO-001 · 交付 1/8 · 2026-11-08

## 1. Git 事实核验（全部实测）

| 项 | 指令书记载 | 实测 | 结论 |
|---|---|---|---|
| 迁移分支 HEAD | 9f6739e（笔误） | **9f6739efe001...**（指令中 9f673e9 为笔误） | 更正 |
| 基线 main | 83c2897 | 83c2897（合并前） | ✅ |
| 领先/落后 | 5 提交 | 5/0，merge-base=main HEAD | ✅ FF 成立 |
| 提交链 | 8d4c18b→9f6739e | 逐一核对一致 | ✅ |

## 2. 审查执行

- **测试复跑**：迁移 worktree 11 套件全 PASS（character 128+56+44+31；Agent/Task 7 套件）。
- **差异复审**：16→11 文件清单、非 Character 修改（R2-D01 5 文件）确认排除。
- **兄弟开发线**：feature/v5-imaging-migration（2 提交，55 文件全 docs/，零文件重叠）——合并不影响其成果。

## 3. 第二轮独立对抗审查（子代理，只读）

9 项必查逐一构造攻击序列，**7 项攻击未遂**（拒绝双路径/粘性冲掉/聚合矛盾/监听器生命周期/异常隔离/授权边界 grep 实证/C3 绕过面）。新发现 **F-N1(P1) + 7×P2 + 4×nit**：

| # | 级别 | 内容 | 处置 |
|---|---|---|---|
| F-N1 | P1 | resync 词表缺 WAITING_FOR_INPUT（重启恢复漏真实落库状态） | ✅ 修复（词表对齐 service._PLAN_TO_TASK + 测试 I-12） |
| F-N2 | P2 | 并发换 store 摘除/注册在锁外泄漏幽灵监听器 | ✅ 修复（锁内完成） |
| F-N3 | P2 | resync 返回值把 dedup 命中计为重演 | ✅ 修复（consumed 差值判定） |
| F-N4 | P2 | FIFO 淘汰后重复 resync 可复活过期等待 | 登记 B-R-01（每源单次 resync + P3 seq 兜底） |
| F-N5 | P2 | attach 先注册后快照的陈旧重演窗口 | 登记 B-R-02（P3 seq 机制同族） |
| F-N6 | P2 | C3 豁免为子串级校验 | ✅ 修复（AST 实质校验 import 在 try 内；并修复校验器自身 cg/guarded 误用） |
| F-N7 | P2 | list(500) 截断无信号 | ✅ 修复（501 探测 + resync_truncated 计数） |
| F-N8 | P2 | 换库重挂陈旧 WAITING 锁死 | ✅ 修复（跨源 attach 先 manager.reset + 测试 I-13） |
| F-N9-F-N12 | nit | is_degraded 粘性语义/显示绑定陈旧/合成事件 status/监听器重入 | ✅ 修复或文档裁定（F-N10 实现展示重绑 I-14） |

新增能力：**CharacterRuntime.resync**（attach 默认重演活跃任务，稳定 event_id 幂等）——补齐 Phase 6 链路 10（重启恢复）。提交 `d33df19`、`cdaf9ae`。

## 4. 结论

迁移成果经两轮独立对抗审查（共 13+12 项发现，全部处置），测试从 184 项增至 272 项。**Gate：PASS，进入合并。**
