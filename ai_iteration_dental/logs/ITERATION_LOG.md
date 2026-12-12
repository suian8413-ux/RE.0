# RE.0 牙科迭代日志（ITERATION_LOG）

> 本文档记录每一轮「目标 → 单一变量 → 证据 → 结论」。
> 所有数字均来自 `ai_iteration_dental/reports/` 下的真实 JSON 报告；
> 未执行/无数据的项一律标 `UNVERIFIED`，禁止把 Mock 当真实业务通过。

## 基线与环境

| 项 | 值 | 证据 |
|---|---|---|
| 工作树 | `feature/v5-ui-morphicons-001`，有大量未提交研究成果 | `git status` |
| Python | 3.11.3（项目 `.venv`） | `python -c "import sys"` |
| torch | 2.11.0+cu128，CUDA 可用 | 探针输出 |
| Flask 路由基线 | 76 条 | `fixtures/baseline_contract.json` |
| pytest 基线 | 365 项，1 失败（`test_char_full_chain::test_full_chain`，Windows 临时目录竞态），104s | `reports/baseline_pytest.xml` |
| 基线源码快照 | `old_versions/v00_initial_baseline`（391 文件，SHA-256 清单，只读） | `manifest.json` |
| 缺牙真值夹具 | 24 例（val 12 lower + 12 upper），逐顶点 FDI 标注派生 | `fixtures/missing_gt.json` |
| 真实端到端探针 | `predict_single` 5628ms + 模型加载 262ms，共 8405ms（CUDA，12 颗牙） | `probe_segment.py` |

---

## r01 — 工程架构瘦身：配置集中 + Flask Blueprint 拆分

**阶段**：phase1_architecture  
**单一变量**：`src/server/app.py` 的模块组织方式（不改变任何算法公式/阈值/返回结构）。

### 目标
1. 建立 `src/config.py`，集中服务地址/端口/解释器/算法阈值，支持 `RE0_*` 环境变量覆盖；
2. 把 1616 行（read 工具口径）的 `app.py` 拆为职责 Blueprint；
3. 保持 76 条路由、请求字段、响应结构、错误码**完全兼容**；
4. `app.py` ≤400 行，成为应用工厂 + 组合根。

### 实施
- 新增 `src/config.py`（`Settings` 冻结快照 + `NO_CUT_WARNING` + 缺牙/修复阈值）。
- 新增 `src/server/runtime.py`（ChatAgent 会话表 / AssistantPipeline / FileStore 懒加载单例）。
- 新增 `src/server/blueprints/`：
  - `pages.py`（`/`、`/health`、`/viewer`、`/v4`）
  - `segmentation.py`（`/segment`、`/segment-enhanced`、`/api/samples`、`/api/teeth/<n>`、`/preprocess-view`、`/cut-preview`、`/output/<path>`）
  - `agent_chat.py`（`/agent/chat`、`/agent/v3/chat`、`/agent/vlm/status`、`/api/identity`、`/api/files*`）
  - `tasks.py`（`/api/tasks*`、`/api/qc/<id>`、`/api/mcp/status`）
  - `character.py`（`/api/v5/character*`）
  - `downloads.py`（`/api/download-*`）
- `_bindings.py`：路由在**调用时**从 app 模块解析 `get_model` / `predict_single` 等符号，
  保留既有 monkeypatch 契约（`tests/test_jaw_interface.py` 依赖）。
- `run.py`：端口/host/VLM 端口/解释器改为读 `config.settings`。

### 关键排障（真实发生，记录在案）
1. 初次拆分后 `test_jaw_interface` 两个用例失败：`app.py` 内用 `from src.server.blueprints import ...`
   硬编码包路径，当 app 以 `server.app` 导入时会绑定到另一套模块实例，patch 不生效。
   → 改为包内相对导入（`.blueprints` / `.runtime`），两种导入名下均正确绑定。
2. 用 PowerShell 字符串替换修改 UTF-8 源文件导致中文乱码（SyntaxError）。
   → 纠正：**所有源码编辑改用文件工具（UTF-8 安全）**，禁止 shell 文本替换。

### 证据
| 检查 | 结果 |
|---|---|
| 路由契约 | 76 → 76，缺失 0，方法变化 0（`reports/contract_after_r01.json`） |
| 算法黄金输出 | 8/8 段完全一致（切分/焊接/边界环/决策表/匹配/弓曲线/标定/骨证据） |
| pytest | 365 项，仅基线已知 flaky 1 项失败，**新增失败 0** |
| `app.py` 行数 | 1616 → **203** |
| 审计后修复 | `test_jaw_interface`/`test_mcp_status`/`test_v42_upload`/`test_character_workspace_api` 全部通过 |

