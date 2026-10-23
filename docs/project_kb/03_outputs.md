# 输出目录与文件契约

## 目录结构

```text
output/<sample>[_upper]/
  tooth_11.stl
  tooth_11.glb
  ...
  manifest.json
  agent/
    metrics.json
    render_summary.json
    renders/
    reports/
```

- 下颌：`output/01343APK/`
- 上颌：`output/01343APK_upper/`
- 同一患者上下颌必须分开，`_upper` 后缀由 `output_sample_name` 生成。

## manifest.json

关键字段：

```json
{
  "schema_version": "1.0",
  "sample_id": "01343APK_upper",
  "jaw": "upper",
  "mode": "cut",
  "status": "success",
  "input": {"path": "...", "sha256": "..."},
  "model": {"path": "...", "sha256": "..."},
  "re0_git": "3e751b6",
  "fdi_ids": [11, 12],
  "teeth": [{"fdi_id": 11, "stl_path": "...", "glb_path": "..."}],
  "warnings": [],
  "detected": {
    "jaw": "upper",
    "jaw_confidence": 0.9986,
    "jaw_probabilities": {"lower": 0.0014, "upper": 0.9986},
    "jaw_source": "classifier",
    "mode": "cut",
    "mode_source": "annotation",
    "low_confidence": false
  }
}
```

`detected` 只在 `jaw=auto` 时写入；显式指定上下颌时为 `null`。

## agent/ 产物

- `metrics.json`：边界环、非流形边、连通片、距离、凹度；
- `render_summary.json`：reference/每颗牙的拼图路径、问题牙；
- `renders/`：beauty、normal_flat、curvature、defects、distance 与拼图；
- `reports/`：`export_report` 生成的 zip。

## 工具读取方式

- `list_samples`：列 `output/` 顶层病例；
- `get_sample_info(sample_id)`：读 manifest；
- `get_metrics(sample_id[, tooth_id])`：读 agent/metrics.json；
- `get_render_summary(sample_id)`：读 agent/render_summary.json；
- `export_report(sample_id)`：打包 zip。

旧病例可能没有 `manifest.json`，此时 `get_sample_info` 返回 `manifest_missing`，jaw/mode 为 null。
