# INTRAORAL_SEGMENTATION_ASSET_AUDIT.md — RE.0 当前口扫分割模型真实性审计

> 审计日期:2026-11-28 · 方式:严格只读(sqlite 以 immutable URI 打开;未修改任何文件;未复跑推理/训练)
> 证据规则:每个结论对应代码 file:line、权重/数据工件、sqlite 记录或真实病例产物;「注释宣称」与「实测工件」严格分列。
> 定位:本报告回答两个问题——**当前模型真实水平如何**、**为什么表现不好**。当前模型仅作选型对照基线,不预设保留。

---

## 0. 一页结论

| 维度 | 真实状态 |
|---|---|
| 网络架构 | 3D U-Net,4 级编解码,base=16,15 类输出(背景+每颌 14 颗 FDI),128³ 双通道体素输入(占据+凹度),Focal(0.4)+Tversky(0.6) |
| 训练数据 | 600 例/颌逐顶点 FDI 标注(420/90/90 划分);**processed 缓存缺全部 `_curv.npy` 与全部 `_upper`;无任何训练日志 → 现有权重的训练不可复现、不可审计** |
| 权重 | lower/upper 各 22.7MB(mtime 2026-10-07/10-17)+ 判颌器 1.16MB(val acc 1.0,n=240) |
| 精度宣称 vs 实测 | 注释宣称「切割域逐类 Dice 0.869,未切割 0.425~0.540」;**全库无任何 per-class Dice 评测工件,test fold 90 例从未评测** |
| 真实质量(本次实测聚合) | 120 病例/1538 颗牙:**watertight 率 0%**;252 颗牙有额外闭合环;80/120 病例含 extra-loop 牙,76/120 含 island 牙;**FDI 42(下切牙)碎片化最重**;最差病例 distance_max 达 3.81-4.57 |
| no_cut 问题 | **41/126(32.5%)生产病例走 no_cut 降级**(无标注锚定,训练域外分布);最差病例全部是 no_cut;QC 不降级(migration 矩阵 R-M2-07 仍 OPEN) |
| 部分牙弓 | 注册样本 **近 2/3 本身就是部分牙弓**(12/13 颗);模型无任何部分弓专门处理;锚点过滤对缺牙是双刃剑(曾有 keep_largest 误删真牙 34 的 bug:「UI 上表现为完美地漏了一颗牙」) |
| QC | **仅文件存在性检查**(input/output/result/task 四类,watertight 0% 也全 PASS);276 条 QC 报告 0 FAIL |
| 工程 | 单网格串行 60-100s/例,无批量 runner;生产后处理链路与调优增强链路**分叉**(生产享受不到已标定改进);8GB 显存与 VLM 共享 |

**分层归因(§8):结构性缺陷=体素缝盲/标签壳范式/no_cut 域外/网格卫生;工程可修=链路分叉/评测缺失/QC 无质量门/批量。**

---

## 1. 网络架构与推理链路(代码证据)

- 架构:`UNet3D(in_channels=2, out_channels=15, base_channels=16)`,DoubleConv3D=Conv3d(3³)+BN+ReLU×2(`src/train/model.py:22-37,72-128`);损失 0.4×Focal(gamma=2,背景 0.05/前景 5.0)+0.6×Tversky(α=0.3,β=0.7)(`trainer.py:25-67,144-152,196`)。
- 输入:128³ 双通道=体素占据(`voxelizer.py:35-73`)+凹度(`curvature.py:70-114`);牙冠域切割 `prepare_crown_input`(`predictor.py:243-314`;切面=最低牙标注顶点下 0.5mm,`synth_crown_only.py:90-128`)。
- 推理主链(`_predict_single_impl`,`predictor.py:1830-1841`):体素化→UNet→体素后处理(close=2/fill_holes/距离过滤 max_dist=0.05)→概率三线性传播回顶点→补洞→滤孤岛→凹槽吸附切缝→亚顶点等值线切分(`_partition_faces_at_boundary`)→逐牙 STL+GLB 导出(`export_teeth_split:997-1042`)。
- **生产/增强链路分叉(关键发现)**:按类锚点过滤 `restrict_by_class_anchors`(`postprocess.py:195-265`)只在 `predict_single_enhanced`(`predictor.py:2118-2141`)启用;生产走旧后处理(close=2、fill_holes=True、max_dist=0.05,而增强路径标定值是 0.03/fill_holes=False/锚点 refine)。**v431 生产产物全部走弱化链路**——调优成果未落生产。
- 标签语义:类别=扫描可见牙体表面(牙冠域+0.5mm 龈领口)的距离场壳(厚 2.5×PITCH≈1.2mm,`postprocess.py:10-13`);无牙根、无修复体类;智齿 18/28/38/48 明确不支持(`label_parser.py:260`、`missing/states.py:28`)。
- FDI 编号=分割类别直接反查(`predictor.py:1019-1020 id_to_fdi`),无独立编号模型/几何排序规则。

