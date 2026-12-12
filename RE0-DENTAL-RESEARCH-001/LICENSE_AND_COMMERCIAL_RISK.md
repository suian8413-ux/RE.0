# LICENSE_AND_COMMERCIAL_RISK.md — 代码、模型、数据集及商业授权审计

> 日期:2026-11-28 · 方法:GitHub LICENSE 文件/Zenodo/HF 记录/官网原文直读,非二手转述;每项标注证据等级【官方】/【二手】。
> 核心纪律(任务书原文):**禁止因为代码开源就认定权重和训练数据可商用**。本文以「代码/权重/数据」三重许可分别核验。

---

## 1. 最高优先级结论(TL;DR)

1. **RE.0 自有数据的许可链条是空白**——600 例口扫网格的来源与授权没有任何书面记录,这是商业化的第一大风险,优先级高于一切外部选型。
2. **开源世界当前许可最干净的「FDI 逐牙+修复体」方案是 TotalSegmentator 的 teeth 任务**(代码+权重均 Apache-2.0 开放组);其次是 DentalSegmentator(Apache-2.0 代码 + CC BY 4.0 权重,但只有 5 类粗结构、无 FDI)。
3. **ToothFairy 全系数据为 CC BY-NC-SA 4.0(禁商用)**;其冠军方案 U-Mamba2 的**代码本身就是 CC BY-NC 4.0**;DENTEX 存在 Zenodo CC BY 4.0 与 README/HF CC BY-NC-SA 的许可矛盾,商用前必须书面澄清。
4. 「代码开源≠权重可商用」已获三个实证:OralSeg(代码 Apache-2.0/权重 CC BY-NC 4.0)、Cui 2022(权重因商业原因不发布)、ToothGroupNetwork(无 LICENSE)。

---

## 2. RE.0 自有资产许可审计

| 资产 | 许可状态 | 证据 | 商业风险 |
|---|---|---|---|
| 自研代码(src/) | 项目自有,无第三方传染许可 | `requirements.txt` 全为宽松许可库(需逐包核对,见 §6) | 低(自身交付层面) |
| 自训分割权重(`models/finetuned/*.pth`) | 自有;**但训练数据许可未记录 → 权重的合法性受数据链条污染** | 权重 git 跟踪入库;训练数据见下 | **高(继承数据风险)** |
| 判颌权重(`models/agent/jaw_classifier_latest.pth`) | 同上 | 同上 | **高(继承数据风险)** |
| VLM 基座 | Qwen3-VL-4B-Instruct / Qwen2-VL-2B-Instruct | **Qwen 系列:Apache 2.0,允许商用与再分发**【官方:各模型卡 LICENSE 条目】 | 低(需最终模型卡复核) |
| **训练/标注数据(600 例口扫网格+逐顶点 JSON)** | **来源与许可完全未记录**:data/ 内无 LICENSE/README 说明;`.gitignore` 确认数据不入库;唯一线索是命名 `{8位匿名ID}` 与 mtime 2026-09-18 | 内部审计 `RE0_INTERNAL_ASSET_AUDIT.md` §6.3 | **极高:无法回答「能否用于商业产品」;必须补齐数据授权链条(供应商合同/知情同意/脱敏证明)后才能商用** |
| patient1/patient2 具名样本 | 与匿名数据混排,无单独授权记录 | splits 对账 | 中:建议移出训练划分 |
| MONAI modelzoo_models.json | 38 个 bundle 未使用,无实际引入 | 内部审计 §10 | 无 |
| meshsegnet_LICENSE.txt | MeshSegNet 论文代码 MIT(Copyright 2020 Chunfeng Lian & Tai-Hsien Wu),**允许商用与再分发**,但 MeshSegNet 代码/权重在 RE.0 中实际未使用,许可证文件为孤立预留 | 全库 grep 无 import | 无(记录性) |

---

## 3. 开源代码许可(逐项原文核验)

