# INTRAORAL_SEGMENTATION_LICENSE_AUDIT.md — 口扫分割候选:代码、权重、数据许可审计

> 日期:2026-11-28 · 方法:LICENSE 文件/README/模型卡/数据托管页**原文直读**;代码、权重、训练数据三链分别核验;查不到标「未查到」。
> 核心纪律:代码开源 ≠ 权重可商用;权重可商用 ≠ 训练数据链干净。三链都要过。

---

## 1. 一页结论

| 判定 | 方案 |
|---|---|
| ✅ **三链干净,可直接商用** | MeshSegNet(MIT+权重随 repo+自有 36 例数据);DCBIA 挑战模板(Apache-2.0 含 reference model) |
| ✅ **代码干净+权重待一次书面确认** | ToothInstanceNet(MIT 代码+Google Drive 权重,期刊版自述训练数据为自有 600 例未公开) |
| ⚠️ **代码干净但权重缺失/不可部署** | PMTSeg(Apache-2.0,无权重)、TSegFormer/IOSSAM/SAMTooth(MIT,无权重) |
| ❌ **无 LICENSE(默认版权保留)** | ToothGroupNetwork、3DTeethSAM、TCATSeg、CrossTooth、DBGANet(权重虽有,商用不可) |
| ❌ **数据 NC 污染权重链** | 一切在 Teeth3DS(CC BY-NC-ND 4.0)上训练的权重(PMTSeg 若自训、TGN/3DTeethSAM/TSegLab 的训练基底) |
| 🤝 商业(授权待谈判) | Dentbird(本地 DLL)、Rechenraum(SDK)、CHOHOTECH(云 API 文档公开)、Medit Open API(合作制)、exocad OEM |

## 2. 开源方案许可明细(逐项原文)

| 方案 | 代码许可(证据) | 权重(渠道+许可) | 训练数据与许可 | 商用判定 |
|---|---|---|---|---|
| **ToothInstanceNet**(nnistelrooij/3dteethland) | **MIT**(LICENSE 原文:"MIT License / Copyright (c) 2026 Niels van Nistelrooij") | Google Drive 官方 checkpoints,**许可未单独声明** | 期刊版自述:自有 600 例 IOS(300 全弓+300 部分弓,湖北诊所 2021-2024,3Shape,PLY)"will not be made available";Teeth3DS 仅评估。checkpoint 具体训练集构成未声明 | ✅ 代码商用无障碍;**权重部署前向 Radboud 作者书面确认训练数据**;输出用于商用产品属正常使用范畴 |
| **MeshSegNet**(Tai-Hsien) | **MIT**(LICENSE 原文,Copyright 2020 Chunfeng Lian & Tai-Hsien Wu) | repo 内 `models/`(上下颌各一),随 MIT 分发 | 作者自有 36 例扫描(24/6/6,20x 增广),非 Teeth3DS——**链最干净** | ✅ 可商用可再分发 |
| 3DTeethSAM(Crisitofy) | **无 LICENSE 文件**(文件树已核) | Google Drive(SAM2 Hiera-L=Apache-2.0 + 微调 ckpt 未声明) | Teeth3DS 训练(CC BY-NC-ND) | ❌ 无许可=默认版权保留;商用不可 |
| ToothGroupNetwork(limhoyeon) | **无 LICENSE**(文件树已核);许可 issue #66/#65/#62(2025-07→2026-07)作者**零回复** | Google Drive,许可未声明 | Teeth3DS | ❌ 商用不可;只能代码研读借鉴 |
| TSegLab | 未发布 | 闭源 demo(seglab.udini.ai) | Teeth3DS 口径评估 | ❌ |
| PMTSeg(znshje) | Apache-2.0(README 已核) | 无权重 | 若自训用 Teeth3DS→NC-ND 污染 | ⚠️ 代码可研读;不可部署 |
| TCATSeg / CrossTooth / DBGANet | 无 LICENSE | CrossTooth repo 内 .pth(未声明) | Teeth3DS 系 | ❌ |
| IOSSAM / SAMTooth / TSegFormer | MIT | 均无权重 | — | 代码可,不可部署 |
| **DCBIA-OrthoLab/3DTeethSeg22_challenge**(官方模板) | Apache-2.0 | 含 reference `model.pth` 随 Apache 分发 | 该 reference 模型训练数据未声明(挑战赛官方产物) | ✅ 作格式适配层参考;其模型能力有限 |

## 3. 数据集许可(评测用途 vs 商用训练)

| 数据集 | 许可(原文出处) | 评估用 | 商用训练 |
|---|---|---|---|
| **Teeth3DS+/3DTeethSeg'22**(1800 扫/23,999 牙) | **CC BY-NC-ND 4.0**(挑战赛官方仓库声明原文;OSF xctdy 托管;商用联系 contact@udini.ai) | ✅ 可作对照评测 | ❌ NC-ND 禁商用+ND 禁衍生 |
| Teeth3DS 标注 JSON 格式 | 格式本身自由使用(仓库 README 描述) | ✅ | ✅(格式不是作品) |
| 3DTeethLand(340 landmark) | Zenodo/挑战站(待逐项核) | ⚠️ | ⚠️ |
| ODD/Bits2Bites/3D 正畸数据集(Sci Data 2024) | 未逐项核(见 benchmark 报告) | ⚠️ | ⚠️ |
| **RE.0 自有 600 例** | **来源已查明(2026-11-28 SHA-256 核验)= Teeth3DS/3DTeethSeg'22 公开训练集全集(1200 扫描)**,标注与网格同 OSF 原件逐字节一致 | ✅ 内部评测 | ❌ **CC BY-NC-ND 4.0:RE.0 现有自研权重的训练数据即此——现有权重同样不可商用;商用需向 contact@udini.ai 谈判授权或更换训练数据;ND 禁止重划分基准集连数据公开分发** |

