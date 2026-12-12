# C005-05 迁移回归用例

**批次**：`V5-BATCH-20260707-005`｜**任务**：C005 子项
**权限**：R1 文档（**全部未执行**）｜**状态**：`NOT_RUN`
**目的**：迁移不得破坏旧功能。每条用例对应 `C005_01` 的 `LEG-*`
**纪律**：不得通过修改预期值、跳过失败、删除断言使测试通过

---

## 1. 用例总表（24 条）

| ID | 对应功能 | 用例 | 类型 | 优先级 | 状态 |
|---|---|---|---|---|---|
| `REG-SEG-01` | `LEG-SEG-001` | `/segment` 下颌正常分割 | 正向 | P0 | **NOT_RUN** |
| `REG-SEG-02` | `LEG-SEG-001` | `/segment` 上颌正常分割 | 正向 | P0 | **NOT_RUN** |
| `REG-SEG-03` | `LEG-SEG-001` | 不支持格式 → 400 | 异常 | P0 | **NOT_RUN** |
| `REG-SEG-04` | `LEG-SEG-001` | 缺文件 → 400「未上传文件」 | 异常 | P0 | **NOT_RUN** |
| `REG-SEG-05` | `LEG-SEG-001` | 非法 `jaw_type` → 400 | 异常 | P0 | **NOT_RUN** |
| `REG-SEG-06` | `LEG-SEG-001` | 无标注 → `no_annotation` 400 或 `warning` | 业务 | P0 | **NOT_RUN** |
| `REG-SEG-07` | `LEG-SEG-001` | `assume_crown=1` **仅抑制警告**，切割结果不变 | **保护语义** | P0 | **NOT_RUN** |
| `REG-SEG-08` | `LEG-SEG-001` | 未检出牙齿 → 400 明确文案 | 业务 | P1 | **NOT_RUN** |
| `REG-SEG-09` | `LEG-SEG-001` | 产物命名 `tooth_<fdi>.glb/.stl` | **保护语义** | P0 | **NOT_RUN** |
| `REG-SEG-10` | `LEG-SEG-001` | `/segment` **不写 manifest**（现状保持） | **保护语义** | P0 | **NOT_RUN** |
| `REG-AGENT-01` | `LEG-SEG-003` | `run_segmentation` 走完整链（Registry→Backend→manifest） | 正向 | P0 | **NOT_RUN** |
| `REG-AGENT-02` | `LEG-SEG-003` | `output_dir` 越界 → `invalid_output_dir` | 安全 | P0 | **NOT_RUN** |
| `REG-AGENT-03` | `LEG-SEG-003` | `requires_confirmation` 未确认 → `CONFIRMATION_REQUIRED` | 安全 | P0 | **NOT_RUN** |
| `REG-AGENT-04` | `LEG-SEG-003` | `jaw="auto"` 低置信 → 应映射业务错（现状 `TOOL_EXECUTION_FAILED`，见 `B005-R14`） | 异常 | P1 | **NOT_RUN** |
| `REG-AGENT-05` | `LEG-SEG-003` | manifest 原子写入（`.tmp` + `os.replace`） | 一致性 | P1 | **NOT_RUN** |
| `REG-FDI-01` | `LEG-FDI-001` | FDI 集合 ⊆ {11–17,21–27,31–37,41–47} | **保护语义** | P0 | **NOT_RUN** |
| `REG-FDI-02` | `LEG-FDI-001` | 产物**不含** 18/28/38/48 | **保护语义** | P0 | **NOT_RUN** |
| `REG-FDI-03` | `LEG-FDI-001` | 未检出 ≠ 缺失（文案核对） | **语义** | P0 | **NOT_RUN** |
| `REG-ART-01` | `LEG-RESULT-001` | `_verify` 6 项在正常产物上全 ✓ | 一致性 | P0 | **NOT_RUN** |
| `REG-ART-02` | `LEG-RESULT-001` | 删一 STL → `tooth_count` ✗、`stl_glb_pair` ✗ | 负向 | P0 | **NOT_RUN** |
| `REG-ART-03` | `LEG-RESULT-001` | 篡改 `fdi_ids` 数量 → `tooth_count` ✗ | 负向 | P1 | **NOT_RUN** |
| `REG-QC-01` | `LEG-QC-001` | `/api/qc/<id>` 四态输出完整 | 正向 | P0 | **NOT_RUN** |
| `REG-QC-02` | `LEG-QC-001` | 无法评估项 → `NOT_EVALUATED`（**不得编造 PASS**） | **语义** | P0 | **NOT_RUN** |
| `REG-EXP-01` | `LEG-EXPORT-001` | `export_report` zip 内容完整 | 正向 | P0 | **NOT_RUN** |
| `REG-EXP-02` | `LEG-EXPORT-001` | 导出不覆盖其他病例 | 安全 | P0 | **NOT_RUN** |

