# Companion P1-F：接入验收计划（companion_acceptance_plan.md）

> RE0-COMPANION-P1 · 交付物 6/10 · 测试设计（P1 只设计不运行；P3 实施后按本计划执行）
> 约束：全部用例不依赖生产 SQLite、不启动 run.py、不写真实桌宠事件目录（用 RE0_COMPANION_EVENTS_DIR 重定向到临时目录）

---

## 0. 测试分层与工具

| 层 | 对象 | 形式 | 遵循 RE.0 既有测试风格 |
|---|---|---|---|
| U 单元 | 各模块纯逻辑 | 自执行脚本（check() 断言，python tests/test_*.py，退出码判定） | ✅ 对齐 tests/ 现有风格 |
| C 契约 | 事件文件 ↔ 桌宠官方协议 | U 类脚本 + schema 断言 | 新增 |
| X 故障注入 | Writer/Adapter 隔离性 | U 类脚本 + monkeypatch/IO 注入 | 新增 |
| S 安全 | 白名单/守卫 | U 类脚本 + 静态扫描 | 对齐 C1-C5 守卫风格 |
| L 联调 | RE.0 真实链路 → 桌宠 | **NEEDS_RUNTIME_VERIFICATION**（P3 收尾，需单独授权） | — |

测试文件建议：`tests/test_companion_event_tap.py`、`test_companion_aggregator.py`、`test_companion_writer.py`、`test_companion_security.py`（P3 建）。

## 1. 正常流程验收（规划书 9.1 八场景 → 可执行用例）

| # | 场景 | 注入事件序列（Tap 层） | 预期输出行（Writer 后） | 断言要点 |
|---|---|---|---|---|
| A-1 | Agent 开始思考 | task_created | `state=thinking` | 首行即 thinking；tool 无 |
| A-2 | 开始执行 | task_created→task_started→step_started(detail=tool:run_segmentation) | `state=working` + `tool=run_segmentation` | busy 集合判定；tool 从 detail 无损解析；解析失败 → 无 tool 字段而非乱值 |
| A-3 | 工具成功结束 | +step_succeeded | 无新行 | step_succeeded→EXECUTING，聚合态不变 → 变化检测不写（去重生效） |
| A-4 | 任务成功 | +task_finished(status=COMPLETED) | `state=idle` | busy→idle 边沿恰好一次；完成通知由桌宠侧产生（联调时人验） |
| A-5 | 工具失败 | step_failed | `state=error` | ERROR 进入黏性集 |
| A-6 | 任务中断 | task_interrupted | `state=attention` | **断言绝不出现 idle/COMPLETED 语义**（中断≠成功） |
| A-7 | 等待确认 | step_needs_confirmation | `state=attention` | 与 A-6 同词但来源不同——内部状态机必须区分（验收查内部态而非仅输出行） |
| A-8 | 空闲 | 全部任务终态后 | `state=idle` | 无残留活跃任务；WARNING 超时（模拟时钟）后回落 idle |

补充 A-9：**task_finished 消歧矩阵**——9 种 status（COMPLETED/WAITING_FOR_CONFIRMATION/WAITING_FOR_INPUT/FAILED/CANCELLED/INTERRUPTED/RUNNING/READY/CREATED）逐个注入，断言输出映射与 state_mapping §3 表逐格一致（表驱动，风格对齐 test_character_system.py 的映射全表测试）。

## 2. 异常流程验收（规划书 9.2 十场景）

