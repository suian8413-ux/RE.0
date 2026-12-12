# PHASE 2 — RE.0 动态图标设计规范（MOTION_DESIGN_SPEC）

> 任务编号：RE0-UI-MORPHICONS-001 · Phase 2
> 依据：Phase 0 现场审计（`PHASE0_PROJECT_AUDIT.md`）+ Phase 1 技术调研（`PHASE1_MORPHICONS_TECHNICAL_RESEARCH.md`）
> 定位：**动效表达状态变化，而不是让界面无意义地运动。**
> 状态：v1.0（参数初值为假设，最终数值必须经 Phase 3 原型实测校准后回填本文件）

---

## 1. 设计总纲

RE.0 是浅色 Liquid Glass 医学 AI 工作站。动态图标的一切规则从这句话推导：

1. **医学影像观察是第一公民**——任何动效不得抢夺影像区注意力（`--vp1/#0e1417` 深色视口区内更克制）。
2. **动效只表达状态变化**——没有状态变化，就没有动画。图标不因 hover/进入视口/页面加载而运动。
3. **与真实业务状态一致**——视觉状态必须由真实事件驱动切换；禁止用循环动画"假装"任务在跑。
4. **融入现有节奏**——现有全局节奏为 `--dur: 160ms` / `--ease: cubic-bezier(0.2,0.7,0.3,1)`（`tokens.css:118-120`）；morph 时长感必须与 160ms 的 CSS 过渡共存而不打架。
5. **克制优先于炫技**——短促、自然、不弹跳；宁可不动画，不做廉价游戏感。

## 2. 动效等级与图标映射

### 2.1 Level 1 — 基础交互（首批接入候选）

| 图标对 | 状态语义 | RE.0 现实落点 | 优先级 |
|---|---|---|---|
| eye ⇄ eye-off | 显示 ⇄ 隐藏 | viewer 牙位可见性切换（`viewer.html:290` 已是互切实现，`ui.js:72-73` 已有对偶 path） | **P0，零成本试点** |
| menu ⇄ close | 打开 ⇄ 关闭 | 现无汉堡场景；模态关闭（`ui.js:192`）、未来移动端抽屉 | P2（暂无落点） |
| chevron-down ⇄ chevron-up | 展开 ⇄ 收起 | 现无折叠面板；`chevronDown` 是死库存（`ui.js:64`） | P2 |
| plus ⇄ check | 添加 ⇄ 已添加 | 病例收藏/批量选择场景（未来）；当前无落点 | P1 |
| play ⇄ pause | 运行 ⇄ 暂停 | 任务执行控制（当前 play 为静态统计图形 `tasks.html:89`） | P1 |

> Level 1 五组全部进入 Phase 3 原型（任务书硬性要求），但**生产接入顺序**以"现实落点是否存在"为准：eye/eye-off 先行，其余待对应交互诞生时启用。

### 2.2 Level 2 — 工作流反馈（评估级）

| 图标对 | 语义 | RE.0 落点评估 |
|---|---|---|
| upload ⇄ check | 上传中/待处理 ⇄ 成功 | segment 上传拖拽区（`segment.html:81`）：上传成功后 morph 为 check，**一次性、事件驱动** ✅ 推荐 |
| refresh ⇄ check | 刷新/执行中 ⇄ 完成 | tasks 详情重载（`tasks.html:211`）：请求成功后短暂 morph check 再回 refresh？**不推荐回摆**——完成后应保持 check 直到状态变化（见 §4.3 反模式） |
| lock ⇄ unlock | 锁定 ⇄ 解锁 | 凭据/授权流（settings、agent 授权条）：授权确认条**每秒重绘（`agent_console.js:274-305`），该处禁用 morph**；settings 内可用 |
| maximize ⇄ minimize | 放大 ⇄ 还原 | viewer/workbench 视口缩放（现为 Unicode ⤢，`workbench.html:53`）——迁移为 SVG 后是理想 morph 对 ✅ |
| arrow-left ⇄ arrow-right | 方向切换 | FDI 牙位导航/分页（未来） |

### 2.3 Level 3 — Agent 与医学工作站（事件驱动级，从严）

**铁律：以下所有 morph 必须由真实业务事件触发（API 响应、WebSocket 事件、状态机迁移），禁止任何形式的自我循环或定时伪造。**

| 图标对 | 触发事件 | 约束 |
|---|---|---|
| agent-idle ⇄ agent-processing | Agent 状态机 idle→running（真实 API 状态） | running 态**不得**自动循环动画；静态图形即可表达"进行中"（现有 spinner 体系已覆盖"进行中"反馈） |
| tool-call ⇄ tool-completed | 工具调用开始/结束事件 | agent console 工具 chip（`agent_console.js:217`）：开始时不动画（仅变色），**结束时** morph 一次 ✅ |
| panel-collapsed ⇄ panel-expanded | 用户点击折叠/展开 | 未来折叠面板诞生时启用 |
| model-visible ⇄ model-hidden | 三维模型图层显隐 | viewer 图层控制（配合 eye/eye-off 语义复用） |
| tooth-isolated ⇄ tooth-restored | 牙位隔离/恢复（`fit` 工具，`viewer.html:291`） | 深色视口内，动画时长取下限（§3.3） |

## 3. 动效参数规范

### 3.1 物理参数（Morphicons spring）

