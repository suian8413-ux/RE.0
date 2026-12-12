# RE0-CHARACTER-KUJIRA-FULL-AUTONOMOUS-001 · M0-M7 全面审计（合并）

- 日期：2026-11-14（终验时刻新鲜核验）
- 方法：既往七阶段证据映射（RE0-AI-AVATAR-M0..M6-REPORT.md，全链路在档）+ 本轮新鲜状态实测
- 裁定：**无阻断项** → 直接进入 M8 实施方案。发现 1 项须在 M9 修复的活体缺陷（B-1 队首阻塞）。

---

## M0 Git 与环境审计（新鲜实测）

| 项 | 值 |
| --- | --- |
| 分支 / HEAD | `feature/v5-ui-morphicons-001` @ 68ec5f0 |
| 工作区 | 35 条未提交路径（本线 avatar 文件 + 并行线 assets/研究目录，互不重叠） |
| 并行 AI | Character 线（src/character 既有实现已冻结迁移版）、角色管线线（assets/character_expression/ 80 文件零引用）、UI 线（liquid.css 1 行空白）——**全部未触碰** |
| 服务四件套 | :8000 RE.0（pid 7208）✅、:8010 VLM ✅、:8796 RuiC-2D ✅、:8797 lab ✅ 全 LISTENING |
| 前序交付 | RE0-AI-AVATAR-SYSTEM M0-M10 全部完成（验收矩阵 A-L PASS），代码未提交待审 |

## M1 公模资产审计（Kujira p01）

- SHA-256 基线 24/24 OK（`ruic-zcode-baseline-sha256.txt`，本轮复测）——原始工程零修改；
- 能力：livliv-model v4、24 层、表情 smile/shy/angry/sad（各带 talk 变体）、口型 f0-f4、
  播放器内置动作 nod/shake/tilt/hop/shy、CC BY-NC-SA 4.0（禁训练/禁商用/须署名）；
- 加载渲染：lab 控制页实测载入（M1 21 断言 + M6 切换门）；换装 1.2s。

## M2 RuiC-2D 控制审计

- 播放器 API 面：setExpression(act,weight)/act(nod|shake|tilt|hop|shy)/blink/lookAt/neutral/
  view/snapshot/puppet.params（15 参数带钳制）/idler.lv 注意力系统——M1 运行时自省在档；
- 口型：三帧状态机（mouthOpen+vowel）+ voice.js 振幅管线；
- **iframe 冻结**：Electron 宿主窗口最小化 → 渲染器冻结（rAF/定时器/JS 全停）；
  已部署 WebAudio 保活（0.001 增益）+ rAF 垫片 + avatar.html 重载按钮——但用户实测仍有冻结发生（本轮 M2 复现：桥 ping 10s 无响应）；
- **★ 活体缺陷 B-1（M9 必修）**：桥命令 FIFO + 页面冻结中拿走的命令永不返回结果 →
  **队首阻塞**饿死后续全部命令；解冻后陈旧命令还会迟到执行（陈旧 load 可能覆盖新状态）。

## M3 Character 架构审计

- 现有 10 态状态机 / 15 词封闭事件 / ICharacterAdapter 6 方法契约——**零修改复用**（C3）；
- AvatarCharacterAdapter 已在生产组合根注册（adapters=['pet_jsonl','AvatarCharacterAdapter']，本轮实测）；
- 角色注册表 registry 白名单（M6 门 5 实测 traversal/unknown 拒绝）；默认角色 ruic2d_p01_kujira_test ✓；
- 统一状态源 /api/v5/character（avatar 字段活快照）+ subscribeCharacter 单轮询契约；
- 真实事件源：chat 双钩子（notify_chat_input/answered）+ TaskStore 事件广播。

## M4 展示位置审计（三位置现状）

| 位置 | 现状 | 问题 |
| --- | --- | --- |
| avatar.html | iframe 渲染端（Kujira） | **当前冻结中（本轮复现用户症状）**；重载按钮已交付 |
| character.html 角色展示 tab（char-stage） | 😊 emoji 占位 | 立绘未接入（P5 预留）——本任务核心交付点 |
| 工作台（charWidget 药丸 / 灵动岛） | emoji glyph 状态指示 | 并行线 UI，职责=状态指示非立绘展示（不重构，§8 边界） |
| **重复渲染/独立状态风险** | ✅ 已实证 | M6 门跑翻转事故：双控制页实例竞争消费桥命令队列——**三位置统一后必须单命令消费者** |

## M5 Agent 与 4B 联动审计

- 真实链路在档：chat 双钩子 → AvatarBrain（HttpVLMClient 复用，96 token 热服务 ~4.2s）
  → ACP → 适配器 → 桥（M5 gate3：真实对话 76.2s，泵 9→11）；
- Mock 与真实严格区分（FakeVLM 仅单元测试；20 轮对话 M9 全真实）；
- 模型繁忙降级：在制合并 + 最小间隔 + neutral 回落 + GPU 串行排队（M3 证据）；
- 现状 phase_hint=''，任务态 WAITING_CONFIRMATION（真实事件流在跑）。

## M6 性能审计（RTX 5060 Laptop 8GB）

- 桥 RTT p50 30.5ms / **p95 47ms**（目标 <150ms）；getParams p95 35.7ms；换装 1174ms；
- FPS 34.8（隐藏节流态，音频保活生效时）；4B 角色决策 ~4.2s 热服务；
- 资源共存：NF4 4B 显存 2.72GB + WebGL 渲染并存实测（M3-M9 全程同机）；10min 浸泡 646 命令 0 错误；
- 隐藏/恢复耗时：恢复=重载按钮（1s 级）；自动恢复为 M9 交付项。

## M7 许可审计

- Kujira：CC BY-NC-SA 4.0——非商业 / 须署名「Kujira：上善无形、ZipZipPipe（CC BY-NC-SA 4.0）；模型：LivLiv」/
  禁单独分发 / **禁 AI 训练**（4B 仅驱动端合规）——manifest.license 与 LICENSE.md 核对一致；
- 代码许可分层清楚：RuiC-2D MIT、播放器运行时 Apache-2.0、RE.0 私有——**不相等同**（✓）；
- 署名在场：avatar.html 页面 + manifest.attribution；char-stage 嵌入时随舞台保留（M9 检查项）。

## 审计结论与 M9 必修项

**无阻断项**。带入实施的硬要求：
- **B-1 队首阻塞**：桥加命令 TTL（页面跳过陈旧命令）+ pending 超时放行；
- **多实例命令竞争**（M6 事故）：三位置统一后渲染实例≥2（avatar.html + char-stage + 直连页）
  → 必须 Leader/Standby 协议：唯一 Leader 消费桥命令，状态经 BroadcastChannel 广播，
  Standby 本地应用同参数（各画布独立渲染，状态单源）；
- **冻结自愈**：Standby 心跳检测 Leader 失联 → 自动接管；页面冻结恢复后自动重同步；
- char-stage 嵌入按 CHARSTAGE-EMBED-PROPOSAL 执行（本任务明确授权应用补丁提案）。
