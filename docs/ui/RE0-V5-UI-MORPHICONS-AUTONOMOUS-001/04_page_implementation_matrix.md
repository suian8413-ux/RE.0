# 04 · 逐页面实施矩阵

> 13 页全量巡检（12 页 V5 + 并行 Agent 新增 overview）。逐页检查项：布局/背景/导航/标题层级/卡片体系/色彩/图标/动态交互/数据展示/空态/加载态/错误态/响应式/无障碍。

| # | 页面 | 本任务动作 | 图标/动效 | 数据真实性 | 巡检结果 |
|---|---|---|---|---|---|
| 1 | index.html 门户 | 视觉巡检 | 五色卡片图标位（现有） | 入口链接真实 | ✅ PASS（evidence/screens/ui_index_mico.png） |
| 2 | workbench 工作台 | **vp-tools Unicode→SVG 迁移**；morph 无落点处不做伪动画 | SVG 三键 + `.mico` 无（无真实状态对） | 3D 视口真实 STL + 统计条 /api/v5/stats + sparkline | ✅ PASS |
| 3 | viewer 三维工作站 | **P0 eye⇄eye-off 就地 morph**；牙位按钮 aria-label 动态化 | 13× `.mico`（E2E 13/13 水合） | 真实 manifest/QC/产物 | ✅ PASS |
| 4 | segment 分割工作区 | **上传区 upload⇄check morph**（smooth） | 1× `.mico` | /api/tasks 真实记录 | ✅ PASS |
| 5 | agent 工作区 | 巡检（能力环形图属 VISUAL-002） | 静态 | /api/v5/capabilities 真实 26 工具 | ✅ PASS |
| 6 | cases 病例管理 | 巡检 + **图表冷载时延问题登记** | 静态 | 颌分布/14 日趋势/牙数分布（真实） | ✅ PASS（带登记项 #1） |
| 7 | tasks 任务中心 | 巡检 | 静态 | 5 张 tint 卡 + 状态环形 + 双系列趋势（真实 SQLite） | ✅ PASS |
| 8 | qc 质控 | 巡检 | 静态 | 检查项环形 + 分类横向条形（真实 /api/qc） | ✅ PASS |
| 9 | artifacts 产物 | 巡检 | 静态 | 31 个真实产物 + 下载 | ✅ PASS |
| 10 | knowledge 知识库 | 巡检 | 静态 | BM25 经 Agent 真实检索 | ✅ PASS |
| 11 | settings 设置 | 巡检 | 静态 | 六层健康 + 能力表真实；`/api/mcp/status` 404 为既有端点缺口（页面优雅降级） | ✅ PASS（登记项 #2） |
| 12 | character | 巡检 | 静态 | CharacterRuntime 真实状态；E2E 任务事件实时出现在时间线 | ✅ PASS |
| 13 | overview（并行 Agent 建设中） | **只巡检不修改**（归属活跃工作） | emoji 设计语言（其活跃决策） | 真实 stats | ⚠️ 建设中，不判定 |

## 登记的非阻断项

| # | 问题 | 归属 | 建议 |
|---|---|---|---|
| 1 | `/api/v5/stats` TTL 过期后冷扫描 5-8s，期间图表面板空白（有标题+注释，无骨架） | charts.js（并行 Agent 活跃文件） | 图表容器加 skeleton 或缓存 stale-while-revalidate |
| 2 | settings 页 `/api/mcp/status` 404 | 后端既有缺口 | 页面已优雅降级；后端可补只读端点或移除调用 |
| 3 | 导航 rail/统计卡 emoji 图标与 SVG 图标体系并存 | VISUAL-002 / overview（活跃） | 待其定稿后统一到 icon() 或确认 emoji 为设计决策 |
| 4 | judge_jaw 对无 input_path 病例报「输入文件不存在：D:\RE.0」（E2E 实测 task_20261110_004959） | 后端 intent/工具层（非本任务范围） | 判颌前校验 input_path 缺失并给可读文案 |

## 响应式与三维工作区红线

- workbench/viewer：影像区保持视觉主体，视口内零动效、零玻璃、零装饰（红线未破）。
- `.wb-insight` sparkline 在窄高容器下由既有 CSS 隐藏规则处理（VISUAL-002 既有逻辑，未动）。
