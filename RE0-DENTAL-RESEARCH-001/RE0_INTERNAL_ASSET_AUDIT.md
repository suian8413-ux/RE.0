# RE0_INTERNAL_ASSET_AUDIT.md — RE.0 当前能力与资产审计

> 审计日期:2026-11-28 · 方式:严格只读(未修改任何文件、未运行训练/推理、未做 Git 写操作)
> 证据规则:每条结论对应实际代码/权重/数据/日志/测试;分级口径为
> **A=已实现且实测验证 / B=已实现未见验证证据 / C=仅接口或占位 / D=仅文档描述 / E=完全没有**。
> 审计基线:主 worktree `D:\RE.0` @ `68ec5f0`(分支 `feature/v5-ui-morphicons-001`,工作区有 148 条未提交变更,属其他 AI 的进行中工作,本审计未触碰)。

---

## 0. 一页结论

| # | 审计项 | 结论 | 等级 |
|---|---|---|---|
| 1 | 牙齿分割模型与 14 类输出 | 3D U-Net(128³ 双通道体素)上下颌各一套权重,每颌 14 颗 FDI 牙 + 背景,共 15 类;标签语义=「扫描可见牙体表面(牙冠域)」,无牙根、无修复体类、智齿(18/28/38/48)明确不支持 | A |
| 2 | FDI 编号/牙位映射/判颌 | 编号=分割类别直接反查 FDI 常量表,**无独立编号模型、无编号精度评测**;判颌分类器(JawNet3D)有权重+指标(val acc 1.0, n=240,规模小需谨慎) | A/B |
| 3 | 三维坐标/牙弓几何/邻牙关系 | 仅缺牙模块内有:v1 弓曲线最小二乘拟合、槽位匈牙利匹配、质心坐标现算;分割主链无任何牙弓/邻接输出;标准导出**不含**中心坐标/包围盒/置信度 | B(v1) |
| 4 | 单牙 STL/GLB 产物 | 大量真实存在:output/ 1.3 GB、166 病例目录、STL 1760 / GLB 1759,登记库 890+890 条含 SHA-256 | A |
| 5 | CBCT/全景/口扫数据资产 | **RE.0 无任何 DICOM/NIfTI/CBCT/全景片读取能力**,是「三维牙模表面网格工作站」;口内扫描网格 600 例/颌(OBJ)为唯一影像资产;来源与许可**未记录** | E(模态)/D(许可) |
| 6 | 训练/验证/测试集 | 600 例(420/90/90),三方 id 对账一致;逐顶点 FDI 标注质量高;**data/processed 缺全部 `_curv.npy` 与全部上颌样本 → 双通道训练当前不可直接复现**;patient1/patient2 混入 train 划分(数据卫生) | A/B |
| 7 | 缺牙识别/修复体识别 | 缺牙:七态引擎 v1 已实现(8 路证据加权)并注册进工具链,骨/嵴证据 v2 已在缺牙分支接线(32 回归绿);修复体识别:**完全没有**(证据 kind 有字段、无检测器);修复设计:NOT_IMPLEMENTED 占位 | A(v1)/E(修复) |
| 8 | Agent/ToolRegistry/工作流/QC/病例链路 | 25 工具统一注册表+票据授权+规划→执行→collect→QC→verify→导出全链真实可用,QC 四类检查落 SQLite | A |
| 9 | 牙位状态/置信度/证据/人工修正持久化 | 七态+置信度+证据链落盘 `missing/missing_analysis.json`(只读展示);**人工修正闭环未实现**(有版本化标注存储模块,无用户回写通道);分割牙位级置信度不落盘 | A(只读)/E(回写) |

---

## 1. 现有牙齿分割模型、14 类输出及真实标签定义

### 1.1 网络与训练(等级 A:有回归测试 + 运行日志 + 权重工件)