| 项目 | 代码许可 | 证据 |
|---|---|---|
| TotalSegmentator | Apache-2.0 | LICENSE 原文【官方】 |
| ToothSeg(MIC-DKFZ) | Apache-2.0 | GitHub Resources 区原文【官方】 |
| DentalSegmentator(gaudot/SlicerDentalSegmentator) | Apache-2.0 | LICENSE.txt 原文【官方】 |
| ToothFairy 官方仓库(AImageLab-zip) | MIT(Copyright 2024 The ToothFairy Organizing Team) | LICENSE 原文【官方】 |
| **U-Mamba2(TF3 冠军,KCL TAIR)** | **CC BY-NC 4.0(禁商用)** | LICENSE 原文【官方】 |
| DENTEX 官方仓库 | MIT(README 口径;**仓库内无独立 LICENSE 文件**) | README 原文【官方】 |
| HierarchicalDet(DENTEX 官方基线) | MIT | README 原文【官方】 |
| OralSeg | Apache-2.0 | LICENSE 原文【官方】 |
| T-Mamba | MIT(Copyright 2023 yykzjh) | LICENSE 原文【官方】 |
| SlicerCBCTToothSegmentation(Kitware) | Apache-2.0 | 原文【官方】 |
| OralBBNet/Instance_seg_teeth | Apache-2.0 | 原文【官方】 |
| **DentCraft(elnajar1,修复 CAD)** | **MIT OR Apache-2.0 双许可** | LICENSE 原文【官方】 |
| **DQ Dental CAD(ZoliQua,修复 CAD)** | **Apache-2.0** | LICENSE 原文【官方】 |
| **ODC(patmo141/odc_public)** | **无许可声明+2021 停更** | 仓库无【官方】→ 不引入 |
| ToothCraft(AI 冠补全) | 代码 **AGPL-3.0**(可购商业授权) | LICENSE 原文【官方】 |
| VBCD(MICCAI 2025 AI 冠) | **无许可文件** | 仓库无【官方】→ 不引入代码 |
| Pare-Dental/Pare3D | AGPL-3.0(+第三方授权牙形库) | 原文【官方】 |
| DentalCraft(dnviti,aligner) | PolyForm Noncommercial 1.0.0 | 原文【官方】→ 禁商用 |
| MeshSegNet(Tai-Hsien) | MIT | LICENSE 原文【官方】 |
| **Cui 2022(Tooth-and-alveolar-bone)** | **无 LICENSE 文件** | 仓库无【官方】 |
| **ToothGroupNetwork(3DTeethSeg 冠军)** | **无 LICENSE 文件(默认版权保留)** | 仓库无【官方】 |
| DentexSegAndDet | 无 LICENSE | 仓库无【官方】 |
| nnUnetV2-Dental-Segmentator(社区) | 无 LICENSE | 仓库无【官方】 |
| nnU-Net v2(ToothSeg/DentalSegmentator 底座) | Apache-2.0(MIC-DKFZ 系) | 上游仓库【官方,随附核验】 |

---

## 4. 模型权重许可(逐一核验,重点)

| 权重 | 许可 | 商用判定 | 证据 |
|---|---|---|---|
| **TotalSegmentator teeth 任务权重** | **Apache-2.0 开放组**(README 权重许可清单第 59-90 行区间原文:"Openly available for any usage (Apache-2.0 license)") | ✅ **可商用**(建议邮件确认留档) | 【官方】 |
| DentalSegmentator 权重(Zenodo 10829675,Dataset112,229.7MB) | **CC BY 4.0** | ✅ 可商用(含署名义务) | Zenodo 记录原文【官方】 |
| ToothSeg 权重(Zenodo 14893540,ToothSeg.zip 920MB + Baselines.zip 2.8GB,发布 2025-02-19) | **CC BY 4.0**(Zenodo Rights 原文 "Creative Commons Attribution 4.0 International") | ✅ **可商用**(署名义务;权重由权利人本人以 CC BY 4.0 发布,是对可分发性的直接背书;唯训练数据 ToothFairy2 为 NC-SA,该「数据→权重」链条的法务定性属未决争议,建议商用前留一次书面确认) | Zenodo 记录原文【官方】 |
| ToothFairy2 官方权重 | **未公开发布** | ❌ 不可得 | 【官方-未查到】 |
| U-Mamba2 权重 | 代码即 CC BY-NC 4.0,未单独发布权重 | ❌ 禁商用 | LICENSE 原文【官方】 |
| OralSeg 权重(HF aiadir/OralSeg) | **CC BY-NC 4.0**(HF tags 原文) | ❌ 禁商用(与代码 Apache-2.0 不同!) | HF 记录原文【官方】 |
| Cui 2022 权重 | **不发布**(README 原文:"Due to the commercial issue, we cannot release the trained model") | ❌ 不可得 | README 原文【官方】 |
| T-Mamba 权重 | 未核实(代码 MIT) | ⚠️ 待核 | 【未查到】 |
| ToothCraft 权重(HF DejvaX/ToothCraft) | **CC BY-NC 4.0**(允许 90 天内部商用测试) | ❌ 商用受限(90 天评测例外) | HF 记录原文【官方】 |
| VBCD 权重 | 未说明(代码无许可) | ❌ 不引入 | 【官方】 |
| ToothGroupNetwork checkpoint(Google Drive) | 随代码,无 LICENSE | ❌ 风险高 | README 原文【官方】 |
| Qwen3-VL-4B / Qwen2-VL-2B | Apache 2.0(模型卡) | ✅ 可商用 | 【官方,终核建议复核模型卡】 |

