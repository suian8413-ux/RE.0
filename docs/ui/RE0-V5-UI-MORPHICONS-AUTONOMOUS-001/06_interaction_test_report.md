# 06 · 交互测试报告（真实 E2E）

> 环境：Flask 全量应用（`tools/serve_ui_test.py`，端口 8944，避开被占端口），真实 SQLite/output 后端，ZCode 内置浏览器（IAB）+ Playwright。
> 方法说明：IAB 指针合成在该环境下对部分元素不稳定（两次 locator 点击超时），交互逻辑验证统一改用页内 `element.click()`（触发真实事件处理器）；指针级点击已尽量尝试并记录限制。

## 1. 动态图标系统（核心验证）

| # | 用例 | 方法 | 结果 |
|---|---|---|---|
| 1 | vendor 动态 import + 水合 | viewer 页 13 个牙位按钮 `.mico` 槽位检查 | ✅ 13/13 生成真实 `<morph-icon>`，`reducedMotion="user"`、`spring="snappy"` |
| 2 | 初次水合失败→修复→重试 | 发现 spark.svg 事故（404 文本被当作图标数据）→ svgToIcon 单点崩溃 → 全站静态降级 | ✅ 修复后 13/13 恢复；并加固逐图标容错 |
| 3 | eye⇄eye-off 就地 morph | 点击 `隐藏牙位 31` | ✅ aria-label `隐藏牙位 31`→`显示牙位 31`、data-mi eye→eye-off、visibleCount 13/13→12/13、**行 DOM 未重绘**（expando 探针存活）、morph-icon 存活 |
| 4 | 快速连点/中断续飞 | 6 次 ×60ms 连点 | ✅ 状态与点击次数严格一致（偶数次回到隐藏），组件存活，无 JS 错误 |
| 5 | 回切 | 再次点击 | ✅ eye / 13/13 恢复 |
| 6 | 降级路径 | `reducedMotion="always"` 下 morphTo | ✅ 瞬时到位（d 属性直接写终态），组件存活 |
| 7 | 静态降级 | vendor 失败场景（用例 2 的降级态） | ✅ 槽位渲染静态 SVG，页面功能正常 |
| 8 | reduced-motion 三态 | 属性级验证 + 上游测试钉住（PHASE1 §2.3） | ✅ user 恒设；always 瞬时；OS 跟随由库处理 |

## 2. Agent 真实任务链路（真实凭据、真实分割）

| # | 用例 | 结果 |
|---|---|---|
| 1 | 只读检查任务（查看病例信息） | ✅ 计划卡渲染；**已成功步骤直接渲染静态 check**（终态不动画，符合规范） |
| 2 | 完整分割任务（真实 STL 311KB/383KB，两次运行） | ✅ 计划（segment+qc）→ 授权条（一次性凭据）→ 真实授权 → 分割执行 → **2/2 步成功** → 任务结果卡（病例/牙数/判颌/QC 徽标） |
| 3 | 步骤 morph 活跃触发 | ⚠️ **未观测到活跃 morph**：后端 confirm 请求同步执行整个任务，DB plan 中间态（running）不外露，前端由终态响应重建卡片（stepHist 采样证实：needs_confirmation×N → succeeded 一次跳变）。updateSteps 的 morph 连线正确但触发窗口依赖后端异步化（如 SSE/事件驱动步进） |
| 4 | 授权防重回归 | ✅ 凭据条状态机（authorizing 锁）全程未出现双击双发（热修 + 守卫 16 项回归） |
| 5 | 失败路径 | ✅ 判颌任务真实失败（无 input_path 病例）→ 步骤标 failed、结果卡错误呈现，**无伪成功动画**（sparkle 保持，不 morph） |

## 3. 全站导航与状态

| # | 用例 | 结果 |
|---|---|---|
| 1 | 13 页全量导航加载 | ✅ 全部 200；非 manifest 4xx 仅 settings 页既有 `/api/mcp/status` 缺口 |
| 2 | 刷新恢复 | ✅ 会话（sessionStorage）与历史消息恢复正常 |
| 3 | 控制台错误 | ✅ 各页无不因本集成产生的错误（perf resource 检查 + 页面逻辑正常） |
| 4 | 服务重启后中断任务提示 | ✅ tasks 页如实提示 6 个 INTERRUPTED 任务（真实状态不隐瞒） |

## 4. 性能

- morph 空闲零开销：单例 rAF 无飞行时完全停止（库特性 + 上游测试钉住）。
- 页面加载/交互过程中未观察到可感知卡顿；图标 morph 每帧仅一个 d 字符串分配。
- 3D 视口（three.js）与 morph 共存正常（viewer E2E 全程）。

## 5. 证据

- 截图：`evidence/screens/`（13 页）
- 服务器日志：`evidence/server_8944.log`（注：stderr 块缓冲导致部分时段日志延迟落盘）
- E2E 任务记录：SQLite task_20261110_004959（判颌失败样本）、task_20261110_005120（inspect）、task_20261110_005516（segment+qc 2/2）及两枚单牙分割样本（output/8162968b_*、31fbdd25_*）