## 2. 训练数据、配置与可复现性

- 数据:raw 600 OBJ/颌(15GB,顶点含 RGB 色);annotations 600 JSON/颌(逐顶点 labels+instances);splits 420/90/90 三方对账一致(含 patient1/2 混入 train)。
- **processed 缓存缺口(实测)**:`data/processed/train/` 只有 600×`_lower_voxel.npy`+600×`_lower_label.npy`(mtime 2026-10-03);`_curv.npy`=0、`_upper` 处理数据=0。`dataset.py:41-58` 缺 curv 即整样本跳过、`trainer.py:126-133` 空数据集直接 RuntimeError——**当前磁盘状态无法复现训练**(推断:_curv 曾存在后被清理,processed 在 .gitignore 无痕迹)。
- **训练日志不存在**:trainer 应写 `models/finetuned/{jaw}_train_log.txt`(`trainer.py:166`)但该目录只有两个 .pth;epochs/batch 等只见默认值,实际训练轮数无从查证。
- **test fold 90 例零评测**:`trainer.py:118-119` 只加载 train/val;`base_name_test_fold.txt` 全库唯一引用在 data_spec 文档。
- 权重:lower 2026-10-07、upper 2026-10-17;判颌器 2026-10-23(val n=240 acc 1.0,患者级独立性未说明)。

## 3. 真实病例质量(本次全量聚合,最重要的新证据)

**数据源**:120 个病例 metrics.json、1538 颗牙(37 no_cut/83 cut;107 例为 2026-11 产物);126 个 manifest;276 条 qc_reports;render_summary 交叉验证。

| 指标 | 实测值 |
|---|---|
| watertight 率 | **0/1538 = 0.0%**(无病例全牙 watertight;切缝导出天然开放,但见下) |
| 额外闭合环牙 | **252/1538**(1 环 1286、2 环 138、3 环 58、4 环 23、6 环 31、7 环 2) |
| 含 extra-loop 牙的病例 | **80/120** |
| 含 island 牙的病例 | **76/120**;头部病例 000MSZGW tooth_31:components=4,island_face_ratio=39.75% |
| 非流形 | 2 例 |
| euler 异常 | -45/-25/-5 等大量偏离闭合曲面应有值 2 |
| 碎片化重灾区 | **FDI 42**(71 例额外环/68 例岛),其次 46/41/37/31/35——**下前牙区是系统性弱点** |
| 最差病例 | 全部 no_cut:`87709ca2_0OF8OOCX`(12 牙,35/37/43/47 distance_max=3.81-4.57)、`4ed6f2e6_01A6GW4A`(island 29.7%)、`048e6d2e`(13.8%) |

**切缝顶点漂移实证**(0OF8OOCX tooth_43,只读计算):STL 仅 390 顶点,与输入 OBJ 顶点精确重合(<1e-3)的占 64.3%,**其余 35%+ 距最近输入顶点 3.62-3.97**——根因:原始扫描含巨型三角形(基座/牙龈区),`_partition_faces_at_boundary` 的新切缝顶点落在大面片中部远离任何顶点。**输出顶点不忠于输入表面**,这是亚顶点切缝范式在大三角形网格上的结构性问题。

## 4. no_cut(域切割降级)问题

- **41/126 manifest 为 no_cut(32.5%)**;auto 模式无同名标注即静默降级(`segmentation.py:148-154`、`predictor.py:293-295` 打印「按未切割旧口径继续」),warnings 仅 `["no_annotation"]`×30,11 个旧 manifest 连警告都没有;**"NO_CUT_WARNING" 字面串在 manifest 出现 0 次**(只是 UI 令牌 `app.py:316-319`)。
- no_cut 是**训练域外分布**:切割改变 PCA 主轴与缩放(`predictor.py:251-258`:「不是多几层牙龈,是另一个坐标系」;旧口径 Dice 0.18-0.27,锚定偏移 3.5-15mm)。
- QC 不降级:migration 矩阵 R-M2-07「用 no_cut 结果冒充分割质量」**OPEN 未关闭**(`docs/migration/v4_to_v5/m2a_migration_matrix.md:81`)。
- 最差病例全部 no_cut(§3),cut 病例质量显著更好(013FHA7K cut:dmax=3.744 但全部单环)。

## 5. 部分牙弓/缺牙扫描的真实行为

