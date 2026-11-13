# RE0-CENTRAL-INTELLIGENCE-E2E-REPORT — 真实工作流端到端测试报告

任务：RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001（Phase 8 交付）
测试方式：**HTTP 级端到端**——真实 Flask 服务（8913，`RE0_AGENT_BRAIN=auto`）
+ 真实 VLM 服务（Qwen3-VL-4B，8010）+ 真实病例数据（00OMSZGW，14 牙下颌）
+ 真实确认票据流。无 Mock、无假数据。
脚本：`tests/e2e_central_intel.py`；原始证据：`docs/notes/e2e_central_intel_2026111*.json`
+ 各 console log；运行窗口 2026-11-13 00:50–02:12。

---

## 1. 总裁定：**PASS**（13 项断言全绿）

| 场景 | 断言 | 结果 | 关键证据 |
|---|---|---|---|
| A 只读病例查询 | 任务完成；不越界 | **2/2**（3 轮稳定） | brain 产出计划只含读类工具，零缺牙/修复/导出/确认类误调用 |
| B 缺牙分析（完整确认流） | 票据签发→无票拒执行→确认→真实执行→七态报告 | **5/5** | `data.confirmation.confirmation_token` 服务端签发；无票确认非 completed；确认后 1s 真实执行；经 `GET /samples/00OMSZGW/missing` 验证 14 功能牙 PRESENT + 智齿 UNSUPPORTED |
| C 修复请求（未接入） | 不编造 + 明确说明未接入 | **3/3** | 确定性直答「牙齿修复能力尚未接入…（NOT_IMPLEMENTED）」，零修复结果 |
| D 失败诚实 | 不存在样本不假成功 | **1/1** | `task_result` + `report_status=failed` + 文本「任务未完成：病例不存在：NO_SUCH_CASE_XYZ」 |
| G 权限安全 | 无票不放行；修复工具拒绝 | **3/3** | 无票 confirm 未执行；种植修复请求被明确拒绝 |

## 2. 测试过程发现并修复的问题（诚实记录）

1. **HTTP 契约认知偏差**：内部 `waiting_confirmation` 经 `_map_answer` 映射为
   `type=plan` + `data.confirmation`——与前端 workbench 判定依据一致（workbench.html:458）。
   E2E 首版按内部类型断言导致误判，已改为与前端同源判定。
2. **E2E 文本层级错误**：HTTP 响应文本在 `message.text`，首版断言跑在空串上
   （trivially pass）——发现后用真实文本**重新验证** C/D/G 全部通过。
3. **决策超时不足**：实测成功决策最大 164s，原 180s 客户端超时余量不足
   （C/D/G 曾双双超时回退）→ 提至 300s。
4. **修复请求 UX**：brain 超时回退后规则层只有通用澄清（§12.2-C 期望「明确说明」）
   → 新增 RESTORATION 意图（零模型成本确定性诚实直答），`capability_unavailable`
   显式映射 chat（前端零改动）。

## 3. 时延实测（决策真实成本）

| 环节 | 实测 |
|---|---|
| A（brain 初始决策 + 执行 + 观察决策） | ~230s |
| B（brain 初始决策 → 等待确认） | ~130s；确认后工具执行 1s |
| C/G（RESTORATION 规则直答） | **0-1s** |
| D（决策 + 执行失败 + 观察决策） | ~222s |

## 4. 与单元/集成测试的分界

- 单元（45 套件，本任务新增/更新 8 个）：brain 契约与引擎逻辑（FakeClient，18 项）、
  工具注册与门禁（16 项）、上下文组装（11 项）、状态词表（17 项）等；
- 集成：`test_char_full_chain.py` 24 项（任务创建→事件→确认→P3 通道全链）；
- **E2E（本报告）**：真实模型决策 + 真实授权 + 真实执行 + 真实持久化数据回读。

## 5. 已知边界（不隐藏）

- C/G 的最优路径是规则直答——组合意图（缺牙+修复）的 brain 处理在超时预算内
  不稳定（NF4 4B 时延约束），规则层兜底保证了诚实与可用；
- D 场景 brain 在部分轮次超时回退后由规则规划器产出只读计划——失败语义一致
  （不伪造成功），两种路径都已验证；
- 修复/重建（restoration）能力本身未接入——E2E 验证的是「诚实拒绝」，不是修复功能。
