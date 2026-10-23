# Day 4：自动判颌分类器（训练代码）

日期：2026-10-23

## 这次加了什么

- `src/agent/tools/jaw_classifier.py`
  - `JawNet3D`：小 3D CNN，约 10 万参数；
  - `mesh_to_grid`：PCA 对齐 + 32³ 占据栅格（训练/推理共用）；
  - `dihedral_transforms` / `augment_grid`：8 变换 TTA / 训练增广；
  - `JawClassifier`：加载权重、`predict_grid/mesh/file`；
  - `resolve_auto_jaw`：给 Backend 的便捷入口。
- `scripts/train_jaw_classifier.py`
  - 发现 `data/raw/train/{lower,upper}` 样本；
  - 患者级 train/val 或 K 折划分；
  - 缓存 32³ 栅格到 `data/processed/agent_jaw_cache/`；
  - 训练、早停、TTA 验证、保存权重与指标。
- `tests/test_jaw_classifier.py`：5 项无训练测试。
- `.gitignore`：放行 `models/agent/*.pth`。

## 预处理要不要改？

**不需要改现有预处理代码。**

- `src/preprocess/normalization.py`、`voxelizer.py` 不动；
- 判颌分类器有自己的 jaw-agnostic 预处理：
  - bbox 中心；
  - PCA 主轴；
  - 统一缩放；
  - 32³ 占据栅格。
- 它**不使用** `normalize_and_align(jaw=...)`，避免把上下颌翻转标签泄漏进特征。
- 分割主链路仍然用原来的 `prepare_crown_input` / `predict_single`，完全不受影响。

## 怎么训练

### 1. 快速验证（建议先跑）

```bat
python scripts/train_jaw_classifier.py --max-samples 100 --epochs 40 --val-fraction 0.2
```

- 每类取前 100 个样本；
- 约几分钟；
- 看验证集 accuracy 是否 ≥95%。

### 2. 全量单次训练

```bat
python scripts/train_jaw_classifier.py --epochs 80 --batch-size 16 --val-fraction 0.2
```

产物：

```
models/agent/
  jaw_classifier.pth
  jaw_classifier_metrics.json
  jaw_classifier_splits.json
```

### 3. 5 折交叉验证

```bat
python scripts/train_jaw_classifier.py --folds 5 --fold 0
python scripts/train_jaw_classifier.py --folds 5 --fold 1
...
python scripts/train_jaw_classifier.py --folds 5 --fold 4
```

每折产物：

```
models/agent/jaw_classifier_fold0.pth
models/agent/jaw_classifier_fold0_metrics.json
...
```

看 5 个 metrics 的 accuracy/balanced_accuracy/AUC 均值和方差。

### 4. 常用参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--size` | 32 | 栅格边长；不够再试 64 |
| `--epochs` | 80 | 早停 patience=15 |
| `--batch-size` | 16 | CPU 可降到 8 |
| `--lr` | 1e-3 | AdamW |
| `--val-fraction` | 0.2 | 患者级验证 |
| `--folds/--fold` | 1/0 | K 折 |
| `--max-samples` | 0 | 每类上限，快速验证 |
| `--overwrite-cache` | 关 | 预处理改动后强制重算 |
| `--num-workers` | 0 | Windows 建议 0 或 2 |
| `--device` | auto | cuda/cpu |

## 训练完成后怎么接 `jaw="auto"`

训练代码**不会自动改 Backend**；训练出权重后，在
`src/agent/backends/segmentation.py` 里把：

```python
if req.jaw == "auto":
    raise AutoNotImplemented(...)
```

替换为：

```python
if req.jaw == "auto":
    from src.agent.tools.jaw_classifier import resolve_auto_jaw
    prediction = resolve_auto_jaw(input_path)
    jaw = prediction["jaw"]
    auto_info = {
        "jaw": jaw,
        "jaw_confidence": prediction["confidence"],
        "jaw_probabilities": prediction["probabilities"],
        "jaw_source": "classifier_v1",
    }
    if prediction["low_confidence"]:
        raise AutoLowConfidence(
            f"判颌置信度低：{prediction['confidence']:.2f}，"
            f"请明确指定 lower/upper")
else:
    jaw = req.jaw
    auto_info = None
```

