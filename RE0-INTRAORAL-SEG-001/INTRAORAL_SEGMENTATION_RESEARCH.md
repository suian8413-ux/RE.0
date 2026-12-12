# INTRAORAL_SEGMENTATION_RESEARCH.md — 口内扫描逐牙分割:国内外成熟方案全景

> 日期:2026-11-28 · 范围:**仅口内扫描三维网格(STL/PLY/OBJ)逐牙实例分割与 FDI 编号**,不涉及 CBCT 体数据(见 RE0-DENTAL-RESEARCH-001)。
> 证据规则:许可证读 LICENSE/模型卡原文,代码/权重/数据三链分别核验;查不到标「未查到」;论文指标一律注明「论文口径,跨论文不可直接比较」。
> 姊妹篇:`INTRAORAL_SEGMENTATION_ASSET_AUDIT.md`(RE.0 现状)、`INTRAORAL_SEGMENTATION_LICENSE_AUDIT.md`(许可)、`INTRAORAL_SEGMENTATION_BENCHMARK.md`(基准)、`INTRAORAL_SEGMENTATION_INTEGRATION.md`(集成)、`INTRAORAL_SEGMENTATION_FINAL_DECISION.md`(决策)。

---

## 0. 一页结论

1. **开源最佳**:ToothInstanceNet(= nnistelrooij/3dteethland,MIT + 权重可下载 + FDI 直出 + 专为完整/部分牙弓设计,2025 期刊版用自有 600 例训练、许可链最清晰)——本次调研唯一同时满足七项硬条件的开源方案。
2. **精度最高但商用不可**:3DTeethSAM(AAAI 2026,T-mIoU 91.90 论文口径,无 LICENSE);ToothGroupNetwork(挑战赛冠军,无 LICENSE + 真实缺牙扫描崩塌实锤 issue #49)。
3. **许可最干净但上限低**:MeshSegNet(MIT,权重随 repo、自有 36 例训练),但只是 14 颗牙逐面片语义分割、无智齿、无 FDI 直出、torch 1.13 老栈。
4. **商业最佳匹配**:Dentbird AI API(Imagoworks,韩)——本地 C++ x64 DLL、CPU 免 GPU、FDI+边界输出、缺牙/附件/无色容错;次选 Rechenraum(欧洲本地 SDK);国内可立即 POC 的云 API=CHOHOTECH LingOralCloud(公开文档+样例,逐面片 FDI 含乳牙/多生牙规则)。
5. **行业暗线**:所有主流口扫扫描仪(TRIOS/Primescan/Aoralscan/Medit)都内置自动分牙,但**官方逐牙导出通道普遍不存在**;「上游已分好牙直接消费」在公开渠道无官方支持。
6. 学术共同盲区(EMBC 2023 批判性分析,arXiv:2305.00244):现有深度学习方法在**部分牙弓扫描上表现急剧下降**,普遍隐含全弓假设——这正是 RE.0 场景的命门。

## 1. 领域分层与选型硬条件

| 硬条件(任务书) | 说明 |
|---|---|
| 逐牙实例(非仅语义) | 输出每颗牙独立的实例 ID |
| FDI 编号 | 牙位标签,模型直出或后处理匹配 |
| 完整+部分牙弓 | 部分弓/缺牙扫描不崩塌 |
| STL/PLY/OBJ 输入 | 表面网格,非体数据 |
| 逐牙三维网格输出 | 可切分导出单牙 STL/GLB |
| 权重真实可下载 | 有正式发布渠道 |
| 三链许可(代码/权重/数据) | 允许商用、修改、闭源集成 |

## 2. 开源/学术方案全景(许可三链核验)

### 2.1 主候选对比表

| 方案 | 论文(venue;指标=论文口径) | 代码许可 | 权重 | 权重许可 | FDI | 部分牙弓 | 维护 | 商用判定 |
|---|---|---|---|---|---|---|---|---|
| **ToothInstanceNet**(nnistelrooij/3dteethland) | MICCAI 2024 LNCS;期刊版(Cao et al., Int Dent J 2025):Teeth3DS TLA .9945/TSA .9862/TIR .9803 | **MIT(原文已核)** | ✅ Google Drive 官方 checkpoint | 未单独声明(训练数据=自有 600 例,未公开) | ✅ 模型直出+动态规划后处理(内置 FDI 对偏移先验表) | ✅ **专做**(300 部分弓入训+人工增广+DL 对齐) | ✅ 2026-08 更新 | **代码可商用;权重商用前向作者(Radboud)书面确认训练数据构成** |
| 3DTeethSAM(Crisitofy) | AAAI 2026;Teeth3DS T-mIoU 91.90/OA 95.48/B-IoU 70.05 | ❌ 无 LICENSE | ✅ Google Drive(SAM2 Hiera-L+微调 ckpt) | 未声明(基座 SAM2=Apache-2.0) | ❌ 无显式机制(per-vertex txt) | 未查到 | 中(2026-03) | ❌ 不可商用 |
| ToothGroupNetwork(limhoyeon) | 3DTeethSeg'22 冠军 Score .9539 | ❌ 无 LICENSE | ✅ Google Drive | 未声明;**3 个许可 issue 作者零回复** | ✅ 模型直出(challenge JSON) | ❌ **弱:真实缺牙扫描输出崩塌(issue #49 实锤)** | ❌ 停更 2023-10,40 open issues | ❌ 不可 |
| MeshSegNet(Tai-Hsien) | IEEE TMI 2020 | **MIT** | ✅ repo 内 models/(上下颌各一) | 随 MIT(自有 36 例训练,非 Teeth3DS) | ❌ 需后处理(14 类语义→连通域→FDI) | 不含第三磨牙;部分弓未验 | ❌ 停更 2023-08,torch 1.13 老栈 | ✅ 可(三链最干净) |
| TSegLab(Rekik et al.) | Comput Biol Med 2025(TLA/TSA/TIR) | ❌ 未发布 | ❌ 仅闭源登录制 demo | — | 论文口径 GNN | 未查到 | — | ❌ 无可下载产物 |
| PMTSeg(znshje) | CVPR 2026(照片引导) | Apache-2.0 | ❌ 无(需自训,Teeth3DS 训练则受 NC-ND 污染) | — | 部分(16 类,未明说) | 未查到 | 弱(3 commits) | 代码可,不可部署 |
| TCATSeg(iscas3dv) | ICASSP 2026 | ❌ 无 LICENSE | ❌ 无 | — | ❌ | 未查到 | 弱(2 commits) | ❌ |
| CrossTooth(XiShuFan) | CVPR 2025(边界保持) | ❌ 无 LICENSE | ⚠️ repo 内 .pth | 未声明 | ❌(语义) | 未查到 | 弱 | ❌ |
| IOSSAM(ar-inspire) | MICCAI 2024 | MIT | ❌ 明确不含权重 | — | 输出层直映射(下颌 14) | 未查到 | 弱(2 commits) | 代码可,无权重 |
| TSegFormer(huiminxiong) | MICCAI 2023 | MIT | ❌ 无托管权重 | — | ❌ | 未查到 | 中 | 代码可 |
| DCBIA-OrthoLab 挑战模板 | 3DTeethSeg'22 官方 | Apache-2.0 | ✅ 含 reference model.pth | 随 Apache-2.0 | 输出 FDI+instance JSON | 同挑战赛设定 | 弱 | ✅(适配层参考价值最高) |
| SAMTooth / DBGANet / Rotation-Invariant-Tooth-Seg | 各 venue | MIT/无/MIT | ❌/❌/❌ | — | — | — | — | 无权重不可部署 |
| iMeshSegNet / MPCNet / STEAM / GFACNet / PSNet / IA-MUNet / 双通道 GNN(2025-2026) | 各刊 | ❌ 代码未查到 | ❌ | — | — | — | — | 不可部署 |

### 2.2 重点方案展开

#### ToothInstanceNet——开源首选(详见决策报告)
- **架构**:大上下文+高分辨率双预测融合的逐牙实例网络;输出 per-scan JSON(分割)+`__kpt.json`(逐牙 landmark)。
- **FDI 机制(亮点)**:阶段 1 模型直出牙位语义;后处理沿牙弓排序→类别 logits 转逐牙代价→FDI 对质心偏移建模为多元高斯产生成对代价→动态规划求最小代价 FDI 序列。**内置 `fdi_pair_distrs.json` 先验表**——这套编号后处理本身(MIT)就是 RE.0 可复用的关键件,可单独移植给任何分割器。
- **部分牙弓(2025 期刊版四项改进)**:人工部分弓增广+DL 对齐模块+FDI 感知后处理+真实部分弓入训;残根/残冠/缺牙/未萌智齿与误差显著相关但量级可控(Kendall τ≈0.10-0.20,残根-假阴性最高 τ=0.204);失败模式=幻觉缺牙(假阳性)、漏掉部分萌出智齿、桥体/预备牙附近错标——**这是文献里唯一把 RE.0 痛点逐项定量披露的工作**。
- **部署**:Python 3.10 + pip install -e(编译 CUDA kernel)+ Dockerfile + 多卡;输入文件名须含 `STEM_(lower|upper)`;无 pointops 式手编算子的 RTX40 翻车史(对比 TGN)。
- **适配成本**:输出 JSON 与 RE.0 标注/3DTeethSeg'22 GT 同构(见 benchmark 报告 §格式对比);改名约定+坐标轴预处理为主。

#### MeshSegNet——许可最干净的能力下限
- 逐面片 15 类语义(14 颗牙+牙龈),36 例自有数据训练(20x 增广),权重随 MIT repo 分发;VTP 输入、vedo 处理、pygco 图割后处理。
- 对 RE.0 的意义:**不是升级**(RE.0 现有 U-Net 也是 14 颗牙语义,还带实例切分导出);价值在许可干净的对照基线与「逐面片→实例化+FDI 映射」的参考实现。

#### 3DTeethSAM——精度上界参考
- SAM2+三适配器+2D-3D 投影;PyTorch3D 源码编译是安装痛点;无 FDI 机制(可移植 ToothInstanceNet 的 DP 编号器补上);无 LICENSE 是商用死结——**只能作科研对照**。

#### ToothGroupNetwork——反面教材与警告
- 冠军光环+社区最常用(348★),但:无 LICENSE、3 个许可 issue(2025-2026)作者零回复、最低 11GB 显存 batch=1、RTX40 报错、停更;**issue #49:真实多颗缺牙扫描输出崩塌(单一标签+背景互错)**——恰是 RE.0 场景。EMBC 2023 的批判分析与其一致。

### 2.3 2025-2026 新方案扫描结论

- CVPR 2026 PMTSeg(照片引导):思路新颖但无权重、需照片+相机对齐,离部署最远。
- MICCAI 2025/2026、KBS、MDPI 等新刊方案(GFACNet/PSNet/IA-MUNet/STEAM/双通道 GNN)均无公开代码权重——**论文数量在涨,可部署开源没有增加**。
- Mamba 路线集中在 CBCT 影像;口扫网格方向无带权重开源实现。
- 通用组件备选:Point-SAM(ICLR 2025,MIT)可提示点云分割,可作自研「采样→传播回网格」路线组件。

## 3. 商业产品与 SDK/API(详见许可报告 §商业)

### 3.1 与 RE.0 集成目标匹配度排序

| 排名 | 产品 | 核心事实(官方原文核验) | 部署 | 集成判定 |
|---|---|---|---|---|
| 1 | **Dentbird AI API(Imagoworks,韩)** | `tooth_segmentation` 模块="Auto Tooth Numbering & Boundary Segmentation",官网原文:**"Segments individual teeth even when teeth are missing, attachments are present, or color information is unavailable"**;输出 FDI+边界点;11 模块可串联(分割/修整/模型/订单录入等);**"Every module ships as a C++ x64 Windows DLL. They run on CPU, with no GPU or server required, and embed directly in your desktop software"** | 本地 DLL+云 SaaS 双形态 | **首选询价**:匹配度最高;价格/授权/OEM 待谈 |
| 2 | **Rechenraum(奥地利)** | 官网原文 "Gumline & Teeth Detection — Save your users' time with our reliable SDKs for gumline and teeth segmentation";non-cloud;提供评估版 | 本地 SDK | 次选询价(欧洲本地 SDK,与 Dentbird 对比) |
| 3 | **CHOHOTECH 朝厚 LingOralCloud(杭州)** | **国内唯一公开开发者文档的分割 API**(cloud-en.docs.lingoral.com):半颌逐牙分割+牙轴+FA 点+**邻牙表 adj_tooth_ids**;输出逐面片 FDI 标签(0=牙龈,含乳牙 51-85/多生牙 91-98/三位数 111-141 规则);Python 样例(Gitee);限流/配额按合同;官方口径约 40s/例;个别模块以 DLL 交付(私有化可能,待谈) | 云 API(online/offline)+部分 DLL | **可立即 POC**;需谈私有化与数据出境 |
| 4 | Medit | 扫描数据内嵌自动分割(下游 App 免手动);Model Builder 自动牙齿检测+margin;**Open API 存在但文档不公开(OAuth+合作制)** | 桌面+云 | 须签 Medit Partner;关键问题=分割结果可否经 API 原样导出 |
| 5 | exocad | Multi-Tooth Segmentation 自动检测牙齿——**要求 DentalCAD Build 9036+ 且开启 Cloud backend(扫描数据上传 exocad 云)**;Smile Creator 有 Segment Teeth;无独立分割 API;OEM 引擎授权成熟 | 桌面+云后端 | OEM 重方案或技师端工具 |
| 6 | 3Shape | 工作流内分割(Kesling setup 实证)+2025 AI margin line;Unite for Partners 合作制;接口文档须申请 | 桌面+Unite | 合作制,生态以病例流转为主 |
| 7 | MovumStudio(西班牙) | 被同行评议研究(J Prosthodontics)列为 5 个 AI 逐牙分割程序之一——**可作基准对比工具**;STL/PLY/OBJ 输入;€25-70/月;AEMPS 器械执照+CE 办理中 | 纯 Web SaaS | ❌ 无 API,不适用集成 |
| 8 | 先临三维 Shining3D | Aoralscan 自动分牙+FA 点(官方);**开放平台 API(审核制:NDA→审核→上线)**支持 "Software Service Provider" 类型,但流转的是病例/订单/STL 文件,**不是分割算法 API** | 扫描仪软件+云 | 适合「上游直通」(若客户用 Aoralscan) |
| 9 | UP3D 云甲 / 黑格 HeyGears / 康泰健 KTJ / 联影 | UP3D:AI CAD 一分钟冠,分牙未证实;HeyGears:生产侧 MES API;KTJ:宣称 13 口扫品牌 API 对接(内部,设计外包谈判对象);联影:CBCT 科研,无口扫产品 | — | 商务接触确认 |

### 3.2 扫描仪原生分割(上游直通可行性)

| 扫描仪 | 结论 |
|---|---|
| Medit | 分割内嵌 Medit Link 数据,取回锁在 Open API 合作之后 |
| 先临 Aoralscan | 自动分牙存在,逐牙导出待确认 |
| 3Shape TRIOS | 标准导出为整弓 STL/PLY,**官方文档无逐牙导出选项** |
| Dentsply Primescan | Open Scan Export License 导整弓 STL,逐牙分段未见 |

**结论:上游直通路线在公开渠道无官方支持承诺,所有扫描仪都要供应商书面确认——不作为主路线。**

### 3.3 供应商询问清单(通用 10 问)

1. 分割输出精确形态(逐牙网格?逐面片标签?牙龈独立?);2. FDI 规则(乳牙/多生牙/残根/种植/桥体如何标注);3. 缺牙/附件/无色容错与准确率(第三方还是自测);4. 部署形态与最低硬件(要不要 GPU);5. 数据驻留/出境/合规;6. 批量(并发/队列/单例耗时);7. 输入输出格式(输出能否映射回输入网格顶点序);8. 人工修改回流(边界线可否编辑后重算);9. 授权模式(按模块/按例/OEM/分发);10. 监管属性(NMPA/MFDS/MDR/FDA)与责任划分。

分产品补充问法见调研底稿(Dentbird:DLL 与云形态差异/最小起订;CHOHOTECH:私有化报价与硬件清单/drc 格式损耗;Medit:Open API 能否取回内嵌分割;exocad:OEM 最小可拆模块)。

## 4. 跨方案关键结论

1. **「代码开源」与「可商用部署」之间隔着权重许可与训练数据链**——本次核验的 13 个带权开源方案中,许可干净且能力够用的只有 ToothInstanceNet(待权重确认)与 MeshSegNet(能力不足);Teeth3DS(CC BY-NC-ND 4.0)污染了大部分冠军权重。
2. **部分牙弓是全行业的真实短板**(EMBC 2023 + TGN issue #49 + 各 README 未提),唯一正面解决的是 ToothInstanceNet 2025 期刊版与 Dentbird(官网明示缺牙容错)。
3. **商业 SDK 的「本地 DLL+CPU+FDI+缺牙容错」是 RE.0 最短路径**(Dentbird),开源(ToothInstanceNet)是最强自主可控路线,两者不互斥——建议 A/B 实测后定主备。
4. RE.0 自研 U-Net 的结构性缺陷(域切割依赖标注锚定、14 类语义输出、接缝质量)在上一份内审已查明;外部方案在「部分弓+缺牙」维度上普遍做得比 RE.0 好。
