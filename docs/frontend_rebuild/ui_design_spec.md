# RE.0 UI 设计规范（Light Liquid Glass · Medical AI Workstation）

> 适用代码：`src/ui/v5/css/*`、`src/ui/v5/js/ui.js`、`src/ui/v5/js/shell.js`
> 设计基线：Apple-inspired Light Liquid Glass + 医学影像工作站；保留原工作台的信息架构（顶部导航 / 左侧菜单 / 中央视口 / 右侧 Agent / 底部流程·任务·牙位）。

## 1. 视觉定位

专业医学影像软件 + 现代 AI 工作站 + 三维影像工作站。目标是长时间工作下的低疲劳、高可读性、明确层级，而不是展示型玻璃拟态。

材质配比（设计意图，非硬性 CSS 比例）：

| 层级 | 占比 | 用法 |
|---|---|---|
| 干净基础界面 | ~70% | 页面底色、卡片、表格、表单、文本 |
| 局部玻璃材质 | ~20% | 左侧导航、顶栏、确认弹窗、浮动状态、Agent 浮层 |
| 渐变/高光装饰 | ~10% | 品牌标识、选中态、视口光晕、极轻背景色温 |

## 2. 色彩与背景

- 页面底色：雾白 `#f6f8f7`、暖白 `#fbfaf7`、浅灰 `#eef2f0`。
- 背景仅允许极轻的薄荷/冰川色温（`app.css` 中 4%~5% 透明度的两个 radial-gradient）。
- **禁止**：大面积蓝绿光球、漂浮气泡、满屏渐变、霓虹光效、过强模糊。
- 文字：`--ink #172420` / `--ink-2 #44544e` / `--ink-3 #7c8c85`。
- 品牌：薄荷绿 `#178f7a`、冰川蓝 `#2f7fd6`，仅作强调，不作大面积底色。
- 状态四态与 QC/任务共用：成功 `#0f9d76`、警告 `#b57b1f`、失败 `#c8433c`、待复核 `#6a63b8`。

## 3. 玻璃材质规则

仅用于：左侧导航、顶部工具栏、确认模态、Toast、Agent 浮层、任务状态浮层。

```css
background: var(--glass-strong);      /* rgba(255,255,255,.82) */
backdrop-filter: var(--glass-blur);   /* blur(22px) saturate(1.25) */
border: 1px solid var(--glass-border);
box-shadow: var(--glass-shadow);
```

内容卡片、表格、表单**不做**统一透明化；它们使用实色 `--surface` + 细边框 + 低扩散阴影。

## 4. 圆角、阴影、间距

- 圆角：6 / 9 / 12 / 16 / 20px（`--r-xs` ~ `--r-xl`）；不再使用 28px 大圆角与 999px 全圆按钮（状态徽标除外）。
- 阴影：`--shadow-card` 用于内容卡片，`--shadow-float` 用于浮层；避免多层发光阴影。
- 间距：4 / 8 / 12 / 16 / 20 / 24 / 32 / 40。
- 字体：系统无衬线栈（Inter / SF Pro / Segoe UI / PingFang SC / Microsoft YaHei），移除 Georgia 衬线标题。
- 字号：12 / 13 / 14 / 15 / 18 / 22 / 28；数据与 ID 使用 `--font-mono`。

## 5. 医学影像优先

- 三维视口使用专业深色底：`radial-gradient(120% 90% at 50% -10%, #24343a, #172226 38%, #0d1417)`。
- 深色仅限影像区域，不把整站改成深色主题。
- 视口工具栏/侧工具使用深色玻璃；按钮命中区 ≥ 28px，图标 + 文本双编码。
- 逐牙模型使用低刺激、可区分的色相（HSL 46% / 62%），选中牙位提高自发光并降低其他牙位透明度。
- 牙位图谱以 16 列 FDI 布局呈现：右上 17–11｜左上 21–27；下颌同构。状态色只表达“检出 / 网格警告 / 非流形 / 未检出”，不冒充医学结论。

## 6. 应用外壳

```
.rail（244px，玻璃，固定） + .main
  .topbar（58px，玻璃，sticky：面包屑 / 页面动作 / 连接状态 / 本机标识）
  .page 或 .wb-page / .viewer-page
```

导航分组：临床工作（工作台、病例管理、三维工作站）、智能协作（Agent、分割）、质量与交付（任务、QC、文件与产物）、系统（知识库、设置、Character）。

面包屑格式：`RE.0 / 分组 / 当前页`；导航项支持键盘焦点与 `aria-current`。

## 7. 关键组件

| 组件 | 类名 | 规范 |
|---|---|---|
| 卡片 | `.panel` / `.card` | 实色表面、1px 边框、16px 圆角 |
| 按钮 | `.btn` + `-primary/-ghost/-danger/-quiet/-sm/-lg` | 高度 34/28/40；主按钮薄荷绿 |
| 徽标 | `.badge` + `b-success/b-warning/b-danger/b-running/b-review/b-muted` | 22px 高，6px 圆点 |
| 分段控件 | `.segmented` | 3px 内边距，选中白底 |
| 表格 | `.table` / `.compact` | 粘性表头、行 hover、选中行薄荷底 |
| 骨架 | `.skeleton` / `.skeleton-stack` | 1.4s shimmer |
| 空/错态 | `.state.empty` / `.state.error` | 图标 + 标题 + 描述 + 可选动作 |
| 模态 | `.modal-mask` / `.modal` | 玻璃、ESC 关闭、焦点落到首个按钮 |
| Toast | `.toast` / `.toast-success/error/info` | 右下、3.4s、可读文字 |
| 步骤 | `.step` / `.ac-step` | 序号、工具标签、状态徽标、错误行 |
| 牙位 | `.tooth-tile` / `.arch` | 16 列，状态色 + 虚线未检出 |

## 8. Agent 控制台

- 结构：身份头 → 上下文条 → 消息流 → 计划卡 → 授权条 → 附件 → 输入区。
- 计划卡必须展示：版本、状态、进度、每步 `description + action + depends_on + optional + error`。
- 授权条必须展示：步骤 ID、写操作提示、凭据剩余时间、拒绝 / 授权并继续。
- 结果卡必须展示：任务状态、病例、牙数、颌、模式、QC、manifest、三维/QC/病例入口。
- 失败但产物存在时，展示黄色“需人工复核”提示与真实输出目录（前端适配，不改变后端状态）。

## 9. 响应式与可访问性

- 断点：1440 / 1240 / 1040 / 900 / 720。
- ≤900px 左侧导航折叠为 68px 图标栏；≤720px 工作台与工作站改为纵向滚动。
- 所有交互元素可 Tab 聚焦；`:focus-visible` 使用 2px 冰川蓝描边；`prefers-reduced-motion` 关闭动画。
- 状态不只靠颜色：同时提供文本/徽标；表格行提供可点击区域与 title。
- 影像区提供明确的加载、空、错误三种状态；WebGL 不可用时给出文字降级说明。
