# MISSING_TOOTH_SOLUTION.md — 缺牙识别技术路线

> 日期:2026-11-28 · 依据:RE.0 内部审计(`RE0_INTERNAL_ASSET_AUDIT.md`)+ 仓库文献综述(`research/missing_tooth/01_cbct_missing_tooth_literature_review.md`,44 篇带 URL)+ 外部开源/商业方案调研(另行交叉验证,见 `DENTAL_AI_RESEARCH_OVERVIEW.md` 与 `LICENSE_AND_COMMERCIAL_RISK.md`)。
> 核心原则(任务书原文):**没有分割出牙齿 ≠ 真实缺牙**。必须多证据融合,单分割模型的差集不可直接当缺牙结论。

---

## 1. 结论先行

1. **RE.0 已经有正确的「骨架」**:七态状态机(PRESENT/MISSING/SUSPECTED_MISSING/UNDETERMINED/OUT_OF_SCAN/IMPACTED_OR_UNERUPTED/UNSUPPORTED)+ 8 路证据加权 + 八规则决策表(R0-R8)已在主树实现并接入 Agent 工具链;缺牙分支(`feature/v5-missing-tooth-001`)已实现写入型 API、人工标注版本链、三维工作台。**缺牙识别的软件架构不需要推倒重来,需要的是「证据供给侧」升级**。
2. **当前最大短板是证据单一**:v1 候选只来自「分割产物逐牙 STL 质心」(E1),restoration/impacted 证据 kind 是空字段、无检测器;骨证据 v2 仅在分支上接线。UNDETERMINED 占比偏高的根因即在此(`pipeline.py:211-214` 自认)。
3. **「CBCT 牙齿实例分割+FDI 编号」层不必自研**:文献与实践一致表明该层已成熟(Dice 92-94%),且有 Apache-2.0 开源的 ToothSeg(MIC-DKFZ,nnU-Net v2,Zenodo 权重)与 ToothFairy 系列 443→530→582 例公开数据。RE.0 应把这层当作**外部基座**接入,而不是继续在 14 类表面网格 U-Net 上外推 CBCT 能力。
4. **「缺牙判定」层(融合层)是文献空白,必须自研**:任何论文都没有输出 RE.0 式七态;「缺牙 vs 漏检 vs 阻生 vs 视野外」的判别在各文献中是分散子问题。这恰是 RE.0 已有架构的差异化价值所在。
5. **缺牙标签必须自建**:ToothFairy1/2/3 均无缺牙状态标签;唯一规模化方案是 Park 2022 的「在真实全牙列掩膜上随机删牙合成缺牙样本」(170 例合成 37,323 个样本);**评测集必须是真实病例**。

---

## 2. 七态状态机与证据体系(RE.0 现状 → 升级方向)

### 2.1 状态定义与文献支撑度

| 状态 | 含义 | 文献支撑度 | RE.0 现状 |
|---|---|---|---|
| PRESENT | 牙位有牙(含被修复体占据) | 高(分割+编号成熟) | ✅ R3 规则 |
| MISSING | 真实缺牙(拔除/先天) | 中(缺牙区检测有方案但不可复现基准) | ✅ R5(嵴+间隙+对称) |
| SUSPECTED_MISSING | 疑似先天缺牙,置信度受限 | 低(象限级分类敏感性仅 0.635,Kim 2024) | ✅ R7(对侧同缺,置信上限 0.6) |
| UNDETERMINED | 证据不足,不强行判断 | 空白(2026 年才出现 IOS 分割不确定性评测) | ✅ R6/R8 + 证据缺失兜底 |
| OUT_OF_SCAN | 扫描范围外 | 空白(仅图像域 FOV 扩展,~20 分钟不实用) | ✅ R1(几何规则) |
| IMPACTED_OR_UNERUPTED | 阻生/未萌出 | 中(阻生检测独立成熟) | ⚠️ R2 规则位,无检测器 |
| UNSUPPORTED | 智齿 18/28/38/48 | 高(主流文献同样排除第三磨牙) | ✅ R0 |

