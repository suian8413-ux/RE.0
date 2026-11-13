# M3 整体验收报告（M3-A / B / C / D）

- **计划编号**：RE0-V5-IMAGING-FULL-MIGRATION-002
- **阶段**：M3 整体（工具接入 + Agent 调用链 + 安全复核）
- **基线链**：`af42dcf`（M3-B 起点）→ `5851eb5`（M3-B）→ `a7c44ac`（M3-C）→ 本轮（M3-D）
- **日期**：2026-11-08
- **结论**：**M3 PASS**

---

## 1. 四个子阶段与结论

| 子阶段 | 目标 | 交付 | 结论 |
|---|---|---|---|
| M3-A | 八项 P0 安全根因修复（统一执行门禁 / 服务端票据 / 下载安全 / 直驱阻断） | `M3_SECURITY_REMEDIATION_REPORT.md` | ✅ 7/7 + 4/4 |
| M3-B | 医学影像工具正式接入 Tool Registry（ToolSpec 12 项契约） | `M3B_*.md` 五份 | ✅ 76/76 |
| M3-C | Agent 完整调用链（意图 → 规划 → 授权 → 执行 → 反馈） | `M3C_*.md` 五份 | ✅ 104/104 |
| M3-D | R-1~R-6 专项复核 + M3 整体验收 | `M3D_SECURITY_AUDIT_REPORT.md` | ✅ 50/50 |

**M3 累计新增断言**：7 + 4 + 76 + 104 + 50 = **241 项**，
加 M1（46）+ M2（8+16）= **311 项，全绿**。

---

## 2. 验收矩阵（按计划书 §4.6 / §5.6 / §6 汇总）

### 2.1 工具层（§4.6）

| 验收项 | 结果 | 证据 |
|---|---|---|
| ToolSpec 契约完整（12 项可机器读取） | ✅ | `M3B_TOOL_SPEC_CONTRACT.md` |
| 工具注册与实际实现一致（21 个工具） | ✅ | M3-B 用例 01–02 |
| 输入输出可验证（pydantic + output_schema 强制） | ✅ | M3-B 用例 45/69–71 |
| 所有工具经统一 Executor | ✅ | M3-A T2/T7；M3-B 用例 74–76 |
| 高风险无法绕过授权 | ✅ | M3-B 用例 26–33；M3-C S3/S6/S7/S8/S9 |
| 所有执行有审计信息 | ✅ | M3-B 用例 75；M3-D R3-9/10 |
| 失败路径状态一致 | ✅ | M3-B 用例 18–25；M3-C S10 |
| 不破坏 M1/M2 能力 | ✅ | 见 §3 回归表 |
| 测试通过率 100% | ✅ | 76/76 |

### 2.2 调用链（§5.6）

| 验收项 | 结果 |
|---|---|
| 正确理解医学影像意图 | ✅ 12 类意图 |
| 正确引用文件 | ✅ 上下文继承 + 三级路径解析 |
| 正确收集参数 | ✅ `jaw`/`mode`/`export_kind`，缺省不猜 |
| 选择正确工具 | ✅ 别名 → 真实 tool_id |
| 通过统一授权执行 | ✅ 单一门禁 + 服务端票据 |
| 处理取消/失败/重复 | ✅ `cancelled` / 明确错误码 / 一次性消费 |
| 反馈真实结果 | ✅ 逐工具评估 + 中文摘要 |
| 不虚构成功 | ✅ 磁盘 / 状态机 / 审计三重保证 |
| 不丢基础对话能力 | ✅ 21 个工具能力清单 |
| 十类场景全部通过 | ✅ 104/104 |

### 2.3 安全复核（§6 R-1~R-6）

| 项 | 结果 | 备注 |
|---|---|---|
| R-1 身份认证 | ✅ | principal 服务端派生，客户端不可指定 |
| R-2 write 标签覆盖 | ⚠️ | 2 个 V4 工具缺口，P1，M6 修 |
| R-3 票据账本 | ✅ | 状态机完整，审计可回溯 |
| R-4 重复签发 | ✅ 已修 | **发现并修复真实缺陷**（同确认点可执行两次） |
| R-5 原子性 | ⚠️ | 单进程安全；跨进程不支持（架构限制，M6） |
| R-6 下载安全 | ✅ | 越界/symlink/篡改/非法名全部拦住（symlink 环境未实测） |

