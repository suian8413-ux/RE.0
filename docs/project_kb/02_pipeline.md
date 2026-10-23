# 分割管线

## 输入

- `.obj` / `.stl` / `.ply` 表面网格；
- 可选：同名逐顶点标注 JSON（`data/annotations/{lower,upper}/<base>.json`）；
- 不是 DICOM/NIfTI；没有 CBCT 体数据读取。

## 训练与推理同口径

训练侧：

```text
load → trim_crown_only（有标注时切牙冠域）→ normalize_and_align
     → voxelize 128³ → concavity 通道 → label npy
```

推理侧由 `prepare_crown_input` 复现：

1. `find_annotation` 找同名标注；
2. 有标注 → `trim_crown_only` 在原始空间切牙冠域；
3. 无标注 → 不切割（`mode=no_cut`），记录 `no_annotation`；
4. `normalize_and_align(jaw=...)`：PCA 对齐、上下颌 y/z 镜像、缩放、clip；
5. `voxelize` 128³；
6. `build_model_input` 拼 2 通道（占据 + 凹度）。

## 上下颌朝向

- 下颌归一化后牙冠朝 `+z`；
- 上颌归一化后牙冠朝 `-z`（y/z 镜像）；
- 模型锚定切面方向必须按颌翻转；
- 输出目录上颌加 `_upper` 后缀，避免同患者上下颌互相覆盖。

## `jaw=auto`

`SegmentationBackend` 在 `jaw="auto"` 时：

1. 调 `JawClassifier`（32³ 占据 + 小 3D CNN）；
2. 得到 `jaw / confidence / probabilities`；
3. 置信度低于 0.70 → 抛 `AutoLowConfidence`，要求用户明确指定；
4. 置信度足够 → 用预测 jaw 继续走原分割；
5. manifest 写入 `detected` 字段。

## 后处理

- 体素后处理：距离过滤、keep_largest、可选闭运算/补洞/回缩；
- 概率三线性传播到原始网格顶点；
- 补漏涂、连通域过滤、凹槽吸附切缝；
- 按顶点标签切分原始网格，导出 `tooth_<FDI>.stl/.glb`。

## 单牙 STL 的性质

默认 `export_mode="split"`：单牙 STL 是从原始网格切出的**开放壳**，保留原始顶点，不做重建。最大边界环是牙颈缘，不是破面。
