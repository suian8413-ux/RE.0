\# 分割契约（Segmentation Contract）



\## 1. 目的



为 RE.0 牙齿分割流程定义统一的请求、结果和输出清单格式。Backend 负责参数校验、调用现有分割函数、收集输出文件并生成 `manifest.json`。



本契约不修改现有分割模型或推理流程。



\## 2. SegmentationRequest



| 字段 | 类型 | 说明 |

|---|---|---|

| `input\_path` | `str` | 输入牙齿模型文件的路径 |

| `jaw` | `lower \\| upper \\| auto` | 目标颌位；`auto` 由 JawClassifier 自动判颌（置信度阈值 0.70） |

| `mode` | `auto \\| cut \\| no\_cut` | 是否进行牙冠裁切 |

| `output\_dir` | `str \\| null` | 指定输出目录；为空时使用默认目录 |

| `overwrite` | `bool` | 是否允许覆盖已有输出 |



\### 参数规则



\- 输入文件必须存在，且扩展名必须在允许列表中。

\- `jaw=auto` 时调用 JawClassifier 判颌；置信度低于 0.70 抛 `AutoLowConfidence`，权重缺失抛 `AutoNotImplemented`。

\- `mode=auto` 时：

&#x20; - 找到同颌标注文件：使用 `cut`。

&#x20; - 未找到同颌标注文件：使用 `no\_cut`，并记录 `no\_annotation` 警告。

\- `mode=cut` 时，如果缺少标注，不应静默地假装完成了裁切。

\- `mode=no\_cut` 表示不进行牙冠裁切，仍然执行牙齿分割。



\## 3. SegmentationResult



结果对象至少包含：



\- `status`：执行状态。

\- `sample\_id`：样本标识。

\- `jaw`：实际使用的颌位。

\- `mode`：实际执行的模式。

\- `output\_dir`：结果目录。

\- `fdi\_ids`：实际生成结果对应的 FDI 编号列表。

\- `warnings`：警告列表。

\- `manifest\_path`：输出清单路径。



\## 4. ToothOutput



每颗牙齿的结果至少包含：



\- `fdi\_id`：FDI 牙位编号。

\- `stl\_path`：对应 STL 文件路径。

\- `glb\_path`：对应 GLB 文件路径。



输出文件命名约定：



\- `tooth\_<FDI>.stl`

\- `tooth\_<FDI>.glb`



\## 5. manifest.json



每次成功完成分割后，在样本输出目录写入 `manifest.json`。



清单至少包含以下信息：



\- `schema\_version`：契约版本。

\- `sample\_id`、`jaw`、`mode`：本次任务信息。

\- `status`：任务状态。

\- `input.path`、`input.sha256`：输入路径和文件 SHA-256。

\- `model.path`、`model.sha256`：模型路径和文件 SHA-256。

\- `re0\_git`：RE.0 仓库 Git 短提交号；无法获取时应明确记录，不能伪造。

\- `fdi\_ids`：实际生成的牙位编号。

\- `teeth`：每颗牙齿的 STL/GLB 路径。

\- `warnings`：本次任务的警告。



写入时先写入临时文件，再通过原子替换生成最终的 `manifest.json`，避免留下半写入的清单。



\## 6. 错误与退出码



| 退出码 | 含义 |

|---|---|

| `0` | 执行成功 |

| `2` | 参数错误或输入无效 |

| `3` | 模型文件缺失 |

| `4` | 裁切失败或没有生成牙齿结果 |

| `5` | 自动判颌不可用（权重缺失或低置信度） |



如果输出目录已存在且不允许覆盖，应返回明确的 `output\_exists` 错误，不应静默覆盖旧结果。



\## 7. 验收标准



1\. 输入、颌位和模式校验符合契约。

2\. Backend 调用现有 `predict\_single`，不修改其函数签名。

3\. 每颗牙齿的 STL/GLB 文件与 `fdi\_ids` 一致。

4\. `manifest.json` 可以被标准 JSON 解析器读取。

5\. 输入文件和模型文件的 SHA-256 与实际文件对应。

6\. 无标注的 `no\_cut` 任务会记录 `no\_annotation` 警告。

7\. 默认情况下保护已有输出；明确指定 `overwrite` 后才允许覆盖。