### 结论
**PASS（架构阶段目标达成）**。app.py 从 1616 行降到 203 行，职责清晰；
算法输出零变化；API 契约零变化。进入阶段二。

---

## r02 — 缺牙识别：游离端（末端磨牙）扫描覆盖门控

**阶段**：phase2_missing  
**单一变量**：末端磨牙位是否允许在「E6 实测覆盖确认」时判 MISSING（新增 R5T）。

### 问题
历史规则 D4 把 37/47/17/27 末端位缺牙**无条件**降级 UNDETERMINED，理由是
「无法排除扫描没拍到该区」。实测 24 例真实标注：23/24 个缺牙位都是末端位，
全部被降级 → 严格 MISSING F1 仅 **0.08**。

### 实施
- `SlotContext` 新增 `in_scan_coverage: bool | None`（None=未测量）；
  pipeline 由 E6 `gap_cover_mm ≤ GAP_COVER_MM` 填充。
- `engine.py` 新增 **R5T**：末端位 + 嵴顶低平（bone ≤0.35）+ 邻间隙正常 +
  非连续缺位 + **覆盖已实测确认** → MISSING（置信度 ≥0.75）。
- 未测量/覆盖外/连续缺位一律保持 R6 降级：**没有原始网格的调用方不会得到
  任何新结论**（精度优先）。
- 新增 `tests/test_missing_terminal_coverage.py`（8 项，含 pipeline 真实接线）。

### 证据（24 例 val 真实标注派生真值，带原始网格）
| 指标 | 基线 | r02 | 变化 |
|---|---|---|---|
| 严格 MISSING F1 | 0.08 | **0.8837** | +0.8037 |
| P / R | 1.0 / 0.0417 | 1.0 / 0.7917 | R +0.75 |
| MISSING∪SUSPECTED F1 | 0.8837 | 0.9333 | +0.0496 |
| UNDETERMINED 比例 | 1.49% | 0.89% | −0.6pp |

**留出验证**（train split offset=200，40 例，未参与调参）：
F1 **0.8923**，P=1.0，R=0.8056 → 泛化成立，不是对 val 过拟合。

### 剩余 FN（7/40，均为保守正确项）
3 例覆盖 12.2–12.8mm（略超 12mm 阈值，判 OUT_OF_SCAN 合理）；
4 例嵴顶证据 0.50–0.85（有结构占据嫌疑，可能是未萌出/漏检，判 UNDETERMINED 合理）。
**强制改判会制造假阳性，故停止**。

---

## r03 — 缺牙识别：近远中可用跨度 + 邻牙倾斜角量化

**阶段**：phase2_missing  
**单一变量**：新增观测量（不改变任何决策）。

### 实施
- 新增 `src/missing/span.py`：弓比例尺估计（邻牙对中位数）、牙弓平面法线（SVD）、
  单牙长轴 PCA 倾斜角、逐缺位跨度量化（NORMAL/COMPRESSED/WIDE/FREE_END/UNKNOWN）。
- pipeline 新增 `spans` / `span_summary` 段，逐 finding 附 `span`；
  有单牙产物时计算邻牙倾斜角，否则 `tilt_state=UNKNOWN`（不臆造）。
- 新增 `tests/test_missing_span.py`（10 项）。

### 证据
- 10/10 单测通过（含 30° 倾斜角 ±1°、比例尺精确性、压缩/过宽/游离端分类）。
- 真实产物：`upper_00OMSZGW` 12 牙 → 2 个游离端缺位均量化成功。
- 决策输出未变（gate goldens 0 diff）。

---

## r04 — 修复规划：虚拟牙冠几何 + 邻牙碰撞 + 咬合间隙

**阶段**：phase2_restoration  
**单一变量**：新增 `src/restoration/geometry.py` 几何规划层（此前只有记录层）。

### 实施
- 术式匹配：单颗/连续缺牙组 → 种植/固定桥/活动义齿/正畸后修复；
- 冠位：邻牙质心中点；游离端从「邻牙外缘 + 半冠宽」外推；
- 冠宽：**模板近远中宽**（不是间隙跨度），上限 = 实测可用跨度 ×92%；
- 碰撞：邻牙顶点到定向椭球的近似有符号距离；**小于 −安全间隙才算穿模**；
- 消解：游离端沿牙弓平移让位（≤8mm），双侧则收缩冠宽（≥最小临床冠宽）；
  仅有解不了才上报碰撞；
