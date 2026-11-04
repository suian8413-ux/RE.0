# 常见问题（FAQ）

## 为什么上颌输出目录带 `_upper`？

`output_sample_name` 会把上颌目录加 `_upper` 后缀，避免同一患者的上下颌结果写进同一个 `output/<sample>/` 互相覆盖。下颌保持旧命名。

## 为什么单牙 STL 的 `watertight=false`？

单牙 STL 是从原始网格切出来的开放壳，牙颈缘是预期开口，不是破面。不要用 watertight 判断单牙质量。

## 为什么没有 18 号牙？

当前 14 类只覆盖 11–17 / 21–27 / 31–37 / 41–47；18/28/38/48 智齿未训练。`explain_fdi(18)` 会返回 `supported_by_current_model=false`。

## `jaw=auto` 怎么工作？

`SegmentationBackend` 调 `JawClassifier`（32³ 占据 + 小 3D CNN），预测 upper/lower 和置信度：

- 置信度 ≥0.70：用预测 jaw 继续分割；
- 置信度 <0.70：抛 `AutoLowConfidence`，要求用户明确指定；
- manifest 写入 `detected` 字段。

## 判颌模型怎么训练？

```bash
python scripts/train_jaw_classifier.py --max-samples 100 --epochs 40
python scripts/train_jaw_classifier.py --epochs 80
```

默认输出 `models/agent/jaw_classifier.pth`；如果只有 `jaw_classifier_latest.pth`，loader 会回退并优先取 `best_state`。

## 为什么无标注时不切牙冠域？

没有同名标注就无法可靠锚定切面。模型预测锚点实测偏差 3.5–15mm，所以默认 `no_cut` 并给警告，而不是静默切错。

## `manifest.json` 里的 `detected` 是什么？

`jaw=auto` 时记录分类器结果：`jaw`、`jaw_confidence`、`jaw_probabilities`、`jaw_source`、`mode`、`mode_source`、`low_confidence`。显式指定 jaw 时为 `null`。

## Agent 有哪些工具？

READ：`list_samples`、`get_sample_info`、`get_metrics`、`get_render_summary`、`detect_jaw`、`explain_fdi`、`search_docs`。

SAFE_ACTION：`run_segmentation`、`render_sample`、`prepare_report`、`export_report`（共 11 个工具，以注册表代码为准）。

DANGEROUS（不注册）：删除、重训、改配置、执行 shell。

## 为什么 `self_intersections` 是 null？

`trimesh 5.1` 移除了 `is_self_intersecting`，当前用 `null` 占位；后续接专用三角对相交检测。

## 怎么查看质检结果？

- `get_metrics(sample_id)` 读 `agent/metrics.json`；
- `get_render_summary(sample_id)` 读 `agent/render_summary.json`；
- `export_report(sample_id)` 打包 zip；
- 渲染图在 `agent/renders/`。

## 为什么 `distance_p99` 不是 0？

单牙 STL 的切缝会新增亚顶点交点，它们不在原始顶点上，所以到最近原始顶点的距离会有约 0.07–0.12 网格单位；这是 split 导出的正常现象。

## 训练/推理需要什么环境？

- 分割：项目 `.venv`（torch/CUDA）；
- 判颌训练/推理：项目 `.venv`；
- 渲染：`D:\RE.0_agent\.venv`（pyvista/vtk）；
- 可用 `RE0_AGENT_PYTHON` 覆盖渲染解释器。
