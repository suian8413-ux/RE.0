# M3—M6 Gate 0：现场核查、真实依赖图与集成冲突登记

**计划编号**：RE0-V5-IMAGING-FULL-MIGRATION-001
**核查时间**：2026-11-08
**核查性质**：只读（git / 文件读取），未修改任何代码

---

## 1. 现场 Git 状态（以实际仓库为准）

| 项 | 实测值 |
|---|---|
| 迁移 worktree | `D:/RE.0_imaging_migration` |
| 分支 | `feature/v5-imaging-migration` |
| 迁移 HEAD | `76106c1461ef24708051f2c41e06c8995dbb9376` |
| 迁移工作区 | **干净**（`git status --porcelain` 为空） |
| 主仓 `main` HEAD | `17b11ddd6e2853146e52c5c20c1a004c1469d980` |
| `origin/main` | `b0e629b11ad2a8ba38a8bd2b96c4f7d89f122b1c`（V4.3 基线，未动） |
| 分叉 | `origin/main...HEAD` = `0 17`（本分支领先 17 提交，远端无新提交） |
| 已有 worktree | 9 个（见 §3） |

**历史提交核验**：`f61c422` / `7ae4649` / `824e4e6` / `680b618` / `1344b45` 全部存在；另有 `76106c1`（M2 报告哈希补齐）。**计划书 §2.1 列出的 5 个提交均真实存在**，但 M2 实际有 3 个提交（`680b618`/`1344b45`/`76106c1`），以现场为准。

**保护文件 blob 哈希**（与 M0 记录逐字节一致）：

| 文件 | 哈希 |
|---|---|
| `src/inference/predictor.py` | `1ec23674…` |
| `src/ui/teeth_viewer_web.html` | `c3df9d79…` |
| `src/agent/tools/project_tools.py` | `ed34f498…` |
| `src/agent/tools/registry.py` | `3924cc64…` |
| `src/agent/v5/executor_v5.py` | `61753e8d…` |

**主仓用户现场**：`M docs/notes/v43_flask.log`、`.workbuddy/memory/*.md`、多份 v431 日志、`docs/companion/p1/` 等未跟踪项 → **原样保留，不清理**。

---

## 2. M0/M1/M2 交付物复核

`docs/migration/v4_to_v5/` 下 15 份 md 全部存在；`_source_audit/` 47 份证据；`src/imaging/` 9 个 Python 模块；`m2_isolated/` 98 个文件。

- M0 结论：V4 24 路由、95 项矩阵、26 风险、8 项 P0 → 仍成立。
- M1 结论：三维视口真实加载与交互，46/46 浏览器断言 → 仍成立。
- M2 结论：`M2_PARTIAL_PASS`，8 项 P0 阻断、真实牙颌 `NOT_VERIFIED` → 本计划的起点。

---

## 3. 并行开发线（关键集成风险，必须登记）

| worktree / 分支 | HEAD | 内容 | 与本计划关系 |
|---|---|---|---|
| `D:/RE.0_character_migration` / `feature/character-system-migration` | `cdaf9ae` | Character System（桌宠）迁移 | §2.3 明确排除；不改、不评价、不覆盖 |
| `D:/RE.0` / `main` | `17b11dd` | 桌宠 P3 desktop-pet JSONL channel | 同上；改了 `src/server/app.py` + `src/character/adapters/pet_channel.py` |
| `D:/RE.0_b005_security` / `feature/b005-r02-security` | `1e3ec1b` | **服务端确认授权账本 B005-R02** | ⚠️ **功能重叠**：新增 `src/agent/v5/confirmation.py`，改 `executor_v5.py` / `v5_agent_api.py` / `workbench.html` |
| `D:/RE.0_p3_channel` / `feature/p3-pet-jsonl` | `17b11dd` | 桌宠 channel | 排除 |
| 其余 4 个 | — | V5 历史阶段分支 | 不动 |

### 3.1 与 `feature/b005-r02-security` 的冲突分析（重要）

该分支已实现 `ConfirmationLedger`：服务端 `secrets.token_urlsafe(16)` 签发、绑定 `(conversation_id, plan_id, plan_version, step_id)`、TTL 600s、单次消费、线程安全；并改 `executor_v5.execute()` 签名从 `confirm_step` → `confirmed_steps`、去掉硬编码 `confirm=True`、replan 重新落 `needs_confirmation`。