**传染性结论**:ToothInstanceNet 的 checkpoint 是当前唯一「自述训练数据不含 Teeth3DS」的主流方案权重;MeshSegNet 权重链完全自有。**RE.0 若把任何 Teeth3DS 训练权重接进生产,等于把 NC-ND 链条带进产品**——必须避免。

## 4. 商业产品授权要点

| 产品 | 授权模式 | 公开程度 | 谈判要点 |
|---|---|---|---|
| Dentbird(Imagoworks) | 按模块授权 DLL 或云 API;SaaS 参考 $4/冠 STL;AI API 价格不公开 | 官网明确 "License one module, or build a full unattended intake" | 单模块(仅 tooth_segmentation)起订、OEM/白标、评估样例数据、监管属性 |
| Rechenraum | SDK 授权,提供免费评估版 | 价格/条款不公开 | 评估版范围、源码级定制、组合授权(咬合/SLAM SDK) |
| CHOHOTECH LingOralCloud | 按合同配额(每分钟/每 5 分钟/每月三级限流) | **开发者文档公开**(认证/限流/输出规格) | 私有化部署报价+硬件清单、数据驻留地、drc 格式转换损耗、配额阶梯 |
| Medit Open API | 合作制(OAuth),文档不公开 | 入口 medit.com/partner-integrations | 分割结果可否经 API 导出、App Box 上架条件 |
| exocad | Perpetual/Flex 订阅+OEM 引擎授权 | 无公开价目 | OEM 最小可拆模块、Multi-Tooth Segmentation 云处理隐私条款 |
| 3Shape | Unite for Partners 合作制 | 接口文档须申请 | 周期、分割类 App 先例 |
| MovumStudio | SaaS €25-70/月 | 官网公开 | 无 API,仅作基准工具 |

## 5. RE.0 自有资产许可(重大更新:数据来源已查明)

- **数据来源之谜已解**:RE.0 的 1200 个扫描=Teeth3DS 挑战赛 public training split 全集(SHA-256 与 OSF 原件一致;`data/splits` 为按患者 70/15/15 重划分)。**许可=CC BY-NC-ND 4.0**:NC 禁商用训练;ND 禁衍生分发(重划分基准集可公开名单+元数据+代码,不可带数据)。
- **直接后果:RE.0 现有自研 U-Net 权重(lower/upper .pth)的训练数据受 NC-ND 约束——「当前模型」本身不能进商业产品**。这改变了选型的基本盘:替换外部方案不再只是「效果考虑」,而是**合规必需**;或向 contact@udini.ai 谈判商用授权。
- 自研代码(模型定义/推理/工具链):项目自有,无第三方传染许可;`meshsegnet_LICENSE.txt` 为孤立预留(MeshSegNet 代码未被使用)。
- 现有依赖(torch 2.11/trimesh/pyvista/Flask/MONAI 等)均宽松许可;**几何库红线:PyMeshLab(GPL-3.0)与 CGAL(GPL)闭源集成有传染/付费问题,用 Open3D(MIT)/trimesh(MIT)/libigl(MPL-2.0)**。
- ToothInstanceNet 的 FDI 编号后处理(`fdi_pair_distrs.json` 先验+DP)是 MIT,可直接移植进 RE.0——这是本次调研许可性价比最高的单件代码。

## 6. 风险登记(口扫分割专项)

| # | 风险 | 严重度 | 缓解 |
|---|---|---|---|
| L1 | **RE.0 数据与现有权重=Teeth3DS(CC BY-NC-ND)**:当前模型商用即违规 | **极高(已证实,非推测)** | ①向 contact@udini.ai 谈判商用授权;②更换训练数据重建自研;③切换到许可干净的外部方案(ToothInstanceNet 待权重确认/Dentbird 商业授权)。选型决策必须把此列为第一权重 |
| L2 | Teeth3DS ND 条款:重划分基准集+数据公开分发 | 高 | 公开名单+统计元数据+评测代码;数据让使用方自取 |
| L2 | Teeth3DS NC-ND 权重混入生产 | 高 | 采购前查权重训练数据声明;Teeth3DS 只作内部对照评测 |
| L3 | ToothInstanceNet 权重训练数据未声明 | 中 | 部署测试前向作者书面确认(Radboud 团队响应记录良好,2026-08 仍维护) |
| L4 | 无 LICENSE 仓库的代码借鉴边界 | 中 | 只读学习架构思路,不复制代码;或等作者回复 |
| L5 | 商业 DLL 的出口合规(韩/奥→中)与数据驻留 | 中 | 商务阶段一并谈判;CHOHOTECH 优先谈私有化 |
| L6 | 分割结果用于临床的监管属性 | 中 | 分割+编号在 FDA 口径已有 Class II 先例(Diagnocat K251072);按目标市场单独立项 |