### 2.2 证据源清单(现状 vs 目标)

| # | 证据源 | kind | 文献依据 | RE.0 现状 | 升级路径 |
|---|---|---|---|---|---|
| E1 | 分割实例存在性(逐牙 STL 质心↔槽位匹配) | instance | Cui 2022;ToothSeg self-correction | ✅ v1 主证据(权重 .30) | CBCT 基座换成 ToothSeg/nnU-Net 系,产出「期望 FDI 集合缺位清单」 |
| E2 | 牙槽骨/嵴顶形态(拔牙窝 vs 漏检) | bone | Al-Asali 2024 缺牙区骨分割;Bayrakdar 2021 | ⚠️ 分支已接(嵴深 <1mm 占据嫌疑/1-3mm 存疑/>3mm 拔牙窝) | 主树合入;CBCT 下升级为「缺牙区骨分割」 |
| E3 | 邻间隙/近中漂移 | arch_residual | Bae 2021 B 样条含缺牙弓拟合 | ✅ v1(近中漂移→先天缺失线索) | 增加「牙弓插值残差」作为序列一致性证据 |
| E4 | 修复体(冠/桥/种植替代) | restoration | ToothFairy2 专标 crowns/bridges/implants | ❌ 空字段,无检测器 | TF2 标注迁移训练修复体分割器,或规则(金属伪影+形态) |
| E5 | 阻生/未萌出 | impacted | Ünal 2025/Helal 2026 阻生尖牙分割定位 | ❌ 空字段 | 「牙冠存在但不在弓线内」几何规则 + 阻生检测模型 |
| E6 | 扫描覆盖范围(FOV) | fov | Schaub 2026 FOV 扩展;Bayrakdar 承认边界失效 | ✅ 规则版 | 显式几何:扫描边界两侧未知牙位标 OUT_OF_SCAN |
| E7 | FDI 序列完整性 | sequence | ToothSeg 最小代价匹配;DENTECT | ✅ v1 | 复用 ToothSeg 匹配框架 |
| E8 | 对称性 | symmetry | Kim 2024(象限级) | ✅ v1(R5/R7 用) | 保持,置信上限约束不变 |

**融合机制(已实现,保持)**:加权融合 + 矛盾对 -15% 惩罚 + clamp [0.05,0.97] + 八规则决策表(`src/missing/engine.py:32-188`)。升级点是**校准**:8 个权重目前是 v1 手工标定值,无标定工件——应在自建标注集上做逻辑回归/加权最小二乘重标定。

### 2.3 为什么「分割差集」不能裸用(证据链)

- Zhou 2025 错误案例:缺牙 #4 漏检被误判为残根(分割错误直接产生假结论);
- Sadr 2023 等编号论文显式排除缺牙/阻生样本——「存在牙编号」与「缺牙推断」在文献里就是两个割裂任务;
- Park 2022 全景缺牙区检测 mAP@0.5 仅 59.09(含修复体/矫治器干扰),说明该任务固有难度远高于分割;
- RE.0 自己的红线(代码声明):「分割没检出 ≠ 缺牙」「证据不足输出 UNDETERMINED,不伪造」。

---

## 3. 技术路线:两个底座 + 一个自研融合层

### 3.1 底座 A(近期,表面网格):现有链路 + 分支合流

RE.0 唯一影像模态是口内扫描网格。此路线不引入新模态,直接强化:

