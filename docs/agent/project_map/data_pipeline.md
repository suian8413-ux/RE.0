# 数据管线地图

> 基准 commit：`f45e21b` ｜ 与 docs/project_kb/02_pipeline.md 同源，补充真实目录

## 训练侧（与推理同口径）

```text
load（src/preprocess/mesh_loader.py）
→ trim_crown_only（有标注时切牙冠域；synth_crown_only.py 合成）
→ normalize_and_align（normalization.py：PCA、镜像、缩放、clip）
→ voxelize 128³（voxelizer.py）
→ concavity 通道（curvature.py）
→ label npy（label_parser.py）
```

## 推理侧

`src/inference/predictor.py` 的 `prepare_crown_input` 复现训练口径：
无标注 → `mode=no_cut` 不切割并记录 `no_annotation`；`jaw=auto` 由 JawClassifier 判颌（只解决颌位，不解决切冠锚点）。

## 关键口径（易错点）

- 输入固定 **2×128×128×128**（占据+凹度），输出 **15 类**（背景+14 牙）；
- 下颌归一化后牙冠朝 **+z**，上颌朝 **-z**（y/z 镜像）；
- 无标注时自动切冠锚点实测偏差 3.5–15mm，不能承诺毫米级；
- 数据位置：`data/annotations/{lower,upper}/`、`data/processed/`、`data/splits/`；
- 已知缺陷：D7（processed 训练数据 _curv 缺失 600/601 配对问题）——重训前必须先确认（详见 known_issues.md）。
