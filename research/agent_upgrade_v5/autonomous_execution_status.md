# RE.0 V5.0 自主执行总控文件

**最后更新**：2026-11-06 12:30（第二道门契约冻结完成，停在用户审查门禁）

## 当前阶段

- **已完成**：R0、U0、U1、U2（v1.1）、A0、A1U3 联合核对（第一道门 PASS WITH GAPS）、**第二道门契约修订与冻结（十份契约文档完成自检）**
- **等待用户决策**：① 第二道门验收报告确认 → 十份契约冻结生效；② 授权 A1/U3 正式代码实施（第三道门并行实施）；③ 四项 P2 开放决策（WAITING_USER/PLANNING 落库、GPU 健康降级、牙位六态配套——推荐方案已给出）
- **下一阶段**：A1+U3 按 `a1u3_contracts/A1U3_api_contract_final.md` + `a1u3/A1U3_change_scope.md` 六阶段并行实施

## 已完成阶段索引

| 阶段 | 结论 | 交付物位置 |
|---|---|---|
| Phase 0 审计 | PASS WITH GAPS | `phase0/` |
| Phase 1.1 盘点 | PHASE_ACCEPTED_WITH_GAPS | `phase1_1/` |
| Phase 1.2 工具系统 | PHASE_ACCEPTED_WITH_GAPS | worktree `2db0d51` |
| Phase 2 Agent 核心 | PHASE_ACCEPTED_WITH_GAPS | worktree `3352751` |
| **R0 独立复核** | **PASS WITH GAPS（无 P0）** | `r0/`（5 报告 + quarantine/） |
| **U0 现状审计** | **完成** | `u0/`（4 报告） |
| **U1 信息架构** | **完成** | `u1/`（4 文档） |
| **U2 高保真设计 v1.1** | **待用户最终确认** | `u2/`（9 HTML v1.1 + 参考图对照 + 修订/一致性报告） |
| **A0 接入设计** | **完成（联合核对差异 6 项登记）** | `a0/`（5 文档） |
| **A1U3 联合核对（第一道门）** | **PASS WITH GAPS（差异 D1~D6 全部为 A1 实施项）** | `a1u3/`（7 文档，存档保留） |
| **A1U3 第二道门契约冻结** | **十份契约完成，自检通过，待用户确认** | `a1u3_contracts/`（10 文档；event/state v2.0 修正第一道门 4 处结论：CREATED 已实现、task_cancelled 代码已有、Step 词表补全、Plan 当前版已持久化） |

## 已授权范围

允许：R0 ✅ / U0 ✅ / U1 ✅ / U2 ✅ / A0 ✅ / A1U3 联合核对 ✅（只读核对+文档）
需新授权：A1 正式实施、U3 正式实施（前置：联合核对报告用户确认 + 契约冻结确认）、P3 真实数据迁移（永久独立授权）

## 关键差异摘要（D1~D6，详见 a1u3/A1U3_preflight_report.md）

- **D1**：V5 会话消息持久化不存在 → A1 新增 chat_messages 表（迁移+备份+回滚）
- **D2**：事件词以生产真实小写风格为权威（A0 大写词仅为文档表述）
- **D3**：状态词三套并存 → state_contract 双向映射冻结，V5 API 白名单输出 12 态
- **D4**：tasks 无独立 steps 表（plan_json 内嵌），契约如实声明
- **D5**：V5Agent 任务尚未落库 → A1.3 实施项
- **D6**：U3 前端技术栈未定 → 待用户确认（建议原生 HTML/JS，不引入构建链）

## 当前阻断/未决问题

1. **A1U3 授权门禁**：联合核对报告 + 三契约待用户确认；正式代码实施未开始。
2. **GAP-D1**：生产 tasks.jsonl 无事件前哈希（R0 登记）；A1 起强制双哈希制度。
3. **真实 GPU 分割端到端**：UNVERIFIED，I0 单列场景。
4. **继承 P2×2**：牙位六态枚举后端未实现；GPU 检测无真实接口（A1.6 如实降级）。

## 工作区状态（最近核对 2026-11-06 11:53）

- 主工作区 `D:\RE.0` @ `main 9eda6dc`，生产数据完好（SQLite 483328B `247fc0a7…` / JSONL 66 行 48167B `38ea2509…` / plans 198）
- 开发 worktree `D:\RE.0_v5_phase1_2` @ `feature/v5-phase1.2-tool-system cfdd114`（干净）
- 测试纪律：ROOT 依赖测试仅 worktree；生产 JSONL 双哈希；端口 8021 专用
