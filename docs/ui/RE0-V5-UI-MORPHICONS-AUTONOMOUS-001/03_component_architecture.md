# 03 · 组件架构（动态图标集成层）

## 1. 分层

```
src/ui/v5/js/vendor/morphicons/     Morphicons 2.0.2 官方 dist（9 文件 + LICENSE，MIT）
src/ui/v5/js/icons.js               Lucide 数据（24 图标，ISC 声明头部，gen-icons.mjs 生成）
src/ui/v5/js/morphicon.js           ★ 集成层（本任务新建，唯一收口）
src/ui/v5/css/components.css        .mico 槽位样式（+6 行）
页面 / agent_console.js             消费方（morphMarkup / hydrateMorphIcons / morphTo 三入口）
```

设计约束映射（来自 Phase 0 风险清单）：
- 零构建 → vendor 相对路径 ESM，动态 import 加载；
- 符号冲突 → 命名空间独立（`morph*` 前缀），不导出 `icon`/`toast`；
- `.ico` tint 耦合 → 独立类名 `.mico`；
- guard/setBusy innerHTML 销毁 → busy 语义区域不集成 morph；
- MPA 无持久元素 → `disconnectedCallback` 由库自身清理，页面重绘后重新 hydrate。

## 2. morphicon.js API（全部导出）

| API | 语义 |
|---|---|
| `morphMarkup(name, {size, spring, sw})` | 生成 `<span class="mico" data-mi=… aria-hidden>` 占位串，用于 innerHTML 模板 |
| `hydrateMorphIcons(root)` | 填充 root 内未初始化槽位：vendor 可用 ⇒ `<morph-icon>`（icon/size/spring/sw/reducedMotion="user"）；不可用 ⇒ 静态 SVG。幂等（`data-ready` 标记） |
| `morphTo(el, name, {spring})` | 状态切换唯一入口：同名 no-op（防重播）；可用 ⇒ `morphTo`；不可用 ⇒ 静态替换；槽位已脱 DOM ⇒ 放弃飞行 |
| `staticSvg(name, size, sw)` | 静态 SVG（降级渲染 + 复用） |

关键工程决策：

1. **vendor 动态 import + 单飞 + 逐图标容错**：morphicon.js 自身只静态依赖 icons.js（本地小数据），vendor 失败只降级不炸页面主流程；单个坏图标数据只跳过不拖垮全站（修复 spark.svg 事故暴露的单点脆弱）。
2. **占位 + hydrate 两段式**：页面模板串始终可静态渲染；填充由 hydrate 统一完成，降级与可用共用同一槽位结构，页面代码无需感知差异。
3. **竞态安全**：morphTo 先写 `data-mi` 再等 ensure()；hydrate 清槽后填充；两者无论先后，最终状态一致。

## 3. 集成点清单（全部事件驱动）

| 落点 | 文件 | 对 | 触发事件 |
|---|---|---|---|
| 牙位可见性（P0） | `viewer.html` renderToothList | eye ⇄ eye-off | 用户点击显隐按钮；**就地 morph 取代整表重绘**（消除列表闪烁 + 动画不被打断） |
| 上传就绪 | `segment.html` dzIcon | upload ⇄ check | 文件加入/清空/提交（renderChips 单一渲染漏斗驱动） |
| 工具步骤完成 | `agent_console.js` updateSteps | sparkle → check | 轮询观察到步骤真实成功（prev≠succeeded → succeeded，`data-morph` 一次性）；终态渲染走静态 check |
| 视口工具一致性 | `workbench.html` vp-side | 静态迁移 | Unicode ↗▦⤢ → SVG external/grid/fit（无 morph 对，不做伪动画） |

明确保持静态（PHASE2 §5 清单，全部遵守）：授权确认条、统计卡图形、导航 rail、Toast 结果图标、深色视口标注、busy 按钮。

## 4. 消费方代码样式（三行模式）

```js
import { morphMarkup, hydrateMorphIcons, morphTo } from '/v5/js/morphicon.js';

el.innerHTML = `...${morphMarkup('eye', { size: 14, sw: 1.7 })}...`;
hydrateMorphIcons(container);          // 渲染后一次
morphTo(slot, 'eye-off');              // 事件驱动切换
```
