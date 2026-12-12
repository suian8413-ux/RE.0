# Batch006 第三轮：执行摘要

**批次：** `V5-BATCH-20261107-006` 第三轮
**时间：** 2026-11-07 19:12 ~ 19:25（GMT+8）
**结果：** 2 个模块 `IMPLEMENTED + UNIT_TESTED`，265 项测试通过，生产零变化，**已停止**

---

## 一、做了什么

| # | 模块 | 交付 | 测试 |
|---|---|---|---|
| 1 | **B006-R01** 状态词兼容 | 2 文件 / +14 -3 行 | 81 项 |
| 2 | **Character System 第一批** | 9 新文件 / 890 行 | 184 项 |
| — | **合计** | 11 源文件 + 4 测试文件 / +2145 -4 | **265 项全通过** |

**提交：** `0cc8567`（主）+ `cb535b0`（双模块名守卫），分支 `feature/v5-r3-impl`，worktree `D:\RE.0_v5_impl`

---

## 二、三个关键数字

```
265  自动化测试通过，0 失败
  0  生产文件变化（四文件哈希 + plans 198 全一致）
  0  服务启动 / 浏览器 / pip install
```

**负向对照**：对未修复代码跑同一套测试 → 9 项 + 8 项失败（exit 1）。**证明不是恒真断言。**

---

## 三、修复的真实效果

```
BEFORE  WAITING_FOR_CONFIRMATION  →  label="WAITING_FOR_CONFIRMATION"  cls=b-muted    actions=[]
AFTER   WAITING_FOR_CONFIRMATION  →  label="等待确认"                  cls=b-warning  actions=["confirm","reject"]
```

同一个语义状态，两个词，一个裸奔。**修的是这个。**

`canConfirm` 也从 `taskStatus === 'WAITING_CONFIRMATION'` 改为 `taskState(taskStatus).actions.includes('confirm')`——消除第二处硬编码源。

---

## 四、必须如实说的三件事

### 1. 确认按钮"能用但不安全"

`confirmation_token` **全仓零校验点**，`confirm_step` 无签名/无 nonce/无过期。
修复让按钮从"不出现"变成"出现可点"，**没有收紧任何权限**。

`B006-R01 = DISPLAY_FIXED + SECURITY_NOT_IMPLEMENTED`，**不是 `ACCEPTED`**。

### 2. 原定的"1 张截图验收"做不到

- `tasks.html` 是 **12 行占位页**（页面写着"阶段 2 接入"），不显示任何任务
- `workbench.html` **不读数据库渲染**，`renderPlan` 只在 `/api/v5/chat` 响应后调用

**所以哪怕 8032 连着有 12 条 `WAITING_FOR_CONFIRMATION` 的库，页面上也看不见它们。**

详见 `04_authorization/r3s_runtime_safety_request.md` §0，需裁定 `R3-D07`。

### 3. 两份规划文档存在冲突，本轮做了裁定

`r3a` 说 normalize 对未知事件返回 `None`，`r3b` 说 `diagnostic_write` 不丢弃。
**采用后者**（生产库真有 1 条 `diagnostic_write`，丢弃会掩盖数据质量信号）。

`step_succeeded` 也**不判定"全部完成"**——manager 没有计划上下文，推断只能靠猜。

---

## 五、四词状态（严格区分）

| 模块 | IMPLEMENTED | TESTED | INTEGRATED | ACCEPTED |
|---|---|---|---|---|
| B006-R01 | ✅ | ✅ UNIT | ❌ | ❌ |
| Character 第一批 | ✅ | ✅ UNIT | ❌ | ❌ |
| G1 隔离验证 | ❌ | ❌ | ❌ | ❌ |
| R3-S 视觉验证 | ❌ | ❌ | ❌ | ❌ |

**Character 第一批没有 HTTP 入口、没有前端消费、没接 Agent 事件流——它是"能跑的状态机"，不是"能看见的看板娘"。**

---

## 六、等你的 8 个裁定

| ID | 事项 | 推荐 |
|---|---|---|
| `R2-D01` | 确认按钮：显示（当前实现）还是隐藏（改 1 行） | **需你定**（涉及安全 vs 可用） |
| `R3-D01` | G1 增补 S1/S2/S3 三项观测点 | A 接受 |
| `R3-D02` | G1R-A2a 是否保留（可省略） | A 保留 |
| `R3-D03` | R3-S 方案：A 静态 harness / B Flask 手测 / C 不验证 | **A** |
| `R3-D04` | 是否批准起 8032 | A 批准 |
| `R3-D05` | 是否批准 Edge headless 截图 | A 批准 |
| `R3-D06` | 是否批准新增 `state-badges.html`（研究用） | A 批准 |
| `R3-D07` | 是否接受"12 条历史任务显示"当前不可验证 | A 接受，改验新任务路径 |
| `R3-D08` | 视觉未验证是否影响验收等级 | A 保持 `UNIT_TESTED` |

**另需补正**：`R2-D09` / `R2-D12` / `R2-D14` 在本轮上下文中无记录，请补正内容。

---

## 七、最有价值的一条建议

**优先做 `B005-R02`（token 校验），而不是继续扩 Character。**

理由：本轮唯一"高"等级风险 `B006R3-R01` 的根因就是它。现在确认按钮已经可见可点了，而校验仍然是零。**功能越完善，暴露面越大。**

---

## 八、文件地图

```
round3/
├── 00_preflight/round3_isolation_record.md        隔离记录（worktree/路径/双模块名实测）
├── 01_g1/g1_pre_execution_verification.md         G1 五项核对（发现 create_app 才是首个写入点）
├── 02_implementation/
│   ├── b006_r01_report.md                         B006-R01 实施报告（含 BEFORE/AFTER 快照）
│   └── character_system_report.md                 Character 实施报告（含 7 处偏离说明）
├── 03_verification/production_integrity_report.md 生产核验（ALL_UNCHANGED）+ Git 记录
├── 04_authorization/r3s_runtime_safety_request.md  8032 运行时安全核查 + 3 方案
├── 05_backlog/open_items_and_risks.md            未完成事项 + 风险（7 新增 / 0 关闭）
├── test_output/                                   6 份原始日志（含负向对照）
└── round3_summary.md                              ← 本文件
```

---

**本轮已完成并停止。**
