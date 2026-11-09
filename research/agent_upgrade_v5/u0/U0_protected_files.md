# U0 保护文件清单

**约束来源**：V5.0 各阶段方案 + 本计划书（前端零改动 Phase 1.x 延续至 U3 门禁）。

## 一、绝对保护（本轮 R0/U0/U1/U2/A0 全阶段零改动）

| 文件 | 保护理由 |
|---|---|
| `src/ui/teeth_viewer_web.html` | 计划书 §9.3 + 历史阶段约束；U3 实施须用户批准的独立修改方案 |
| `output/agent/agent_context.db`（及 -wal/-shm） | 生产 SQLite；P3 前禁止任何写操作 |
| `output/agent/tasks.jsonl` | 生产 JSONL；R0 已确立双哈希登记制度 |
| `output/agent/plans/`（198 个） | 生产计划数据（F-3 第三存储） |
| `output/` 其余产物目录（2994 个产物） | 用户真实分割产物 |
| `data/` | 输入影像数据 |
| `research/agent_upgrade_v431/` | V4 结项资料 |
| `research/agent_upgrade_v5/phase0/`、`phase1/` | 阶段 0/1.x 审计文档（保护，不覆盖） |
| `research/agent_upgrade_v5/r0/quarantine/` | R0 事件证据 |
| `.workbuddy/` | 用户工作区资料 |
| 模型权重（`models/`、finetuned 等） | 未经评测禁止改动 |

## 二、分支保护

- `main` @ `9eda6dc`：生产基线，U3 前不动。
- `feature/v5-phase1.2-tool-system` @ `cfdd114`：V5 代码基线，A1 在此继续。
- `feature/v5-phase1.1-task-source`：另一工作流，不触碰。
- 本轮新文档写入主工作区 `research/agent_upgrade_v5/{r0,u0,u1,u2,a0}/`（未跟踪新增，不覆盖任何文件）。

## 三、生产环境操作纪律（R0 确立）

1. 生产 tasks.jsonl 任何接触前后 SHA-256 双登记。
2. ROOT 依赖型测试仅在 worktree 运行。
3. Backup API 副本为唯一合法 SQLite 分析途径。
4. 端口 8000/8010 为用户服务保留，测试用专用端口。