并在 `Manifest` 里增加可选字段 `detected: dict | None = None`。
CLI 里给 `AutoLowConfidence` 增加一个退出码（建议 5，和未实现区分开可以给 6）。

> 这一步等训练出 `models/agent/jaw_classifier.pth` 再做；现在 `jaw=auto`
> 仍然明确报“未实现”，不会静默猜。

## 切冠模式

- 有同名标注：`mode=cut`，走 `trim_crown_only`，最可靠；
- 无标注：`mode=no_cut` + `no_annotation` 警告；
- **不要**在没有标注时承诺自动精确切冠：现有模型锚点实测偏差
  3.5–15mm；
- 以后可以再训一个 `crown_classifier` 判断“该不该切”，但它仍然只解决
  “要不要切”，不解决“切在哪”。

## 运行时单例检查

`JawClassifier.load()` 兼容三种权重格式：

- `{"state_dict": ...}`；
- `{"best_state": ...}`（训练断点里常见）；
- 直接是 `state_dict`。

默认路径 `models/agent/jaw_classifier.pth` 不存在时，会自动回退到
`models/agent/jaw_classifier_latest.pth`，并优先取其中的 `best_state`。

```bat
python -m src.agent.tools.jaw_classifier ^
  data\raw\train\upper\01343APK_upper.obj ^
  --model models\agent\jaw_classifier.pth
```

输出：

```json
{
  "jaw": "upper",
  "confidence": 0.98,
  "probabilities": {"lower": 0.02, "upper": 0.98},
  "tta": 8
}
```

## 验收

- [x] 患者级验证 accuracy 0.9958（best epoch 23）；TTA 240 例 accuracy 1.0；
- [x] balanced accuracy / AUC 见 `jaw_classifier_metrics.json`；
- [x] 单例 CPU 推理 <1s；
- [x] 判颌置信度低时不硬猜；
- [x] 没有改动 `predict_single` / Flask 路由 / 现有预处理。

## Day 4 完成记录（2026-10-23）

### 权重

- 实际文件：`models/agent/jaw_classifier_latest.pth`，其中 `best_state`
  是第 23 轮最优权重（best_accuracy=0.9958）。`model_state_dict` 是第 38 轮，
  不是最优；loader 优先取 `best_state`。
- `JawClassifier.load()` 支持 `state_dict` / `best_state` / `model_state_dict`
  / 裸 state_dict；默认 `jaw_classifier.pth` 缺失时回退到 `latest.pth`。

### 端到端自动判颌

| 输入 | 预测 | 置信度 | mode | 来源 | 牙数 |
|---|---|---:|---|---|---:|
| `01343APK_upper.obj` | upper | 0.9986 | cut | annotation | 13 |
| `01343APK_lower.obj` | lower | 0.9987 | cut | annotation | 12 |
| `0Y047OQK_lower.stl` | lower | 0.9743 | no_cut | no_annotation | 14 |

manifest 中新增：

```json
"detected": {
  "jaw": "upper",
  "jaw_confidence": 0.998641,
  "jaw_probabilities": {"lower": 0.001359, "upper": 0.998641},
  "jaw_source": "classifier",
  "mode": "cut",
  "mode_source": "annotation",
  "low_confidence": false
}
```

### CLI 退出码

| 退出码 | 含义 |
|---|---|
| 0 | 成功 |
| 2 | 参数/输入/输出目录错误 |
| 3 | 分割模型缺失 |
| 4 | 切冠失败或无牙 |
| 5 | `jaw=auto` 不可用（判颌权重缺失） |
| 6 | 自动判颌置信度 <0.70，需要用户明确指定 |

### 测试

- `tests/test_jaw_classifier.py` 6/6
- `tests/test_auto_jaw_backend.py` 4/4
- `tests/test_agent_metrics.py` 6/6
