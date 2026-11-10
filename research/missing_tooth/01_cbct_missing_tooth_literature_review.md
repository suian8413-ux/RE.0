# CBCT 缺牙识别(Missing Tooth Analysis)学术文献深度调研

> 调研日期:2026-11-10
> 用途:RE.0 前门禁(正式算法开发前强制调研)——"CBCT 缺牙识别 / Missing Tooth Analysis"立项文献依据
> RE.0 现状:牙科 CBCT 工作站,已有每颌 14 类 FDI 牙位 U-Net 分割模型(不含智齿 18/28/38/48);拟研发独立的 FDI 牙位级缺牙识别,输出七态:PRESENT / MISSING / SUSPECTED_MISSING / UNDETERMINED / OUT_OF_SCAN / IMPACTED_OR_UNERUPTED / UNSUPPORTED,并估计缺牙空间位置。
> 可信度标注:所有条目给出可访问 URL;凡未能直接打开原文核对细节的,在"备注"中标"未核实"。DOI 凡由 PII/URL 推断而非从出版商页面直接读出的,标"(推断)"。

---

## 1. 检索方法说明

### 1.1 检索渠道
- 通用学术检索(网页搜索,US 节点):覆盖 PubMed/PMC、arXiv、Nature、ScienceDirect(部分被反爬拦截,改用 PubMed/PMC 镜像)、MDPI、IEEE(Xplore 摘要层)、Springer、grand-challenge.org、Zenodo、GitHub。
- 数据集与挑战官方站:grand-challenge.org(ToothFairy/ToothFairy2)、ditto.ing.unimore.it(Unimore 团队数据集门户)、synapse.org(3DTeethLand)、Zenodo 数据记录。
- 代码仓库:GitHub(MIC-DKFZ/ToothSeg、zhiqin1998/U-Mamba2 等)。

### 1.2 检索词(英文,按主题分组)
| 主题 | 检索词 |
|---|---|
| 挑战/数据集 | `ToothFairy dataset CBCT tooth segmentation landmark detection challenge`;`ToothFairy3 MICCAI 2024 challenge multi-structure segmentation cone-beam CT`;`ToothFairy2 challenge results Medical Image Analysis Bolelli`;`3DTeethLand challenge MICCAI 2024 intraoral 3D scans` |
| CBCT 检测/分割/编号 | `CBCT automatic tooth numbering FDI deep learning 3D detection segmentation`;`CBCT tooth numbering FDI deep learning` |
| 全景片对照 | `panoramic radiograph tooth numbering deep learning CNN detection enumeration`;`Dental enumeration multiple treatment detection panoramic` |
| 缺牙检测 | `tooth agenesis hypodontia detection panoramic radiograph deep learning`;`missing tooth detection CBCT deep learning segmentation absent tooth socket alveolar`;`congenitally missing teeth hypodontia CNN panoramic children`;`third molar agenesis deep learning panoramic` |
| 阻生牙 | `impacted tooth detection CBCT deep learning canine unerupted` |
| 牙弓/序列 | `dental arch curve reconstruction CBCT automatic detection arch form deep learning`;`"tooth numbering" graph convolutional network intraoral scan 3D mesh` |
| FOV 受限 | `small FOV limited field of view CBCT tooth identification localization AI`;`Field-of-View Extension in Dental Cone-Beam CT` |
| 不确定性 | `uncertainty estimation dental tooth segmentation deep learning confidence arxiv`;`Bayrakdar deep learning dental implant planning CBCT missing teeth detection`;`Ezhov clinically applicable artificial intelligence dental diagnosis CBCT`;`Gerhardt automated detection labelling teeth missing teeth partial edentulism CBCT` |

### 1.3 收录标准
- 2018-2026 年发表(个别 2018 前的经典几何方法仅作背景)。
- 有实质方法内容(检测/分割/编号/缺牙判断),而非纯观点综述。
- 每篇记录:标题、年份、venue、方法要点、输入模态、是否三维、是否真正做缺牙判断、智齿覆盖、代码开源、链接。

### 1.4 核实方式
- 对关键论文(ToothFairy 系列、ToothSeg、Cui 2022、Park 2022、Zhou 2025、Kim 2024、Schaub 2026、Jang 2021、Sadr 2023、Yüksel 2021)直接抓取了摘要/全文/GitHub/Zenodo 页面并逐项核对。
- ScienceDirect/Nature 部分页面被重定向/反爬拦截,改用 PubMed/PMC/ResearchGate/Semantic Scholar 等可访问镜像;这类条目在备注注明。

---

## 2. 核心结论(TL;DR)

1. **"CBCT 牙齿实例分割 + FDI 编号"已高度成熟**:多中心大数据(Dice 92-94%)、开源代码(nnU-Net 系)均已具备(Cui 2022 Nat Commun;ToothSeg 2025 JBHI;ToothFairy2/3 挑战)。RE.0 不需要重造这一层,可直接复用/微调。
2. **"缺牙区/无牙区检测"有初步方案但不成体系**:CBCT 上 Gerhardt 2022(缺牙标记 99% 准确率)与 Bayrakdar 2021(约 95.3%)报告了很高精度,但数据规模小(75-300 例量级)、单中心、无公开基准;全景片上 Park 2022 的缺牙区域检测 mAP@0.5 仅 59.09%,说明该任务的泛化难度显著高于分割。
3. **文献中不存在与 RE.0 七态输出对应的完整方案**:没有任何论文输出 PRESENT/MISSING/SUSPECTED_MISSING/UNDETERMINED/OUT_OF_SCAN/IMPACTED_OR_UNERUPTED/UNSUPPORTED 的 FDI 牙位级状态机;"缺牙 vs 漏检 vs 阻生 vs 视野外"的判别逻辑在各文献中是**分散的子问题**,从未被统一建模。
4. **编号类论文普遍回避缺牙样本**:Sadr 2023 显式排除缺牙/阻生/多生牙图像;Yüksel 2021 排除 12 岁以下混合牙列;Park 2022 排除第三磨牙。即"存在牙编号"与"缺牙推断"在文献里是两个割裂的任务。
5. ** ToothFairy 系列是当前最可复用的 CBCT 公开数据底座**(443→530→582 例,42→77 结构),TF2 专门标注了 crowns/bridges/implants(可用于区分"修复体替代"与"真缺牙"),但**没有任何一版包含缺牙状态(MISSING/先天缺牙)标签**——缺牙标签必须自建或合成生成。
6. **阻生/未萌出检测是独立研究线**(阻生尖牙/第三磨牙,全景+CBCT 均有),未见与缺牙识别融合为统一状态机的先例。
7. **limited FOV 场景没有牙位级解决方案**:现有工作是图像域 FOV 扩展(INR+扩散模型,2026 arXiv),而非"在 FOV 外的 FDI 牙位推断";RE.0 的 OUT_OF_SCAN 态需自研(牙弓投影 + 差集 + 对称性先验)。
8. **不确定性/质量评估**(2026 年才出现在牙科 3D 分割)尚停留在 IOS 网格分割,未用于缺牙-漏检验证 → RE.0 的 UNDETERMINED 态没有文献现成方案,属差异化创新点。