- **架构**:`UNet3D(in_channels=2, out_channels=15, base_channels=16)`,4 级编码/解码 3D U-Net,DoubleConv3D=Conv3d(3³)+BatchNorm3d+ReLU×2(`src/train/model.py:22-37,72-128`);约 5.65M 参数,权重文件 22.7 MB(`models/finetuned/lower_unet_best.pth`、`upper_unet_best.pth`,各 22,656,223 B)。
- **输入**:128³ 双通道 = 体素占据 + 凹度(`src/preprocess/voxelizer.py:35-73`、`src/preprocess/curvature.py:70-114`;唯一定义声明 `curvature.py:19-22`)。凹度=dot(顶点法线, 一环质心−顶点)体素内 max 聚合。
- **损失**:0.4×Focal(gamma=2,背景权重 0.05/前景 5.0)+ 0.6×Tversky(alpha=0.3, beta=0.7,强调召回)(`src/train/trainer.py:25-36,39-67,148-151,196`)。
- **训练配置**:AdamW lr=3e-4 + ReduceLROnPlateau + AMP + 梯度裁剪(`trainer.py:156-160,199`);`configs/` 目录为**空**,超参全部硬编码在源码(`trainer.py:282-287`)。
- **牙冠域切割**:训练/推理同口径——沿「牙朝上」轴在最低牙标注顶点下 0.5 mm 切除牙龈/封底(`src/inference/predictor.py:243-314`、`src/preprocess/synth_crown_only.py:90-128`、`batch_preprocess.py:39-101`)。

**可复现性缺口(实测)**:`data/processed/train/` 现有 600 voxel + 600 label,**`*_curv.npy` 为 0 个**且全部为 `_lower` 样本——`ToothDataset(use_curv=True)` 依 README 约定会直接报错;`trainer.py:165` 应写的 `{jaw}_train_log.txt` 在 `models/finetuned/` 不存在。**当前数据状态下双通道训练无法直接复现**。

### 1.2 14 类输出的真实标签定义(等级 A:标注/训练/推理三处一致)

- **唯一定义处**:`src/preprocess/label_parser.py:49-56`
  - 上颌 `FDI_TO_CLASS_UPPER = {11:1…17:7, 21:8…27:14}`
  - 下颌 `FDI_TO_CLASS_LOWER = {31:1…37:7, 41:8…47:14}`
  - 推理侧复制品 `predictor.py:46-54`(上颌标注「预留,当前未启用训练」)
- **每颌 14 颗牙**:下颌 31-37+41-47,上颌 11-17+21-27。**智齿 18/28/38/48 明确不在体系**:38/48 顶点在标签解析时清零为背景(`label_parser.py:260`);缺牙模块定义 `WISDOM_FDI=(18,28,38,48) → UNSUPPORTED`(`src/missing/states.py:28`)。
- **标签语义(重要)**:类别不是「整颗牙」,是**「扫描可见牙体表面(以牙冠为主)+ 0.5 mm 龈领口」**——体素标签来自逐顶点 FDI JSON 的距离场壳(厚 1.2 pitch≈0.53 mm,`label_parser.py:44-47,138-222`),且进入模型的域先做过牙冠域切割。**无牙根**(口内扫描无根)、**无修复体类别**、无龋坏等病变类。
- **标注格式实测**(`data/annotations/lower/00OMSZGW_lower.json`):逐顶点数组,`labels` 长度=顶点数(该例 180,225),取值 {0, 31..37, 41..47};另有 `instances` 逐顶点实例编号(0-14)。

### 1.3 分割能力边界(必须牢记)

该模型回答的是「**这块可见表面属于哪颗牙**」,不是「这个牙位是否缺牙」,更不是「这个牙是什么修复状态」。任何缺牙/修复结论若直接拿「没分割出来=缺失」当依据,在现有标签语义下都是错的(分割漏检与真实缺牙不可区分)。

---

## 2. FDI 编号准确性、牙位映射、上下颌分类

### 2.1 判颌分类器(等级 A,但指标解读需谨慎)

