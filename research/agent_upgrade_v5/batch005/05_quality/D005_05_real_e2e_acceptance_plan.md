# D005-05 真实业务 E2E 验收计划

**批次**：`V5-BATCH-20260707-005`｜**任务**：D005（指令 §七）
**权限**：R1 文档（**未执行**）｜**状态**：`NOT_RUN`
**指令硬约束**：模拟工具只能用于**明确标记的模拟测试**；**不得**用模拟冒充真实闭环

---

## 1. 真实闭环七步（目标态）

```
① 上传      → POST /api/v5/files（.obj/.stl/.ply）
② 模型检查  → get_sample_info / check_mesh（只读）
③ 判颌      → detect_jaw 或 jaw 手选（auto 有置信度门禁）
④ 分割      → run_segmentation → SegmentationBackend → predict_single
⑤ QC        → run_quality_control → run_full_qc（4 类 × 4 态）
⑥ 产物展示  → manifest + tooth_*.glb/.stl → 3D 视口
⑦ 导出      → export_report → zip → 下载
```

## 2. 每步的真实性要求（防伪表）

| 步 | 「真实」的判据 | 「模拟」的识别特征 | 禁止 |
|---|---|---|---|
| ① 上传 | 磁盘真实出现文件 + `files` 表有行 + sha256 可核 | 只返回 `file_id` 但磁盘无文件 | 只查 200 |
| ② 检查 | 读到真实 `manifest.json` 字段 | 硬编码返回 `{jaw:'lower'}` | 用 mock 返回固定值 |
| ③ 判颌 | `detect_jaw` 返回置信度；低置信报错 | `jaw` 恒为 `lower` | 忽略 `auto` 失败 |
| ④ 分割 | 新 `output/<case>/` 目录 + `tooth_*` 文件数 == `fdi_ids` | 复用历史目录、复制旧产物 | 无新产物却报成功 |
| ⑤ QC | 4 类 check 有 `evidence` 字段 | 全 PASS 无 evidence | 把 `NOT_EVALUATED` 算 PASS |
| ⑥ 展示 | 3D 中可见牙体且可旋转 | 静态图/渐变块 | 用截图冒充 |
| ⑦ 导出 | zip 内文件数 == 产物数，可解压 | 空 zip / 404 | 只返回 URL 不验证 |

## 3. 三条测试路径（严格区分）

| 路径 | 工具 | 数据 | 允许宣称 | 当前 |
|---|---|---|---|---|
| **P1 模拟 E2E** | 隔离 mock 工具（`_isolated`） | 合成数据 | **仅**「流程可编排」 | ❌ 未跑（R2 未批） |
| **P2 半真实** | 真实 `UnifiedToolService` + mock 推理 | 真实 STL + 不跑 `predictor` | 「工具链通，推理未验」 | ❌ 未跑（R3） |
| **P3 真实全链路** | 真实 `predictor.py` + 真权重 | 真实 STL + GPU/CPU | 「医学闭环可跑」 | ❌ **未授权** |

**铁律：P1 通过不得写成「闭环可用」；P2 通过不得写成「医学正确」。**

## 4. 候选真实用例（基于实测数据）

| 用例 | 输入 | 颌位 | 预期产物 | 依赖 | 状态 |
|---|---|---|---|---|---|
| `E2E-01` | `data/processed/agent_uploads/615f8685-…/c97fd18f/00OMSZGW_lower.obj` | lower | `tooth_*` ∈ 31–37/41–47 子集 | P3 | **NOT_RUN** |
| `E2E-02` | `data/raw/inference/0Y047OQK_lower.stl`（38MB） | lower | 同上；**测大文件路径** | P3 | **NOT_RUN** |
| `E2E-03` | `data/processed/agent_uploads/v431/423f3873f7ad/case.ply` | lower | 同上；覆盖 `.ply` | P3 | **NOT_RUN** |
| `E2E-04` | 同一输入 `jaw=upper`（**故意错**） | upper | 应失败或低质量 → 验证判颌门禁 | P3 | **NOT_RUN** |
| `E2E-05` | 缺失文件路径 | — | `INVALID_ARGUMENT` | P2 | **NOT_RUN** |
| `E2E-06` | 空 STL | — | 明确失败 | P2 | **NOT_RUN** |

## 5. 验收断言（每用例）

| # | 断言 | 判据 |
|---|---|---|
| A1 | 新产物目录 | `output/<case>/` 的 `mtime` 在本次运行之后 |
| A2 | 牙数一致 | `len(tooth_*.stl) == len(manifest.fdi_ids)` |
| A3 | STL/GLB 配对 | `len(glb) == len(stl)` |
| A4 | 无智齿位 | FDI ∩ {18,28,38,48} = ∅ |
| A5 | manifest 可解析 | `json.loads` 成功，含 `schema_version` |
| A6 | QC 四态合法 | 每项 ∈ {PASS,WARNING,FAIL,NOT_EVALUATED}；`overall` 取最差 |
| A7 | 3D 可加载 | 至少 1 个 `tooth_*.glb` 在视口中可见且可旋转 |
| A8 | 导出完整 | zip 内文件数 == 产物数 |
| A9 | 生产零污染 | 生产四文件哈希不变 |
| A10 | 幂等 | 同 `operation_id` 二次调用不产生第二个产物目录 |

## 6. 已知阻断（逐条）

| # | 阻断 | 影响步 | 解除条件 |
|---|---|---|---|
| 1 | **无 CBCT/DICOM 体数据** | 全部 | **不可解除**（仓库确实没有）→ **不得声称 CBCT 闭环** |
| 2 | 3D 视口未实现 | ⑥ | R3（3D 共享模块） |
| 3 | SSE 未通 | 进度展示 | R3 |
| 4 | 真实推理需 GPU/权重 + 写 `output/` | ④ | **单独授权**（R3 + 数据授权） |
| 5 | 无 pytest/CI | 全部 | R3（第 0 步） |
| 6 | 隔离服务未建 | 全部 | G1-A2 |
| 7 | 产物无 artifact_id / sha256 | ⑥⑦ | R3（`C005_04`） |
| 8 | 快速分割无 manifest → 无法 QC | ⑤ | 既有缺陷，需单独授权（`B005-R12`） |

## 7. 时间与资源估算（不承诺工期，只列事实）

| 用例 | 预估耗时 | 主要成本 |
|---|---|---|
| `E2E-02`（38MB STL） | 分割可能 > 600s | **必然触发 `SSE-D2`**；需先修 SSE 或不用 SSE |
| 其余 OBJ/PLY | 未知（取决于模型与 CPU/GPU） | `RE0_SEG_TIMEOUT` 默认 900s |

**→ E2E 与 SSE 修复有强耦合：长任务必须先把 SSE 超时改为空闲超时，否则进度条在 600s 时断。**

## 8. 结论

| 项 | 结果 |
|---|---|
| 计划是否完整 | ✅ 6 用例 + 10 断言 + 7 步真实性判据 |
| 已执行 | **0** |
| 可立即执行 | **否**（P3 未授权；3D/SSE 未实现） |
| 是否用模拟冒充 | **否**（本文件明确区分 P1/P2/P3） |
| CBCT | **不可声称**（仓库无数据） |
