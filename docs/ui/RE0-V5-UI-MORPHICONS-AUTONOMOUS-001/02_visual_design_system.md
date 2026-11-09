# 02 · 视觉设计系统

> 定位：**Professional Medical Imaging + Modern AI Workspace + Premium Desktop Application**。
> 本任务视觉层 = 前序动效规范（`docs/ui/morphicons/PHASE2_MOTION_DESIGN_SPEC.md`）+ 并行 VISUAL-002 五色体系（已在工作树落地）+ 本会话 `.mico` 集成规范。三者合并为全站统一口径。

## 1. 色彩体系

### 1.1 基底（现有，保留）

浅色 Liquid Glass 医学工作站：`--bg` 柔和浅底、内容卡片实色、玻璃仅用于导航/顶栏/弹窗/Toast/悬浮组件（70/20/10 配比红线不破）。

### 1.2 五色辅助色（VISUAL-002 已落地，`tokens.css:49-68`，本任务沿用）

| 颜色 | 令牌 | 主用途 |
|---|---|---|
| 薄荷绿 | `--aux-mint(-deep/-soft/-line)` | 医学主品牌、成功、正常 |
| 青蓝 | `--aux-cyan(…)` | AI 分析、影像处理、信息 |
| 薰衣草紫 | `--aux-violet(…)` | 智能 Agent、模型能力 |
| 柔和橙 | `--aux-orange(…)` | 等待、提醒、处理中 |
| 浅粉 | `--aux-pink(…)` | 辅助提示、交互强调 |

调色板约定：语义图表用状态四态色；构成类图表按 mint→cyan→violet→orange→pink 取色。状态语义（queued/running/completed/failed/cancelled）由 `statusBadge()` 徽标 + 图形 + 文字三者承载，不单靠颜色。

## 2. 动效系统（本任务核心交付）

### 2.1 参数规范（自 PHASE2 规范，生产校准值）

| 场景 | spring | 实测观感 |
|---|---|---|
| 小图标状态切换（默认） | `snappy`（k420/c30, ζ0.73） | 200-350ms 收敛，轻微过冲，与 `--dur:160ms` CSS 过渡衔接自然 |
| ≥20px 结构性反馈（上传区大图标） | `smooth`（k170/c26, ζ1.0） | 临界阻尼零过冲，最克制 |
| `bouncy` | 禁用（唯一例外：Character 桌宠，本轮未启用） | — |

### 2.2 触发铁律（生产实测后固化）

1. 动效只表达状态变化：click/业务事件触发，hover/加载禁止。
2. 一次性原则：事件 → morph 一次 → 停在终态；禁止回摆。
3. 终态静态：已处于终态的步骤/结果渲染为静态 SVG（`stepRow` 对 succeeded 步骤直接渲染 `icon('check')`），**不因页面加载/历史恢复而动画**。
4. 连续操作依赖弹簧中断续飞（E2E 6×60ms 连点验证）。
5. `guard`/`setBusy`/确认条每秒重绘区域内禁用 morph（innerHTML 整体替换会销毁 morph 实例）。

### 2.3 无障碍

- 所有 morph 实例 `reducedMotion:"user"`（跟随 OS），由 `hydrateMorphIcons` 统一设置，代码层不提供关闭入口。
- morph 图标槽位 `aria-hidden="true"`，语义由控件 `aria-label` 承载（viewer 牙位按钮实测：`隐藏牙位 31` ⇄ `显示牙位 31` 动态更新）。
- morph 终态是语义明确的图形（eye-off/check），不单靠颜色。

### 2.4 静态降级

vendor 加载失败 ⇒ 全站退回静态 SVG（与 ui.js `icon()` 同构的 24 网格描边），控件功能零影响。降级路径已实测（见 06）。

## 3. 图标一致性（本任务修正项）

- workbench 视口侧工具 Unicode 字形（↗ ▦ ⤢）迁移为 ui.js 体系的 SVG（external/grid/fit），对齐 `data-tool` 按钮组。
- 遗留（并行 Agent 设计语言，本任务不越界）：导航 rail emoji 图标、统计卡 emoji 环、agent_console 文件 chip 的 ✕ —— 属 VISUAL-002/overview 方向的活跃设计决策，登记待其定稿后统一。

## 4. 页面背景与玻璃

沿用现有体系（柔和浅底 + 极轻光晕 + 局部玻璃）。本任务未改动全局背景令牌；`.mico` 新增样式仅 6 行，不引入新颜色层。
