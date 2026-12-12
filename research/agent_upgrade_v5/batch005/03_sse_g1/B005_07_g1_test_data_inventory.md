# B005-07 G1 测试数据清单

**批次**：`V5-BATCH-20260707-005`｜**任务**：B005-02 子项
**权限**：R0 只读盘点｜**状态**：`VERIFIED`（`find` 实际遍历，非文档推断）
**用途**：G1 隔离验收的真实数据来源。**本批次未复制、未上传任何文件。**

---

## 1. 仓库真实数据盘点（实测）

| 类型 | 数量 | 位置分布 | 可用于 G1 |
|---|---|---|---|
| `.glb`（产物） | **677** | `output/<case>/tooth_*.glb` | 展示候选（但无 3D 加载器） |
| `.stl`（产物 + 输入） | **678** | 产物 `output/<case>/tooth_*.stl`；输入 `data/raw/inference/`、`data/processed/` | ✅ **上传候选** |
| `.obj` | **1331** | `data/raw/` 1200、`data/processed/` 127、`output/cut_preview/` 4 | ✅ **上传候选（最丰富）** |
| `.ply` | **5** | `data/processed/agent_uploads/v431/*/case.ply`（3）、`data/processed/_diag/domain_gap/*.ply`（2） | ✅ 上传候选（覆盖白名单第三格式） |
| `manifest.json` | **39** | 33 个在 `output/<case>/manifest.json`，其余在 `agent/` 子目录 | 产物/QC 展示 |
| 病例目录（含 `agent/`） | **31** | `output/<case>/agent/` | 产物展示 |
| `output/` 一级目录 | **68** | — | — |
| **CBCT / DICOM 体数据** | **0** | 全仓无（批次 004 已核，本批重复确认） | ❌ 不可用 |

## 2. 上传候选（G1-03 用）

| # | 路径 | 格式 | 大小 | 说明 |
|---|---|---|---|---|
| U1 | `data/processed/agent_uploads/615f8685-…/c97fd18f/00OMSZGW_lower.obj` | `.obj` | 未测 | **真实历史上传样本**，下颌 |
| U2 | `data/processed/agent_uploads/3ab8054a-…/71f2f72d/0EAKT1CU_lower.obj` | `.obj` | 未测 | 真实历史上传，下颌 |
| U3 | `data/raw/inference/0Y047OQK_lower.stl` | `.stl` | **38,410,633 B（≈38MB）** | 真实推理输入，下颌；**体积大，可测大文件路径** |
| U4 | `data/processed/agent_uploads/v431/423f3873f7ad/case.ply` | `.ply` | 未测 | 覆盖 `.ply` 白名单 |
| U5 | `data/processed/_diag/0EJBIPTC_as.stl` | `.stl` | 未测 | 诊断样本（`_diag`，非正式训练） |

> **推荐组合**：U1（obj）+ U3（stl，大文件）+ U4（ply）→ 覆盖白名单三格式 + 大文件边界。
> **注意**：`.obj/.stl/.ply` 是上传白名单；**`.glb` 不在白名单内**（`v5_agent_api.py:230`），不可用于上传测试。

## 3. 负向用例数据（G1-03 错误路径）

| # | 构造 | 预期 |
|---|---|---|
| N1 | 空文件（0 B，`.stl`） | `400` + 明确原因（非 `500`） |
| N2 | 不支持格式（`.glb` / `.txt`） | `400` + 「仅 .obj/.stl/.ply」（`v5_agent_api.py:241`） |
| N3 | 伪装扩展名（`.stl` 但内容是文本） | 上传成功但后续解析失败 → 需观察是否 `500` |
| N4 | 超大文件（>100MB） | 是否有大小限制 → **UNKNOWN**（未查上限） |
| N5 | 中文/特殊字符文件名 | 是否乱码或 500 |
| N6 | 无 `session_id` | `400` |
| N7 | 跨会话引用 `file_id` | `403`（批次 003 已验证此路径） |

