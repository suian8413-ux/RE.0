# P2_COMMIT_INTEGRATION_MATRIX.md — 集成演练冲突矩阵（P2 阶段实测）

> 演练现场：worktree `D:/RE.0_v5_integration`（feature/v5-integration = imaging@cf0a046），
> `git merge main`（755c84e）已执行、冲突未解决——现场原样保留供续作。

## 冲突矩阵（9 文件）

| 文件 | 冲突块 | 规模 | 语义级别 | 融合策略 |
|---|---|---|---|---|
| src/agent/context/store.py | 1（整文件级 534↔1091 行） | **重** | imaging=m4 版本化迁移框架完全重写（persistence/context_schema.py+备份+事务）；main=事件监听器钩子+recent_events | **imaging 版为基体**，将 main 的 add_event_listener 钩子+recent_events 移植进 imaging 版（两处增量，约 40 行） |
| src/agent/v5/executor_v5.py | 3 | 中 | imaging=确认链改造+D1 三字段评估器；main=B005-R02 confirmed_steps 授权 | **语义级融合**：imaging 确认链为主体，逐块比对 main 的 confirmed_steps 是否已被 imaging 方案覆盖（大概率覆盖→取 imaging 侧，main 侧残留登记） |
| src/agent/v5/agent_core.py | 8 | 中 | imaging=确认账本接线+truth-001 修复；main=B005-R02 ConfirmationLedger | 同上——两边各自实现了确认账本！需对照合并为单一实现（这是**安全敏感融合**的核心） |
| src/server/app.py | 1（1-2864 整文件） | **重** | imaging=医学 V5 路由+存储改造；main=Character 接线+character API+glass 静态 | 融合：imaging 路由为主体 + main 的 character 接线/路由（_attach_character_runtime、/api/v5/character、/character/test）+ imaging 医学路由 |
| src/server/v5_agent_api.py | 2 | 小 | imaging=医学路由演进；main=confirmation_token 读取+error 型映射 | 逐块合并（小） |
| src/ui/v5/index.html | 1 | 小 | imaging=三维工作区入口卡；main=Character 入口卡 | 两卡都保留 |
| src/ui/v5/js/api_client.js | 1 | 小 | imaging=确认链修复；main=character()+confirmationToken | 合并（两者兼容） |
| src/ui/v5/pages/workbench.html | 1 | 中 | imaging=m1 三维工作区重构；main=凭据流+character widget | **逐块融合**（两边都大改，workbench 是两边功能交汇点） |
| tests/test_v5_agent_core.py | 1 | 小 | main=workspace API 测试演进；imaging=确认链测试 | 以 imaging 确认语义为准+main 断言保留 |

## 双确认机制对照（安全敏感融合核心）
| 维度 | imaging 确认链（be07e4e+cf0a046） | main B005-R02 账本（ConfirmationLedger） |
|---|---|---|
| 凭据 | 前端确认链修复（api_client/workbench） | 服务端 Ledger 签发 token（128bit/单次/TTL/绑定四元组） |
| executor | D1 三字段评估器 | confirmed_steps 逐步骤授权 |
| 融合裁定建议 | **以 imaging 链为基体**（其经 truth-001 真实取证），把 main Ledger 的 TTL/单次/绑定强项作为增量核验 | — |

## 提交分类（36 提交逐类）
- m0 docs×2 / m1 三维工作区 / m2 医学核心隔离 / m3 工具注册+P0 安全×8 / m4 存储框架+恢复+实例标识 / m5 验收 36 场景 / g3 真实链路+D1 / truth-001+D2 / g6g7 切换准备 —— **全部属"必须集成"**（本计划主角）；无实验性/无关提交迹象（逐条见 git log）。
- main 侧 18 提交（Character/UI）**同样必须保留**——融合非取舍。

