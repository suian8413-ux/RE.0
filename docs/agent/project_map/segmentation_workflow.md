# 分割工作流地图

> 基准 commit：`f45e21b`

## 标准流程（Agent 视角）

```text
1. 确认输入：文件存在、格式（.obj/.stl/.ply）、路径在授权范围
2. 颌位：已知 jaw 直接用；未知 → detect_jaw / SegmentationBackend(jaw="auto")
3. 标注检查：有同名标注 JSON → 切冠（mode=cut）；无 → mode=no_cut（提示精度下降）
4. run_segmentation（SAFE_ACTION，交互确认）→ SegmentationBackend
5. 产物核验：output/<sample>/tooth_<FDI>.stl/glb + manifest.json
6. 质检：agent/metrics.json（拓扑/边界环/距离/单牙体素）
7. 渲染与报告：render_sample / prepare_report / export_report
```

## 完整工作流 Skill

`segmentation-workflow`（触发词：分割/segment/切分/跑一个分割）；
缺 input_path 时返回 blocked + 恢复建议（dispatcher.RECOVERY_BY_CODE）。

## 上下颌命名契约

- 下颌：`output/<ID>/`；上颌：`output/<ID>_upper/`（output_sample_name 生成）；
- 同一患者上下颌必须分开。

## 限制提醒（回答用户时必须说明）

- 18/28/38/48 智齿不在 14 类内，不能生成对应 STL；
- 单牙 STL 为开放壳（watertight=false 正常）；
- 无标注时不能承诺毫米级自动切冠。
