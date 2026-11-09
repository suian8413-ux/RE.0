# 01 环境基线报告（Phase 0）

审计时间：2026-11-09 ｜ 审计者：V5 Phase1 后端独立审计（RE0-V5-PHASE1-BACKEND-AUDIT-001）

## Worktree 清单（15 个，实测 git worktree list）

| Worktree | 分支 | HEAD | 与本审计关系 |
|---|---|---|---|
| D:\RE.0 | **main** | **ccbb13e** | 前端 AI 工作区（3 个新提交，见 02）——**不触碰** |
| D:\RE.0_v5_integration | feature/v5-integration | 2e656f3 | **审计对象**（融合终态提交，工作树干净 0 dirty） |
| D:\RE.0_imaging_migration | feature/v5-imaging-migration | 08f30b5 | 只读对照基线 |
| 其余 12 个 | b005/char002/p3/ui-v2/v5-impl/v5-phase…/visual001/m4a-baseline | — | 并行历史线，只读 |

## 融合对象状态核验

- feature/v5-integration @ 2e656f3 = RE0-V5-AUTONOMOUS-CODE-FUSION-001 终态提交：
  `git status --porcelain` = **0 条**（无未提交文件可冒充交付成果）。
- 提交链：ed24874（merge）→ 15d0198（G-P0-01/G-P5）→ a98961e（G-P8）→ 2e656f3（docs）。

## 运行服务（netstat 实测，全部未触碰）

| 端口 | PID | 绑定 | 判定 |
|---|---|---|---|
| 8000 | 48348 + 48628（两个监听者） | **0.0.0.0** | V4 生产服务（内存 ~735MB ×2，疑主备/双进程）——**生产，禁触** |
| 8123 | 43092 | 127.0.0.1 | 其他会话实例（遗留存活） |
| 8124/8125/8126 | 5828/25212/47112 | 127.0.0.1 | 其他会话实例 |
| 8133 | 无 | — | 昨日融合任务隔离服务，已停止，端口空闲；运行时审计复用 |

## 并行开发任务确认

- **前端 AI 在 main 直接提交**（e9c5705 → b5099e8 → ccbb13e），工作区
  D:\RE.0 有 39 条未跟踪/修改条目（.workbuddy 记忆、docs/notes 日志、
  docs/companion/p1/ 等）——全部**不触碰**。
- 前端 AI 在 feature/v5-integration 工作树**零存在**（0 dirty）→ 本审计
  在该树内的工作无覆盖风险。
- main 新提交文件足迹：src/ui/v5/**（55 文件，含 vendor/three 本地化）
  ——**后端目录（src/agent、src/server、src/imaging、scripts、run.py）零触碰**
  （`git diff 755c84e..ccbb13e -- <backend paths>` 为空，实测）。

## 保护纪律声明（全程遵守）

未执行 reset/clean/checkout 覆盖/强制切分支；未删除 worktree；未停止
任何在跑服务；未触碰生产库与真实用户数据；本阶段全部代码工作为**只读
审计 + 隔离测试**，不修改任何前端文件。
