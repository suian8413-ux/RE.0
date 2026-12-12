# 遗留问题与风险清单

任务：`RE0-V5-LIQUID-FUSION-002`
状态：全部为**非阻塞**；无需要回滚的缺陷。

---

## 1. 测试与验收边界

| # | 项 | 影响 | 现状 / 缓解 |
|---|---|---|---|
| R1 | 物理 iOS Safari / Android 真机未验收 | 真机字体、安全区、触控可能与模拟器有差异 | Playwright WebKit 13/13 桌面 + 375px 通过；建议发布前真机抽查 2–3 页 |
| R2 | Headless rAF 被限制 4–11 FPS | rAF 帧率数据不代表真实显示器 | 已改用 CDP TaskDuration + Long Task；总览/任务页空闲 <0.3%，导航 29ms/600ms |
| R3 | 分割推理未实际执行 | 未验证 40–65s 推理过程在视觉升级后的表现 | 本轮未改算法；已验证上传 → 计划 → 确认链路（2 步、确认卡出现、未执行）。推理耗时与进度不属于本轮视觉范围 |
| R4 | VLM 未启动（测试环境健康 3/6） | 测试环境无 VLM 结果 | 不影响 UI；VLM 面板正确显示未运行；正式环境按既有启动流程 |

---

## 2. 产品/交互取舍

| # | 项 | 说明 | 缓解 |
|---|---|---|---|
| R5 | 导航栏点击后 340ms 才发起 URL 跳转 | 为 MPA 页面切换保留完整视觉反馈；视觉响应在 0ms 发生，不等 460ms 动画结束 | 快速连点只导航最后目标；reduced-motion 下 0ms 等待（实测 101ms 含加载） |
| R6 | 桌宠仍可能在长列表页遮挡左下内容 | 桌宠为既有全局组件，按设计悬浮 | 已在 Agent / 工作台 / 三维工作站 / 分割页隐藏；其余页面可按产品需要继续折叠 |
| R7 | 大面积 backdrop-filter 在低端 GPU 上成本较高 | 导航 40px、顶栏 24px、浮层 22–40px | 主内容面不使用 blur；医学影像/图表/统计卡不 blur；提供 `@supports` 实底降级；后续可在设置页增加“降低透明度/禁用模糊”开关 |
| R8 | 移动端壳层仍保留 68px 图标栏 | 375px 内容宽度约 245px | 0 横向溢出；如需更大内容区，后续可改为底部 Tab 栏（本轮不改变信息架构） |

---

## 3. 并行工作区

| # | 文件 | 处理 |
|---|---|---|
| R9 | `src/ui/v5/js/charts.js`（+1 行：零值不画柱） | 并行 Agent 改动，**未暂存/未提交** |
| R10 | `docs/frontend_rebuild/*`（页面完成度、设计规范、3 张彩色截图） | 并行 Agent 改动，原样保留 |
| R11 | `research/ui_morphicons/playground/stress.html`（路径修正） | 并行 Agent 改动，原样保留 |
| R12 | `docs/notes/*.log`、`.zcode/`、`.workbuddy/` | 本机运行日志/工具目录，不纳入提交 |
| R13 | `research/ui_morphicons/playground/js/icons.js` | 本轮新增导航图标时重新生成；与生产 `src/ui/v5/js/icons.js` 同步 |

本轮只提交自己的文件（见 [GIT_CHANGELOG.md](GIT_CHANGELOG.md)）。不覆盖、不合并、不 push。

---

## 4. 数据安全

- 测试服务使用 `RE0_DATA_ROOT=D:\RE.0\.runtime\liquid_test`；复制 2 个样本 + `agent_context.db` 到该隔离根。
- 测试中的上传、计划、QC 计算均写入隔离根。
- `tests/test_v5_activation.py` A16 校验正式 `output/agent/agent_context.db` 哈希未变。
- 未修改正式数据库结构、QC 规则、授权内核、医学分割算法。

---

## 5. 已知非阻塞视觉细节

1. 报告图像在部分宽屏下使用 `object-fit` 默认比例，极端长宽比会留黑边（原行为，未改）。
2. 入口页右侧玻璃示意为纯 CSS 装饰，低端设备上 `backdrop-filter` 降级后会变成半透明实底，仍有层次但不模糊。
3. 任务列表 50 行是 API 现有上限，长列表滚动性能正常，但未做虚拟滚动（非本轮范围）。
4. 病例表格在 1320px 以下会进入单列详情布局，详情在列表下方（有意为之，避免压缩表格）。
5. 375px 下部分工具条按钮字号 10.5px，满足可点击面积但接近下限；真机可读性需 R1 抽查。

---

## 6. 回滚

- 纯展示层改动，可整体移除 `liquid.css` 引用 + 还原 `shell.js` / `tokens.css` / `icons.js` / 13 页 HTML 即回到 V5 上一版。
- 不涉及数据库迁移、后端接口、算法或授权，无数据回滚需求。
- 未切换生产入口，V4 `/v4` 与 `/viewer` 回退路由保持可用（`test_v5_activation.py` A4/A5 PASS）。

---

## 7. 结论

无 BLOCKED 项。建议以 **PASS_WITH_WARNINGS** 交付，发布前完成 R1 真机抽查即可。
