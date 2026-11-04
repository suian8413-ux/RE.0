# 质量控制地图（QC）

> 基准 commit：`f45e21b` ｜ 对应 V3.0 方向三：程序化优先，视觉 QC 另行验证

## 现状（三态标注）

| 类别 | 现状 | 状态 |
|---|---|---|
| B 分割结果质检 | `src/agent/tools/metrics.py`：拓扑（顶点/边/面/连通分量）、边界环（牙颈缘 vs 可疑闭环）、法线不一致边、凹度、距离统计、单牙指标（compute_tooth_metrics）、汇总报告（build_metrics_report） | 已验证 |
| A 输入质检 | 无独立模块（文件存在性在工具层校验；格式/维度/异常坐标无系统检查） | 未实现 |
| C 输出文件质检 | 部分散落（工具层读文件即校验可解析性；无清单式校验） | 仅设计未闭环 |
| D 任务执行质检 | 无独立模块（依赖 AuditLogger 与 manifest 事实记录） | 未实现 |

## 可量化指标口径（metrics.json）

- 拓扑：watertight（单牙开放壳为正常）、边界环数量/长度、法线不一致边比例；
- 距离：牙冠-牙根界距离分布；
- 单牙：体素数、网格面积/体积、FDI 对照；
- 渲染缺陷标注：牙颈缘蓝、额外闭环红。

## 统一状态规范（V3.0 目标，待建设）

`PASS / WARNING / FAIL / NOT_EVALUATED`

## 铁律

- 程序质检 PASS ≠ 医学正确（STL 可解析 ≠ 边界准确）；
- 4B 视觉塔未训练，不得虚构视觉结论；视觉 QC 需独立模型或人工复核；
- 回答质量问题必须引用可量化指标与来源路径。

## 质检入口

- Skill：`segmentation-quality-check`（触发：qc/质量/质检/指标/问题牙）
- 工具：get_metrics、get_render_summary；底层 metrics.py