1. **合流缺牙分支**:`feature/v5-missing-tooth-001`(missing_api.py 写入型 API + 人工标注版本链 + 562 行三维工作台)合回主线——注意主树已用 `7e8531c` 单提交移植了引擎+只读端点,合流时以分支为准、保留只读端点兼容。
2. **补 E2 骨证据进主树**(mesh_evidence v2 已在分支接线,32 回归绿)。
3. **补 E5 阻生的几何证据**:「匹配到实例但质心偏离弓线 > 阈值」→ impacted 证据 >0.6,激活 R2。这是纯几何规则,一周内可落地。
4. **修复体证据的最小可行版**:表面网格上无法可靠检测修复体,但可接收**人工标注**(分支的 annotations 人工确认链已就绪)与**上游牙位图导入**(诊所 PMS/牙位表)。把「人工标注」本身作为证据源之一(kind=human_annotation, value=1.0)是诚实且可落地的。
5. **修 bug 与断链**:`arch.py:57` 悬空 greedy 回退;`research/missing_tooth/07_algorithm_design_spec.md` 引用断链。
6. **权重重标定**:用人工标注过的病例回填,重估 8 个证据权重。

### 3.2 底座 B(中期,CBCT):接入成熟开源分割编号层

当 RE.0 要支持 CBCT(必须支持——缺牙判断在 CBCT 上才有骨证据、修复体识别才有根):

| 组件 | 推荐 | 许可/可得性(已核验,2026-11-28) |
|---|---|---|
| 分割+编号(首选) | **TotalSegmentator `-ta teeth`**(wasserth,3184★,2026-11-25 仍活跃):76 类=FDI 11-48 逐牙+牙髓 111-148+**bridge/crown/implant**+颌骨/下颌管 | 代码与权重均列于 Apache-2.0 开放组(README L59-90 原文);基于 ToothFairy3;CLI 一行,权重自动下载;CT/GPU 约 30s |
| 分割+编号(备选) | **ToothSeg**(MIC-DKFZ,nnU-Net v2 双分支+最小代价匹配 self-correction) | 代码 Apache-2.0 + **权重 Zenodo 14893540 CC BY 4.0(已核验,可商用)**;训练数据=ToothFairy2(⚠️ CC BY-NC-SA)+机构内部数据 |
| 颌骨/牙弓粗分割 | **DentalSegmentator**(gaudot,203★,2026-11-24 活跃):5 类(上/下颌骨、上/下牙、下颌管),无 FDI | 代码 Apache-2.0 + 权重 Zenodo **CC BY 4.0**(可商用) |
| 数据/微调 | **ToothFairy2**(530 例 CBCT,42 类含 32 牙 FDI;主办=UNIMORE+Radboud,非 KCL;KCL U-Mamba2 是 TF3 冠军) | 数据 **CC BY-NC-SA 4.0** → 只能科研验证,不能商用训练 |
| 前沿参考 | ToothFairy3(532 NIfTI/77 类含根/髓/种植/冠桥);冠军 U-Mamba2 **代码即 CC BY-NC 4.0(禁商用)** | TF3 数据 CC BY-NC-SA;U-Mamba2 不可商用 |
| 缺牙专用数据 | **Feng 2026(Sci Data,邵逸夫医院等):158 例 CBCT/501 缺牙位点,85 例 3D 标注,CC BY 4.0** | ScienceDB DOI 10.57760/sciencedb.26465;任务书所指「2026 缺牙 CBCT 专用数据集」即此 |
| 自训数据补充 | DentVoxel(100 CBCT,CC BY 4.0)、CTooth(22 例,CC BY 4.0)、UFBA-425(全景,CC BY 4.0) | 均官方 API/页面原文核验 |

**接入方式**:独立服务容器(DICOM→NIfTI→nnU-Net/TotalSegmentator 推理→FDI 实例集),输出「FDI→存在/缺位+实例质心」,作为 E1' 证据进入同一个七态融合引擎;TotalSegmentator 的 crown/bridge/implant 类可直接作为 **E4 修复体证据**(解决空字段问题)。RE.0 现有 14 类 U-Net 继续服务口扫交互,两条模态的证据在融合层汇合——这正是任务书要求的「多模态影像证据」。

**风险修正**:ToothFairy2 权重许可未在仓库声明(Zenodo 记录待核);TotalSegmentator teeth 的商用依据是其 README 权重许可分组原文,若用于产品建议向维护方邮件确认一次并留档。

