# RE0-MOTION-DESIGN-SYSTEM-001 · 动效设计规范（概念版）

> 本文件为**概念设计**，供未来实施引用；不修改现有 tokens.css。参数均以现有 token 命名空间为兼容目标。

## 1. 设计原则（医学工作站四原则）

1. **状态先行**：动效唯一使命是传达状态变化（激活/等待/运行/成功/失败），无状态不加动画。
2. **清晰无遮挡**：任何动画不得降低导航文字/功能入口可读性；玻璃层下文字对比度 ≥4.5:1。
3. **可中断可回退**：所有动画可被快速连续操作打断且收敛到正确终态（复用现有圆幕兜底模式）；`prefers-reduced-motion` 全覆盖降级为 1ms/瞬时。
4. **性能红线**：仅动 `transform/opacity/filter(有限)`；viewer 页动效预算减半；GPU 合成层 ≤5。

## 2. 时长与缓动 Token（提案）

| Token | 值 | 用途 |
|---|---|---|
| `--dur-1` | 120ms | hover 反馈、色变、描边 |
| `--dur-2` | 200ms | 按压回弹、色条滑入 |
| `--dur-3` | 260ms | 分组展开、玻璃浮起 |
| `--dur-4` | 320ms | 页面圆幕、灵动岛宽度 |
| `--dur-5` | 480ms | 大型进场（首次加载骨架→内容） |
| `--ease-out-soft` | cubic-bezier(.22,.61,.36,1) | 默认进 |
| `--ease-in-soft` | cubic-bezier(.4,0,1,1) | 默认出 |
| `--ease-spring-soft` | linear(0, .0036,.0099,.0206,.0357,.0552,.0796,.1087,.1422,.1801,.2221,.2682,.3182,.3721,.4298,.4911,.5559,.6238,.6943,.7669,.8411,.9166,1)（近弹簧近似曲线） | 胶囊/岛 |
| spring 物理预设 | smooth(stiffness 260/damping 30) · snappy(320/26) · bouncy(400/18) | 与 morphicons spring-B 预设同名对齐 |

## 3. 组件级规范

### 3.1 导航（Rail + NavPill）
- 选中胶囊：弹簧滑动 snappy；位置=目标项中心；宽度=项高；**唯一运动元素**。
- 磁吸（方案 C/E）：仅 `pointer:fine` 启用；偏移 ≤4px；k=0.15；离开热区 spring 回位。
- 分组展开：`grid-template-rows: 0fr↔1fr` + `--dur-3`；子项 stagger 30ms、`translateY(4px)→0` + opacity。
- 图标三态：idle(线性)→hover(scale 1.06)→active(morphTo + 主色)；hover 用 `--dur-1`。

### 3.2 页面转场（圆幕）
- 离场：圆心=点击点，`scale 0→cover`，`--dur-4`，玻璃版加 backdrop blur 24px。
- 进入：`cover→scale 0` 收缩至新页激活项，末帧 12ms 揭示。
- 连点：新目标接管（现有兜底保留）；reduced-motion：整体 1ms。

### 3.3 Agent 灵动岛（方案 E）
- 宽度过渡 spring snappy；高度 40px 恒定；内容交叉淡入 150ms。
- 四态规范：
  | 态 | 视觉 | 动效 | 色 |
  |---|---|---|---|
  | 空闲 | 头像+在线点 | 无（点 2s 呼吸 1 次） | 薄荷绿 |
  | 思考 | 三点流光 | 3 点 1.2s 循环（stagger 150ms） | 薰衣草紫 |
  | 执行 | 分段进度环+工具名 | 环 60fps 描边（conic） | 青蓝 |
  | 待授权 | 「点击确认」按钮 | 琥珀描边脉冲 1.6s×2 | 柔和橙 |
  | 失败 | X morph + 「重试」 | 摇摆 ±3° 1 次 | 浅粉 |
- 待授权岛**可点击**=直达确认流（复用 G4 凭据恢复入口语义）。

### 3.4 玻璃（Liquid Glass）
- 材质配方：`backdrop-filter: blur(20px) saturate(1.4)`；内描边 `inset 0 1px 0 rgba(255,255,255,.14)`；顶缘高光 `linear-gradient(180deg, rgba(255,255,255,.08), transparent 40%)`。
- 光斑：`--mx/--my` 径向渐变 8% 白，仅 rail/dock 内，`pointer:fine`。
- progressive blur：顶部 24px 带，`mask-image: linear-gradient(black→transparent)`，blur 24→0 由 3 层阶梯实现（Safari 兼容）。
- **禁**：大面积彩色光晕、动态色相旋转、折射置换（除非悬浮层且提供开关）。

### 3.5 反馈微交互
- 按钮：按压 `scale(.97)` `--dur-1`；成功对勾 morph（Morphicons）+ 短暂主色描边流光（conic-gradient 旋转 1 圈 600ms，仅成功态）。
- 卡片：hover lift `translateY(-2px)` + 投影加深；3D Tilt 仅病例卡片，`perspective 800px`，rotateX/Y ≤6°，离开 spring 回位。
- 列表增删：新行进入 = 高度 `0fr→1fr` + 淡入；删除 = 反演 200ms 后移除（FLIP 思想，纯 CSS）。

### 3.6 数据可视化
- 柱状图：进入 stagger 自左向右 40ms/柱；hover：柱体亮度 +12%、显示数据提示（8px 跟随，120ms 延迟防误触）。
- 环形：stroke-dashoffset 过渡 `--dur-4`；分段进度用 conic-gradient。
- 切换：旧图 opacity 0 + scale .98 ↔ 新图反向，200ms 交叉。

## 4. 可访问性与降级

| 场景 | 策略 |
|---|---|
| `prefers-reduced-motion` | 全部时长→1ms；圆幕跳过；磁吸/dock 缩放禁用；morph 直接终态（现有能力） |
| `pointer: coarse`（触屏） | 磁吸/dock 距离缩放禁用；hover 态并入点击 |
| viewer 页（Three.js 渲染中） | 玻璃 blur 层 ≤2；圆幕时长 ×0.6；岛简化为静态点 |
| 低端设备（`hardwareConcurrency ≤4` 或首次帧测降级） | 磁吸/光斑/流光禁用，保留状态动效 |

## 5. 与现有实现的衔接清单（供未来实施评审，本阶段不执行）

1. token 追加至 `tokens.css`（不改动现有键）。
2. 磁吸/岛/面板为**新增模块**（`rail_magnet.js` / `agent_island.js` / `command_palette.js`），不改动 shell.js 现有逻辑。
3. 全部新动效挂 `data-motion` 属性以便守卫测试断言。
4. 每项实施前补对应守卫测试（沿用 tests/*.mjs 模式）。

> 本文件不含任何代码改动。参数为提案值，实施时以真实帧率实测为准（W1 教训：先建基准再优化）。
