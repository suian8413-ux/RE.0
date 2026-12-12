# 01 · Morphicons 技术研究

> 主体调研由本任务前序会话完成（2026-11-09/10，`docs/ui/morphicons/PHASE1_MORPHICONS_TECHNICAL_RESEARCH.md`），本会话在实施中对其关键结论做了**实测复核**，全部成立。本文收录结论摘要 + 复核证据，完整源码级分析见前序报告（证据链：`research/ui_morphicons/vendor/morphicons-upstream/` 浅克隆 @ 8c3e3c7 + npm 2.0.2 解包）。

## 0. 结论摘要（复核后维持）

| 评估项 | 结论 | 本会话复核方式 |
|---|---|---|
| 机制可信度 | resample+Procrustes 对齐 → 任意 24 网格描边对皆可 morph；弹簧可中断续飞 | 生产集成实测（快速连点 6×60ms 状态一致） |
| 无构建接入 | `morphicons/element` + `morphicons/adapters` 零依赖 ESM，相对路径 chunk | 生产实测：Flask 静态服务下动态 import 成功 |
| reduced-motion | 三态 never/user/always；`user` 跟随 OS | 生产实测：`always` ⇒ morphTo 瞬时到位 |
| 体积 | element 绑定 7 文件 ≈20.3KB gzip（无打包直发） | vendor 9 文件共 74KB 原始（见 03 架构） |
| 许可证 | 代码 MIT；图标数据 ISC（Lucide）需随分发保留声明 | `vendor/morphicons/LICENSE` + `icons.js` 头部 ISC 声明 |
| 浏览器基线 | Chrome 93+ / FF 92+ / Safari 15.4+（ESM + Object.hasOwn） | 内部工作站可接受 |
| fill 图标 | region chunk 惰性加载；RE.0 全部为描边对，不触发下载 | 生产未请求 region.js（日志无该请求） |

## 1. 生产集成选用的官方 API（非自制轮子）

- `defineMorphIcon()`（element.js）：注册 `<morph-icon>` 自定义元素，幂等。
- `svgToIcon(markup)`（adapters.js）：Lucide SVG → IconNode；**必须经 JS 属性赋值**（HTML 属性只接受 d 字符串，多元素图标如 eye=path+circle 必须走 JS）。
- `el.morphTo(icon, spring?)` / `el.icon` / `el.reducedMotion` / `el.spring`：状态切换与参数。
- spring 预设：`snappy`（默认，ζ0.73）/ `smooth`（临界阻尼，大尺寸用）/ `bouncy`（默认禁用）。

## 2. 实施中发现的两个关键工程事实（前序报告未覆盖）

1. **数据转换单点脆弱**：`svgToIcon` 对非 SVG 文本抛错。前序会话曾把 unpkg 404 错误文本误存为 `spark.svg`，生成脚本不校验内容 → 一个坏图标让整站降级。**修复**：morphicon.js 逐图标 try/catch，坏数据只跳过该图标（`ready = Object.keys(NODES).length > 0`），并在 E2E 中验证了降级路径本身可用。
2. **`<morph-icon>` 升级前内容为空**：自定义元素未注册/未填充时视觉上是空位。本集成所有 morph 节点由 morphicon.js 的 `hydrateMorphIcons()` 统一填充（可用→morph-icon；不可用→静态 SVG 同槽替换），保证降级时视觉与功能一致。

## 3. 证据索引

| 证据 | 位置 |
|---|---|
| 前序完整调研（源码级） | `docs/ui/morphicons/PHASE1_MORPHICONS_TECHNICAL_RESEARCH.md` |
| 上游克隆 / npm 包 | `research/ui_morphicons/vendor/`（浅克隆 @ 8c3e3c7；morphicons-2.0.2.tgz 解包） |
| 生产 vendor 副本 | `src/ui/v5/js/vendor/morphicons/`（9 文件 + LICENSE，MIT） |
| 图标数据 + ISC 声明 | `src/ui/v5/js/icons.js`（24 个 lucide-static@0.544.0 图标） |
| 生成脚本 | `research/ui_morphicons/playground/tools/gen-icons.mjs` |
| 原型验证 | `research/ui_morphicons/playground/`（五组核心对、三档弹簧、中断、降级、压力页） |
| 生产实测 | 见 06 交互测试报告 |