- **实现**:`JawNet3D` 3 级 Conv3d(16/32/64)+BN+ReLU+MaxPool+GAP+Linear,约 10 万参数;输入 32³ 占据栅格,jaw-agnostic PCA 预处理,推理 8 个 dihedral 变换 TTA,低置信阈值 0.70(`src/agent/tools/jaw_classifier.py:95-142,160-188,266-315`)。
- **权重与指标**:`models/agent/jaw_classifier_latest.pth`(1.16 MB);`models/agent/jaw_classifier_metrics.json`:val accuracy/balanced_accuracy/AUC = 1.0,混淆矩阵 tn=120/tp=120,**n=240**(480 训练患者/120 验证患者)。
- **接线**:jaw=auto 经 `src/agent/backends/segmentation.py:124-173` 调用,输出 jaw + jaw_confidence/jaw_probabilities;测试 `tests/test_jaw_classifier.py`(6 用例)、`tests/test_auto_jaw_backend.py`。
- **风险**:n=240 且 acc=1.0,患者级划分独立性未见说明,存在乐观偏差;但作为路由决策(而非临床输出)足够。

### 2.2 牙位编号(等级 A 实现 / B 精度)

编号 = 分割 15 类输出直接经 `id_to_fdi` 反查常量表(`predictor.py:1019-1020`),**无第二阶段编号模型、无几何排序规则**。端到端产物可见(见 §4),但仓库内**无编号精度的独立评测工件**(test fold 90 例从未跑过评测,见 §6)。

### 2.3 牙弓几何/邻牙关系(等级 B:仅缺牙模块 v1)

- 槽位模板 14 槽位非均匀 |t| + 候选↔槽位匈牙利匹配:`src/missing/arch.py:21-79`;弓曲线二次多项式最小二乘拟合(≥4 点)、邻间隙比:`src/missing/pipeline.py:80-140`。
- 分割/推理主链(`predictor.py`、`postprocess.py`)**无任何牙弓曲线/邻接计算**;`predictor.py:1574-1627` 的 smooth_vertex_labels 是网格邻接投票平滑(去噪),非牙位排序。
- `arch.py:57` 存在悬空回退(`from .greedy import _greedy_match`,仓库无 greedy.py,scipy 缺失才触发)——占位代码。

---

## 3. 牙齿三维坐标、牙弓几何、邻牙关系(汇总)

- **标准分割导出不含**:牙齿中心坐标、包围盒、逐牙置信度。清单字段仅 `{name, fdi_id, stl_path, glb_path, vertex_count, face_count}`(`predictor.py:1016-1038`)。
- 牙齿质心在缺牙管线中**从单牙 STL 现算**(`src/missing/pipeline.py:53-72`),不落盘到分割产物。
- `predict_single_enhanced` 返回顶点级 `'conf'` 数组(`predictor.py:2018-2025`),仅内存返回,不落盘、不进 UI。

---

## 4. 现有 STL、GLB 等单牙模型和三维产物(等级 A)

- **产物规模(实测)**:`output/` 1.3 GB、166 个病例目录(114 个 `*_v431_202611xx` 版本化运行目录 + 39 基础病例 + 9 chat);STL 1760 / GLB 1759 / JSON 673 / PNG 1648。
- **登记库**:`artifacts/artifact_registry.sqlite3`(1.2 MB):samples 69 行、artifacts 1849 行(=890 tooth_stl + 890 tooth_glb + 69 manifest)、qc_reports 276 行,artifacts 表含 `fdi_id` 列与 `idx_artifacts_fdi` 索引,SHA-256 校验(`src/imaging/qc_adapter.py:21-24`、`persistence/artifact_schema.py:33,68`)。
- **样例病例**(`output/00OMSZGW/`):manifest.json(schema 1.0:sample_id/jaw/mode/status/input{path,sha256}/model{path,sha256}/re0_git/fdi_ids/teeth[]) + tooth_31~47 共 14 颗牙 STL+GLB 成对文件 + `agent/`(metrics.json、render_summary.json、renders/、reports/)。
- **metrics.json 是网格质量指标**(watertight/euler/boundary_loops/concavity 分位),**无 Dice、无中心坐标**(`output/00OMSZGW/agent/metrics.json`)。
- 导出 zip 走 `output/_exports/`(`imaging_tools.py:657`);V5 唯一产物取件通道 `/api/v5/artifacts/<id>/file`(`src/server/v5_artifacts_api.py:349`)。

---