## 2. 四条「保护语义」用例详述（P0 核心）

### `REG-SEG-07` `assume_crown` 只抑制警告

| 项 | 内容 |
|---|---|
| 前置 | 一个**无同名标注 JSON** 的输入文件 |
| 步骤 | ① `POST /segment`（`assume_crown` 不传）② 同文件 `assume_crown=1` |
| 预期 | ① `cut.applied` 为 false/缺失 **且** `msg` 含 `NO_CUT_WARNING` ② `cut.applied` **同为 false**，但 `msg` **无**警告 |
| 判定 | 两次产物文件（牙数、`teeth[].name`）**必须完全一致**；若第二次切割行为改变 → **FAIL（破坏 R2）** |
| 依据 | `app.py:811-812`：`if not cut_meta.get("applied") and not assume_crown: cut_meta["warning"]=...` |

### `REG-SEG-10` `/segment` 不写 manifest

| 项 | 内容 |
|---|---|
| 步骤 | 记录 `output/` 目录清单 → `/segment` → 再记录 |
| 预期 | 新增目录**只含** `tooth_*.glb/.stl`（+ 可能的 `agent/` 无关目录），**无 `manifest.json`** |
| 判定 | 出现 `manifest.json` → **FAIL（改变 R5 产物生成规则）** |
| 注意 | 若未来「修复」该缺陷，须用户单独授权；本用例的「预期」届时同步更新 |

### `REG-FDI-02` 不含智齿位

| 项 | 内容 |
|---|---|
| 步骤 | 扫全部 `tooth_*.stl` 文件名，提取 FDI |
| 预期 | 交集 `{18,28,38,48}` = 空集 |
| 判定 | 非空 → **FAIL**（`_verify` 已有 `no_wisdom` 检查，`service.py:415-418`） |
| 覆盖 | 对 ≥3 个真实病例跑（不同 jaw） |

### `REG-QC-02` 不得把无法评估写成 PASS

| 项 | 内容 |
|---|---|
| 步骤 | 构造一个缺标注病例 → `run_full_qc` |
| 预期 | 相关检查项为 `NOT_EVALUATED`，且 `overall` 遵 `_OVERALL_ORDER` 取最差 |
| 判定 | 出现 `PASS` 但无证据字段 → **FAIL** |
| 依据 | `qc.py:10`「无法评估的项标 NOT_EVALUATED，不编造」 |

## 3. 新旧行为对照表（迁移必须逐项核对）

| 维度 | 旧行为（基线） | 新行为（迁移后必须保持） |
|---|---|---|
| `/segment` 响应 | `{code, teeth:[{name,glb_url}], sample_name, cut, msg}` | **完全一致** |
| `/segment` 错误码 | 400/422/500 + `{code:1,msg}` 或 `{code:1,reason,msg}` | **完全一致** |
| 产物命名 | `tooth_<fdi>.glb` / `.stl` | **完全一致** |
| 产物目录 | `output/<sample_name>/` | **完全一致** |
| manifest | 仅 Agent 路径产生 | **完全一致** |
| FDI 范围 | 无 18/28/38/48 | **完全一致** |
| QC 四态 | PASS/WARNING/FAIL/NOT_EVALUATED | **完全一致** |
| 临时文件清理 | `finally: shutil.rmtree` | **完全一致** |
| 判颌 | `jaw_type` 手选（默认 lower） | **完全一致** |

**任何一项不一致 → 迁移判 FAIL，不得「以新版为准」。**

## 4. 执行前置条件（全部未满足）

| # | 条件 | 状态 |
|---|---|---|
| 1 | 真实分割执行授权（R3 + GPU/权重） | ❌ 未授权 |
| 2 | 可写 `output/` 的隔离环境 | ❌ 未建 |
| 3 | 分割基线快照（旧行为） | ❌ 未采集 |
| 4 | 测试数据（见 B005-07） | ✅ 存在 |
| 5 | `pytest` 收集器 | ❌ 无（36 个脚本式测试） |

**→ 24 条用例全部 `NOT_RUN`。本批次只做用例设计。**

## 5. 结论

| 项 | 结果 |
|---|---|
| 用例数 | 24 |
| 已执行 | **0** |
| 保护语义用例 | 6 条（`REG-SEG-07/09/10`、`REG-FDI-01/02/03`） |
| 迁移是否可行 | ✅ 路径清楚；❌ 尚未开始 |
| 是否改动旧行为 | **零** |