| 场景 | 预设 | 理由 | 初值（待原型校准） |
|---|---|---|---|
| 默认（按钮态切换、小图标） | `snappy`（k420/c30, ζ0.73） | 快、轻微过冲，与 160ms CSS 过渡观感衔接自然 | 全站默认 |
| 大面积/结构性强反馈（面板、视口工具） | `smooth`（k170/c26, ζ1.0） | 临界阻尼零过冲，最克制 | 大尺寸(≥20px)图标 |
| `bouncy`（k300/c14, ζ0.40） | — | **默认禁用**。明显过冲与医学工作站气质冲突；仅允许 Character 桌宠页面例外（角色属性，有情绪表达正当性） | 禁用 |

自定义 `{stiffness, damping}`：仅当预设无法满足节奏时使用，且必须记录参数与理由到本文档。

### 3.2 触发规则

1. **仅状态变化触发**：click/toggle/业务事件。hover **禁止**触发 morph（悬停是最廉价的多余动效来源）。
2. **一次性原则**：事件→morph 一次→停在终态。禁止"播完自动回摆"的伪反馈。
3. **连续操作**：依赖 Morphicons 弹簧的中断续飞特性（保留速度重新规划），连续点击天然平滑，无需节流（Phase 4 将实测验证）。
4. **busy 冲突规避**：`guard`/`setBusy` 会整体替换按钮 innerHTML（`shell.js:160-176`）——busy 态按钮内**不放 morph 图标**（spinner 语义已由现有体系承担）。

### 3.3 时长感

- 目标：morph 全程观感落在 **200–350ms** 区间（snappy 实际收敛时间以 Phase 4 实测为准），与全局 `--dur:160ms` CSS 过渡形成"主-次"节奏而不是竞争。
- 深色影像区（`--vp1` 视口内工具）：取区间下限，过冲量趋近零 → `smooth` 或收紧的 snappy。

### 3.4 尺寸与着色

- morph 图标尺寸沿用现有口径：16/20/24px，stroke-width 2（24 网格）；`color: currentColor`，沿用 `.tint-*`/`--aux-*` 上色体系，**不新增颜色令牌**。
- `<morph-icon>` 使用独立容器类 `.mico`，**不复用 `.ico`**（避免与 tint 系统 inset ring 布局假设冲突，见 Phase 0 风险 #8）。

## 4. 明确禁止（反模式清单）

| 反模式 | 说明 |
|---|---|
| 所有图标常动 | 禁止。默认全站图标静止 |
| hover 触发 morph | 禁止（§3.2.1） |
| 过度弹跳/强烈缩放 | 禁止（bouncy 禁用规则 §3.1） |
| 闪烁、高频循环 | 禁止。循环反馈只允许现有 spinner/进度条体系 |
| 与业务状态不符的动画 | 禁止。视觉态 = 真实态，一一对应 |
| 为 morph 而 morph | 禁止。静态图标保持静态（§5 静态清单） |
| "刷新后回摆"伪反馈 | refresh⇄check 完成后**保持 check**，直到下一次状态变化 |

## 5. 必须保持静态的图标清单（基于 Phase 0 审计）

1. **授权确认条内所有图标**（shield/check，`agent_console.js:294-305`）——每秒重绘，morph 必碎。
2. **统计卡大数字旁的 play/check/alert/clock**（`tasks.html:88-92`、`workbench.html:440-443`）——纯静态语义图形，无状态切换。
3. **`guard`/`setBusy` 期间被 spinner 替换的按钮内容**。
4. **导航 rail 的 11 个导航图标**（`shell.js:6-38`）——位置恒定、无状态切换，morph 无语义。
5. **toast 内的结果图标**（`ui.js:175`）——出现即终态。
6. **深色视口内的影像标注类图形**——与医学影像竞争注意力的任何动效都不允许。

## 6. 无障碍与降级规范

1. **reduced-motion**：所有 morph 实例必须 `reducedMotion:"user"`（跟随 OS）； Morphicons 原生支持（`PHASE1` §2.3），RE.0 Controller 层不得覆盖为 `never`。
2. **键盘**：morph 图标所在的控件必须本来就是 `<button>`/可聚焦元素；图标本身 `aria-hidden`，语义由按钮 `aria-label`/文本承载（Morphicons 无 `label` 属性时自动 `aria-hidden="true"`，正好符合"装饰性"定位）。
3. **不依赖颜色传递状态**：morph 终态必须是语义明确的图形（check/lock-open 等），不得只靠颜色变化。
4. **静态降级**：JS 加载失败时必须回退为静态 SVG 图标（现 `icon()` 体系天然就是降级形态）；Controller 层保证"morph 不可用 ⇒ 静态渲染可用"，按钮功能永不受动画异常影响（Phase 5 架构的核心约束）。

## 7. 验证闭环

本规范中所有**初值**（spring 选择、时长区间、落点评估）在 Phase 3 Playground 中逐一实测：

- 五组 Level 1 图标对全量原型化；
- snappy/smooth/bouncy 三档对比区；
- reduced-motion 模拟区；
- 连续点击/中断测试区；
- 静态降级测试区。

实测结论回填：`PHASE4_VALIDATION_REPORT.md`。生产接入前本文件状态为 **DRAFT（参数未校准）**；Phase 4 完成后升为 **CALIBRATED**。