## 5. CBCT、全景片、口扫等数据资产(等级:E 多模态 / D 许可)

| 资产 | 现状 |
|---|---|
| CBCT(DICOM/NIfTI) | **完全没有读取能力**。全库无 DICOM 解析依赖;`research/missing_tooth/03_internal_assets_inventory.md` 自认:「RE.0 无任何 DICOM/NIfTI/CBCT 读取能力,是三维牙模表面网格工作站」 |
| 全景片 | 完全没有 |
| 口内扫描(网格) | 唯一模态:600 例/颌 OBJ(`data/raw/train/{lower,upper}/` 各 600 个 OBJ,15 GB)+ 1 个推理用 STL(`data/raw/inference/0Y047OQK_lower.stl`, 37 MB) |
| 传统 3D 模型工具 | 无 STL 导入限制(accepts OBJ/STL/PLY,`backends/segmentation.py:90` 起) |
| VLM 多模态(Qwen3-VL-4B) | 有,但分析对象是**渲染图**,不是医学影像(`scripts/vlm_service.py`,端口 8010,`src/agent/vlm/`) |
| modelzoo_models.json | 38 个条目全部是 MONAI 通用 bundle(脾脏/胰腺/全身等),**无牙科模型,与分割系统无关** |

**结论:RE.0 当前是纯表面网格系统。任何 CBCT/全景方案都需从零新建模态接入层(DICOM 解析→体数据→分割→与网格配准),没有可复用的影像底座。**

---

## 6. 训练集、验证集、测试集的规模、质量、标注和许可

### 6.1 规模与划分(等级 A:三方对账一致)

- splits:`base_name_train_fold.txt` 420 / val 90 / test 90,合计 600;与 `data/raw/`(lower/upper 各 600 OBJ)、`data/annotations/`(各 600 JSON)逐集合 diff 为空,lower==upper 同 id。
- 数据体量:data/ 合计约 19.9 GB(raw 15 GB + annotations 905 MB + processed 3.9 GB)。

### 6.2 质量(等级 A/B)

- 标注为逐顶点 FDI 标签(非粗框),质量口径高;标注 JSON 与 14 类映射实测吻合。
- **数据卫生问题**:patient1/patient2 两个具名样本混入 train 划分;test 90 例从未用于评测(无任何 per-class Dice 工件,`docs/notes/v3_final_acceptance_results.json:15` 等只是相互引用注释数字 0.869/0.425~0.540,唯一「实测」出处是代码注释 `src/server/app.py:316`)。
- **复现缺口**:processed 缺全部 `_curv.npy` 与全部 `_upper` 样本(见 §1.1)。

### 6.3 许可(等级 D:未记录)

- **data/ 内无任何 README/LICENSE 说明数据来源与许可**;根 README 只说「数据本体不入库」(`.gitignore` 确认 raw/annotations/processed/output 均不入库)。
- 这是**商业化的最大单一合规风险**:600 例匿名数据的授权链条(是否来自商业口扫厂商/技工所/诊所)没有任何书面记录,无法回答「能否用于商业产品」。

---

## 7. 现有缺牙识别、修复体识别能力

### 7.1 缺牙识别(等级 A:v1 已实现并接线;分支上 v2 更进一步)

**主树 `src/missing/`(7 文件,v1)**:

- **七态输出**(`src/missing/states.py:21-87`):`PRESENT / MISSING / SUSPECTED_MISSING / UNDETERMINED / OUT_OF_SCAN / IMPACTED_OR_UNERUPTED / UNSUPPORTED`。**这正是任务要求的「不是简单有牙/无牙二分类」的状态机**,且「证据不足输出 UNDETERMINED、不强行判断」已在代码红线中明确(`pipeline.py:7-9`:「当前版本证据缺失时输出 UNDETERMINED,不伪造」)。
- **8 路证据加权引擎**(`src/missing/engine.py:32-80`):instance .30 / bone .25 / arch_residual .15 / restoration .15 / impacted .10 / fov .05 / sequence .05 / symmetry .05;置信度=加权融合×矛盾对 -15% 惩罚,clamp [0.05,0.97](`engine.py:68-81`)。**权重为「v1 标定值」,无标定工件**。
- **八规则决策表 R0-R8**(`engine.py:88-188`):R0 智齿 UNSUPPORTED;R1 扫描范围外 OUT_OF_SCAN;R2 阻生(impacted≥0.6→IMPACTED_OR_UNERUPTED);R3 匹配到实例→PRESENT;R4 修复体证据≥0.6→PRESENT 不判缺(修复体在缺牙链的唯一作用位);R5 嵴低平+间隙一致+对称位在位→MISSING(≥0.75);R6 连续缺牙/末端磨牙降级 UNDETERMINED(引 Bayrakdar 2021/Park 2022);R7 对侧同缺→SUSPECTED_MISSING 置信上限 0.6;R8 兜底。
- **证据结构**(`states.py:43-86`):ToothEvidence{kind, value(0..1), source, detail} 可追溯;输出 ToothFinding(状态+置信度+证据链+rationale)。
- **v1 候选来源只有分割产物逐牙 STL 质心(E1)**:弓曲线拟合→槽位匹配→对称位(R5)/连续缺牙降级(D4)等规则。
- **持久化**:落盘 `output/<sample>/missing/missing_analysis.json`(`missing_tools.py:148-151`),只读端点 `/api/v5/samples/<id>/missing`(`v5_artifacts_api.py:304-328`,未分析返回 404 不编造)。
- **测试**:`tests/test_missing_engine.py`、`test_missing_pipeline.py`、`test_missing_annotations.py`、`test_mesh_evidence.py` 合计约 600 行,覆盖决策表规则/匹配/标注保护/骨证据;**均为合成 fixture,无独立运行日志存档**(「32 回归全绿/真实案例 01346914 首轮验证」仅见于 commit 信息与 UI 手工验收记录)。
- **占位/未接线**:restoration/impacted 证据 kind 有字段、**无检测器**;`arch.py:57` greedy 回退悬空;模块自述设计契约 `research/missing_tooth/07_algorithm_design_spec.md` **不存在(引用断链)**。
- **VLM 与缺牙判断解耦**:缺牙牙位由几何 metrics(expected−present)先行算出,VLM 仅做解释;`vlm/prompts.py:139` 与 `vlm/validators.py:235-289` 强制丢弃不在 missing_fdi_ids 中的 VLM 缺牙结论——**VLM 不做独立缺牙判断,不构成多证据一环**。

**缺牙分支 `feature/v5-missing-tooth-001`(worktree `D:\RE.0_missing`,另一 AI 开发中,只读核查)**:

- 提交链:七态结构+八规则引擎(`8ea9c50`)→管线 v1(`1532b49`)→**版本化标注存储/人工确认保护**(`cb8c612`)→missing_api 接入 TaskService(`9c967f5`)→**缺牙位三维空间估计+弓曲线拟合**(`3186f62`)→独立工作台第 13 页 missing.html(`ef4e9c2`)→**网格骨证据 v2**(`8f5f247`)→**骨证据接入 API 流水线、32 回归全绿**(`91b38a6`)。
- `diff main...feature/v5-missing-tooth-001`:735 文件,+102,520/−3,911;缺牙直接相关:`src/missing/` 7 模块、`src/server/missing_api.py`(主树没有)、`src/ui/v5/pages/missing.html`、4 个 test_missing_*.py、research/missing_tooth/ 2 篇文档。
- **判定:另一 AI 的缺牙线已做到「骨证据 v2 接线 + API + 独立工作台 + 32 回归绿」,明显领先主树;主树缺 missing_api.py。集成决策必须以该分支为基础,不要重写。**

### 7.2 修复体识别(等级 E:完全没有)

- 分割模型无修复体类(§1.2);缺牙引擎的 `restoration` 证据 kind 是**空字段**——没有任何牙冠/桥体/种植体检测器。
- ** reserved 工具 `dental_restoration`、`cbct_reader` 为 NOT_IMPLEMENTED 占位**(`src/agent/tools/reserved_tools.py:73-101`,handler 直接抛错,Executor 门禁先行拒绝 `executor.py:129-139`)。