## 4. 病例产物候选（G1-10 用）

| # | 病例目录 | 牙数 | jaw | mode | status | 说明 |
|---|---|---|---|---|---|---|
| C1 | `output/000MSZGW_v431_20261105_084830/` | **13** | lower | `no_cut` | `success` | FDI `[31,32,33,34,35,37,41,42,43,44,45,46,47]`；warnings `['no_annotation']`；model sha256 记录完整 |
| C2 | `output/00OMSZGW/` | 未测 | 未测 | 未测 | 未测 | 存在 manifest |
| C3 | 其余 31 个含 `agent/` 子目录的病例 | — | — | — | — | 可选 |

**C1 的 manifest 真实字段**（已读）：
```
schema_version, sample_id, jaw, mode, status, input, model,
re0_git, fdi_ids, teeth, warnings, detected
```
- `teeth` 是 **list**，长度 13（每项含牙位信息）
- `detected` 为 `None`（本病例未检测）
- `model.path` = `D:\RE.0\models\finetuned\lower_unet_best.pth` + `sha256`（**绝对路径，跨环境不可用**）

> ⚠ **跨环境陷阱**：manifest 内 `model.path` 是**绝对路径** `D:\RE.0\...`。复制到隔离目录后，若某功能读取该字段会指向主仓 → **隔离环境下该字段不可信**，展示层应只读 `sample_id`/`jaw`/`fdi_ids`/`teeth`/`warnings`。

## 5. FDI 牙位事实核对（保护语义）

C1 真实 `fdi_ids` = `[31,32,33,34,35,37,41,42,43,44,45,46,47]`

| 检查 | 结论 |
|---|---|
| 是否只含 11–17 / 21–27 / 31–37 / 41–47 | ✅ 全部在下颌范围内 |
| 是否含 38 / 48 | ✅ **不含**（符合「18/28/38/48 不在训练支持范围」） |
| 是否含 36 / 40 | ❌ 不含（未检出，**不等于临床缺失**） |

→ **G1 展示必须遵守**：未检出 ≠ 缺失；QC PASS ≠ 人工复核完成。

## 6. 隔离复制规则（`G1-A4` 获批后执行）

| 规则 | 内容 |
|---|---|
| 允许复制 | `output/<case>/` 内的 `manifest.json`、`tooth_*.glb`、`tooth_*.stl`、`agent/`（仅该病例自己的） |
| **禁止复制** | `output/agent/agent_context.db`、`output/agent/tasks.jsonl`、`output/agent/plans/`（**生产事实源**） |
| 复制后校验 | 生产四文件哈希必须不变（只读源，`cp` 不影响） |
| 目标 | `D:\RE.0_v5_g1\output\<case>\` |
| 数量 | 2~3 个病例（避免体积膨胀） |

## 7. 不可用的数据（诚实声明）

| 需求 | 现状 |
|---|---|
| 真实 CBCT / DICOM 体数据 | **0 个**，全仓无。→ **不得声称完成 CBCT 端到端验收** |
| 真实 GPU 推理产物（新生成） | 需 R3 + 权重 + 授权；本批次不生成 |
| QC 报告产物 | `data/processed/agent_uploads/` 下有历史产物，**但格式/字段未核**（`UNKNOWN`） |
| 多颌位配对样本（同患者上下颌） | **UNKNOWN**（未核 `data/raw` 是否成对） |

## 8. 结论

| 项 | 结果 |
|---|---|
| 上传测试数据 | ✅ 齐备（obj/stl/ply 三格式 + 大文件 + 7 类负向） |
| 产物展示数据 | ✅ 齐备（33 病例、677 GLB、678 STL） |
| 3D 加载数据 | ✅ 文件存在，但**无加载器** → 数据不是瓶颈，代码是瓶颈 |
| CBCT | ❌ 无 |
| 是否已复制/上传 | **否，零操作** |