---

## 5. 数据集许可(逐一核验)

| 数据集 | 规模/内容 | 许可(原文出处) | 商用判定 |
|---|---|---|---|
| **Feng 2026 缺牙 CBCT**(任务书所指 2026 数据集) | 158 例 CBCT/501 缺牙位点;85 例 3D 标注+检测代码 | **CC BY 4.0**(论文 Data availability 原文);**论文本身 CC BY-NC-ND**(不影响数据) | ✅ 可商用(署名) |
| **TotalSegmentator 训练数据口径**:基于 ToothFairy3(CC BY-NC-SA)训练 → **许可干净的是「权重成品」而非「用其数据再训」** | — | 训练数据 NC-SA | ⚠️ **可用其权重,不可用其数据复训商用** |
| ToothFairy(TF1) | 443 CBCT(IAC) | **CC BY-NC-SA 4.0**(官方 dataset 页原文 "non-commercial use only") | ❌ 禁商用 |
| ToothFairy2 | 530 CBCT,42 类含 32 牙 FDI | **CC BY-NC-SA 4.0**(官方) | ❌ 禁商用 |
| ToothFairy3 | 532 NIfTI,77 类(含根/髓/种植/冠桥) | **CC BY-NC-SA 4.0**(官方) | ❌ 禁商用 |
| DENTEX | 693+634+1005 标注+1571 无标注全景 | **矛盾**:Zenodo 7812323 字段 CC BY 4.0 vs README/HF CC BY-NC-SA 4.0 | ⚠️ 按最严格口径 NC-SA 处理;商用前联系主办方书面澄清 |
| Teeth3DS+(1800 口扫/23,999 牙 FDI) | 口内 3D | **OSF "Other"(自定义未明示)** | ⚠️ 商用前书面确认 |
| UFBA-425(全景 425) | FDI+bbox+polygon | **CC BY 4.0**(Figshare API 原文) | ✅ 可商用 |
| DentVoxel(100 CBCT) | 38 实例结构 | **CC BY 4.0**(Figshare API 原文) | ✅ 可商用 |
| CTooth(22 例标注 CBCT) | 逐牙体素 | CC BY 4.0(Kaggle 页,二手) | ✅(以 Kaggle 页终核) |
| AKUDENTAL(333 全景,含缺牙间隙标注) | 牙+种植/冠/充填/桥 | **CC BY-NC-SA 4.0**(README) | ❌ 禁商用 |
| MMDental(169 患者) | 弱标注 | 未查到明确许可;PhysioNet 认证访问 | ⚠️ 需申请流程 |
| RE.0 自有 600 例 | 口扫网格+逐顶点 FDI | **未记录** | ❌ **必须先补授权链** |

**SA(ShareAlike)传染提示**:CC BY-NC-SA 数据上微调/派生的模型与数据集,法务上可能被要求以同许可发布——即使只是「内部商用」,SA 条款对衍生数据集的约束也需要法务确认。**因此 ToothFairy2 只能用于科研验证,任何商用产品训练链路不得触碰。**

---

## 6. RE.0 依赖库许可速查(需要逐包核对的部分)