- 咬合：对颌点云沿𬌗向到冠顶的距离；无对颌 → None（`occlusal_verified=False`）。
- 新增 `src/restoration/service.py`、`src/server/restoration_plan_api.py`
  （`POST /api/restoration/geometric-plan`）、`tests/test_restoration_geometry.py`（13 项）。

### 证据
| 版本 | 计划冠数 | 穿模率 | 说明 |
|---|---|---|---|
| 首版（冠宽=间隙跨度） | 2 | **100%** | 冠占满间隙 → 必然与邻牙重叠 |
| 二版（模板冠宽 + 外缘外推） | 2 | 0% | 真实游离端案例 |
| 三版（+碰撞消解/平移） | 4 | **0%** | 含上颌真实产物；不可解才上报 |

### 失败与修正（记录在案）
首版把 `available_mm` 当冠宽，导致 100% 穿模——这是**几何建模错误**，不是检测器
灵敏度问题；二版修正后归零。三版发现上颌游离端冠位侵入 25 号 2.62mm，
通过沿牙弓平移消解（收缩会低于 5mm 临床下限，属不可接受的「假达标」）。

---

## r05 — 全链路编排 + API

**阶段**：phase3_chain  
**单一变量**：新增 `src/services/dental_chain.py` 与 `POST /api/dental/full-chain`。

### 实施
- 阶段：分割 → 单牙导出 → 缺牙识别 → 修复规划 → 碰撞检查，**逐阶段计时**；
- 两种模式：multipart（真实模型）/ `sample_id`（复用产物，不跑模型）；
- 每阶段失败映射明确错误码（INPUT_NOT_FOUND / NO_TEETH / NO_ANNOTATION /
  CROWN_CUT_FAILED / CHAIN_FAILED），异常不冒泡到 Flask；
- 新增 `tests/test_dental_chain.py`（9 项，含真实 HTTP 与错误码）。

### 证据（真实 C3TQ47Z0 下颌，CUDA）
| 阶段 | 耗时 |
|---|---|
| 模型加载（冷） | 5.10s |
| 分割+导出 | 6.71s |
| 缺牙识别（含骨/覆盖/跨度） | 0.42s |
| 修复规划+碰撞 | 0.05s |
| **端到端** | **11.68s**（稳态去模型加载 ≈6.6s） |
| 几何链路（复用产物） | **181ms** |

结论：功能链路完整、无阶段跳过；**2500ms 目标对几何链路达成，对含 3D U-Net
端到端未达成**（模型推理为瓶颈，见最终报告）。

---

## r06 — 牙齿切分：单牙网格质量与颈缘平滑

**阶段**：phase2_segmentation  
**单一变量**：`export_teeth_split` 增加单牙后处理（退化面/碎片/颈缘平滑）。

### 实施
- 新增 `src/inference/mesh_quality.py`：
  - `face_components`（scipy 稀疏图，30 万面毫秒级）；
  - `remove_degenerate_faces`（重复索引/零面积）；
  - `remove_isolated_fragments`（相对 2% + 绝对 20 面双阈值，保留最大连通块）；
  - `boundary_loops` + `cervical_roughness`（边界环平均转角，度）；
  - `smooth_boundary`（只动边界顶点，位移上限 0.25mm）；
  - `polish_tooth_mesh`（平滑仅在锯齿度改善 >2% 时接受）。
- 集成进 `predictor.export_teeth_split`，阈值集中在 `config.settings`。
- 新增 `tests/test_mesh_quality.py`（10 项）。

### 证据（真实 C3TQ47Z0，12 颗牙，同输入前后对比）
| 指标 | 改造前 | 改造后 | 变化 |
|---|---|---|---|
| 颈缘锯齿度 均值 | 26.79° | **16.24°** | **−39.4%** |
| 颈缘锯齿度 最大 | 37.65° | 22.35° | −40.6% |
| 孤立碎片 | 0 | 0 | 保持 |
| 退化面 | 0 | 0 | 保持 |
| 面片总数 | 21065 | 21065 | 拓扑不变 |
| 端到端分割 | 6.71s | 6.60s | 无性能回退 |

原始（未平滑）产物保留在 `fixtures/baseline_cache_pre_polish/` 作对照。

---

## r07 — 牙齿切分：后处理形态学包围盒裁剪（向量化/范围优化）