- 注册样本 tooth_count:12 颗×33 例、13 颗×10 例、14 颗×26 例——**近 2/3 上传本身就是部分牙弓**;但代码无任何部分弓专门处理。
- 输出按类循环导出,某类无预测→无文件→manifest 牙数减少;**无法从现有工件区分「模型没预测到」与「被后处理删掉」**(复跑被禁止)。
- 锚点过滤的双刃性:`postprocess.py:250-253`「顶点侧完全无同类锚点→整类清零」对真缺牙正确(防幻觉),但传播弄弱真牙标签时会**整牙误删**;历史 bug 记录(`postprocess.py:425-431`,2026-10-06):keep_largest 时幻觉块是最大连通域,真牙 34 的 911 体素被当非最大删除——「UI 上表现为完美地漏了一颗牙」。
- 真实部分弓产物:0OF8OOCX/0EJBIPTC(no_cut 12 牙)即最差病例;day3 记录(`docs/notes/day3_render_metrics.md`):0Y047OQK(无标注 STL)14 牙中 33/37/45/46 额外闭环+碎片,「渲染图能看到主牙周围有小碎片」。
- 判颌器对部分弓无专门处理(全网格分类,部分弓在外推区);37 例 auto 全成功,但无「缺到只剩几颗」的 auto 实录。

## 6. QC 体系真相

- 四类检查(input/output/result/task)全部是**存在性与一致性检查**:276 条 qc_reports 中 FAIL=0,仅 3 条 WARNING(内容都是「可选报告未导出」);**1538 颗牙 watertight 0% 全部 PASS**——QC 是「文件在不在」,不是质量门。
- 注册覆盖不全:samples 表仅 69 条 vs output/ 166 目录。
- 网格质量指标(metrics.json 的 watertight/boundary_loops/islands)已被计算出来但**不参与任何判定**。

## 7. 接缝/边界质量的既有认知(代码自述)

- **体素分辨率结构性缝盲**(`predictor.py:1289-1293`):牙缝凹槽 0.87mm 在 128³ 体素化后消失,「模型在接触壁上看不见缝,缝位置是先验盲猜 ±1 体素」→ 切分错位/台阶/碎条的直接根源。
- 龈缘吸附长毛刺(2026-10-17 渲染实测,生产 include_bg=False 的由来,`:1308-1311`);镜像不翻法线绕向(`:1332-1339`);灾难护栏承认正常吸附也会 +10-15% 交界边(`:1450-1459`)。
- 诊断脚本(`diag_seam_jaggedness.py`、`calibrate_crown_postprocess.py`)**只 print 不落盘**,`output/_seam_*`、`_calib_*` 目录全空——标定结论无工件留存。

## 8. 结论:为什么表现不好(分层归因)

**A. 架构层(结构性,换模型/换表征才能根治)**
1. 128³ 体素化物理抹掉牙缝→切缝先验盲猜(§7)——错位/台阶/碎条根源;
2. 标签=2.5×PITCH 距离场壳,近龈背景误涂率约 50%(`postprocess.py:279`),整个后处理体系都在为标签体系打补丁;
3. 14 类先验固定、无部分弓/缺牙域设计。

**B. 数据层(部分结构性)**
1. **no_cut=训练域外分布,却占生产 32.5%**;
2. `_curv`/`_upper` 缓存缺失+无训练日志→权重不可审计;
3. 原始扫描含巨型三角形/基座区(网格卫生),放大切缝顶点漂移。

**C. 域切割依赖**:无标注锚定即无可靠切割域(锚定偏 3.5-15mm);QC 不透出降级。

**D. 后处理(工程可修)**:生产/增强链路分叉;各补丁各有已知失败模式(误删整牙/整类清零/长毛刺/级联吃穿)。

**E. 评测缺失(工程可修,且是「表现不明」主因)**:无 per-class Dice 工件;test fold 零评测;诊断不落盘;QC 无质量门。

**F. 工程**:单网格串行 60-100s;无批量 runner;8GB 共享显存治理限制并发。

**对照实验视角**:RE.0 当前模型在「部分弓+缺牙+无标注」的真实生产分布上系统性失守(最差病例全在此域);而文献(EMBC 2023 批判分析)与外部方案(ToothInstanceNet 2025 期刊版/Dentbird)恰恰把这一域当作一等公民解决——**这正是重新选型的核心依据**。

## 9. 现有产物与工具链资产(可复用部分)

- 产物:output/ 1.3GB、166 目录、STL 1760/GLB 1759;登记库 890+890 条含 SHA-256;
- 工具链:25 工具注册表、run_segmentation(900s 超时)、collect/QC/verify/export 链、七态缺牙引擎(E1 证据=逐牙 STL 质心)、VLM 渲染 QC 解释、GPU 治理;
- **这些资产与分割模型解耦良好**(§依赖清单见 INTEGRATION 报告)——替换分割模型不必重写业务系统,这是本次选型可以「换引擎不动车身」的结构基础。