### 7.3 修复设计(等级 E:完全没有 + 诚实直答)

- v5 意图层有 RESTORATION 修复意图正则(`v5/intent.py:93-95`),命中即**诚实直答未接入**(`v5/agent_core.py:165-175`)——这是正确行为:接口存在但明确告知未实现,不伪装。
- 全库无边缘线(margin)/就位道/邻接/咬合/厚度检查等任何修复 CAD 代码。

---

## 8. Agent、ToolRegistry、工作流、QC 与病例数据链路

### 8.1 工具系统(等级 A:数量被测试锁定)

- ToolRegistry(`src/agent/tools/registry.py:118`),ToolSpec 含 permission(READ/SAFE_ACTION/DANGEROUS)、requires_confirmation、timeout_s、output_schema;DANGEROUS 默认拒绝注册(`registry.py:130`);统一执行 `tools/executor.py`,超时守护线程(`protocol.py:67-91`)。
- **V5 注册表 25 个工具**(`tools/v5_registry.py:33-50`):
  - ProjectToolbox 14 个(`project_tools.py:139-219`):list_samples / get_sample_info / get_metrics / get_render_summary / detect_jaw / check_mesh / **explain_fdi**(FDI 解释,14 类外拒绝) / search_docs / **run_quality_control** / query_task_history / **run_segmentation**(真实分割,timeout 900s) / render_sample / prepare_report / export_report。
  - imaging_tools 8 个(`imaging_tools.py:699-794`):validate_imaging_input / **collect_imaging_result**(登记+QC+manifest) / list_artifacts / get_artifact(SHA-256 校验) / get_qc_report / get_viewport_manifest / **verify_sample_artifacts**(manifest FDI↔STL/GLB↔登记库三向核验) / export_artifacts。
  - missing_tools 1 个:**missing_tooth_analysis**(七态缺牙几何证据分析)。
  - reserved 2 个:dental_restoration / cbct_reader(**NOT_IMPLEMENTED 占位**)。
- 调用方式:V4 程序化 intent→tool 直调(`chat/agent.py:452`);V5 经 UnifiedToolService(`tools/unified.py:88`);VLM 路由用 **JSON-in-content**(prompt 约束 JSON,非原生 function calling,`vlm/router.py:50-69` + `validators.py:157-190` 白名单校验)。
- 工具数==14 被 `tests/test_qc_module.py:86` 锁定防漂移。

### 8.2 QC 体系(等级 A:有测试断言;覆盖面有限)

- **四类检查**(`src/agent/qc.py:4-10`):A 输入(格式/路径守卫/网格可解析/尺度 sanity)、B 结果(**牙数校验、牙位缺失/预期外、智齿禁出**(FDI 18/28/38/48)、单牙网格健康、STL-GLB 成对)、C 输出(四类元数据存在性)、D 任务(manifest 一致性)。
- **覆盖缺口**:无对称性检查、无 FDI 连续性检查、无数值质量阈值(IoU/Dice)——对称性/连续性证据在缺牙引擎里(`engine.py:41,148-183`),不属 QC。
- **落库与防伪**:QCReport→SQLite qc_reports(`persistence/artifact_schema.py:37-44`),`assert_no_downgrade` 防伪造降级(`src/imaging/qc_adapter.py:93-116`);端点 `/api/v5/samples/<id>/qc`;executor 对 QC FAIL 判步骤失败(`executor_v5.py:380-388`)。测试 `test_qc_module.py:53-58` 断言 tooth_count PASS。

### 8.3 工作流(等级 A:真实存在,有授权与重规划)

