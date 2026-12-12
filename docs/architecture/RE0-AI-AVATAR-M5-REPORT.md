# RE0-AI-AVATAR-M5 · RE.0 实装报告

- 任务：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 · 阶段 M5
- 日期：2026-11-14
- 裁定：**M5 阶段门通过**（计划 §9.6 七项全过：真实页面加载/真实 4B 驱动/真实对话状态同步/Agent 状态接线/页面伺服/回正端点/降级纪律）

---

## 1. 改动清单（如实列出；全部停留在工作区**未提交**，等用户审核）

### 生产文件补丁（2 个，全部 guarded + additive）

| 文件 | 改动 | 保护措施 |
| --- | --- | --- |
| `src/server/app.py` | 3 处：`_attach_character_runtime` 内 avatar 适配器注册块（~10 行）+ 全局状态声明 + `/api/v5/character` 响应注入 avatar 活快照 + 新路由 `/api/v5/character/avatar/reset`（8 行） | `RE0_AVATAR_DISABLE=1` 一键停用；try/except 静默降级（同既有 Character 纪律：角色崩溃不影响 Agent） |
| `src/server/v5_agent_api.py` | 2 处：chat 路由 `add_message` 后 `notify_chat_input(message)`（用户输入事件源）；`_map_answer` 后 `notify_chat_answered()`（回答就绪事件源） | 双 try/except 静默；不阻塞路由 |

### 新增文件（3 个）

| 文件 | 职责 |
| --- | --- |
| `src/character/avatar/integration.py` | 运行时胶水：适配器构造 + 注册进现有 CharacterRuntime 适配器列表（**零修改** integration.py/manager.py——C3 落实）+ BridgeTransport 泵启动 + 双钩子 + 4B 决策线程 |
| `src/ui/v5/pages/avatar.html` | 角色舞台页：iframe lab 渲染（8000→8797 跨域纯展示，控制全走服务端）+ 状态面板（`subscribeCharacter` 复用，G3 契约零新增轮询）+ 隐藏/呼出/回正 + **许可署名在场** |
| `evals/avatar/m5_gate.py` | 实装阶段门脚本 |

## 2. 挂接架构（复用现有管线，不建第二套）

```
POST /api/v5/chat
  ├─ add_message → notify_chat_input(text) ──→ thinking 覆盖层
  │                                            └→ 4B 角色决策线程（~4s，GPU 串行）
  ├─ AgentV5.handle（真实任务事件 → TaskStore → CharacterRuntime 广播
  │                  → AvatarCharacterAdapter.update_state ←── 与 Pet 适配器同管线）
  └─ _map_answer → notify_chat_answered() ──→ responding 覆盖层（20s 回落）
                                                    │
                                    CommandOutbox → BridgeTransport（泵线程）
                                                    ▼
                                    RuiC-2D lab 桥（8797）→ Kujira 渲染
```

- 适配器与 CompanionPetAdapter 并列注册——现有广播管线原样复用；
- 前端状态经 `/api/v5/character` 的 avatar 字段透出（唯一状态源 + 唯一订阅入口契约保持）；
- 回正端点走 adapter → 桥（与 4B 决策同通道）。

## 3. 阶段门证据（m5_gate_20261114_170947.json，终轮 7/7）

| 门 | 结果 | 关键证据 |
| --- | --- | --- |
| 1 角色加载 | ✅ | adapters=['pet_jsonl','AvatarCharacterAdapter']，bridge_online=True |
| 2 Agent 状态接线 | ✅ | 泵 9 发送 0 失败（真实任务事件流随 M7 工作台实际使用验证——test 面板只喂独立测试管理器，既有设计如实记录） |
| 3 真实对话同步 | ✅ | **brain=on 真实对话 76.2s，泵发送 9→11**，ops 含 setExpression+act |
| 3b 4B 角色情绪 | ✅ | notify_chat_input 真实触发 4B 决策（表情通道下发实证） |
| 4 页面伺服 | ✅ | /v5/pages/avatar.html（4350B，iframe+按钮） |
| 5 回正端点 | ✅ | reset → seq=12 → 桥送达 |
| 6 降级纪律 | ✅ | 三层 guard：env 停用 / attach 静默降级 / 适配器-传输永不抛 |

浏览器实测（ZCode IAB）：Kujira 完整渲染于 RE.0 工作台页面内（截图存档），状态面板实时显示
enabled/bridge/emotion/transport/phase_hint/state，许可署名文本在场。

## 4. 调试过程四个真相（设计由此修正，全部留痕）

1. **phase_hint 方案被证伪**：实测 planning 相位只在任务规划分支设置（agent_core:204），
   纯聊天（brain_deliver/CHITCHAT）从不写——phase_hint 监视方案对聊天无效 →
   改为 chat 路由**双钩子模型**（输入/回答两个确定时刻），覆盖全部路径。
2. **静态遥测误导**：avatar 字段最初贴的是 attach 时刻返回值（无 transport 键）→
   门 2/3 读数全空；改活快照 `avatar_snapshot()` 后恢复真相。
3. **character/test 面板通道误区**：它只驱动独立测试管理器 `_character_test_manager`
   （既有设计），不广播到 adapters——门 2 改为接线证据，真实任务流归 M7。
4. **消息→意图路径差异**："你好"走 CHITCHAT 确定性快路径（秒回，先于 brain 分支）；
   分析类消息走 brain（67-110s）——门脚本轮询窗口与断言据此分型。

## 5. 回归确认

- M2 66/66、M3 14/14、M4 15/15 全绿（补丁后复跑）；
- `py_compile` 全部补丁文件通过；
- chat 主链路行为不变（brain=on 74-88s 与历史一致，回复正常）。

## 6. 已知限制（如实）

1. 真实任务事件流（EXECUTING/WAITING_CONFIRMATION 等）的端到端表现留待 M7 随
   工作台真实使用验证（接线已证：适配器在广播列表 + M2 单元已证事件→命令）。
2. confirm/replan 子路径暂无 answered 钩子（v1 覆盖主 handle 路径）。
3. avatar 页未进导航组（shell.js 归并行线，URL 直达）；char-stage 立绘嵌入
   character.html 需与并行 AI 协调，暂以独立页替代。
4. 渲染端仍依赖 lab 服务（8797）独立进程；产品化打包（vendor 直引）归 M6。

## 7. 分支与提交策略（等用户决策）

所有改动停留在当前工作区（feature/v5-ui-morphicons-001 分支上，未提交）。
建议：用户审核后创建 `feature/v5-ai-avatar-001` 分支提交本线文件
（src/character/avatar/**、tests/test_avatar_*.py、evals/avatar/**、
src/server/app.py、src/server/v5_agent_api.py、src/ui/v5/pages/avatar.html、
docs/architecture/RE0-AI-AVATAR-*.md）——不裹挟并行线的未提交资产。
