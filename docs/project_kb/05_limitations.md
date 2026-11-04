# 已知限制与口径

## 单牙 STL 是开放壳

默认导出 `export_mode="split"`：单牙 STL 从原始网格切出，是开放表面，不是封闭实体。

- `watertight=false` 是正常现象，**不能据此判缺陷**；
- 最大边界环 = 牙颈缘（预期开口）；
- 额外闭合环/开放链才可疑；
- 渲染 defects 视图时，牙颈缘标蓝，额外闭环标红。

## 无标注时不切牙冠域

- 有同名标注 JSON：`trim_crown_only` 用牙齿顶点锚定切面，可靠；
- 无标注：`mode=no_cut`，模型在未切割网格上推理，精度会下降；
- 模型预测锚定的切面实测偏差约 3.5–15mm，不能承诺毫米级自动切冠；
- `jaw=auto` 只解决上下颌，不解决切冠锚点。

## 智齿缺失

18/28/38/48 不在 14 类里；相关评估只能基于全牙弓局部裁剪，或明确告知未分割。

## 分辨率与量化

- 输入固定 128³；
- 有效 pitch 约 0.44mm（2.0 / 128）；
- 亚体素细节、极薄牙尖、细缝可能受量化影响；
- 切缝通过概率等值线亚顶点切分，但仍受体素概率场限制。

## 指标口径

- `distance_p99` 是生成顶点到参考网格**顶点**的 KDTree 近似，不是点到面精确距离；
- 单位是网格单位（Teeth3DS 为 mm）；
- split 导出下 p99 通常 0.07–0.12（切缝新增顶点导致），不是错误；
- `normal_inconsistent_edges` 包含切缝边界造成的绕向差异，只记录、不参与缺陷汇总；
- `trimesh 5.1` 移除了 `is_self_intersecting`，当前 `self_intersections=null`；
- `watertight` 仅记录，不作为单牙开放壳的合格标准。

## 渲染环境

- `render_sample` 需要 pyvista/vtk，默认使用 `D:\RE.0_agent\.venv\Scripts\python.exe`；
- 可用环境变量 `RE0_AGENT_PYTHON` 覆盖；
- 项目主 `.venv` 没有 pyvista，这是刻意隔离。

## VLM 现状（2026-11-04）

- 默认模型为 **`Qwen3-VL-4B-Instruct`**，以 NF4 4bit 量化在 GPU 推理（显存约 2.71 GB）；
  设 `RE0_VLM_MODEL` 指向 2B 目录可回退，`RE0_VLM_QUANTIZE=auto` 按权重体积自动开关量化。
- 接入链路：`run.py` 在独立 venv 拉起 `scripts/vlm_service.py`（`127.0.0.1:8010`），
  主服务经 `HttpVLMClient` 调用 `/generate`、`/health`、`/model`。
- VLM 已承担：Router 意图判断（`src/agent/vlm/router.py`）、样本/单牙 QC 视觉评估
  （`src/agent/vlm/evaluator.py`）、回复话术改写（`src/agent/vlm/responder.py`）。
- **确定性指标仍是事实来源**：与 `metrics.json` 矛盾的缺陷结论会被
  `src/agent/vlm/validators.py` 丢弃，VLM 不改写指标。
- `search_docs` 是 BM25 项目知识检索（`src/agent/rag/`），与 VLM 是两条独立链路；
  源文件比索引新时会自动重建，避免把过期事实回答给用户。
- 图像分辨率：样本级分析默认不限制（原图），可用 `RE0_VLM_MAX_PIXELS` 或
  `--max-pixels` 限速；该值参与 `sample_analysis.json` 的缓存键。
- 已知边界：工具调用是 prompt 约束的 JSON-in-content，未使用原生 Function Calling；
  不含视觉微调；`run_qc` 尚未注册为独立聊天工具；`docs/notes/` 默认不进 RAG 索引。