### 3.3 融合层(自研,RE.0 已有 80%)

保持并升级 `src/missing/`:
1. 证据 schema 不变(ToothEvidence{kind,value,source,detail}),新增 CBCT 侧证据通过同一 schema 注入;
2. 新增 kind:`synthetic_gap`(合成删牙训练的缺牙感知模型输出)、`cbct_bone`(缺牙区骨分割)、`human_annotation`;
3. 决策表 R0-R8 增补:CBCT 模式下 R5 的骨证据从「嵴深启发式」升级为「骨分割实例存在性」;
4. 置信度校准:自建 100-300 例七态标注测试集,上报每 FDI 混淆矩阵,重点测**第二磨牙远中**与**连续缺牙**(文献明确的两大失效点)。

### 3.4 缺牙监督合成(训练侧,如需自训缺牙感知模型)

按 Park 2022 方案:在真实全牙列掩膜上随机删牙合成 MISSING 样本(170 例→37,323 个),真缺牙病例全部留作纯测试集。RE.0 的 14 类掩膜与体素化管线可直接复用。

---

## 4. 多模态融合与置信度设计要点

1. **模态间不投票,证据入同一个状态机**:口扫(E1/E3/E8)+ CBCT(E1'/E2'/E4')+ 人工标注,按模态可靠度先验给证据初值,由融合引擎统一输出。避免「两个模型结果打架再仲裁」的反模式。
2. **不确定性三档输出**:高置信判定(MISSING/PRESENT)、SUSPECTED_MISSING(上限 0.6)、UNDETERMINED(证据<阈值)。宁可 UNDETERMINED 多,不可伪造 MISSING(任务书红线,也是临床安全边界)。
3. **证据可追溯**:每个 FDI 的结论必须能展开 evidence 列表(kind/value/source/detail)——现 schema 已满足,UI(分支版三维工作台)已能展示。
4. **人工修正闭环**:人工确认写入版本链且不被 auto 覆盖(分支 annotations.py 已实现);每次人工修正回填为下一轮权重校准样本。

---

## 5. 风险与边界

| 风险 | 说明 | 缓解 |
|---|---|---|
| 数据许可 | ToothFairy 系数据 CC BY-NC-ND(待核验),不能直接商用训练 | 用其做科研验证;商用训练数据自建(合成删牙 + 真实病例标注) |
| CBCT 接入工程量 | RE.0 零 DICOM 基础 | ToothSeg/DentalSegmentator 容器化服务,不动现有网格链路 |
| 缺牙判定精度无公开基准 | 文献口径混乱(99% 自评 vs 59 mAP) | 自建评测集,只信自己的混淆矩阵 |
| 混合牙列/儿童 | 文献普遍排除;Kim 2024 敏感性仅 0.635 | 明确产品边界:成人恒牙列;混合牙列输出 UNSUPPORTED 或 UNDETERMINED |
| 修复体混淆 | 冠/桥/种植替代天然牙是误判 MISSING 的最大来源 | E4 证据(TF2 标注迁移或人工)+ R4 规则位已预留 |
| 多 AI 并行开发 | 缺牙线由另一 AI 维护,分支未合流 | 集成动作前先协调;以分支为缺牙功能事实来源 |

---

## 6. 分阶段落地顺序(详见 IMPLEMENTATION_ROADMAP.md)

- **P0(1-2 周)**:合流缺牙分支;E2 骨证据进主树;E5 阻生几何规则;修悬空回退与文档断链。
- **P1(3-6 周)**:人工标注闭环全量打通(标注→版本链→权重重标定);8 证据权重校准;自建 100 例七态标注测试集(口扫)。
- **P2(6-12 周)**:CBCT 底座接入(ToothSeg/DentalSegmentator 容器服务 + DICOM 接入层);缺牙感知模型合成训练(可选);多模态证据汇入融合引擎。
- **P3(12 周+)**:修复体识别(E4)——TF2 标注迁移研究路线或自建数据;置信度校准与临床边界声明。
