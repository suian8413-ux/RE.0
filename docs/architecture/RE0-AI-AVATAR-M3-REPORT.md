# RE0-AI-AVATAR-M3 · 真实 4B 模型接入报告

- 任务：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 · 阶段 M3
- 日期：2026-11-14
- 裁定：**M3 完成**（计划 §7.4 场景 A-H 全部真实闭环通过，零伪造模型驱动）

---

## 1. 交付物（纯新增）

```
src/character/avatar/brain.py    AvatarBrain 角色决策大脑 + 决策契约校验 + FakeVLM 测试桩
tests/test_avatar_brain.py       14 项单元检查（FakeVLM 固定 JSON 模式，计划 §7.1 允许并明确区分）
evals/avatar/m3_scenarios.py     8 场景真实闭环 harness（真实模式）
evals/avatar/results/            4 轮真实运行证据 JSON（m3_scenarios_*.json）
```

复用声明（计划"不建第二套大脑"）：模型调用 100% 复用 `src/agent/vlm/http_client.py.HttpVLMClient`
（含其禁代理处理），服务为 RE.0 现有 `scripts/vlm_service.py`（Qwen3-VL-4B-Instruct NF4 @ 127.0.0.1:8010）。

## 2. 决策契约（§7.2）

- 模型输出：`{state, emotion, motion, priority, duration_ms, reason}`（≤96 token，中文理由）。
- **状态权限收敛（C1 落实）**：模型仅可输出对话覆盖层三态（responding/speaking/interrupted）；
  权威状态（idle/listening/thinking/executing/waiting_confirmation/success/warning/error）一律由
  真实事件（CharacterManager 词表）决定，模型越权输出被 validate 拒绝。
- 能力协商：motion ∉ manifest → 拒绝并记录（与 M2 BridgeRenderer 双层防护）。
- 宽容解析：Qwen json_mode 偶发把 null 写成字符串 `"null"` → 视为 null（实测触发过）。
- 非法/空输出/超时/不可达 → **安全降级 neutral**，不影响正常对话（计划 §7.2）。
- 防洪（§7.3）：在制合并（最新事件单槽）+ 最小间隔 + 决策历史留证（60 条环形）。

## 3. 真实闭环证据（§7.4 终轮 2026-11-14 16:03，evidence m3_scenarios_20261114_160316.json）

| 场景 | 驱动方式 | 4B 决策（真实输出） | 桥命令 | 判定 |
| --- | --- | --- | --- | --- |
| A 用户问候 | **真实模型** 3.7s | happy + nod + p1（"友好回应用户问候，展现欢迎姿态"） | setExpression+act | ✅ |
| B 复杂医学问题 | **真实模型** 4.4s | curious + nod + responding（"用户提出专业分析需求，需展现专注与耐心"） | setExpression+act | ✅ |
| C 模型开始回答 | 事件驱动 | 不调模型（§6.1：状态由真实事件触发） | 覆盖层 responding | ✅ |
| D 回答结束 | 事件驱动 | 轻 nod + 覆盖层清除 | act | ✅ |
| E 用户打断 | 事件驱动 | 清动作队列 + interrupted + 停止说话 | act | ✅ |
| F 任务执行 | 真实事件+**真实模型** 4.3s | serious + nod（"任务执行中保持专注"） | act | ✅ |
| G 等待确认 | 真实事件+**真实模型** 4.4s | serious + nod；**状态伴随 tilt 由事件层抢占下发** | act×2 | ✅ |
| H 任务失败 | 真实事件+**真实模型** 4.1s | concerned + shake + p4（"任务失败，需用户注意中断原因"）——**无成功表现** | act×2 | ✅ |

**延迟数据（C1 关键证据）**：角色决策（96 token）热服务实测 **3.7-4.4s，均值 4.2s**；
对比 V5 全量决策（512 token）历史 65-164s/均值 106s —— 低 token 决策路径快约 **25 倍**，
具备准实时驱动可行性。冷启动首轮实测 16-27s（M3 首轮），已在报告中如实区分。

四轮运行全程模型调用 20 次，0 次伪造（每轮 evidence JSON 含模型原始响应原文）。

## 4. 过程中修复的设计缺陷（全部回归验证）

1. **覆盖层越权**（首轮发现）：模型输出的 responding/interrupted 曾压住权威的
   WAITING_CONFIRMATION/ERROR（违反 §6.2 优先级）→ 修复：覆盖层仅在对话态
   （idle/listening/thinking）生效，权威硬状态永远优先。
2. **状态伴随动作被吞**：调度器残留模型动作压住状态切换的伴随动作（G 的 tilt）→
   修复：权威状态**切换**时伴随动作以 PRIORITY_ATTENTION 提交（可抢占常规动作）。
3. **重发同类动作被渲染差分拦截**：新增调度轮次检测（started_at）→ 强制重渲染。
4. **NameError 静默吞事件**：PRIORITY_ATTENTION 未导入导致 G/H 全 0 命令（被 try 捕获）→
   修复 + harness 快照增加 last_errors 防再次静默。
5. **模型字符串 null**：宽容解析（实测 Qwen 输出 `"state": "null"`）。

## 5. 环境坑（第 3 个宿主限制，已破解并留档）

**Electron 页面长期隐藏 → Chromium 冻结 renderer**（rAF 停 + 定时器停 + JS 全停）：
页面 /hello 由桥侧应答正常，但 /next 轮询全停 → 桥命令 120s 超时（实测 ms=120014）。
破解：avatar-control 页加 WebAudio 保活（0.001 增益振荡器保持 audible 状态免冻结）+ rAF 垫片。
命令实测 0.058s 恢复。生产实装的隐藏暂停策略归 M5/M7 决策。

## 6. 已知模型判断瑕疵（设计已兜底，如实记录）

- H 场景模型两次输出 state=interrupted（任务失败语境）——提示词已约束仍偶发；
  **无实际影响**：composer 对权威硬状态忽略覆盖层，effective state=error ✓。
- G 场景模型未选 tilt（选 nod）——状态伴随 tilt 由事件层独立下发，双层互补 ✓。

## 7. 对 M4/M5 的接口

- M4 口型：`interact({"type":"speech","viseme":<id>})` 已通（manifest 5 viseme 映射到位）；
  接 RE.0 TTS/音频事件即可。
- M5 集成：组合根只需三件——`AvatarCharacterAdapter.initialize(profile)` + 把
  CharacterRuntime 的状态/事件喂给 update_state/notify + BridgeTransport.start()；
  4B 决策触发点挂 chat 生命周期（M3 harness 已验证的事件形态）。

---
*证据：evals/avatar/results/m3_scenarios_{152425,152822,153321,153700,154642,160316}.json（六轮全真实）；*
*全部新文件未提交，等待用户审核。*
