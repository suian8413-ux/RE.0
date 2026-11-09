# 02 Git 关系审计（Phase 0/1）

## 提交关系图（实测 2026-11-09）

```
83c2897 (merge-base)
   ├── main:  755c84e ── e9c5705 ── b5099e8 ── ccbb13e   ← 前端 AI（Liquid Glass 重构+vendor three.js）
   │             (VISUAL-001)    └─ 纯前端足迹，后端目录零 diff
   ├── imaging: … 19bf21c ── 75aa0c6 ── 08f30b5          ← 3 个 docs-only 提交
   │              （代码与 integration 零分歧，实测 log feature/v5-integration..imaging 仅此 3 提交）
   └── integration: 83c2897 ─ …（m0-m5 全套代码）… ─ cf0a046
                    ─ ed24874(merge main@755c84e) ─ 15d0198 ─ a98961e ─ 2e656f3
```

- `git merge-base --is-ancestor feature/v5-imaging-migration feature/v5-integration`
  = false：imaging 领先 3 个**纯设计文档**提交（P0-P4 融合设计 11 文档 +
  P0 审计 4 报告），代码零分歧——将来收敛时应合并或 rebase 收编，无风险。
- main 领先 integration **3 个提交**：**全前端**（workbench.html +1023 行、
  viewer.html +429、tasks.html +313、vendor/three 本地化 +53k 行）。
  含义：**V5 切换前必须再做一次 main→integration 合并**，届时
  workbench.html 与融合线的 D3/确认链修改将产生真实冲突（见 09 风险册 R-01）。

## 昨日融合的 4 个提交逐一体检（对象级核验）

| 提交 | 审计要点 | 结论 |
|---|---|---|
| ed24874 merge | 九文件 blob 与工作树一致；confirmation.py 确实删除；conflict_evidence 9 blob 与 index 提取记录一致 | 见 03 |
| 15d0198 | service.grant_provider/_link 计划、api_client 语法、workbench D3 代码在 HEAD 仍存在 | 见 03/06 |
| a98961e | find_live/_link_plan_artifacts/单轮询器纪律在 HEAD 仍存在 | 见 04/06 |
| 2e656f3 | 14 报告 + conflict_evidence + logs 全部入库 | 见 03 |

## 未跟踪文件核查

- integration 树：0 dirty / 0 untracked —— 不存在「未提交文件被当成
  交付成果」的情况。
- main 树 39 条未跟踪（.workbuddy、docs/notes 日志、docs/companion/p1/）：
  属前端 AI 现场与历史日志，本审计不采信其内容为交付成果，亦不修改。

## 隔离与切换相关事实

- 无任何分支被 push（origin/main 仍在旧位，其余 feature 分支无远端跟踪更新）。
- 未发生 reset/clean/强制切换（reflog 无痕迹，各树状态自洽）。
