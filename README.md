# CBCT 牙齿 3D 分割系统

3D U-Net 对 CBCT 牙弓进行 15 类（背景 + FDI 14 颗牙）体素分割，再把预测回标到原始网格顶点，**按牙切分原始网格**导出每颗牙的 STL / GLB——几何来自原始顶点坐标，表面纹理与沟壑 100% 保留。

## 目录结构

```
src/
  preprocess/   网格加载、归一化对齐、体素化、标签生成（距离场标注）
  train/        3D U-Net、数据集、训练器（Focal + Tversky）
  inference/    推理管道、顶点标签传播/补洞、切分导出
  server/       Flask 服务（/viewer 可视化、/segment、/segment-enhanced）
  ui/           浏览器端 3D 查看器
scripts/        标定、诊断、冒烟对比工具
tests/          单元测试（python tests/test_*.py）
data/splits/    训练/验证/测试名单（数据本体不入库）
```

## 环境

```bash
pip install -r requirements.txt
# torch 需按 CUDA 版本安装，见 https://pytorch.org
```

## 数据与权重放置（不随仓库分发）

| 内容 | 位置 |
|---|---|
| 原始网格 `*_lower.obj` / `*_upper.obj` | `data/raw/train/lower/` `data/raw/train/upper/` |
| 逐顶点标注 JSON | `data/annotations/lower/` `annotations/upper/` |
| 处理后体素/标签 npy | `data/processed/train/` |
| 训练权重 | `models/finetuned/lower_unet_best.pth` / `upper_unet_best.pth` |

## 使用

```bash
# 训练（下颌为例）
python src/train/trainer.py --jaw lower

# 一键启动可视化服务（浏览器自动打开）
python run.py
# 打开 http://localhost:8000/viewer
```

## 测试

```bash
python tests/test_split_export.py
python tests/test_fill_label_holes.py
python tests/test_dataset_flip.py
python tests/test_propagation.py
python tests/test_jaw_interface.py
```
