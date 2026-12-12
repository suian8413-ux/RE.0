# P2 决策记录

| # | 决策 | 依据 |
|---|---|---|
| 1 | 工作流级授权放授权内核（consume 标记）而非 executor 循环 | agent_core 与 TaskService 两条确认路径都汇入 authority.consume；单点生效 |
| 2 | 派生票据绑定「派生时刻 step.args 摘要」 | 参数漂移即失效，防止授权范围外执行 |
| 3 | 空闲释放阈值 120s、检查间隔 15s、一次性/空闲段 | 分割链确认→collect 间隔可达 900s+，120s 不误伤交互；M2 否决的是每请求清缓存，本机制不冲突 |
| 4 | PYTORCH_CUDA_ALLOC_CONF setdefault 兜底 | Windows 不支持该选项（实测警告），保留为未来跨平台收益；空闲释放为主力 |
| 5 | 全屏兜底用 rAF+setTimeout 双通道 | 实测后台页签 rAF 挂起场景 |
| 6 | 头像拖动 pointerdown 即 capture + endDrag 手动还原 toggle | 实测 capture 重定向 click 的浏览器行为（两种方案都试过） |
| 7 | 全身点击互动经后端白名单预设转发 | 桥无 CORS 头不能直连；白名单防任意命令注入；资产全部取自 manifest 声明 |
| 8 | 本轮不 commit | 任务书 §13.2；所有改动留工作区并逐文件登记 |
