# DESKTOP_PET_INTEGRATION_REPORT.md — 桌宠联动状态（合并后复核）

- 通道在 main 上运行正常（合并后实测：pet started=True / writer_lock=True / errors=[] / 最近输出 attention）；
- **单写者锁交接实证**：双 dev server 并发 → 第二实例按设计离线（probe NONE）；前者退出 → 后者自动获锁并恢复输出；
- 网页端与桌宠同源：同一 CharacterRuntime 快照驱动（网页 ✋ 与通道 attention 行同拍实测）；
- 真实桌宠程序联合 12 链路：维持 NEEDS_RUNTIME_VERIFICATION（启用包见 002 E2E_REPORT §2——写 custom_agents + 重启桌宠，用户 2 分钟操作）；
- 上游功能建议（登记）：custom channel 支持 dead-writer 探测与自定义气泡文案字段。