| # | 场景 | 注入方式 | 断言 |
|---|---|---|---|
| X-1 | 桌宠未运行 | 不启动桌宠，RE.0 侧跑完事件序列 | 全部用例本就无桌宠（U/C 层）；RE.0 侧零异常、任务照常完成 |
| X-2 | 事件目录不存在 | 预删目录 | Writer 自动建目录成功；建失败（只读父目录模拟）→ channel_offline + 退避，调用方无异常 |
| X-3 | JSONL 写入失败 | monkeypatch write 抛 OSError | 该行丢弃 + errors+1；后续事件继续；调用方（add_event 路径）无感知（计时断言 <1ms 额外开销） |
| X-4 | 重复事件 | 同一 dedup_key 事件×3 | Manager duplicates==2；输出仅状态变化行；无错误状态回退 |
| X-5 | 乱序事件 | seq 倒序注入（模拟迟到迟到完成） | 过期事件被丢弃（stale 计数）；输出状态单调不回退 |
| X-6 | 事件文件损坏 | 手工写入坏行（半行 JSON/二进制）到文件 | Writer 追加不受影响；（桌宠侧行为在联调 L 组验证其 replace 容忍） |
| X-7 | RE.0 重启 | 重建 Adapter 实例（模拟进程重启），预置 TaskService 假活跃任务 | 启动重演写出一行正确聚合态；无重复风暴（≤2 行） |
| X-8 | 桌宠重启 | 清空"桌宠视角"（等效 backfill 跳过历史）→ 触发 keepalive | ≤10 分钟内出现状态重申行；重申行与当前聚合态一致 |
| X-9 | Adapter 内部异常 | 注入 map_event 抛异常 / Aggregator 抛异常 | Manager 降级（WARNING+is_degraded）；Aggregator 异常被吞 + degraded 计数；add_event 主路径零影响（主用例照常断言成功） |
| X-10 | 非白名单字段 | 构造带额外字段的内部事件（恶意/未来字段） | 输出行序列化后**不含**该字段（白名单在出口强制重建，而非信任输入） |
| X-11（补充） | 轮转 | 灌 >1MB | re0.jsonl.1 存在且为上一代；新行继续写 re0.jsonl；无丢失窗口（轮转前后行数守恒） |
| X-12（补充） | 双实例 | 两个 Adapter 指向同一目录 | 第二实例拿不到锁 → channel_offline；文件无交错行 |

## 3. 安全验收（规划书 9.3 + security §8）

| # | 验收项 | 方法 |
|---|---|---|
| S-1 | 行 schema 白名单 | 逐行 json.loads → keys ⊆ {ts,agent,state,tool}；state ∈ 六态；agent=="re0"；tool ∈ 注册工具名或缺失 |
| S-2 | 无敏感内容泄漏 | 全文件 grep：路径模式（`[A-Za-z]:\\\\`、`/`、`.obj/.stl/.ply`、`sample_`、`task_`、`conversation_`）、detail 片段样本（用例预埋含路径的 task_failed detail，断言输出文件无痕迹） |
| S-3 | 零危险 import | Companion 包 AST 扫描：无 flask/sqlite3/requests/urllib/socket/subprocess；无内网地址常量 |
| S-4 | 零读回路径 | AST 扫描：无 open(mode 含 r)；无 os.path.exists 之外的文件系统读 |
| S-5 | 无确认入口 | grep "confirm" 仅命中过滤/忽略逻辑与注释；无任何写操作端点 |
| S-6 | 静态守卫扩展 | 在 test_companion_security.py 固化 S-1~S-5 为永久守卫（对齐 C1-C5 风格，防止后续开发漂移） |
| S-7 | B005-R02 一致性 | 上线检查单：FEATURE_FLAGS.confirm_actions 状态与确认机制整改状态一致（人工核对，记入 P3 检查单） |

## 4. 联调验收 L 组（NEEDS_RUNTIME_VERIFICATION，P3 收尾单独授权）

| # | 场景 | 说明 |
|---|---|---|
| L-1 | 真实任务全流程 | RE.0 跑一次真实/模拟分割任务，人眼验证桌宠 thinking→working（工具气泡）→idle（完成通知）节奏 |
| L-2 | 桌宠离线/恢复 | 关桌宠→跑任务→开桌宠→10 分钟内状态纠正 |
| L-3 | 确认场景表现 | 真实 WAITING_CONFIRMATION → attention 气泡出现且**无确认按钮**（桌宠侧菜单不因此出现新操作项） |
| L-4 | 延迟测量 | 事件产生→桌宠表现延迟（期望 ≤3s：写出 + 1.5s 轮询 + 渲染） |
| L-5 | 生产库只读性 | 联调前后 task_events 行数/内容比对（Companion 零写库复证） |

## 5. 通过标准

- U/C/X/S 全部用例退出码 0，且 S 组守卫进入常规测试集（未来 `python tests/` 全绿包含它们）。
- 交叉一致性：本计划的事件词/状态词/字段白名单与 event_contract、state_mapping、security 三文档逐字一致（P1 结束前核对）。
- L 组通过后，P3 才可宣告完成；L 未授权时 P3 只能标注"单元/契约级已验收，联调待授权"。
