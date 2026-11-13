# RE.0 缺牙识别——内部资产盘点（§6.2 / 技术选型输入）

> 审计日期：2026-11-10；基线 feature/v5-ui-morphicons-001 @ ae9e22e。只读审计。

## 1. 关键事实：数据中心的真实模态

**RE.0 当前没有任何 DICOM/NIfTI/CBCT 体数据读取能力。**

- 证据：`grep -rniE "dicom|\.dcm|nifti|\.nii|nrrd|cbct" src/ --include="*.py"` 零命中。
- 上传约束：`/segment`、`/segment-enhanced`、`/preprocess-view`、`/cut-preview` 只接受 `.obj/.stl/.ply`（app.py:425、974、1085、1219）。
- data/（20G）：raw 为**牙颌网格 OBJ**（train/lower、train/upper、inference），annotations 为逐顶点 JSON，processed 为体素 npy。
- 推理路径：网格 → 体素化 128³（voxelizer.py）→ 2ch U-Net → 三线性反投 + 形态学后处理（predictor.py）。

**结论**：现有系统是"三维牙模（表面网格）工作站"，CBCT 是规划语言而非现有数据模态。计划书§6.1"缺牙分析必须能够直接读取原始 CBCT"在本系统语境下应转译为：

> **缺牙分析必须直接读取分割管线的原始输入（网格/体数据），走独立证据链，不得以分割产物为唯一依据。**

技术选型需正式决策：是否新增 DICOM/NIfTI 摄取层（文献界主流方案均为体数据路线，新增摄取层可直接复用 ToothSeg 等开源权重做交叉验证，但工程量大：体数据预处理、切片/体渲染 Viewer、数据中心扩展）。

## 2. 分割资产（现有 14 类体系）

| 资产 | 位置 | 要点 |
|---|---|---|
| FDI 映射 | predictor.py:45-53 | `FDI_MAP_LOWER`（31-37→1-7, 41-47→8-14）、`FDI_MAP_UPPER`（11-17→1-7, 21-27→1-14，**注释"预留，当前未启用训练"**） |
| 模型权重 | models/finetuned/{lower,upper}_unet_best.pth | 各 22.7MB；2ch→15cls（背景+14牙）；base16 U-Net ~5.65M 参数 |
| 判颌 | models/agent/jaw_classifier_latest.pth（1.1MB） | metrics.json: val acc 1.0/240 样本 |
| 后处理标定 | predictor.py:58-79 | 三线性 blur=1.5（2026-10-17 标定），背景通道单独 1.0；标定脚本 scripts/calibrate_crown_postprocess.py |
| 诊断工具 | src/inference/diagnose.py | CLASS_TO_FDI_LOWER 映射 + 漏检/误类分析 |
| **约束** | — | **每颌 14 类，18/28/38/48 不分割**（前端 fdi.js:1 注释同口径） |

**复用判定**：FDI 常量、判颌分类器、体素化器可复用；U-Net 分割结果仅作**辅助证据**（计划书红线：不依赖、不修改）。

## 3. 产物与样本结构

- 样本目录：`output/<sample_id>[_版本后缀]/`，含 `manifest.json` + 逐牙 `tooth_<FDI>.stl/.glb` + `agent/`。
- manifest.json（schema 1.0）：sample_id、jaw、mode（no_cut/crown_cut）、status、input{path,sha256}、model{path,sha256}、re0_git、fdi_ids[]、teeth[{fdi_id,stl_path,glb_path}]、warnings[]。
- 运行时库：`output/agent/agent_context.db`（SQLite FileStore/ChatStore）+ tasks.jsonl + plans/。
- 实例：`000MSZGW_v431_20261105_084830` 下颌检出 13/14（无 tooth_36）——"漏检 vs 真缺牙"歧义的现成案例。

**缺牙系统接入点**：manifest 可扩展 `missing_analysis` 节（版本化），或独立 `missing/<task_id>/` 目录（推荐，避免污染分割产物——计划书§12红线）。

## 4. 前端资产（V5）

| 资产 | 位置 | 对缺牙工作台的价值 |
|---|---|---|
| FDI 牙位图 | src/ui/v5/js/fdi.js | NAMES 含智齿中文名、四象限常量、UNSUPPORTED=[18,28,38,48]、`archHTML()` 16 列牙位图组件**可直接复用**；但 `teethState()` 把"未检出"直接标 `missing`——**正是计划书禁止的"漏检=缺牙"混淆**，七态化改造点（保留原函数，新增七态版） |
| 3D 视口 | src/ui/v5/js/viewport.js | Three.js 0.160.0 本地 vendor、STLLoader、逐牙加载、轨道控制、牙位选择/隔离——**缺牙标注投影的宿主容器** |
| 页面体系 | src/ui/v5/pages/（12 页） | 缺牙工作台新增 missing.html 平级页面；viewer.html 的 3D 模式可复用 |
| API 客户端 | api_client.js、store.js、states.js | 统一状态管理与请求封装 |
| Character 组件 | character_client/page/widget.js + src/character/ | 工作台内嵌 Character 联动（融合阶段统一） |

## 5. 任务/授权/事件底座（缺牙分析任务化依托）

- 后端：TaskService（app.py 全局单例）、`/api/tasks`（列表）、`/api/tasks/<id>`（详情）、`/confirm`、`/cancel`、`/events`（SSE）、V5 会话 API（v5_agent_api.py）。
- 前端：workbench.html 左结果右对话布局（2026-11-10 固定尺寸改造后）、tasks.html 任务页。
- **缺牙分析任务**应走同一 TaskService/task_id 体系（计划书§9 要求真实 task_id、后端维护状态、失败可见）。

## 6. 直接可复用 vs 需新建

**直接复用**：FDI 常量与语义、判颌分类器、体素化/网格装载（mesh_loader/voxelizer/normalization）、manifest 模式、TaskService+授权+SSE、fdi.js 牙位图（改造七态）、viewport.js（扩展缺牙标注层）、V5 视觉体系（liquid.css tokens）。

**需新建**：
1. 独立证据链算法（牙弓拟合、缺牙区几何/强度证据、序列一致性、对称先验）——模块名建议 `src/missing/`（与 src/inference 平级）。
2. 七态状态机 + 置信度 + 证据结构（PRESENT/MISSING/SUSPECTED_MISSING/UNDETERMINED/OUT_OF_SCAN/IMPACTED_OR_UNERUPTED/UNSUPPORTED）。
3. 缺牙标注体系（版本化、人工确认不可被覆盖）。
4. 三维投影（牙弓曲线渲染 + 缺牙位标记 + 虚拟占位——viewport.js 新图层）。
5. 独立工作台页 + API 蓝图（missing_api.py，模式仿 v5_agent_api.py）。
6. （待选型决策）DICOM/NIfTI 摄取层。
7. 自建缺牙测试集与参考真值（文献确认：无公开缺牙标签数据集；合成删牙是主流监督手段——Park 2022 用 170 全牙列合成 37,323 样本）。

## 7. 对技术选型的约束汇总

1. 消费级 GPU（现有 U-Net 22.7MB 可跑）——重型模型（ToothFairy3 U-Mamba2 量级）需评估显存。
2. 主 venv Python 3.11.3 + torch 2.11.0+cu128 可直接用；新依赖（pydicom/nibabel 若做摄取层）需入 requirements 并锁定版本（现有依赖漂移教训）。
3. 分割核心算法、QC 阈值、授权机制不可修改（§12）——缺牙系统只读其输出。
4. 不把缺牙结果写入分割产物目录（§12）——独立命名空间。