**结论**：
- 它覆盖了本计划 8 项 P0 中的 **P0-04 / P0-05 / P0-06 及部分 P0-07**（确认票据相关）。
- **未覆盖**：P0-01 / P0-08（两条下载接口任意读写）、P0-02（`TaskService.start(confirm=True)` HTTP 直驱）、P0-03（`_YES` 自然语言授权）、以及参数摘要绑定 / 撤销 / 审计等本计划 §5.2 要求。
- 本计划 §3.2 授权在**隔离 worktree** 内修 P0；§2.3/§2.4 禁止覆盖并行线。因此本分支**不 cherry-pick、不覆盖**该分支提交，而是实现独立、可验收的授权内核，并在 M6 集成报告中明确：**两条线的确认机制必须二选一或合并，绝不能并存两套账本**。
- 为避免模块名直接冲突，本分支授权内核命名为 `src/agent/v5/authorization.py`（并行线为 `confirmation.py`），并在集成清单中列出签名差异。

### 3.2 `app.py` 冲突

`main` 的 `17b11dd` 在 `app.py` 增加了 `_attach_character_runtime()` 挂接；本分支 P0-01/08 修复也要改 `app.py` 的下载路由。两处改动区域不同（启动挂接 vs 下载路由），但**同一文件**，M6 必须做逐行冲突分析，不得自动 ours/theirs。

---

## 4. M3—M6 真实依赖图

```
Gate 0 现场核查（本文件）
        │
        ▼
M3-A 八项 P0 修复 ──────────────┐
  ├─ authorization.py（票据内核） │
  ├─ executor_v5 / agent_core   │ 硬依赖
  ├─ v5_agent_api / app.py      │
  ├─ runtime/service.py         │
  ├─ agent_pipeline / chat.agent│
  └─ 下载接口 → artifact_id 约束│
        │                       │
        ▼                       │
M3-B ToolSpec 契约 + 8 工具接入 ◄┘（需要可信授权入口）
        │
        ▼
M3-C Agent 调用链（意图→参数→引用→权限→确认→Executor→适配层→反馈）
        │
        ▼
M4-A/B 后端业务接口 + 数据持久化（Artifact-Task-QCReport 关联 / 迁移回滚）
        │
        ├──────────────► M4-C 后端真实生成 viewport manifest
        │                      │
        ▼                      ▼
M4-D 前端工作台 ◄────── M1 视口（已具备）
        │
        ▼
M4-E 单一状态通道与刷新/重启恢复（D-1 裁定）
        │
        ▼
M5 全链路 / 异常 / 稳定性 / 安全回归 / 44 决策 + 21 Step 矩阵
        │
        ▼
M6 集成冲突分析（不合并 main）+ 10 份报告 + 结项
```

**硬串行**：`M3-A → M3-B → M3-C → M4-A/B → M4-C/D/E → M5 → M6`。
**可并行**：M3-A 的下载接口修复与票据内核相互独立；M4 文档可与代码同步。
**外部条件（不阻断工程）**：合规真实牙颌样本 → 医学验证 `NOT_VERIFIED`；生产部署授权 → 不在本计划范围。

---

## 5. 本计划授权边界复核

| 边界 | 状态 |
|---|---|
| 允许改 Executor / Registry / 确认机制 / 下载接口（§3.2） | ✅ **本次新增授权**，与 M0/M1/M2 的阻断状态不同，须在报告中明确说明授权来源 |
| 仅在隔离 worktree + 隔离测试 | ✅ 遵守 |
| 禁止 push / merge main / 删除他线文件 / 生产库 / 真实患者数据 | ✅ 遵守 |
| 禁止用删除权限检查、扩大默认权限、前端按钮当边界、可预测 ID、客户端 token、`confirm=True` 默认绕过 | ✅ 作为修复设计的硬约束 |
| 不改 `src/character/**` | ✅ 遵守 |
| 不写正式 `output/`、不替换正式 DB | ✅ 遵守 |

---

## 6. Gate 0 判定

**PASS**。基线可安全解释，分叉已登记，并行线冲突已识别并给出协调原则。可执行 M3-A。