---

## 3. 文献明细表

### 3.1 CBCT 三维牙齿检测 / 实例分割 / FDI 编号

| # | 标题 | 年份 | Venue | 方法要点 | 模态 | 三维 | 做缺牙判断? | 智齿 | 代码 | 链接 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | ToothNet: Automatic Tooth Instance Segmentation and Identification from Cone Beam CT | 2019 | CVPR 2019 | 首个 CBCT 端到端牙齿实例分割+识别网络;基于距离/位置推理 FDI 编号 | CBCT | 是 | 间接(编号仅覆盖已存在牙) | 未明确 | 未开源(未核实) | [CVF PDF](https://openaccess.thecvf.com/content_CVPR_2019/papers/Cui_ToothNet_Automatic_Tooth_Instance_Segmentation_and_Identification_From_Cone_Beam_CVPR_2019_paper.pdf) |
| 2 | A fully automatic AI system for tooth and alveolar bone segmentation from cone-beam CT images | 2022 | Nature Communications 13:2096 | V-Net ROI 定位 + 形态学引导两级网络(骨架/质心聚类分离牙齿) + 多任务逐牙分割并输出 FDI 类别;牙槽骨第二分支;4938 例 CBCT(15 中心,含缺牙/金属伪影病例);内测牙 Dice 94.1%、外测 92.54% | CBCT | 是 | 间接(含缺牙病例训练,但不输出缺牙状态;错误案例即"漏检缺牙被误诊为残根") | 覆盖全牙列(1-32 无专门分析) | 部分(Baidu Pan 学术用 + 50 例 CBCT 公开) | [DOI](https://www.nature.com/articles/s41467-022-29637-2) |
| 3 | A fully automated method for 3D individual tooth identification and segmentation in dental CBCT | 2021(arXiv)/2022 | IEEE TPAMI(arXiv:2102.06060) | 2.5D 路线:CBCT 沿参考曲线投影成上/下颌全景图 → 2D 检测+识别 → 3D 宽/紧 ROI → 3D 分割;识别 F1 93.35%,分割 Dice 94.79% | CBCT | 是(2.5D) | 否 | 未明确 | 未开源 | [arXiv](https://arxiv.org/abs/2102.06060) |
| 4 | ToothSeg: Robust Tooth Instance Segmentation and Numbering in CBCT using Deep Learning and Self-Correction | 2025 | IEEE JBHI, DOI 10.1109/JBHI.2025.3650444 | nnU-Net v2 双分支(语义分支逐牙类别 + 实例分支 border-core),最小代价匹配把实例对齐到 FDI 标签(self-correction);在 ToothFairy2 上评估;Apache-2.0 开源+Zenodo 权重 | CBCT | 是 | 否(编号鲁棒化,不输出缺牙;但其"实例→FDI 标签匹配"机制天然给出"该牙位无实例"信号,可作为缺牙推断基座) | 覆盖 ToothFairy2 牙列(含 8) | **是**(GitHub + 权重) | [GitHub](https://github.com/MIC-DKFZ/ToothSeg) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/41477803) · [Zenodo](https://zenodo.org/records/14893540) |
| 5 | A deep learning framework for automated dental segmentation and diagnostic report generation from cone-beam computed tomography | 2025 | Head & Face Medicine 21:80, DOI 10.1186/s13005-025-00555-0 | nnU-Netv2+3D TransUNet 逐牙分割(通用编号 1-32)+ 3D DenseNet169 七类牙体状态分类(龋/楔缺/充填等)→ 结构化诊断报告;450 例;分割 DSC 0.9409 | CBCT | 是 | 部分(牙体病分类,非缺牙;错误案例:缺牙 #4 漏检并被误判残根) | 覆盖 1-32,第三磨牙 DSC 略低 | 否(承诺部分数据上 Kaggle) | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12661820) |
| 6 | Artificial intelligence system for automatic tooth detection and numbering in the mixed dentition in CBCT | 2025 | Eur J Paediatr Dent 26(2), PMID 40008830 | 首个面向儿童混合牙列的 CBCT 3D 自动牙检测+FDI 编号系统评测 | CBCT | 是 | 否 | — | 未开源 | [PubMed](https://pubmed.ncbi.nlm.nih.gov/40008830) · [期刊页](https://journals.aboutscience.eu/index.php/EJPD/article/view/4125) |
| 7 | Localization and Classification of Teeth in Cone Beam CT / Dental pathology detection in 3D cone-beam CT | 2019 / 2018 | ZIB 报告 / arXiv:1810.10309 | 早期 CBCT 牙齿 bbox 定位 + FDI 位置/类型分类的深度学习尝试 | CBCT | 是 | 否 | — | 未核实 | [ZIB](https://opus4.kobv.de/opus4-zib/frontdoor/index/index/docId/7434) · [arXiv](https://arxiv.org/abs/1810.10309) |
| 8 | OralSeg: open deep learning framework for tooth instance segmentation (CBCT) | 2025 | Clinical Oral Investigations, DOI 10.1007/s00784-025-06578-w(推断) | 开源 CBCT 牙齿实例分割框架 | CBCT | 是 | 否 | — | 是(声称开源) | [Springer](https://link.springer.com/article/10.1007/s00784-025-06578-w) |
| 9 | Clinically applicable artificial intelligence system for dental diagnosis with CBCT | 2021 | Scientific Reports, DOI 10.1038/s41598-021-94093-9 | 商业级系统(Diagnocat 系)评测:自动牙齿检测/编号 + 多病变检测 + 自动牙图(chart)生成;使 CBCT 阅片时间缩短 6.78%,提升医生敏感性/特异性 | CBCT | 是 | 否(病变成分,缺牙经由牙图间接呈现) | 覆盖 | 未开源 | [Nature](https://www.nature.com/articles/s41598-021-94093-9) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/34294759) |

### 3.2 ToothFairy 系列挑战/数据集(及 3DTeethLand、STS)

| # | 名称 | 年份 | Venue | 内容要点 | 模态 | 三维 | 做缺牙判断? | 智齿 | 代码/数据 | 链接 |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | ToothFairy: A Cone-Beam CT Segmentation Challenge(MICCAI 2023) | 2023 | MICCAI 2023 挑战 + Zenodo 记录 | Task1 下牙槽神经(IAN)体素分割;Task2 牙齿分割+标志点检测;443 例公开 CBCT(CC BY-NC-ND) | CBCT | 是 | 否 | 牙列标注见挑战页(未核实是否含 8) | 数据公开 | [Zenodo DOI 10.5281/zenodo.7835324](https://zenodo.org/records/7835324) · [挑战站](https://toothfairychallenges.github.io) · [数据集](https://ditto.ing.unimore.it/toothfairy) |
| 11 | ToothFairy2 challenge: Multi-Structure Segmentation in CBCT(MICCAI 2024;成果论文 MedIA) | 2024/2026 | MICCAI 2024 挑战;Medical Image Analysis(article 104095, 2026 年刊) | 530 例全标注 CBCT,42 结构:**牙、冠/桥/种植体、IAN、颌骨**等;长期基准;LNCS 汇编 | CBCT | 是 | 否(无缺牙标签;但冠/桥/种植标注可支持"修复体替代"区分) | 覆盖 | 数据公开(challenge 站) | [挑战站](https://toothfairy2.grand-challenge.org/dataset) · [Semantic Scholar](https://www.semanticscholar.org/paper/6e94774871499e1eda4c1225662f3bb4a281666b) · [LNCS 书](https://link.springer.com/book/10.1007/978-3-031-88977-6) |
| 12 | ToothFairy3: Scaling CBCT Maxillofacial Segmentation to 77 Structures(U-Mamba2) | 2026 | MICCAI 2026(LNCS 16883,暂定收录) | TF2 扩展 102 例 → 共 582 例、77 类(含 32 个逐牙髓腔类 → 全牙列含智齿);40,000+ 标注对象;50 例隐藏测试防泄漏;U-Mamba2(瓶颈 Mamba2 块)最优均值 Dice/HD95 | CBCT | 是 | 否 | **覆盖 32 颗牙髓腔 → 含 18/28/38/48** | 代码开源([U-Mamba2](https://github.com/zhiqin1998/U-Mamba2));数据 [TF3](https://ditto.ing.unimore.it/toothfairy3/) | [论文页](https://papers.miccai.org/miccai-2026/1066-Paper0853.html) |
| 13 | 3DTeethLand: Detecting Dental Landmarks from Intraoral 3D Scans(及前身 3DTeethSeg22) | 2024/2025 | MICCAI 2024 挑战;arXiv:2512.08323 | 340 例口内扫描(IOS)牙齿标志点检测基准;前身 3DTeethSeg22 为 IOS 牙齿分割+标签 | IOS | 是(网格) | 否 | — | 数据公开(Zenodo) | [arXiv](https://arxiv.org/abs/2512.08323) · [Teeth3DS](https://crns-smartvision.github.io/teeth3ds) |
| 14 | STS Challenge(MICCAI 2024,半监督牙齿分割) | 2024 | MICCAI 2024 挑战(LNCS 汇编)/期刊 | 全景+CBCT 混合半监督牙齿分割基准 | 全景+CBCT | 混合 | 否 | — | 见挑战页 | [MICCAI 挑战页](https://conferences.miccai.org/2024/en/challenges.asp) |

### 3.3 全景片牙齿编号与缺牙检测(对照组)

| # | 标题 | 年份 | Venue | 方法要点 | 模态 | 三维 | 做缺牙判断? | 智齿 | 代码 | 链接 |
|---|---|---|---|---|---|---|---|---|---|---|
| 15 | Tooth detection and numbering in panoramic radiographs using CNNs | 2019 | Dentomaxillofacial Radiology 48:20180051, DOI 10.1259/dmfr.20180051 | Faster R-CNN 牙检测 + 编号子网络;全景编号开创性工作(被引 600+) | 全景 | 否 | 否 | 含(未细分) | 否 | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC6592580) |
| 16 | DENTECT: Dental enumeration and multiple treatment detection on panoramic X-rays | 2021 | Scientific Reports 11:12342, DOI 10.1038/s41598-021-90386-1 | 三级级联:象限语义分割 → YOLO FDI 编号(旋转归一)AP 89.4% + YOLO 治疗检测(拔牙/根管/充填等)AP 59.0%,IoU 合并;1005 例;**排除 <12 岁(混合牙列)** | 全景 | 否 | 部分(拔牙治疗检测≈历史缺牙;非缺牙状态判定) | 含 | 否 | [Nature](https://www.nature.com/articles/s41598-021-90386-1) |
| 17 | Deep learning for tooth identification and enumeration in panoramic radiographs | 2023 | Dental Research Journal 20:116(PMC10758389) | 两步 Faster R-CNN(象限检测→象限内 1-8 编号,左右翻转+规则后处理);AP50 编号 95-96%;**显式排除缺失/阻生/多生/种植/无牙颌图像** | 全景 | 否 | 否(排除缺牙样本) | 排除 | 否 | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10758389) |
| 18 | Deep instance segmentation of teeth in panoramic X-ray images(Jader et al.) | 2018 | SIBGRAPI 2018 | Mask R-CNN 全景牙齿实例分割;发布 UFBA_UESC_DENTAL_IMAGES_DEEP 公开数据集(后成为缺牙/编号研究通用底座) | 全景 | 否 | 否 | 排除(28 牙) | 数据公开(GitHub) | 见 [Park 2022 引用 33](https://www.mdpi.com/2076-3417/12/3/1595) |

### 3.4 CBCT/全景缺牙区检测与先天缺牙分类(直接相关核心)

| # | 标题 | 年份 | Venue | 方法要点 | 模态 | 三维 | 做缺牙判断? | 智齿 | 代码 | 链接 |
|---|---|---|---|---|---|---|---|---|---|---|
| 19 | Automated detection and labelling of teeth and small edentulous regions on CBCT using CNNs(Gerhardt et al.) | 2022 | Journal of Dentistry(PMID 35461974;DOI 10.1016/j.jdent.2022.04.003,推断) | CNN 检测+标记已存在牙与小范围无牙区;报告牙检测/标记 99.7%、缺牙检测 99% 准确率;全牙列+部分无牙颌 | CBCT | 是 | **是(缺牙区域检测与标记)** | 未明确 | 否(商业背景,Dr.Ceph/云) | [PubMed](https://pubmed.ncbi.nlm.nih.gov/35461974) · [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S0300571222001956) |
| 20 | A deep learning approach for dental implant planning in CBCT images(Bayrakdar et al.) | 2021 | BMC Medical Imaging(PMC8132372) | U-Net 系列分割牙、颌骨、下颌管、上颌窦 + **缺牙区**;75 例评测,缺牙检出约 95.3%;明确指出"缺牙区预测依赖邻牙位置/倾斜/排列信息,**连续缺牙时会不准**" | CBCT | 是 | **是(缺牙区检测,种植规划)** | 未明确 | 否 | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC8132372) |
| 21 | Deep Learning Based Detection of Missing Tooth Regions for Dental Implant Planning(Park et al.) | 2022 | Applied Sciences 12:1595, DOI 10.3390/app12031595 | 两级:Mask R-CNN 28 牙实例分割(mAP 92.14)→ Faster R-CNN 从牙掩膜图检测缺牙区 bbox+FDI 编号(mAP@0.5 仅 59.09;@0.5:0.95 仅 20.40);**合成监督:从 170 个全牙列掩膜随机删牙生成 37,323 张缺牙样本**;107 例真缺牙测试;第二磨牙缺牙最差(末端无邻牙引导) | 全景 | 否 | **是(多缺牙区同时检测+FDI 位置)** | **显式排除第三磨牙** | 否(数据按需申请) | [MDPI](https://www.mdpi.com/2076-3417/12/3/1595) |
| 22 | Deep learning-based 3D bone segmentation of missing tooth regions(Al-Asali et al.) | 2024 | Scientific Reports, DOI 10.1038/s41598-024-64609-0 | U-Net 3D 分割 CBCT 中**缺牙区骨**并预测种植位;证明"缺牙区的骨形态证据"可被分割利用 | CBCT | 是 | 是(骨区而非牙位状态) | — | 未核实 | [Nature](https://www.nature.com/articles/s41598-024-64609-0) |
| 23 | Classification of presence of missing teeth in each quadrant using DL on panoramic radiographs of pediatric patients(Kim et al.) | 2024 | J Clin Pediatr Dent 48(3):76-85, DOI 10.22514/jocpd.2024.062 | 儿童全景四象限二分类"有无缺牙";806 例(3224 象限);敏感性 0.635/特异度 0.814/Acc 0.738;Grad-CAM;**象限级而非 FDI 牙位级**;磨牙最差 | 全景(儿牙) | 否 | 是(弱形态:象限级) | — | 否 | [JCPD](https://www.jocpd.com/articles/10.22514/jocpd.2024.062) |
| 24 | Assessment of using transfer learning with different classifiers for hypodontia detection(Uyar et al.) | 2025 | PMC11734474 | 迁移学习分类器做儿童全景先天缺牙(hypodontia)判别 | 全景(儿牙) | 否 | 是(先天缺牙判别) | — | 未核实 | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC11734474) |
| 25 | Deep learning-based detection of missing teeth on panoramic radiographs for prosthodontic treatment planning(Kuşçu et al.) | — | (会议/期刊页,avesis 条目) | 分割模型判断牙存在/缺失,支持修复规划 | 全景 | 否 | 是 | — | 未核实 | [条目页](https://avesis.bozok.edu.tr/yayin/552e279e-d7de-4454-a7bc-16a9947ab3fd/deep-learningbased-detection-of-missing-teeth-on-panoramic-radiographs-for-prosthodontic-treatment-planning) |

### 3.5 阻生/未萌出牙检测(与缺牙区分相关)

| # | 标题 | 年份 | Venue | 方法要点 | 模态 | 三维 | 做缺牙判断? | 智齿 | 代码 | 链接 |
|---|---|---|---|---|---|---|---|---|---|---|
| 26 | Deep learning-based 3D automatic segmentation of impacted canine(Ünal) | 2025 | (PMC12723826,期刊未核实) | 159 例 CBCT、173 颗阻生尖牙的 3D 自动分割 | CBCT | 是 | 否(阻生定位/分割) | — | 未核实 | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12723826) |
| 27 | Diagnostic accuracy comparative study: AI for impacted maxillary canines(Helal) | 2026 | Children 13(4):507(MDPI) | AI 框架自动检测/定位/分类阻生上颌尖牙,与 CBCT 诊断对比 | CBCT | 是 | 否 | — | 未核实 | [MDPI](https://www.mdpi.com/2227-9067/13/4/507) |
| 28 | Hierarchical deep learning approach for diagnosing impacted maxillary incisors(Pirayesh et al.) | 2024 | (PMC11344340,期刊未核实) | CBCT 分级诊断阻生/低位上颌切牙(CIRR) | CBCT | 是 | 否 | — | 未核实 | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC11344340) |
| 29 | Canine impaction classification from panoramic dental radiographs(Aljabri et al.) | 2022 | (S2352914822000673,期刊未核实) | DenseNet-121/VGG-16/Inception-V3 等分类阻生尖牙类型(被引 80+) | 全景 | 否 | 否 | — | 否 | [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S2352914822000673) |
| 30 | Fully automated DL framework for detection and classification of impacted mandibular third molars(Veerabhadrappa et al.) | 2025 | JoMOS | 第三磨牙阻生检出+分类 | 全景 | 否 | 否 | **仅 8(第三磨牙)** | 未核实 | [JoMOS](https://www.jomos.org/articles/mbcb/full_html/2025/01/mbcb240248/mbcb240248.html) |

### 3.6 牙弓曲线重建 / 序列与图建模 / 解剖先验

| # | 标题 | 年份 | Venue | 方法要点 | 模态 | 三维 | 做缺牙判断? | 智齿 | 代码 | 链接 |
|---|---|---|---|---|---|---|---|---|---|---|
| 31 | Automatic analysis algorithm for acquiring standard dental arch shape(Hwang et al.) | 2018 | Scientific Reports, DOI 10.1038/s41598-018-31869-6 | 3D CBCT 牙弓形状标准提取算法(几何路线) | CBCT | 是 | 间接(可用于缺牙位推断的先验) | — | 否 | [Nature](https://www.nature.com/articles/s41598-018-31869-6) |
| 32 | Evaluation of digital dental models with missing teeth: modified cubic B-spline arch form(Bae et al.) | 2021 | Computerized Medical Imaging and Graphics(PII S0010482521000500,DOI 未核实) | **专门针对含缺牙病例**的改进三次 B 样条牙弓拟合(平滑填充缺牙间隙)→ 可反推缺牙位置 | CBCT 数字模型 | 是 | 是(缺牙下牙弓重建,位置推断) | — | 否 | [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0010482521000500) |
| 33 | Detection of jaw orthogonal plane and dental arch curve(Jiang et al.) | 2025 | (PubMed 40366741,期刊未核实;另见 OpenReview bTdvmasZ54《3D Dental Arch Curve Detection from CBCT》) | 从 CBCT 检测颌正交平面与牙弓曲线,曲线居于颌/牙中部 | CBCT | 是 | 间接 | — | 未核实 | [PubMed](https://pubmed.ncbi.nlm.nih.gov/40366741) · [OpenReview](https://openreview.net/forum?id=bTdvmasZ54) |
| 34 | DeAPIR: dental arch-guided panoramic image reconstruction(Fawad et al.) | 2023 | Applied Sciences 13(22):12365(DOI 10.3390/app132212365,推断) | 形态学提取 CBCT 牙弓曲线引导全景重建 | CBCT | 是(2.5D 输出) | 间接 | — | 未核实 | [MDPI](https://www.mdpi.com/2076-3417/13/22/12365) |
| 35 | 3D tooth segmentation and labeling using deep convolutional neural networks(Xu, Liu, Zheng) | 2018/2019 | IEEE TVCG 25(5):2336-2348, DOI 10.1109/TVCG.2018.2839685 | 数字牙模型(网格)牙齿分割+标签;序列/拓扑先验 | IOS/数字模型 | 是 | 否 | — | 未核实 | (DOI 见 [Yüksel 引文](https://www.nature.com/articles/s41598-021-90386-1)) |
| 36 | Dual-channel graph neural network for dental 3D point cloud segmentation(Guo et al.) | 2026 | Scientific Reports(s41598-026-63571-3) | 双通道 GNN 口扫点云牙齿实例分割(图建模路线) | IOS | 是 | 否 | — | 未核实 | [Nature](https://www.nature.com/articles/s41598-026-63571-3_reference.pdf) |
| 37 | A Comprehensive AI Framework for Dental Charting(Kabir et al.) | 2022 | (UTHealth 机构库,venue 未核实) | 全景+口内像统一牙位编号框架(charting) | 全景+口内 | 否 | 间接 | — | 未核实 | [DigitalCommons](https://digitalcommons.library.tmc.edu/cgi/viewcontent.cgi?article=1461&context=uthshis_docs) |

### 3.7 FOV 受限与视野外推断

| # | 标题 | 年份 | Venue | 方法要点 | 模态 | 三维 | 做缺牙判断? | 链接 |
|---|---|---|---|---|---|---|---|---|
| 38 | Field-of-View Extension in Dental CBCT via Implicit Neural Representations and Diffusion Refinement(Schaub et al., Basel) | 2026 | arXiv:2609.28110 | 小 FOV 临床动机(剂量/探测器);INR 外推投影→OS-SART 重建→扩散细化;MMDental 403 例;**图像域补全,不做牙位识别**;代码公开 | CBCT | 是 | 否(但为"FOV 外结构推断"提供图像级技术储备) | [arXiv](https://arxiv.org/html/2609.28110v1) |
| 39 | Optimization of the size and location of FOVs for CBCT | 2025 | (PMC12144699) | 最小 FOV 选择与定位原则(临床背景:FOV 受限是常态) | CBCT | 是 | 否 | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12144699) |

### 3.8 不确定性建模 / 质量评估 / 综述

| # | 标题 | 年份 | Venue | 方法要点 | 链接 |
|---|---|---|---|---|---|
| 40 | Assessment of uncertainty estimation and distillation for reliable 3D dental mesh segmentation in orthodontics | 2026 | Scientific Reports(s41598-026-73371-4) | 系统评测 IOS 牙齿分割的不确定性估计方法(条目链接核实,内容未细读,未核实) | [Nature](https://www.nature.com/articles/s41598-026-73371-4) |
| 41 | HUS-QA: Heuristic Unsupervised Quality Assessment of dental segmentations | 2026 | arXiv:2610.40587 | 无 GT 分割质量评估,捕捉过度自信错误(内容未细读,未核实) | [arXiv](https://arxiv.org/html/2610.40587v1) |
| 42 | Evolution of deep learning tooth segmentation from CT/CBCT: a review(Kot et al.) | 2025 | BMC Oral Health, DOI 10.1186/s12903-025-05984-6 | CT/CBCT 牙齿分割 DL 演进综述 | [Springer](https://link.springer.com/article/10.1186/s12903-025-05984-6) |
| 43 | Deep learning for tooth detection and segmentation: a systematic review | 2025 | (PMC12312236) | 牙齿检测/分割系统综述(含 95%CI 报告) | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12312236) |
| 44 | The Application of Deep Learning on CBCT in Dentistry(review) | 2023 | (PMC10296994) | CBCT DL 应用综述(牙齿分割/分类/病变) | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10296994) |

---

## 4. 按技术路线分组小结

### R1 传统几何 / 形态学 / 投影重建(牙弓曲线)
代表:Hwang 2018(#31)、Bae 2021(#32)、Jiang 2025(#33)、DeAPIR 2023(#34)、Jang 2021 的 2.5D 投影(#3)。
- 贡献:牙弓曲线是"FDI 牙位序列"的天然坐标系;Bae 2021 证明**含缺牙时**可用 B 样条插值重建牙弓 → 这是"缺牙空间位置估计"最直接的几何先验;2.5D 投影(Jang)把 3D 问题降维,是工程上低成本的编号方案。
- 局限:无法区分"漏检 vs 真缺牙",对拥挤/扭转/术后颌骨鲁棒性差;现代文献已把几何法降级为后处理/先验模块。

### R2 3D 实例分割 + FDI 编号(端到端深度学习)
代表:ToothNet 2019(#1)、Cui 2022(#2)、ToothSeg 2025(#4)、Zhou 2025(#5)、OralSeg 2025(#8)、Ezhov 2021(#9)。
- 现状:CBCT 牙齿分割 Dice 92-94%,FDI 编号通过(a)逐实例分类头(Cui 2022)、(b)最小代价匹配(ToothSeg 的 self-correction)、(c)距离/序列规则(ToothNet/Jang)实现。Cui 2022 训练集**包含缺牙病例**,说明"缺牙输入下的编号鲁棒性"已被当作工程问题处理。
- 关键缺口:这些方法只输出"已存在牙的 FDI";缺牙是隐式差集,没有置信度,也不区分缺牙原因;Zhou 2025 的错误案例(缺牙 #4 漏检被误判残根)直接证明纯分割差集会产出假 MISSING。

### R3 2D 检测 + 规则/序列编号(全景,对照路线)
代表:Tuzoff 2019(#15)、DENTECT 2021(#16)、Sadr 2023(#17)、Jader 2018(#18)。
- 现状:全景编号 AP≈89-96%;后处理普遍是**翻转+规则**(Sadr 用象限内 1-8 枚举校验)。
- 对 RE.0 的镜鉴:Sadr 2023 直接把缺牙/阻生/多生样本排除出评测——说明该社区默认"编号"与"缺牙判定"解耦,且缺牙下的序列一致性校验正是开放问题;DENTECT 的"拔牙治疗检测(AP 59.0)"与 Park 的"缺牙区检测(mAP 59.09)"同量级,提示**缺牙判定任务的固有难度约为编号任务的 60-70%**。

### R4 缺牙区域检测 / 先天缺牙分类(核心对标路线)
代表:Gerhardt 2022(#19)、Bayrakdar 2021(#20)、Park 2022(#21)、Al-Asali 2024(#22)、Kim 2024(#23)、Uyar 2025(#24)、Kuşçu(#25)。
- 三种子路线:
  1. **直接检测缺牙区 bbox**(Park:Faster R-CNN 于牙掩膜图;Bayrakdar:U-Net 分割缺牙区);Park 用"随机删牙"合成监督——这是文献中唯一规模化解决"缺牙标注稀缺"的办法,RE.0 可直接复用(在已有 14 类 U-Net 掩膜上合成删牙)。
  2. **相邻牙/排列信息推断**(Bayrakdar 明确说缺牙预测依赖邻牙位置、倾斜与排列,并承认连续缺牙失效)→ 对应 RE.0 的"牙位序列一致性"证据源。
  3. **象限/图像级先天缺牙分类**(Kim 2024 敏感性仅 0.635)→ 说明先天缺牙(尤其磨牙区)自动判别远未成熟。
- 性能口径警告:Gerhardt 99% 与 Bayrakdar 95.3% 均为小样本单中心自评,与 Park 全景 59.09 mAP 形成强烈反差;缺牙识别的"可复现公开基准"不存在。

### R5 图 / 序列 / 分配建模
代表:Xu TVCG 2018(#35)、Guo 2026 GNN(#36)、Kabir 2022(#37)、3DTeethLand(#13)、ToothSeg 的最小代价匹配(#4)。
- 现状:图建模主要在 IOS 点云/网格上做实例分割与编号;"把检测结果分配到 FDI 序列"的匹配框架(ToothSeg)是开源可复用的关键件。
- 缺口:图/序列模型用于"缺牙位填补推断"(类似完形填空)未见文献——这是 RE.0 可引用牙弓 B 样条(#32)+序列匹配(#4)自行组合的空白区。

### R6 阻生 / 未萌出牙识别
代表:Ünal 2025(#26)、Helal 2026(#27)、Pirayesh 2024(#28)、Aljabri 2022(#29)、Veerabhadrappa 2025(#30)。
- 现状:阻生尖牙/切牙/第三磨牙的检出、定位、分型均有专门工作(全景+CBCT),CBCT 上以分割/定位为主。
- 缺口:**没有任何工作把"阻生/未萌出"作为缺牙识别的一个输出状态**;RE.0 的 IMPACTED_OR_UNERUPTED 态需把阻生检测证据(牙冠存在但不在牙弓线内)与缺牙证据融合,属集成创新。

### R7 FOV 受限
代表:Schaub 2026(#38)、FOV 优化(#39)。
- 现状:临床小 FOV 常态化;现有技术是**图像域重建外推**(INR+扩散),可恢复 FOV 外大致解剖,但耗时 ~20 分钟且不做牙位识别。
- 缺口:无"FOV 外 FDI 牙位推断"文献;RE.0 的 OUT_OF_SCAN 需用"可见牙集 + 牙弓投影 + 差集 + 对称先验"规则法(相当于把 R1+R4 的先验用于边界推理),文献仅提供间接支持。

### R8 多证据融合 / 不确定性 / 质量评估
代表:不确定性评测 2026(#40)、HUS-QA 2026(#41)。
- 现状:2026 年刚出现牙科 3D 分割的不确定性系统评测(且在 IOS 网格),无监督质量评估可捕捉"过度自信的漏检"。
- 缺口:**"分割漏检 vs 真缺牙"的多证据融合判别在 CBCT 缺牙任务上完全空白**。可组合的证据源(文献各自验证过的):分割实例存在性(R2)、缺牙区骨形态(R4/Al-Asali)、邻牙排列一致性(R4/Bayrakdar)、牙弓插值拟合残差(R1/Bae)、阻生检测(R6)、FOV 几何(#38)。文献没有统一融合框架,但每个证据源单独都有出处——这是 RE.0 最清晰的差异化创新位。

---

## 5. RE.0 十个关键问题的文献侧回答

**Q1 现有研究是否已解决 CBCT 三维缺牙识别?**
部分解决、未闭环。牙齿分割+编号(底座)已解决(Dice>92%,开源);缺牙区检测有方案但小样本/无公开基准(#19/#20);**FDI 牙位级、多状态、带置信度的缺牙识别端到端方案无文献先例**。

**Q2 能否直接输出 FDI 级缺牙结果?**
"间接可以":编号网络给出已存在牙 FDI,差集即候选缺牙位(#2/#4)。但直接"输出缺牙 FDI bbox/状态"的全景路线精度低(mAP 59,#21),CBCT 上 Gerhardt/Bayrakdar 报告高精度但口径不可复现。结论:FDI 级缺牙输出可行,但必须叠加验证证据,不能裸用差集。

**Q3 如何区分缺牙 / 分割漏检 / 阻生 / 视野外?**
无统一文献方案。可提取的线索:(a) 合成删牙数据训练"缺牙态"感知(#21);(b) 邻牙排列一致性(#20);(c) 骨内证据(缺牙区骨可分割,#22);(d) 阻生牙独立检测(#26-28);(e) FOV 几何与图像外推(#38);(f) 无监督质量评估捕捉漏检(#41)。RE.0 应将其组成证据融合状态机——文献证明各证据源有效,但融合层属空白。

**Q4 骨内证据(牙槽嵴萎缩/骨桥/萌出通道)是否被使用?**
仅到"缺牙区骨分割"程度(#22,#20);没有人用骨嵴形态区分先天缺牙 vs 拔牙后 vs 未萌出。SUPECTED_MISSING(先天缺牙倾向)判定无文献支撑,需自建标签与证据。

**Q5 智齿(18/28/38/48)处理现状?**
主流编号/缺牙工作显式排除第三磨牙(#21 排除、#17 排除阻生、#16 排除混合牙列);覆盖全牙列的(Cui 2022、Zhou 2025、ToothFairy3 的 32 髓腔)报告第三磨牙 Dice 偏低。RE.0 现有 14 类不含智齿 → 将 8 号牙归 UNSUPPORTED 与文献主流一致;若要扩展,TF3 数据+U-Mamba2 代码是现成起点。

**Q6 修复体/种植体等混淆因素?**
ToothFairy2 专门标注 crowns/bridges/implants(#11)——这是区分"缺牙"与"牙被修复体替代"的最好公开资源;DENTECT 检测拔牙/根管史(#16);"缺牙区含种植体"在种植规划文献中是常规场景(#20/#22)。文献无联合推理,RE.0 需要在状态机里显式建模(如 MISSING + 假体证据)。

**Q7 limited FOV 下牙位判断?**
无牙位级文献。图像域 FOV 扩展(#38)可补全上下文但不实用(20 min);因此 OUT_OF_SCAN 态只能走规则路线:利用可见牙的 FDI + 牙弓投影 + 对称性 + 差集,把"扫描边界两侧的未知牙位"显式标为 OUT_OF_SCAN 而非 MISSING——这正与"Bayrakdar 承认邻牙推断在信息缺失处失效"(#20)一致。

**Q8 缺牙空间位置估计的成熟度?**
中等:缺牙区 bbox(#21)、缺牙区骨+种植位(#22/#20)、单牙位导板(#20 系列)均有;3D 牙弓插值给出缺牙间隙位置(Bae #32)。RE.0 的"估计缺牙空间位置"可站在这些工作上,但要从"种植规划语义"转为"缺牙分析语义"。

**Q9 公开数据集/基准是否支持缺牙标签?**
不支持。TF1/TF2/TF3 均无缺牙状态标签(#10-12);Park 全景缺牙数据不公开(#21);UFBA_UESC 只有实例分割(#18)。**缺牙(FDI 级 MISSING/原因)标签必须自建**,可用合成删牙(#21 方案)扩展训练,但评测集必须真实病例。

**Q10 儿童混合牙列、正畸拔牙、发育牙等混淆因素?**
混合牙列:CBCT 编号已有专门工作(#6)、全景缺牙分类弱(#23/#24);正畸拔牙/残根误判:Zhou 2025 错误案例暴露(#5);发育未萌与先天缺牙的区分:无文献。RE.0 若面向成人恒牙列(排除混合牙列或单独处理),与文献边界一致,风险可控。

---

## 6. 文献证据 → RE.0 七态输出映射

| RE.0 状态 | 文献支撑度 | 可引用依据 |
|---|---|---|
| PRESENT | 高 | 分割+编号成熟(#2/#4/#11);ToothSeg 开源可直接基线化 |
| MISSING | 中 | 缺牙区检测有方案(#19/#20/#21),CBCT 高精度报告不可复现,需自建评测 |
| SUSPECTED_MISSING | 低 | 先天缺牙分类仅象限级且敏感性 0.635(#23/#24);骨形态证据未用于该判定(#22 仅分割) |
| UNDETERMINED | 低(空白) | 不确定性/质量评估刚出现且在 IOS(#40/#41);需自研阈值与证据门控 |
| OUT_OF_SCAN | 低(空白) | 图像域 FOV 扩展(#38)+ FOV 临床常态(#39);牙位级推断需规则自研 |
| IMPACTED_OR_UNERUPTED | 中 | 阻生检测独立成熟(#26-30);与缺牙态融合属集成创新 |
| UNSUPPORTED | 高 | 主流文献默认排除智齿/混合牙列(#17/#21);RE.0 的 14 类范围与此一致 |

---

## 7. 对 RE.0 研发的可执行建议(来自文献)

1. **底座复用**:以 ToothSeg(#4,Apache-2.0,nnU-Net v2,ToothFairy2 数据)或 TF3 U-Mamba2(#12)作 32 牙实例分割+编号基线;RE.0 现有 14 类 U-Net 可继续服务交互,缺牙分析建议挂在独立编号模型上。
2. **缺牙监督合成**:按 Park(#21)方案在真实掩膜上随机删牙合成 MISSING 训练样本,真缺牙病例留作纯测试集。
3. **证据融合状态机**(文献空白,即创新点):实例存在性 → 骨区证据(#22)→ 邻牙序列一致性(#20)→ 牙弓插值残差(#32)→ 阻生分支(#26-28)→ FOV 几何(#38);输出每牙位状态+置信度,低置信进入 UNDETERMINED。
4. **编号自校正**:复用 ToothSeg 最小代价匹配(#4)吸收分割噪声,天然产出"期望 FDI 集合的缺位清单"。
5. **评测**:自建 ~100-300 例多中心七态标注 CBCT 测试集(参照 TF3 隐藏测试集机制),上报每 FDI 牙位混淆矩阵;重点测第二磨牙远中/连续缺牙(文献明确的两处失效点,#20/#21)。
6. **智齿策略**:维持 UNSUPPORTED(与主流一致);扩展路径预留 TF3 数据。

---

## 8. 完整参考链接清单(按正文编号)

1. ToothNet CVPR 2019: https://openaccess.thecvf.com/content_CVPR_2019/papers/Cui_ToothNet_Automatic_Tooth_Instance_Segmentation_and_Identification_From_Cone_Beam_CVPR_2019_paper.pdf
2. Cui 2022 Nat Commun: https://www.nature.com/articles/s41467-022-29637-2
3. Jang 2021 arXiv(TPAMI): https://arxiv.org/abs/2102.06060
4. ToothSeg JBHI 2025: https://github.com/MIC-DKFZ/ToothSeg · https://zenodo.org/records/14893540 · https://pubmed.ncbi.nlm.nih.gov/41477803
5. Zhou 2025 Head Face Med: https://pmc.ncbi.nlm.nih.gov/articles/PMC12661820
6. Ozudogru 2025 EJPD: https://pubmed.ncbi.nlm.nih.gov/40008830 · https://journals.aboutscience.eu/index.php/EJPD/article/view/4125
7. Neumann 2019 ZIB: https://opus4.kobv.de/opus4-zib/frontdoor/index/index/docId/7434 · arXiv 1810.10309: https://arxiv.org/abs/1810.10309
8. OralSeg 2025: https://link.springer.com/article/10.1007/s00784-025-06578-w
9. Ezhov 2021 Sci Rep: https://www.nature.com/articles/s41598-021-94093-9
10. ToothFairy 2023: https://zenodo.org/records/7835324 · https://toothfairychallenges.github.io · https://ditto.ing.unimore.it/toothfairy
11. ToothFairy2 2024/2026: https://toothfairy2.grand-challenge.org/dataset · https://www.semanticscholar.org/paper/6e94774871499e1eda4c1225662f3bb4a281666b · LNCS: https://link.springer.com/book/10.1007/978-3-031-88977-6
12. ToothFairy3 / U-Mamba2 2026: https://papers.miccai.org/miccai-2026/1066-Paper0853.html · https://github.com/zhiqin1998/U-Mamba2 · https://ditto.ing.unimore.it/toothfairy3/
13. 3DTeethLand: https://arxiv.org/abs/2512.08323 · https://crns-smartvision.github.io/teeth3ds
14. STS 2024: https://conferences.miccai.org/2024/en/challenges.asp
15. Tuzoff 2019 DMFR: https://pmc.ncbi.nlm.nih.gov/articles/PMC6592580
16. DENTECT 2021 Sci Rep: https://www.nature.com/articles/s41598-021-90386-1
17. Sadr 2023 Dent Res J: https://pmc.ncbi.nlm.nih.gov/articles/PMC10758389
18. Jader 2018 SIBGRAPI: 见 #21 参考文献
19. Gerhardt 2022 J Dent: https://pubmed.ncbi.nlm.nih.gov/35461974 · https://www.sciencedirect.com/science/article/pii/S0300571222001956
20. Bayrakdar 2021 BMC Med Imaging: https://pmc.ncbi.nlm.nih.gov/articles/PMC8132372
21. Park 2022 Appl Sci: https://www.mdpi.com/2076-3417/12/3/1595
22. Al-Asali 2024 Sci Rep: https://www.nature.com/articles/s41598-024-64609-0
23. Kim 2024 JCPD: https://www.jocpd.com/articles/10.22514/jocpd.2024.062
24. Uyar 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC11734474
25. Kuşçu(未核实): https://avesis.bozok.edu.tr/yayin/552e279e-d7de-4454-a7bc-16a9947ab3fd/deep-learningbased-detection-of-missing-teeth-on-panoramic-radiographs-for-prosthodontic-treatment-planning
26. Ünal 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12723826
27. Helal 2026: https://www.mdpi.com/2227-9067/13/4/507
28. Pirayesh 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11344340
29. Aljabri 2022: https://www.sciencedirect.com/science/article/pii/S2352914822000673
30. Veerabhadrappa 2025: https://www.jomos.org/articles/mbcb/full_html/2025/01/mbcb240248/mbcb240248.html
31. Hwang 2018 Sci Rep: https://www.nature.com/articles/s41598-018-31869-6
32. Bae 2021 CMIG: https://www.sciencedirect.com/science/article/abs/pii/S0010482521000500
33. Jiang 2025: https://pubmed.ncbi.nlm.nih.gov/40366741 · https://openreview.net/forum?id=bTdvmasZ54
34. DeAPIR 2023: https://www.mdpi.com/2076-3417/13/22/12365
35. Xu TVCG 2018: DOI 10.1109/TVCG.2018.2839685(见 #16 引文)
36. Guo 2026 GNN: https://www.nature.com/articles/s41598-026-63571-3_reference.pdf
37. Kabir 2022: https://digitalcommons.library.tmc.edu/cgi/viewcontent.cgi?article=1461&context=uthshis_docs
38. Schaub 2026 FOV extension: https://arxiv.org/html/2609.28110v1
39. FOV 优化 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12144699
40. 不确定性 2026: https://www.nature.com/articles/s41598-026-73371-4
41. HUS-QA 2026: https://arxiv.org/html/2610.40587v1
42. Kot 2025 综述: https://link.springer.com/article/10.1186/s12903-025-05984-6
43. 系统综述 2025: https://pmc.ncbi.nlm.nih.gov/articles/PMC12312236
44. CBCT DL 综述 2023: https://pmc.ncbi.nlm.nih.gov/articles/PMC10296994

---

## 9. 未核实项与风险提示

- **未核实(仅链接可达,未读原文)**:#8 OralSeg 细节、#25 Kuşçu、#26/#28 期刊名、#29 期刊名、#31 之外 #32/#34 的 DOI、#33 期刊名、#36 内容、#37 venue、#40/#41 内容。
- **DOI 推断项**:Gerhardt 2022(10.1016/j.jdent.2022.04.003,由 PII 推断)、Helal 2026(10.3390/children13040507,由 URL 推断)、DeAPIR(10.3390/app132212365)、OralSeg(10.1007/s00784-025-06578-w)。
- **口径风险**:Gerhardt 99%/Bayrakdar 95.3% 为小样本自评,不能外推为产品精度;Park 的 59.09 mAP 是全景、含修复体/矫治器干扰下的下界口径,CBCT 3D 下大概率更高但无公开数字。
- ** toothfairy3 论文状态**:MICCAI 2026 暂定收录(LNCS 16883),正式 DOI 未出。
- 本文件不修改仓库任何其他内容;后续若需补充检索(如 2026 年新缺牙论文),在本目录追加 02_xxx 文件即可。
