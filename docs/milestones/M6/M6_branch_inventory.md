# M6-A 分支资产盘点

> 2026-11-08 · 基准：`feature/v5-imaging-migration` @ `b550ad1`（含 M5 全部提交）
> 盘点方式：`git worktree list` / `merge-base` / 双方 diff 文件交集计算。只读，未触碰其他分支。

## 1. Worktree 与分支全景（13 个）

| 分支 | HEAD | 与迁移分支关系 | 状态判断 |
|---|---|---|---|
| `feature/v5-imaging-migration` ★本分支 | b550ad1 | — | 活跃（M5 完成） |
| `main` | 1af17d0（ahead 28） | 迁移分支领先 30 提交、落后 18 | main 收了 char002.1 文档与部分历史合并；**迁移分支未合并**（预期） |
| `feature/v5-phase1.2-tool-system` | cfdd114 | **独有 0** | 已完全包含于迁移分支 |
| `feature/v5-phase3-implementation` | 83c2897 | **独有 0** | 已完全包含于迁移分支 |
| `feature/v5-phase1.1-task-source` | dbfd555 | 独有 23（旧分叉 9eda6dc） | 独立血缘：task-source 专项，与迁移分支无文件级冲突（早期分叉） |
| `feature/character-system-migration` | cdaf9ae | 独有 7 | 其他 AI 活跃工作（Character 系统迁移） |
| `feature/char-auto-002` | 7a6e7b7 | 独有 14 | Character 联动工程 |
| `feature/char-auto-002-1` | 7a6e7b7 系 | 独有 15 | Character 可视化工作台 |
| `feature/p3-pet-jsonl` | 17b11dd | 独有 8 | 桌面宠物 JSONL 通道 |
| `feature/b005-r02-security` | 8f93292 | 独有 9 | B005 安全加固（API plumbing） |
| `feature/visual-001` | f292b4d | 独有 20 | 视觉高保真效果图 |
| `feature/v5-r3-impl` | 6732625 | 独有 3 | R2-D01 隐藏确认/状态徽标 |
| `D:/RE.0_m4a_baseline` | 8f9320c detached | — | 历史基线快照 |

## 2. 文件级冲突面（合并 main 或其他分支时的真冲突）

对每个其他 AI 分支计算「双方都改过的文件」：

| 对手分支 | 双方都改的 src/ 文件 | 冲突性质 |
|---|---|---|
| character-system-migration | `src/agent/context/store.py`、`src/server/app.py` | 见 §3 分析 |
| char-auto-002 / 002-1 / p3-pet-jsonl / b005-security / visual-001 / v5-r3-impl | 0（无双方同改文件） | 无真冲突 |

## 3. 两个真冲突文件的性质分析

### `src/agent/context/store.py`（character +66 行 vs 迁移 155+/106-）

- character 侧：**纯增量**——TaskStore 增加事件监听器（`__init__` 注册表 + `add_event` post-commit 旁路通知）。契约自述：只读消费、异常吞掉、禁止监听器内同步写同库。
- 迁移侧：TaskStore 重构（M4-A 持久化架构）。
- **判定：类型 C（业务契约）→ 兼容可合**。监听器是旁路增量，与迁移后的写库语义正交；合流时把「注册表 + post-commit 通知」移植到迁移版 TaskStore 即可，二者无语义冲突。

### `src/server/app.py`（character +28 行 vs 迁移 76+/49-）

- character 侧：**纯增量**——可选 Character 运行时挂接（None=降级，失败静默）。
- 迁移侧：任务路由与 V5 蓝图装配调整。
- **判定：类型 B（非破坏性）→ 可合**。挂接点在任务服务构造后，与迁移改动区域相邻但不重叠。

## 4. 保护声明（计划 §5.4 类型 E）

- 本分支**未修改、未覆盖、未合并**任何其他 AI 分支的工作；
- 其他分支全部在独立 worktree，工作区互不重叠；
- Character 相关集成建议（供未来合流执行者参考，不在本分支执行）：
  1. 先合迁移分支进 main（业务链路主干）；
  2. Character 分支 rebase 后按 §3 方式手工合流两文件；
  3. 合流后运行迁移分支全量回归 + Character 侧验收，双向确认。

## 5. 分支间依赖

- v5-phase1.2 / v5-phase3：已包含于迁移分支，可在确认后归档；
- v5-phase1.1（task-source）：独立专项，与影像迁移无文件交集，独立推进；
- b005-security：安全加固与迁移分支改动文件不相交，可独立合并。