- torch/Apache-2.0(BSD 系)、numpy(BSD)、scipy(BSD)、trimesh(MIT)、pyvista(MIT)、vtk(其自有宽松许可)、Flask(BSD)、MONAI(MIT)——均为宽松许可【常规核验,建议用 `pip-licenses` 生成完整清单入合规档案】。
- 需要特别留意:`bitsandbytes`(MIT)、`accelerate`(Apache-2.0)、`transformers`(Apache-2.0)。
- **修复自研几何库红线**:PyMeshLab(GPL-3.0)与 CGAL(GPL)闭源集成有传染/付费问题;用 Open3D(MIT)/trimesh(MIT)/libigl(MPL-2.0)。

## 7. 商业产品授权(经商业调研核验,2026-11-28)

> 详见 `DENTAL_AI_RESEARCH_OVERVIEW.md` §3。要点:
> - **Relu(Automate/Hosted Engine)**:唯一公开 REST API+OpenAPI 文档的修复设计自动化服务(docs.relu.ai);CE MDR 种植规划认证;按 credits 计费;商用 API 条款细则未公开【待供应商确认】。文档域名出现 docs.relu.eu→eu.virtualpatientengine.com 重定向,与 Virtual Patient Engine 的关系需向供应商澄清。
> - **exocad**:无公开 API/SDK;开放=文件格式(STL/XML/DICOM 导入)+CAM 对接+OEM 插件(不对公众);母公司 Align Technology。集成=「文件交换/生态合作」,不是接口调用。
> - **3Shape**:PMSWEB REST API 面向 PMS 对接(官方指南公开);设计能力无自助 API;深度集成需商务签约【待供应商确认】。
> - **Dentsply DS Core**:open.dscore.com 平台级 API(伙伴登录墙后);Imaging 3 份 OpenAPI 规范完全公开(非 DICOM)。
> - **Diagnocat / Pearl / Overjet / Videa / Denti.AI**:均为原生商务集成,无自助开发者接入;监管编号见全景报告 §3.1(FDA 库原文核验)。
> - **国内**:羽医甘蓝=国内首张口腔 AI 三类证(国械注准20253080393);领健开放平台需线下索取接口文档;其余「待供应商确认」。

## 8. 商业化风险登记册(按严重度排序)

| # | 风险 | 严重度 | 缓解 |
|---|---|---|---|
| R1 | RE.0 训练数据授权链空白 | **极高** | 补数据来源合同/授权/脱敏记录;无法补齐则重建数据集 |
| R2 | 在 ToothFairy 系(NC-SA)数据上训练任何进产品的模型 | **高** | 隔离:科研环境与商用环境物理分离;商用只许用 Apache-2.0/CC BY 权重或自建数据 |
| R3 | 权重许可误判(如把 OralSeg/U-Mamba2 当可商用) | 高 | 采购前查权重自身许可(本报告 §4);每项留原文截图/链接 |
| R4 | DENTEX 类许可矛盾 | 中 | 书面澄清前按 NC-SA 最严口径 |
| R5 | Teeth3DS+/ToothGroupNetwork 无明确许可 | 中 | 不引入;或仅科研 |
| R6 | 商业产品「以为有 API 实则没有」 | 中 | 商用前供应商书面确认(本报告标「待供应商确认」项) |
| R7 | 监管(医疗器械软件 SaMD) | 中 | 缺牙/修复输出若面向临床决策,需按目标市场(FDA/CE/NMPA)评估注册路径——本调研范围外,单独立项 |

## 9. 「确定可商用」清单(截至 2026-11-28,官方原文核验)

1. **TotalSegmentator teeth 任务**(代码+权重 Apache-2.0)——FDI 逐牙+牙髓+冠/桥/种植体。
2. **ToothSeg**(代码 Apache-2.0+权重 CC BY 4.0)——FDI 逐牙实例分割+编号,self-correction 匹配。
2. **DentalSegmentator**(代码 Apache-2.0+权重 CC BY 4.0)——颌骨/牙弓 5 类。
3. **Feng 2026 缺牙 CBCT 数据集**(CC BY 4.0)——缺牙 3D 标注。
4. **DentVoxel / UFBA-425 / CTooth**(CC BY 4.0)——自训数据补充。
5. **Qwen3-VL-4B / Qwen2-VL-2B**(Apache 2.0)——VLM 基座(现役,已合规)。
6. **MeshSegNet**(MIT)——口扫网格分割参考实现。
