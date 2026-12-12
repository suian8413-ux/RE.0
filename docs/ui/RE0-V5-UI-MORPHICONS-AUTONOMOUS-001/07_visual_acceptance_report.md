# 07 · 视觉验收报告

> 分辨率：1440×900（主验）；截图存于 `evidence/screens/`（ui_<page>_mico.png）。
> 判定标准：页面间视觉一致性、色彩一致性、字体层级、图标对齐、卡片间距、滚动区域、弹窗层级、三维影像优先、图表布局、空态、控制台。

## 1. 逐页判定

| 页面 | 判定 | 依据（截图） |
|---|---|---|
| index 门户 | ✅ PASS | 浅色 Liquid Glass、六入口五色图标位、层级清晰 |
| workbench | ✅ PASS | 3D 影像为视觉主体；统计条四色 mini 卡 + sparkline；vp-tools SVG 对齐；底部三面板间距一致 |
| viewer | ✅ PASS | 病例信息/牙位列表/QC/产物四栏对齐；牙位行 morph 图标与 1.6 描边体系视觉同权（sw=1.7 校准）；QC 结论卡层次分明 |
| segment | ✅ PASS | 上传区 morph 图标（26px smooth）视觉居中；参数面板"真实契约"文案完整 |
| agent | ✅ PASS | 身份卡 + 能力环形（真实 26 工具）+ 工具表 |
| cases | ✅ PASS（登记 #1） | 统计卡 tint 化；三图表真实渲染（环形/趋势/柱状）；冷载期空白已登记 |
| tasks | ✅ PASS | 5 tint 卡 + 状态环形（语义色）+ 双系列趋势 + 中断任务诚实提示条 |
| qc | ✅ PASS | WARNING 头卡 + 牙位网格（已检出/警告/非流形三态）+ 检查项环形 + 分类横向条 |
| artifacts | ✅ PASS | 31 产物三列网格 + 过滤 tab + 下载图标对齐 |
| knowledge | ✅ PASS | 检索范围卡（语料/索引/算法真实参数） |
| settings | ✅ PASS | 六层健康卡 + 身份卡（AVAILABLE/DEGRADED/NOT_IMPLEMENTED/UNAVAILABLE 四态徽标）+ 工具表 |
| character | ✅ PASS | 角色状态 + Agent 列表 + 事件时间线（真实 E2E 事件）+ 运行诊断 |
| overview（并行建设中） | ⚠️ 不判定 | 已纳入巡检；设计语言归其所有 |

## 2. 一致性检查

- **色彩**：五色 tint 卡、状态四态色、图表调色板跨页一致 ✅
- **字体层级**：page-head h1 / panel-head h3 / 正文/说明四级一致 ✅
- **卡片间距/圆角/阴影**：全站统一 panel 体系 ✅
- **图标对齐**：`.mico` inline-flex 垂直居中；vp-tools SVG 14px 与文字按钮基线对齐 ✅
- **滚动区域**：牙位列表/产物列表/任务列表独立滚动正常 ✅
- **弹窗层级**：未新增弹窗；既有 modal 体系未受影响 ✅

## 3. 发现与处置

| 发现 | 处置 |
|---|---|
| cases 图表冷载空白 | 诊断确认纯数据时延（非渲染缺陷），登记改进项 |
| settings /api/mcp/status 404 | 既有缺口，页面优雅降级，登记 |
| 导航 emoji 图标 | 并行 Agent 活跃设计决策，登记待统一 |

**总判定：✅ PASS_WITH_NOTES**（全部发现均已登记、无阻断）。