- **v5 主链**(`v5/agent_core.py:131`):票据准备→意图分类→(brain 决策,默认 off `brain/engine.py:85-95`)→V5Planner 规划(`planner_v5.py:127-328`)→V5Executor 执行(票据授权)→逐步 QC→失败重规划(成功步骤保留、需确认步骤不降级 `planner_v5.py:334-411`)。
- **分割工作流节点**:jaw→segment(需确认)→collect(需确认,独立票据)→qc→verify_sample_artifacts→export(`planner_v5.py:249-318`)。
- **授权**(`v5/authorization.py:1-48`):服务端签发不可预测票据,绑定 principal/plan/version/step/参数摘要 SHA-256,TTL 600s/工作流 1800s;confirm 布尔不构成授权(`executor_v5.py:122-127`);**明确无真实用户认证**(`authorization.py:18-21`)——内部工具定位。
- **能力解析**(`v5/capability_resolver.py`):未知动作如实返回 NOT_IMPLEMENTED(`:61-64`),is_usable 只认 AVAILABLE/DEGRADED。

### 8.4 病例数据链路(等级 A)

上传 OBJ/STL/PLY(`/api/v5/files` `v5_agent_api.py:525`)→ run_segmentation(`backends/segmentation.py:90`,调 `src/inference/predictor.py`)→ collect_imaging_result(登记+QC+manifest)→ 展示(V4 `/viewer`;V5 SPA `/v5/`)→ 导出 zip。病例 schema:`src/agent/schemas.py:33-46`、`src/imaging/contracts.py:60-130`。

---

## 9. 牙位状态、置信度、证据来源、人工修正的持久化

| 能力 | 现状 | 证据 |
|---|---|---|
| 牙位状态(七态) | ✅ 落盘 JSON(只读) | `src/missing/states.py:21-87`、`missing_tools.py:148-151`、端点 `v5_artifacts_api.py:304-328` |
| 置信度(缺牙) | ✅ 融合置信度+8 路证据 value(0..1) | `engine.py:32-80`、`states.py:43-86` |
| 证据来源 | ✅ evidence{kind,value,source,detail}+rationale | `states.py:51-53` |
| 分割牙位级置信度 | ❌ 不落盘(仅 enhanced 内存返回) | `predictor.py:2018-2025` |
| **人工修正** | ⚠️ **主树无回写通道**;缺牙分支已实现写入型 API:POST `/api/missing/analyze`、GET/POST `/api/missing/tasks/<id>/annotations`(human_confirm,标注版本链 human 确认不可被 auto 覆盖,`src/missing/annotations.py:79-114`)+ 562 行三维工作台 missing.html(three.js 视口/弓曲线/缺位标记)**均在 feature 分支未合回主线**(主树仅移植引擎+只读端点,`7e8531c`) | 分支 `src/server/missing_api.py:64-160`、`src/ui/v5/pages/missing.html` |
| 任务/会话持久化 | ✅ SQLite `output/agent/agent_context.db`(files/conversations/tasks/task_events/chat_messages,v1-v6 迁移链)+ JSONL `tasks.jsonl` | `persistence/context_schema.py:28-166`、`taskstore.py:26-67` |
| 产物登记 | ✅ SQLite `artifact_registry.sqlite3`(artifacts 含 fdi_id;派生库可由磁盘 reconcile 重建) | `persistence/artifact_schema.py:9,33,68` |
| state_vocab.py | ⚠️ **只是任务/计划状态词表**(10 任务态+8 计划态),**不含牙位词表**;牙位词表在 `src/missing/states.py` | `state_vocab.py:43-80` |

**结论:七态缺牙分析已是「牙位状态+置信度+证据」的完整只读闭环;差的是「人工确认/修正回写」这最后一公里(标注存储模块已在缺牙分支就绪,缺 API+UI)。**

---

## 10. VLM 体系(等级 A 实现;生产启用为默认 off 的 brain)

- **角色**:①工具路由(JSON-in-content);②渲染图 QC 分析:QCEvaluator 单牙拼图+metrics→QC 报告(`vlm/evaluator.py:97-113`)、analyze_sample 三视图(`:115-204`,SHA-256 缓存)。
- **防幻觉设计(亮点)**:`vlm/validators.py` 把与确定性指标矛盾的 VLM 结论整条丢弃——hole 与 extra_boundary_loops=0 矛盾→丢弃(`:467-469`);non_manifold 与指标=0 矛盾→丢弃(`:470-472`);**missing_tooth 牙位必须 ⊆ metrics.missing_fdi_ids 否则丢弃**(`:286-290`);模型漏报的指标确认缺陷反向补入(`:331-379`)。
- **服务**:`scripts/vlm_service.py` 独立 venv HTTP 服务(8010),Qwen3-VL-4B-Instruct NF4(2B 回退),GPU FairGate 调度;`reports/_p1_vlm_4b_nf4.log` 等真实启动日志存在。
- **brain**(4B 决策引擎)已实现、默认 off(`brain/engine.py:92`),无生产启用证据。

