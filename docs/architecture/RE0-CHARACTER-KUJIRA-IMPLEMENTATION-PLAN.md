# RE0-CHARACTER-KUJIRA-FULL-AUTONOMOUS-001 · 实施方案（M8）

- 日期：2026-11-14
- 输入：M0-M7 合并审计（B-1 队首阻塞、多实例命令竞争、冻结自愈三大硬要求）
- 原则：复用 M0-M6 全部既有模块（适配器/协议/桥/registry），新增仅限渲染端协议层与 char-stage 嵌入

---

## 1. 核心架构决策：Leader/Standby 渲染协议（三位置统一）

### 备选方案对比

| 方案 | 优点 | 缺点 | 裁定 |
| --- | --- | --- | --- |
| A. 仅 avatar.html 渲染，其他位置嵌 iframe 同一画布 | 零新协议 | 多 iframe 显示同一 8797 页 → 该页仍是唯一消费者，但用户直连页/多标签仍会竞争；iframe 视觉尺寸受限 | 弃 |
| B. 每页独立渲染 + 各自消费桥命令 | 实现最简 | **多消费者竞争**（M6 事故根因），状态漂移 | 弃 |
| C. 每页本地渲染（各自 Player 画布）+ **Leader 唯一消费桥命令，状态经 BroadcastChannel 广播，Standby 本地应用同参数** | 单命令消费者 ✓；多页显示一致 ✓；Leader 冻结/关闭自动故障转移 ✓；无跨页 canvas 共享难题 | 需新协议层（~120 行） | **采纳** |

### 方案 C 协议设计（渲染协议 v3）

```
桥命令（8797 /__bridge）
   │ 唯一消费者 = Leader 页（选举：BroadcastChannel 心跳 + localStorage 租约）
   ▼
Leader 应用命令到本地 Player → 广播 {modelId, params快照, expression, motion事件}
   ▼ BroadcastChannel "re0-avatar-render"
Standby 页（char-stage iframe、其他标签）→ 本地 Player 应用同参数 → 显示一致
```

- **选举**：页面启动 → 抢租约（localStorage `re0.avatar.lease`，10s TTL，心跳 2s）；
  租约有效者=Leader；Leader 每 2s 广播全量状态快照 + 事件增量；
  Standby 连续 6s 收不到快照 → 视为 Leader 死亡 → 重新抢租约（故障转移）；
- **冻结自愈**：Standby 自身不消费桥命令 → Leader 冻结不影响 Standby 显示；
  Standby 接管后自己成为 Leader 从桥续命令——用户任意窗口冻结，其他窗口的角色继续动；
- **B-1 修复**：桥 pending 超时（120s）放行 + 页面执行前检查命令时间戳（>30s 陈旧命令
  直接跳过并回 result:expired）——陈旧 load 不再覆盖新状态；
- **状态单源**：Standby 的显示状态=Leader 广播（来自桥/ACP），非本地自造（§"不能各自维护独立状态"）；
- **表情/动作语义**：standby 收到的是参数快照与动作事件，本地以相同钳制规则应用。

### 模型一致性

- Leader 加载/切换模型 → 广播 modelId → Standby 本地 `player.load(同 id)`；
- localStorage `re0.avatar.active` 为持久层（boot 恢复沿用）。

## 2. 改动清单（全部落点）

| 文件 | 动作 | 内容 |
| --- | --- | --- |
| lab `public/avatar-control-m6.js` → 重命名 `avatar-renderer.js`（v3） | 重写 | Leader/Standby 协议 + embed=1 + B-1 客户端 TTL 跳过 + 保活沿用 |
| lab `public/avatar-control.html` | 改 script src | 引 v3 |
| lab `server.mjs` 不动；`bridge-preload.mjs` | 小改 | pending 超时后放行队列（B-1 桥侧） |
| `src/ui/v5/pages/character.html` | **按提案嵌入** | 角色展示 tab stStage 加 iframe（?embed=1）+ 署名行——本任务授权应用 CHARSTAGE-EMBED-PROPOSAL |
| `src/ui/v5/pages/avatar.html` | 微调 | 重载按钮语义不变；状态面板加 leader/standby 标识 |
| `src/character/avatar/integration.py` | 不动 | 服务端单消费者不变（泵）；registry 默认 p01 已成立 |
| `evals/avatar/kj_e2e.py` | 新增 | M10 的 18 场景 e2e |

不动：src/character 既有文件、Agent Runtime、灵动岛、医学管线、保护文件、RuiC-2D 原始工程。

## 3. 展示位置统一后的形态

| 位置 | 渲染 | 命令消费 | 状态来源 |
| --- | --- | --- | --- |
| avatar.html | 本地 Player | Leader 时消费 / Standby 时广播应用 | 桥（经 Leader） |
| character.html char-stage | 本地 Player（embed=1 纯角色） | 同上（任意实例可为 Leader） | 同上 |
| 直连 8797 页（开发用） | 本地 Player | 同上 | 同上 |

三页同资源（registry 唯一 modelId）、同协议（ACP→params 快照）、同状态源（桥经 Leader）——
满足"不能各自维护独立状态"。

## 4. 资源控制

- 多页并存 = 多 WebGL 上下文：Standby 页在 `document.hidden` 时暂停渲染循环
  （visibilitychange），可见时恢复——同屏通常仅 1-2 个可见实例，8GB 显存充裕；
- 低资源方案：事件驱动（快照广播 4Hz + 动作事件），无逐帧网络传输。

## 5. 风险与回退

- 协议缺陷 → 回退=v2 单实例模式（v3 文件独立命名，回滚=改回 HTML script src）；
- BroadcastChannel 不可用（极旧内核）→ 自动降级为单 Leader 独占（其余页显示静态提示）；
- char-stage 嵌入冲突 → diff 单块可逆删除。

方案定稿，直接进入 M9 实装。
