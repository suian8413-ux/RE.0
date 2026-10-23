# Day 3 记录：渲染与指标（P2 第一天）

日期：2026-10-23

## 新增

- `src/agent/tools/metrics.py`
  - 焊接后的拓扑指标：边界环、最大环=牙颈缘、额外闭环、开放链、非流形边、
    连通片、退化面、法线绕向不一致边。
  - 逐顶点凹度（与 `predictor.refine_seams_by_crease` 同式）。
  - 生成顶点到参考网格的最近距离（顶点 KDTree 近似）。
- `src/agent/tools/render.py`
  - pyvista 离屏渲染：beauty / normal_flat / curvature / defects / distance。
  - 8 个 beauty 视角 + 3 个诊断视角。
  - defects 视图：牙颈缘蓝、额外闭环红、开放链橙、非流形边品红。
  - 拼图 `collage_beauty.png` / `collage_diag.png`。
- `tests/test_agent_metrics.py`：6 项指标回归测试。
- `output/_agent_test/<sample>/agent/`：每样本的 `metrics.json`、
  `render_summary.json`、`renders/`。

## 运行命令

```bat
D:\RE.0_agent\.venv\Scripts\python.exe -m src.agent.tools.render ^
  --manifest output/_agent_test/01343APK_upper/manifest.json --size 512
```

## 三样本结果

| 样本 | 牙数 | 额外闭环 | 非流形边 | 用时 |
|---|---:|---|---|---:|
| 01343APK_upper | 13 | 无 | 无 | 79 s |
| 01343APK_lower | 12 | 无 | 无 | 71 s |
| 0Y047OQK_lower（无标注 STL） | 14 | FDI 33/37/45/46 | 无 | 82 s |

`0Y047OQK_lower` 的额外闭环伴随 `components > 1`，渲染图里能看到主牙周围有
小碎片；这是无标注三角汤输入下真实存在的分片，不是渲染器误报。

## 合成孔洞验证

- 在 `tooth_11.stl` 上删除半径 2 的顶面区域，生成 `tooth_11_hole.stl`。
- 指标：`boundary_loops 1 → 2`，`extra_boundary_loops 0 → 1`。
- defects 渲染：红色闭环清晰可见，牙颈缘仍为蓝色。
- 测试通过：`tests/test_agent_metrics.py` 6/6。

## 已知限制

- 相机目前是通用 8 方向，不是解剖命名；P3/P7 再接上下颌归一化。
- 距离是顶点 KDTree 近似，不是点到面精确距离；split 导出下 p99 约
  0.07–0.12 mesh units（切缝新增顶点导致，属预期）。
- `trimesh 5.1` 移除了 `is_self_intersecting`，`self_intersections` 暂为
  `null`，待接专用检测。
- `normal_inconsistent_edges` 只记录、不参与缺陷汇总；它包含切缝边界带来的
  绕向差异，需要后续标定。
- 未接 VLM；当前产物是确定性的图 + 指标。

## 下一步

- Day 4：把 `render_summary.json` / `metrics.json` 接进 Agent 的 QC 报告；
  或按计划做 P3 自动判颌实验。先确认三样本拼图人工检查通过。