**阶段**：phase2_segmentation  
**单一变量**：`clean_prediction` 的计算范围（全幅 128³ → 逐类包围盒 + 边距）。

### 问题（cProfile 实测，模型已预热）
| 阶段 | 耗时 | 占比 |
|---|---|---|
| `postprocess_pipeline` | 2.14s | 35% |
| └ `clean_prediction` | 1.94s | 32%（265 次形态学 + 239 次填洞，全幅 128³） |
| `sample_probs_trilinear` | 1.29s | 21% |
| `prepare_crown_input`（含体素化） | 0.64s | 11% |
| `export_teeth_split` | 0.48s | 9% |

14 个类别各自在整幅 128³ 上做闭运算/连通域/填洞，而每类前景只占很小包围盒。

### 实施
- `clean_prediction` 改为「逐类包围盒 + 边距」计算，写回原体积。
- **边距必须 ≥ close_iterations + 1**：首版边距 1 时，scipy 边界反射会在
  裁剪体边缘造出原体积不存在的掩码 —— 被等价性单测当场抓住（3 项失败），
  改为 `max(1, close_iterations)+1` 后 11 项全过。
- 新增 `tests/test_clean_prediction_equivalence.py`（5 项）：与改造前逐字实现
  在随机体积/保留多连通域/关闭形态学/空体积/单体素五种口径下**逐体素相等**。

### 证据（真实 C3TQ47Z0 下颌，模型预热，CUDA）
| 阶段 | 改造前 | 改造后 | 变化 |
|---|---|---|---|
| 分割+导出 | 5539ms | **3878ms** | **−30.0%** |
| 缺牙识别 | 458ms | 389ms | −15% |
| 修复规划 | 56ms | 43ms | −23% |
| **全链路（稳态）** | **6089ms** | **4337ms** | **−28.8%** |

语义：等价性单测 11/11 通过；gate goldens 0 diff；全量 pytest 新增失败 0。

**仍未达 2500ms**：剩余大头是 `sample_probs_trilinear`（15×128³ 高斯模糊）
与模型推理本身，需另做一輪（不在本轮变量内）。

---

## 最终门禁与停止结论（2026-12-10 14:45）

**门禁命令**：`python ai_iteration_dental/gates/eval_dental_gate.py --mode final --with-model`
**报告**：`reports/gate_20261210_144529.json`

| 检查 | 结果 |
|---|---|
| pytest | **422 项**，新增失败 **0**（仅基线已知 Windows flaky 1 项） |
| 路由契约 | 原 76 条缺失 0、方法变化 0；新增 2 条业务端点 |
| 算法黄金输出 | 8/8 段一致 |
| 单牙拓扑 | 孤立碎片 **0**、退化面 0 |
| 缺牙 | F1 **0.8837**（P=1.0）、F1（含疑似）0.9333、UNDET 0.89% |
| 修复 | 4 个规划冠、穿模率 **0.0%** |
| 边界用例 | 7 类全部优雅降级 |
| 代码 | app.py **285 行**，6 个职责蓝图 |
| 端到端（含模型） | **6900.37ms** |

**目标**：孤立碎片 ✅ / 穿模率 ✅ / 几何链路 181ms ✅ / 缺牙 F1 ❌ / 端到端 ❌
→ 门禁判定 **FAIL**（仅上述 2 项目标未达，无回归）。

**停止原因**：未达项已定位为数据条件（派生真值 + 口扫无骨内信息）与模型推理成本；
同一路径继续实验不会产生可复现改善。按「不制造无价值修改、不伪造通过」原则停止，
保留未解决问题。

**未回滚修改**：0 次（`ROLLBACK_CONFLICT` 0）；所有保留修改均经门禁验证。

---

## 归档索引

- 基线：`old_versions/v00_initial_baseline/`（391 文件，只读，SHA-256 清单）
- 轮次备份：`round_r01_blueprints` / `round_r02_terminal_coverage` / `round_r06_consolidated`
- 门禁：`gates/eval_dental_gate.py`、`gates/capture_baseline.py`
- 夹具：`fixtures/baseline_contract.json`、`missing_gt.json`、`missing_gt_holdout.json`、
  `cache/`（当前产物）、`baseline_cache_pre_polish/`（平滑前对照）
- 报告：`reports/gate_*.json`、`reports/FINAL_REPORT.md`、`reports/change_inventory.json`
- 根目录隔离：`quarantine_archive/root_20261210/`（5 个文件 + manifest）
- 记忆：`.workbuddy/memory/2026-12-10.md`（更新前副本在 `old_versions/`）



