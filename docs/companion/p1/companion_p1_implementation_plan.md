# Companion P1：后续实施计划（companion_p1_implementation_plan.md）

> RE0-COMPANION-P1 · 交付物 9/10 · 规划文档（本计划本身不授权实施；每个阶段开工前需用户单独批准）

---

## 1. 阶段路线总览

```
P1（本阶段，设计完成）
  └─▶ P2  Character System 合流与缺口修复        ～0.5 天（纯 git + 测试补齐）
        └─▶ P3  Companion JSONL 事件通道           ～1-2 天（新包 + 4 行挂钩 + 测试）
              └─▶ P3-L 联调验收（需运行时授权）
                    └─▶ P4  桌宠通知与工作台导航     ～1 天（桌宠源码改 + 前端深链）
P5 原创角色素材（独立线，随时可启动，美术决策主导）
```

## 2. P2：Character System 合流与缺口修复

| # | 任务 | 依据 | 工作量 |
|---|---|---|---|
| P2-1 | 复跑 3 个测试文件确认 0 失败（test_character_system / test_character_adapters / test_v5_state_source_guard） | merge_review §8 验收单 | 10 分钟 |
| P2-2 | fast-forward 合并 feature/v5-r3-impl → main（或 --no-ff，用户选择） | merge_review §7 | 10 分钟 |
| P2-3 | D5 粘性实现：WAITING_CONFIRMATION 仅可由 5 类事件离开（task_confirmed/task_finished 终态/task_failed/task_cancelled+interrupted/新轮次 task_started——按 character_state_model.md §5.4 的 T07-T09 用例清单落地），state_mapper 或 manager 层实现（建议 manager 层，保持纯函数纯度）+ 新增粘性测试 | P1 风险 R1-2；设计文档 §5.4 | 2-3 小时 |
| P2-4 | 并发测试：3 个多线程 consume 用例（并发去重/并发降级/并发 snapshot） | R1-3 | 1-2 小时 |
| P2-5 | 文档修订：B2-5"无锁"描述、合流状态更新（migration_m0/v5_feature_inventory.md 的 Character 条目） | R1 类风险 | 30 分钟 |
| P2-6 | （可选，推荐）executor emit 结构化 tool 字段：agent_core._task_event_emitter 中 emit 事件已含 tool 键——确认 executor_v5 emit dict 增加独立 tool 键（1-2 行），使 R1-4 升级为契约 | R1-4 | 1 小时 |

P2 完成定义：main 含 src/character 且 8 项验收单全过（merge_review §8）；粘性+并发测试进 tests/。

## 3. P3：Companion JSONL 事件通道

### 3.1 实施顺序（每步独立可验证）

| # | 任务 | 产出 | 验收 |
|---|---|---|---|
| P3-1 | `src/companion/` 骨架：event_tap.py / consumer.py / aggregator.py / adapter.py / writer.py / __init__.py | 新包 ~400 行 | 导入隔离守卫（零 flask/sqlite3/network） |
| P3-2 | JsonlWriter（先做，可独立测）：队列线程/轮转/keepalive/锁文件/目录创建 | writer.py | X-2/X-3/X-11/X-12 通过 |
| P3-3 | CompanionEventTap + store.py 挂钩（方案A：订阅者列表 + post-commit 通知，try/except 全包） | store.py +4 行 | 主路径计时断言（<1ms 开销）+ X-9 |
| P3-4 | Consumer + Aggregator：normalize→Manager→聚合优先级/超时/过期过滤 | consumer/aggregator | A-1~A-9 + X-4/X-5 |
| P3-5 | CompanionAdapter（实现 ICharacterAdapter）：六态映射出口 + probe | adapter.py | 与 desktop.py 纪律对照（probe 不伪造） |
| P3-6 | 装配：TaskService 构造后启动（懒加载单例，对齐 app.py 既有模式）；优雅退出钩子 | app.py 或 runtime 装配点 +2 行 | X-7 重启重演 |
| P3-7 | 测试五件套 + S 组安全守卫 | tests/test_companion_*.py | acceptance_plan 全绿 |
| P3-8 | 用户指引文档 + 开关（RE0_COMPANION_DISABLE / OMIT_TOOL / EVENTS_DIR） | docs/companion/ 用户页 | R4-3 缓解落地 |

### 3.2 用户操作清单（P3 联调前，人工）

1. 确认桌宠已安装且为官方通道支持版本（本机 4.2.1 已满足）。
2. 编辑桌宠 `%APPDATA%\dsh-pet-standalone-webm-chat\config.json`：`agent_link.custom_agents` 追加 `{"key":"re0","name":"RE.0 工作站"}`（path 省略 = 默认 agent-events/re0.jsonl）。
3. 重启桌宠 → 右键"Agent 联动"开启 RE.0。
4. 通知 Agent 执行 L 组联调。

### 3.3 P3 完成定义

acceptance_plan U/C/X/S 退出码全 0；L 组经授权执行并通过；risk_register R1-1/R1-2/R4-1/R4-2 转 CLOSED；本套 P1 文档按实现回写（R4-5）。

## 4. 与其他整改线的排序建议（需用户裁定）

```
推荐序列：
① B005-R02 确认机制整改（安全债，最高优先——security §5 时序约束的源头）
② P2 Character 合流（纯增量，随时可插队）
③ P3 Companion 通道
④ phase1.1 G1 双事实源统一（执行前复核 add_event 挂钩点，dependency_graph §3）
理由：①解决"attention 误读为确认入口"的土壤并解除 P3 时序约束；②零行为影响先行合流可让 ③ 直接 import 真接口；④ 与 ③ 触碰同一文件，避免冲突（R4-6）。
```

## 5. P4 预告（依赖 P3，需单独规划书）

- 桌宠侧：通知点击→深链（开源桌宠 quick_launch 已有雏形，MIT 可改）；RE.0 自产角色热加载。
- RE.0 侧：workbench.html 支持 `?task=<task_id>` 定位（前端小改）。
- 明确不做：桌宠确认入口（永久红线）。

## 6. P5 预告（独立线）

- 按桌宠官方 ASSET-PIPELINE（MIT）：AI 绿幕视频→抠像→归一化→640×360 VP9 alpha WebM 动作池（idle/turn/move/click/drag/random 分类 + manifest.json）。
- RE.0 医学主题原创角色；素材许可与版本管理入库（素材不入 git，走 packs-index 同款分发思路）。
- 与 P3 通道解耦：素材完成后放入桌宠外部角色目录即生效。

## 7. 需要用户批准的事项汇总（进入下一步的门槛）

1. **批准 P2**：合流方式（ff / no-ff）+ D5 先合后修路线确认（merge_review §6/§7）。
2. **批准 P3**：挂钩方案 A（store.py +4 行）+ src/companion/ 新包 + 测试五件套。
3. **批准 P3-L 联调**：运行时验证授权（含一次真实/模拟分割任务、桌宠在线观察）。
4. **裁定排序**：第 4 节推荐序列 vs 用户自己的优先级。
5. **B005-R02 整改排期**（security §5 时序约束）。
6. （可选）P4/P5 是否需要各自的规划书（比照 P1 粒度）。