---

## 3. 全量回归（M3-D 变更后）

| 阶段 | 内容 | 结果 | 日志 |
|---|---|---|---|
| M3-D | R-1~R-6 审计 | **50/50** | `m3d_audit/logs/audit.log` |
| M3-C | Agent 调用链 | **104/104** | `m3d_audit/logs/reg_m3c.log` |
| M3-B | 工具接入安全 | **76/76** | `m3d_audit/logs/reg_m3b.log` |
| M3-A | 八项 P0 | **7/7** | `m3d_audit/logs/reg_m3a.log` |
| M3-A | HTTP 路由 | **4/4** | `m3d_audit/logs/reg_http.log` |
| M2 | 适配层 | **8/8** | `m3d_audit/logs/reg_m2.log` |
| M2 | 浏览器 E2E | **16/16** | `m3d_audit/logs/reg_m2_e2e.log` |
| M1 | 三维视口 E2E | **46/46** | `m3d_audit/logs/reg_m1_e2e.log` |
| **合计** | | **311/311** | 退出码全部 0 |

---

## 4. M3 期间修复的真实缺陷总览

### 4.1 P0（6 项）

| 编号 | 问题 | 阶段 |
|---|---|---|
| P0-01/08 | 下载接口可越权取任意文件 | M3-A |
| P0-02/07 | 任务直驱 / 内部旁路绕过确认 | M3-A |
| P0-03 | 自然语言当授权 | M3-A |
| P0-04/05/06 | 统一门禁缺失 / 票据可伪造 / 裸 confirm 放行 | M3-A |
| F-M3C-01 | 无会话标识时抛未捕获异常 | M3-C |
| F-M3C-02 | 伪造票据把计划钉死，形成确认流程 DoS | M3-C |
| F-M3C-03 | 多确认计划永远无法推进 | M3-C |

（P0 计数按 M3-A 的八项 + M3-C 的三项 = 11 条独立根因）

### 4.2 P1（8 项）

| 编号 | 问题 | 阶段 |
|---|---|---|
| F-M3C-06 | 查询牙数被复述为「分割出 N 颗牙」 | M3-C |
| F-M3C-07 | QC 失败原因为 `None` | M3-C |
| F-M3C-08 | 重规划只改文案不改参数 | M3-C |
| F-M3C-09 | 重规划后无新票，用户卡死 | M3-C |
| F-M3C-14 | 伪造票据尝试不进审计 | M3-C |
| F-M3D-01 | 同一确认点可被消费两次 | M3-D |
| F-M3D-02 | `export_report`/`prepare_report` write 无需确认 | M3-D（定级） |
| R-M3B-05 | 同上（M3-B 已登记） | M3-B |

### 4.3 P2/P3（7 项）

意图覆盖（3）、导出撞名（1）、提示不精确（1）、样本未继承（1）、
错误码误导（1）。

### 4.4 测试自身缺陷（4 项，全部记录）

F-M3C-T01、F-M3C-T02、F-M3D-T01、F-M3D-T02、F-M3D-T03
——含「假通过」（T02）、「测试间污染」（T03）、「与新语义冲突」（T01）。

---

## 5. 状态声明（必须明确，避免误读）

| 声明 | 状态 |
|---|---|
| M3（工具 + 调用链 + 安全） | ✅ **PASS** |
| 三维医学影像功能是否已完成迁移 | ❌ **否**。M4（持久化 / 接口 / 五区工作台）、M5（真实样本 / 医学验证 / 性能）、M6（合并 / 最终报告）未开始 |
| 真实牙颌医学正确性 | **`NOT_VERIFIED`**（全部样本为非患者公开模型或合成几何） |
| 分割算法是否被验证 | ❌ 否。M3 只验证「票据放行后确实进入工具执行」，不验证算法输出 |
| 是否接触生产数据 / 真实病例 / 生产数据库 | ❌ 否。全部在隔离目录（`m3b_isolated/`、`m3c_isolated/`、`m3d_audit/`） |
| 是否修改 V4.3.1 冻结文件 | ❌ 否（`src/inference/predictor.py`、`src/ui/teeth_viewer_web.html` 未改） |
| 是否合并 / 推送 main | ❌ 否。分支 `feature/v5-imaging-migration`，仅本地提交 |
| 是否只监听 127.0.0.1 | ✅ 是（M1/M2 E2E 全部 loopback） |

