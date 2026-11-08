# P3_IMPLEMENTATION_REPORT.md — P3 桌宠通道实现报告

> CHAR-AUTO-001 · 交付 6/8

## 1. 交付物

| 文件 | 内容 |
|---|---|
| `src/character/adapters/pet_channel.py`（约 320 行） | `CompanionPetAdapter`（ICharacterAdapter 实现）+ `_JsonlWriter`（独立线程写器） |
| `src/server/app.py` | 组合根装配：`_attach_character_runtime` 挂接 Pet Adapter（guarded；DISABLE 开关） |
| `tests/test_companion_pet_channel.py` | 46 项测试矩阵 |

**架构决策**：通道实现于 `src/character/adapters/` 内（而非 P1 设想的独立 `src/companion/` 包）——作为 Adapter 天然继承"零反向依赖/零写库/不抛异常"契约，C3/C5 守卫无需豁免，展示层解耦边界即 Adapter 层。

## 2. 关键实现点

1. **写线程**：queue(64) put_nowait，满则丢最新+计数；单行 ≤200B O_APPEND 追加 + flush；1MB 轮转（.1 一代）。
2. **stop() 时序**（全链路验收 L11b 逼出）：排空队列 → 写退出行 → join——sleeping 不插队；`_append_sync` 与排空共用 RLock 防写线程/排空交错。
3. **keepalive**：写线程 0.5s tick，距上次写出 ≥ 周期且状态无变化 → 重申；OFFLINE 停止重申。
4. **单写者**：msvcrt/fcntl 非阻塞文件锁；失败 → 通道离线（probe NONE，不伪造可用）。
5. **诚实 probe**：AVAILABLE 仅当 writer 已启动 + 持锁 + 零错误。

## 3. 测试（46 项全绿）

P1 六态映射全表+行字段白名单；P2 预留态；P3 keepalive（2.2s 实测 ≥2 行）；P4 轮转+续写；P5 双写者锁；P6 DISABLE；P7 只读目录降级；P8 sleeping 幂等；P9 真实 TaskStore→Runtime→Adapter→文件端到端；P10 OFFLINE 停止重申；P11 映射完整性。

## 4. 已知边界（登记）

- tool 过程播报未启用（协议 §2 说明）；
- 异常退出残留态：无进程死亡通知，靠 keepalive/重启 resync 纠正（桌宠侧 dead-writer 探测属桌宠项目改造，未做）；
- 真实桌宠联动冒烟 = NEEDS_RUNTIME_VERIFICATION（需用户配置 custom_agents）。
