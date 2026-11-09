# Companion P1：依赖关系图（companion_p1_dependency_graph.md）

> RE0-COMPANION-P1 · 交付物 7/10 · 设计文档

---

## 1. 模块依赖图（P3 目标态，标注存在性）

```mermaid
flowchart TD
    subgraph RE0现役["RE.0 现役（main@83c2897）"]
        TS[TaskService<br/>runtime/service.py] --> TS2[TaskStore.add_event<br/>context/store.py:311<br/>★唯一咽喉点]
        V5[V5Agent/Executor<br/>agent/v5/*] --> TS
        V4[V4 planner/router] --> TS
    end

    subgraph CharacterSys["Character System（feature/v5-r3-impl，待 P2 合流）"]
        CM[CharacterManager<br/>10态状态机 RLock]
        EP[event_protocol<br/>15词 normalize/dedup]
        SM[state_mapper<br/>map_event 纯函数]
        IF[ICharacterAdapter<br/>6方法ABC]
        DA[DesktopCompanionAdapter<br/>占位 永不AVAILABLE]
        CM --> EP
        CM --> SM
        DA --> IF
    end

    subgraph CompanionNew["Companion（P3 新建 src/companion/）"]
        TAP[CompanionEventTap<br/>订阅 add_event post-commit]
        CON[CharacterEventConsumer]
        AGG[Aggregator<br/>多任务聚合/优先级/超时]
        ADP[CompanionAdapter<br/>实现 ICharacterAdapter]
        WRT[JsonlWriter<br/>独立线程/轮转/keepalive]
        TAP --> CON --> CM
        CON --> AGG --> ADP --> WRT
        ADP -.实现.-> IF
    end

    TS2 -- "①订阅通知(仅A方案+4行)" --> TAP
    WRT -- "②追加写UTF-8 JSONL" --> FILE["%APPDATA%\\dsh-pet-<br/>standalone-webm-chat\\<br/>agent-events/re0.jsonl"]
    PET["桌宠 CustomAgentMonitor<br/>(只读tail 1.5s 六态)"] -- ③读 --> FILE
    PET --> DESK[用户桌面表现]

    style TS2 fill:#ffe6cc
    style CM fill:#d5e8d4
    style ADP fill:#d5e8d4
    style FILE fill:#fff2cc
```

依赖规则（约束性）：
1. 依赖方向唯一向下：Companion → Character（接口/状态机）→ 无；Character/Companion → RE.0 业务层 = **0**（C3 守卫延续到 Companion：Companion 只经 Tap 订阅拿到事件数据，不 import agent/server——Tap 是唯一触点且为回调注入）。
2. Companion 内部单向：Tap→Consumer→Aggregator→Adapter→Writer，禁止反向调用。
3. Writer 是唯一 IO 出口；Consumer/Aggregator 纯内存。

## 2. 文档间依赖（交付物阅读/维护顺序）

```
event_contract（字段/协议根基）
   ├─▶ state_mapping（消费事件词与状态表）
   ├─▶ adapter_design（消费挂钩点/Writer 规格）
   └─▶ security_boundary（消费白名单；security 与三者互引，冲突时 security 优先）
acceptance_plan（引用前三者的词表/字段/场景编号）
merge_review（独立，输出 P2 输入）
dependency_graph / risk_register / implementation_plan（汇总引用全部）
final_report（总结）
```

一致性锚点（任何修订必须同步）：
- 15 事件词集合 = task_events 真实词（event_contract §1.2 = merge_review §4.4）
- 六态词表 + 显式 state 优先（event_contract §6 = state_mapping §3 = acceptance S-1）
- 4 字段白名单（event_contract §7 = security §2 = acceptance S-1）
- 优先级/超时数值（state_mapping §5 = adapter_design §2.3）
- keepalive 10 分钟 + 轮转 1MB（event_contract §4/§6 = adapter_design §2.5 = acceptance X-11）

## 3. 阶段依赖（P1→P5）

```
P0-A（已完成：项目认知）
  └─▶ P1（本阶段：设计/契约）
        ├─▶ P2 Character System 合流与缺口修复
        │      输入：merge_review §7 合流顺序 + §8 验收单
        │      产出：main 含 src/character；D5 粘性修复；并发测试
        ├─▶ P3 Companion JSONL 事件通道
        │      依赖：P2 的 ICharacterAdapter 可 import（或先行用本地副本接口）
        │      侵入：store.py +4 行挂钩（方案A）+ src/companion/ 新包
        │      验收：acceptance_plan U/C/X/S 全绿 + L 组授权后执行
        ├─▶ P4 桌宠通知与工作台导航
        │      依赖：P3 通道；桌宠侧深链/通知点击改造（桌宠源码，MIT）；RE.0 前端 ?task= 定位
        │      约束：不新增确认功能（security §5 永久红线）
        └─▶ P5 原创角色素材
               依赖：无硬依赖（可与 P2-P4 并行）；素材按桌宠官方 MIT 管线制作
               约束：素材授权自持（禁止引入 NC 素材——P0 桌宠调查结论）
外部依赖项（非本仓代码）：
  - 桌宠 config.json custom_agents 用户配置（P3 联调前置，用户手工操作）
  - B005-R02 确认机制整改（P3 上线时序约束，security §5）
  - phase1.1 G1 双事实源统一（非阻塞；若先做，挂钩点 A 需复核 add_event 是否仍在）
```

## 4. 关键单点与回退

| 单点 | 影响 | 回退 |
|---|---|---|
| store.py 挂钩（方案A，+4 行） | Companion 全量事件来源 | 订阅者列表清空即摘除；或 git revert 单提交 |
| src/companion/ 新包 | 通道全链 | 整包删除零残留（无 schema、无表、无外部配置——事件文件由桌宠或用户清理） |
| 桌宠 custom_agents 配置 | 用户侧开关 | 用户删除配置项即关闭联动 |
| Character 合流 | P3 import 目标 | 合流本身快进可回退；合流前 Companion 可用接口本地副本开发（风险：漂移——不推荐） |