## 11. 测试覆盖(等级 A:约 70 个测试文件)

实际断言牙数/FDI 的:test_qc_module(牙数 PASS、工具数 14)、test_agent_tools(单牙 fdi 11、explain_fdi 16 过/18 拒)、test_verify_sample_artifacts(三向一致、fdi_ids=[31,41])、test_missing_engine(七态规则)、test_missing_pipeline(真实几何)、test_state_vocab、test_task_store。局限:**多为合成 fixture,缺真实牙模端到端回归集**。

## 12. Git/多 AI 开发状态(只读观察)

- 22 个 worktree;活跃(11-11 后):`RE.0_missing`(缺牙线)、`RE.0_unified`、`RE.0_central_intel`、`RE.0_perf`、`RE.0_ia_simplify`、`RE.0_fusion`、`RE.0_governance`、`RE.0_asr`。
- 本审计基线 `feature/v5-ui-morphicons-001` 工作区不干净(148 条变更)——**其他 AI 正在进行中,任何集成动作前必须先协调分支与变更归属**。
- remote:github.com/suian445/RE.0.git,存在 main 分支。

## 13. 硬件与运行基线(等级 A:有 JSON 工件)

- GPU:NVIDIA RTX 5060 Laptop 8GB(`src/gpu/config.py:44-45`)。
- 分割推理:128³ 推理 0.42s(AMP)、峰值 allocated 534MB;CLI 全流程 18.2~29.8s ×3 exit=0(`evals/gpu/results/m1_baseline_094730.json`,ts=2026-11-15;`docs/gpu-governance/M1-PERFORMANCE-BASELINE.md`)。
- GPU 治理:跨进程 SQLite 租约(`src/gpu/reservations.py`,`data/processed/gpu_governance/reservations.db` 实存),医学优先级 P0。
- 训练耗时:无工件(仅代码打印逻辑 `trainer.py:245-248`)。

## 14. 文档承诺 vs 代码现实(抽查)

| 文档说法 | 代码现实 | 判定 |
|---|---|---|
| 「新模型切割域逐类 Dice 0.869,未切割 0.425~0.540」(`app.py:316` 注释及迁移文档) | 无 per-class 评测工件;test fold 90 例从未评测 | **降级为注释级宣称** |
| 「判颌 val accuracy 1.0」 | metrics.json 存在,n=240 | 真实但规模小 |
| 「缺牙模块 v2 原始网格几何证据接入」(`pipeline.py:7-9` 自述) | 主树未接;**缺牙分支已接(骨证据 v2, 32 回归绿)** | 分支已兑现 |
| 「dental_restoration / cbct_reader」能力 | NOT_IMPLEMENTED 占位,handler 抛错 | 诚实占位 |
| 「RE.0 无 DICOM/CBCT 能力」 | 属实,全库无 DICOM 依赖 | 自我认知准确 |

## 15. 审计结论(供技术选型直接引用)

1. **真正具备**:口内扫描网格 → 15 类分割 → FDI 编号 → 逐牙 STL/GLB → QC/登记/导出的完整工程链(实测工件在案);判颌分类器;缺牙七态证据引擎 v1(+分支上 v2 骨证据);GPU 治理;25 工具 Agent 与票据授权。
2. **缺失**:任何医学影像模态(CBCT/全景)、修复体识别、修复设计、人工修正闭环、编号/分割精度的可核查评测、数据许可记录。
3. **被高估**:「Dice 0.87」只是注释宣称;「智能体大脑」默认关闭。
4. **可复用底盘**:14 类标签体系、判颌器、体素化/凹度预处理、QC 框架、产物登记库、七态状态机——这些是引入外部 CBCT 方案后可直接对齐的「语言」。
