# RE0-BC-INTERACTION-IMPLEMENTATION-001 · Phase 0 现状审计报告

> 日期：2026-11-13　|　审计对象：D:\RE.0 主树（morphicons 分支 @ f928e55）实际运行 UI（8000 端口统一版）
> 任务边界：B（Liquid Glass 局部）+ C（磁吸/Morphicons/弹性）渐进式改造；**禁灵动岛、禁改 Agent Runtime/Character、不改整体 UI**

## 1. Git 与服务现场

| 项 | 状态 |
|---|---|
| 分支/HEAD | `feature/v5-ui-morphicons-001` @ f928e55（含统一集成合并 2c18ef3） |
| 工作区 | 干净（仅 docs/research/ 等未跟踪研究产物，属本轮输入，不动他人文件） |
| 运行入口 | http://127.0.0.1:8000/（统一版，RE0_AGENT_BRAIN=auto） |
| VLM | 8010 在线（brain=auto 可用） |
| 其他 AI 边界 | 无未提交跟踪文件冲突；未跟踪 modelzoo*/meshsegnet_LICENSE 等文件不动 |

## 2. B/C 相关已有能力（**已实现，禁止重做/替换**）

| 能力 | 位置 | 现状 |
|---|---|---|
| 玻璃 rail | `liquid.css` + `app.css`（backdrop-filter 材质体系） | ✓ 已玻璃化（融合线成果） |
| NavPill 弹簧胶囊 | `liquid_nav.js:23-139 NavPillController` | ✓ spring 滑动/settle/pause/resume/instant/reduced-motion 跳过 |
| Morphicons 导航双态 | `shell.js:205-211`（旧项 morphTo(idle)、新项 morphTo(active) 同帧 + 胶囊迁移） | ✓ 点击驱动真实形变 |
| Morphicons 刷新对勾 | `morphicon.js:87-136 bindRefreshMorph` | ✓ 多页使用 |
| 按压反馈 | `app.css`：nav-item/img-btn/vp-tool/tooth-tile/ac-send 等 `:active scale()` | ✓ 已规范（多处） |
| 页面圆幕转场 | `page_transition.js` + `.liquid-veil` | ✓ 连点兜底/首帧预绘制/reduced-motion 1ms |
| Motion Token | `tokens.css:151-161`（--dur-1~5/--ease/spring） | ✓ |
| hover 基础态 | nav-item 背景/文字过渡 | ✓ 基础已有 |
| SPA 守卫测试 | tests/*.mjs 106 项 | ✓ 全过（本轮回归基线） |
| 基线截图 | overview/workbench/viewer/missing 四页（浏览器实测留存） | ✓ 已拍 |

## 3. 缺口清单（本轮实施范围）

| # | 缺口 | 方案 B/C 对应 | 级别 |
|---|---|---|---|
| G1 | rail 鼠标光斑跟随（--mx/--my 玻璃高光） | B | A 级 |
| G2 | 导航项轻磁吸（≤3px 偏移 + 弹簧回位） | C | A 级 |
| G3 | `:focus-visible` 统一键盘焦点环 | B（统一状态） | A 级 |
| G4 | 卡片 hover lift / 悬浮面板描边高光统一 | B | A 级 |
| G5 | 弹性过渡 token 化（spring 曲线应用到新交互） | C | A 级 |
| G6 | 动效生命周期管理（RAF 合并/hidden 暂停/reduced-motion/pointer:fine 守卫/destroy） | C | A 级 |
| G7 | 快速连续交互稳定性验证（磁吸 + 胶囊 + 转场并发） | C | 验收项 |
| G8 | Morphicons hover 态联动评估（hover 仅 scale，避免动效噪音） | C | 评估项 |

## 4. 明确不做（任务书禁令映射）

- ❌ 灵动岛（组件/样式/动画/接口预留）——调研报告中的方案 E 灵动岛**不实施**，仅概念存档
- ❌ Agent Runtime/API/SSE/轮询/任务状态机、Character 系统——零触碰
- ❌ 导航增删入口、主题/布局变更、大规模 CSS/JS 替换
- ❌ 二级手风琴折叠：**评估后放弃**——现导航全量平铺，折叠会改变入口可见性（违反"不改变整体 UI"），登记为未实施理由
- ❌ 图标动画库引入（Lordicon/Rive/Lottie）——Morphicons 能力已覆盖

## 5. 修改范围清单（预计触碰文件）

| 文件 | 改动类型 | 说明 |
|---|---|---|
| `src/ui/v5/js/rail_fx.js` | **新增** | 光斑 + 磁吸统一模块（单 RAF、生命周期、守卫） |
| `src/ui/v5/js/shell.js` | +2 行 | import + mount rail_fx（不改现有逻辑） |
| `src/ui/v5/css/liquid.css` | 增量 | 光斑层、磁吸 transform 通道、focus-visible、面板描边高光 |
| `src/ui/v5/css/tokens.css` | 增量 | spring token 补充（不改现有键） |
| `src/ui/v5/css/app.css` | 增量 | focus-visible / 卡片 hover lift 统一 |
| `tests/test_v5_liquid_fusion.mjs` 等 | 增量 | 新增 B+C 守卫断言（不改动现有断言） |
| 文档/截图 | 新增 | 审计报告、测试报告、前后对比图 |

全部为**增量式**修改：无删除、无重写、无架构变更；每步可用 `git revert` 单提交回退。
