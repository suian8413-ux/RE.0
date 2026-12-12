# 05 · 真实数据与图表审计

> 原则：只用真实接口数据，不伪造、不用随机数、不用静态假图表。

## 1. 数据源盘点（E2E 实测）

| 接口 | 内容 | 消费方 | 实测（2026-11-10 00:4x-01:0x） |
|---|---|---|---|
| `GET /api/v5/stats`（60s TTL） | 任务九态计数、14 日趋势（新建+完成双系列）、耗时 avg/p50/p95、QC overall 分布、output 病例扫描（颌/模式/牙数分桶）、上传量 | workbench 统计条、cases 3 图、tasks 2 图、qc 2 图、overview | ✅ 真实：54 任务（25 完成/13 待确认/10 失败/6 中断）、43 登记病例、14 日峰值 30 例、中位耗时 29s |
| `GET /api/tasks` + `/api/tasks/<id>` + SSE | 任务列表/详情/事件流 | tasks、agent 控制台、character | ✅ 真实（E2E 任务 task_20261110_005516 全程可见） |
| `GET /api/qc/<sample>`、manifest、metrics | 逐病例 QC 报告 | qc 页、viewer QC 面板 | ✅ 真实（15 检查项：14 PASS / 1 WARNING） |
| `GET /api/v5/capabilities` | 工具注册与权限 | agent 页环形图、settings 表 | ✅ 真实（26 工具：18 可用/4 降级/1 未实现/3 不可用） |
| `GET /api/v5/character` | 桌宠运行时状态 | character 页、悬浮组件 | ✅ 真实（writer_lock_busy 等真实诊断字段如实显示） |

## 2. 语义色与可读性核验

- 状态图表用状态四态色（成功=绿/待授权=薰衣草/失败=红/中断=灰），与列表徽标一致（tasks 页截图核验）。
- 构成类图表按五色顺序（cases 颌分布：mint 上颌 + cyan 下颌）。
- 每图具备：中文标题、单位、图例（含数值）、通俗解释（`.chart-note`）、空态、tooltip。
- 无障碍：图表动画受 `prefers-reduced-motion` CSS 兜底（components.css 既有）。

## 3. 本任务对图表层的工作边界

- charts.js / stats.js / `/api/v5/stats` 为并行 Agent VISUAL-002 成果（本任务快照保全），**本任务未修改其代码**，仅做全量真实验证。
- 缺口登记：stats 冷载时延期间图表面板空白（建议骨架屏，登记于 04 报告 #1）；后端如需按任务类型/时间范围筛选，需扩展 stats 参数（前端已具备 `fetchStats({force})` 通道）。

## 4. 结论

全站图表 **100% 绑定真实接口**；无 Mock、无随机数、无静态假图。空态/加载态/错误态由 charts.js 统一提供。✅ 通过。