---

## 6. 未闭合项清单（交 M4/M5/M6）

| 编号 | 内容 | 等级 | 目标阶段 |
|---|---|---|---|
| F-M3D-02 | `export_report` / `prepare_report` 需加确认 | P1 | M6 |
| R-5 | 票据账本跨进程（多 worker）不支持 | P1（单进程可控） | M6 |
| C-01 | 双授权账本并存（`confirmation.py` vs `authorization.py`） | 高 | M6 §9.2 |
| R-M3B-09 | V4 输入路径不校验项目根 | 中高 | M6 |
| R-M3C-01 | 规划期 `output_dir` 同秒同名 | 中 | M4 |
| R-M3C-02 | 分割算法医学验证 | — | M5-A/B |
| R-M3C-03 | V4 14 工具无 `idempotency` 声明 | 中 | M6 |
| R-M3B-06 | 同上 | 中 | M6 |
| symlink | 越界保护未在本环境实测 | 低 | M5（Linux 补验） |

---

## 7. 交付物索引

### 7.1 报告

| 文件 | 内容 |
|---|---|
| `M3_SECURITY_REMEDIATION_REPORT.md` | M3-A 八项 P0 修复 |
| `M3B_PREFLIGHT_REPORT.md` | M3-B Gate 0 预检 |
| `M3B_TOOL_SPEC_CONTRACT.md` | 12 项契约逐条落地 |
| `M3B_TOOL_REGISTRY_REPORT.md` | 工具接入与去重 |
| `M3B_SECURITY_TEST_REPORT.md` | 14 类安全测试 |
| `M3B_FINAL_REPORT.md` | M3-B 总结 |
| `M3C_AGENT_WORKFLOW_DESIGN.md` | 调用链设计 |
| `M3C_DIALOGUE_SCENARIOS.md` | 十类场景实录 |
| `M3C_AUTHORIZATION_FLOW_REPORT.md` | 授权流与 11 项比对 |
| `M3C_AGENT_E2E_REPORT.md` | E2E 结果与覆盖矩阵 |
| `M3C_FINAL_REPORT.md` | M3-C 总结 |
| `M3D_SECURITY_AUDIT_REPORT.md` | R-1~R-6 复核 |
| **本文件** | M3 整体验收 |

### 7.2 实现

| 文件 | 角色 |
|---|---|
| `src/agent/tools/executor.py` | 唯一执行门禁（权限 / 票据 / 超时 / 审计 / 输出契约） |
| `src/agent/tools/registry.py` | ToolSpec 契约（16 键 `schema_contract`） |
| `src/agent/tools/imaging_tools.py` | 7 个医学影像工具 |
| `src/agent/tools/v5_registry.py` | V5 单一装配入口 |
| `src/agent/v5/authorization.py` | 服务端票据账本（issue/consume/inspect/reject/revoke） |
| `src/agent/v5/intent.py` | 12 类意图 |
| `src/agent/v5/planner_v5.py` | 动态规划与重规划 |
| `src/agent/v5/executor_v5.py` | 计划执行与逐步评估 |
| `src/agent/v5/agent_core.py` | Agent 门面（直答 / 澄清 / 规划 / 确认 / 摘要） |

### 7.3 测试与证据

| 路径 | 内容 |
|---|---|
| `m3_security/` | M3-A：八项 P0 测试 + HTTP 回归 |
| `m3b_isolated/` | M3-B：样本准备 + 14 类安全测试 |
| `m3c_isolated/` | M3-C：104 项调用链断言 |
| `m3d_audit/` | M3-D：50 项 R-1~R-6 审计 |
| 各目录 `failure_log.md` | 全部缺陷记录（含测试自身缺陷） |

---

## 8. 下一步

按计划书顺序进入 **M4**：

| 子阶段 | 内容 |
|---|---|
| M4-A | 数据持久化架构（产物库 / 任务 / 病例元数据） |
| M4-B | 后端业务接口（会话 / 任务 / 产物 / 下载） |
| M4-C | Manifest 与视口联动（后端唯一事实源） |
| M4-D | 前端五区工作台 |
| M4-E | 状态恢复（刷新 / 断线 / 重入） |

M3 建立的约束在 M4 继续生效：统一执行门禁、服务端票据、不虚构成功、
隔离区验证、不碰 V4.3.1 冻结文件、不合并推送 main。
