# DENTAL_AI_RESEARCH_OVERVIEW.md — 国内外方案全景调研

> 日期:2026-11-28 · 方法:WebSearch+WebFetch 官方页面原文直读 + GitHub LICENSE/Zenodo/HF 记录核验;每项标注【官方】/【二手】;查不到的标「未查到」。
> 姊妹篇:`LICENSE_AND_COMMERCIAL_RISK.md`(许可细节)、`INTEGRATION_COMPARISON.md`(对比矩阵)、`RESTORATION_SOLUTION.md`(修复设计专项)。

---

## 1. 领域分层图(先给认知框架)

牙科 AI 的能力分五层,商用许可与集成难度逐层上升:

```
L1 影像预处理     DICOM/NIfTI 解析、体数据重建        —— 无争议
L2 分割与编号     牙齿/颌骨/神经管分割、FDI 编号       —— 开源成熟,许可分化
L3 结构识别       修复体(冠/桥/种植)、病灶、缺牙区     —— 开源起步,商用为主
L4 诊断报告       龋齿/根尖周/阻生诊断、结构化报告      —— 商业产品主导(强监管)
L5 修复设计 CAD   边缘线/就位道/冠桥种植设计/STL 输出   —— 商业软件垄断,开源几乎空白
```

**RE.0 现状**:L1(仅网格,无 DICOM)有、L2 有(表面网格 14 类,无 CBCT)、L3 空缺(缺牙有规则引擎无检测器)、L4 无、L5 无(诚实占位)。

---

## 2. 开源方案全景(许可三重核验,详见许可报告)

### 2.1 CBCT/CT 分割与 FDI 编号(可直接部署)

| 方案 | 能力 | 代码许可 | 权重许可 | FDI | 修复体 | 缺牙 | 维护 | 商用 |
|---|---|---|---|---|---|---|---|---|
| **TotalSegmentator teeth 任务** | 76 类:FDI 11-48 逐牙+牙髓+**冠/桥/种植**+颌骨/下颌管 | Apache-2.0 | **Apache-2.0 开放组** | ✅ | ✅ | 缺号可推断 | 非常活跃(3184★,2026-11-25) | ✅ |
| **ToothSeg**(MIC-DKFZ) | nnU-Net v2 双分支逐牙实例+编号(self-correction) | Apache-2.0 | **CC BY 4.0**(Zenodo 14893540) | ✅ | ❌(只留牙) | 缺号可推断 | 活跃 | ✅(数据链条注意) |
| **DentalSegmentator** | 5 类粗结构(上/下颌骨、上/下牙、下颌管) | Apache-2.0 | CC BY 4.0(Zenodo) | ❌ | ❌ | ❌ | 活跃(2026-11-24) | ✅ |
| OralSeg(SwinUNETR+Mamba) | 35 类逐牙 FDI | Apache-2.0 | **CC BY-NC 4.0**(HF) | ✅ | ❌ | ❌ | 中 | ❌ 权重卡死 |
| U-Mamba2(TF3 冠军,KCL) | 77 类(含根/髓/种植/冠桥) | **CC BY-NC 4.0** | 未单独发布 | ✅ | ✅ | ❌ | 中 | ❌ 代码即 NC |
| Cui 2022(Nat Commun) | 逐牙+牙槽骨(Dice 94.1%) | 无 LICENSE | **因商业原因不发布** | ✅ | ❌ | ❌ | 停滞(2022) | ❌ |
| T-Mamba | CBCT SOTA 分割 | MIT | 未核实 | ✅ | ❌ | ❌ | 中 | ⚠️ |

### 2.2 口内扫描网格分割(与 RE.0 现模态同域)

| 方案 | 能力 | 许可 | 权重 | 维护 | 商用 |
|---|---|---|---|---|---|
| MeshSegNet(IEEE TMI 经典) | 网格多尺度逐牙分割 | MIT | 未核实明确链接 | 当日仍活跃(2026-11-28) | ✅(权重待核) |
| ToothGroupNetwork(3DTeethSeg'22 冠军) | 点云/网格分组+编号 | **无 LICENSE** | Google Drive 公开 | 停滞(2024-07) | ❌ 风险高 |
| TCATSeg / 3DTeethSAM(SAM2, IoU 91.9%) | 新方法 | 待核 | 待核 | 新 | ⚠️ |

### 2.3 全景片(2D)方向

| 方案 | 能力 | 许可 | 商用 |
|---|---|---|---|
| DENTEX 挑战(官方基线 HierarchicalDet) | 象限/FDI 枚举/4 类病灶(含阻生牙) | MIT 代码;**数据许可矛盾**(Zenodo CC BY 4.0 vs README/HF CC BY-NC-SA) | ⚠️ 需书面澄清 |
| OralBBNet + UFBA-425 | 全景实例分割+FDI | Apache-2.0;数据 CC BY 4.0 | ✅ |
| awerdich/dentexmodel | 检测+分类 | CC BY 4.0 | ✅ |

### 2.4 修复设计 CAD 开源(2026 年新格局,详见 RESTORATION_SOLUTION.md)

| 项目 | 能力 | 许可 | 商用 |
|---|---|---|---|
| **DentCraft(elnajar1)** | **单冠端到端**:边缘线(描迹+测量)→就位道+倒凹报告→粘接间隙→解剖牙形(含用户 STL 牙形库导入)→邻接/咬合距离图→厚度检查→STL/PLY/OBJ 导出+headless CLI;桥/嵌体/贴面=roadmap 未实现 | **MIT OR Apache-2.0 双许可** | ✅(自认未达生产、非认证器械) |
| **DQ Dental CAD(ZoliQua)** | **冠+嵌体+桥**;边缘线自动检测+手动编辑;就位道+倒凹热图;intaglio 间隙;RBF 牙形变形;**QC 门槛(水密/壁厚/连接体截面积/margin fit 不过禁止导出)**;Web 端 | **Apache-2.0** | ✅(署名;MVP beta) |
| ODC(patmo141/odc_public) | Blender 插件:底座/倒凹/夹板;无冠设计 | **无许可声明+2021 停更** | ❌ 避免 |
| ToothCraft(VISAPP 2026) | **AI 冠补全**(SDF 扩散,邻牙+对颌上下文) | 代码 AGPL-3.0(可购商业授权);**权重 CC BY-NC 4.0(90 天内部测试)** | ⚠️ |
| VBCD(MICCAI 2025) | AI 冠生成 | **无许可文件** | ❌ 不引入代码 |
| 几何库 | Open3D/trimesh(MIT)、libigl(MPL-2.0)可用;PyMeshLab(GPL-3.0)闭源避开;CGAL 闭源需购 | — | — |

### 2.5 数据集(缺牙方向 2025-2026 新发布)

| 数据集 | 内容 | 许可 | 商用 |
|---|---|---|---|
| **Feng 2026(Sci Data,邵逸夫医院等)** | **158 例 CBCT/501 缺牙位点,85 例 3D 标注+检测代码**——任务书所指「2026 缺牙 CBCT 专用数据集」即此 | **CC BY 4.0**(数据);论文 CC BY-NC-ND | ✅ |
| ToothFairy 系列(TF1/2/3:443/530/532 例) | 42/77 类,含 32 牙 FDI、冠桥种植(TF2/3) | **CC BY-NC-SA 4.0** | ❌ 只能科研 |
| DentVoxel | 100 CBCT/38 结构 | CC BY 4.0 | ✅ |
| UFBA-425 | 425 全景 FDI | CC BY 4.0 | ✅ |
| CTooth | 22 例标注 CBCT | CC BY 4.0(以 Kaggle 页终核) | ✅ |
| Teeth3DS+(1800 口扫/23,999 牙) | 口扫 3D FDI | OSF "Other"(未明示) | ⚠️ 书面确认 |
| AKUDENTAL | 333 全景,含缺牙间隙标注 | CC BY-NC-SA | ❌ |
| MMDental | 169 患者混合影像 | 未明确,PhysioNet 认证 | ⚠️ 申请制 |

### 2.5 开源格局要点

1. **「分割+编号」层已经商品化级别成熟且可商用**(TotalSegmentator/ToothSeg),RE.0 不应自研该层。
2. **「缺牙判定」层开源空白**:没有开源项目输出牙位级缺牙状态;Feng 2026 数据集是唯一 CC BY 4.0 的缺牙专项数据。
3. **「修复设计 CAD」层开源几乎空白**(详见 RESTORATION_SOLUTION.md)。
4. 中文社区无原创 CBCT 逐牙分割开源(多为英文项目转述)【二手】。

---

## 3. 商业产品全景(监管编号均经 FDA 库/官网原文核验)

### 3.1 诊断/识别类(对标 RE.0 缺牙识别)

| 产品 | 核心能力 | 公开 API | 监管(关键编号) | 可集成性 |
|---|---|---|---|---|
| **Denti.AI Auto-Chart** | **缺牙+牙位编号+冠/桥/种植/充填/根管识别**(全景/根尖/咬翼;牙位检测灵敏度 97.4%/PPV 99.6%) | 无 | **FDA K222054**(2022-11,缺牙+修复体识别最完整公开监管证据)+K230144 | ★★★(PMS 直写) |
| Diagnocat | CBCT AI 报告(2D 25 种/3D 65+ 异常;种植报告含**缺牙自动识别**;分割导出 STL) | 伙伴 API,无公开文档 | **FDA K251072**(Segmentron Viewer,CBCT 牙齿分割,2025-09)+K252934(PARL);CE 标识(证书号未公开) | ★★★ |
| Pearl | 2D 多病灶;**Second Opinion 3D=首个 FDA 清除的牙科 CBCT AI**(K242989,2025-05);Panoramic K250525 | 无(40+ 影像/PMS 原生集成) | K210365/K242989/K250525 | ★★★ |
| Overjet | 龋病勾画+骨水平+CBCT 辅助(累计约 12 张清除) | 无 | K210187、K241684 等 | ★★★ |
| Videa | 龋病 Assist(K232384 含全景)+K251002;唯一 FDA 清除的儿童牙科 AI | 无 | K232384/K251002 | ★★★ |
| 领健 e看牙 | 「AI看牙」37+ 问题,宣称综合准确率约 94% | 开放平台入口存在但文档不公开(需联系获取) | 待确认 | ★★ |
| 牙医管家(睿知影) | CBCT/全景 AI,宣称约 60s 出结果 | 否 | 待确认 | ★★ |
| **羽医甘蓝** | 龋病全景辅助检测——**国内首张口腔 AI 三类证** | 待确认 | **国械注准20253080393**(2025-02-18) | ★ |
| 先临三维 Aoralscan | 口扫内置 AI 分牙/FA 点/缺牙区拾取 | 否(设备内置) | 设备类注册 | ★★ |
| 联影智能 uAI | CBCT 牙齿/牙槽骨分割有研究发表;**未见口腔三类证/商用产品页** | — | 待确认 | — |

### 3.2 修复设计 CAD(对标 RE.0 修复路线)

| 产品 | 集成边界 | 关键事实(已核验) | 可集成性 |
|---|---|---|---|
| **Relu(Automate/Creator/Hosted Engine)** | **唯一公开 REST API + OpenAPI 规范**(docs.relu.ai,api.automate.relu.ai/redoc);4 种集成路径(下单 API/Inbox/**iframe 嵌入查看器**/Agents);FDI(ISO 3950)统一牙位 | 覆盖冠桥模型/托盘/夜磨牙垫/正畸/CBCT 分割/**种植规划**;CE MDR 种植规划认证(2025-10)+Creator FDA 清除(编号待确认);按 credits 计费,无席位费 | **★★★★★** |
| **Dentbird(韩)** | **公开 AI API 入口**(dentbird.com/business/ai-api,面向集成伙伴):AI 边缘线+云端冠设计 | 条款/定价/监管待确认 | ★★★★(待谈) |
| Dentsply DS Core | 平台级开放 API(open.dscore.com;参考文档在伙伴登录墙后);Imaging 3 份 OpenAPI 3.0 规范完全公开(非 DICOM) | 与 Pearl 经 DS Core 联动是示范案例 | ★★★★ |
| 3Shape Unite | **PMSWEB REST API**(面向 PMS 对接,官方集成指南公开);无自助开发者门户;深度集成需商务签约 | Dental System 2025 内置 AI 边缘线检测 | ★★★ |
| exocad DentalCAD(Core/Ultimate) | **无公开 API/SDK**;开放的是文件格式(STL/XML/DICOM 导入)+CAM 对接+OEM 插件(不对公众);母公司 Align Technology(2020 收购,非 Hexagon/Dentsply) | Perpetual+Flex 双轨;Ultimate 永久约 $6,000-9,000+(经销商标价) | ★★(文件级) |
| Planmeca Romexis 7 | 开放格式+启动第三方应用;无公开 mAI API | AI 分割(牙/神经管/颌骨/气道/窦)+AI 种植导板 | ★★ |
| Dentbird(韩) | 在线冠设计 CAD;**有公开 AI API 入口**(business/ai-api) | 条款待确认 | ★★★★ |

### 3.3 商业格局要点(已核验)

1. **修复设计层只有 Relu 一家真正公开 API 化**(REST+OpenAPI+iframe 嵌入);exocad/3Shape 的「开放」是文件格式与 PMS 对接,不是设计能力 API。
2. **缺牙+修复体识别的商业标杆是 Denti.AI K222054**(FDA 原文可查:缺牙、牙位、冠、桥、种植体、充填体、根管)——这直接证明「任务书 B 部分」的识别目标在监管层面是可达成、可注册的。
3. Diagnocat K251072 证明「CBCT 牙齿自动分割+可视化」作为独立 Class II 器械在美国的注册路径已走通(2025-09)。
4. **国内口腔 AI 三类证极稀缺**:影像诊断类公开可证实的只有羽医甘蓝一张(龋病全景);CBCT AI 三类证未见获批报道。110+ 张全国 AI 三类证里牙科占比极低——对 RE.0 是壁垒也是机会。
5. 其余定价、CE 证书号、各家 API 条款均标「待供应商确认」,未做推测。

---

## 4. 文献层补充(与 RE.0 七态相关的学术证据)

详见仓库文献综述 `research/missing_tooth/01_cbct_missing_tooth_literature_review.md`(44 篇,全部带 URL)。关键数字:

- CBCT 分割+编号:Dice 92-94%(Cui 2022 Nat Commun 多中心 4938 例;ToothSeg 2025 JBHI);
- CBCT 缺牙区检测:Gerhardt 2022 报告 99%、Bayrakdar 2021 约 95.3%——**均为小样本单中心自评,不可复现**;
- 全景缺牙区检测:Park 2022 mAP@0.5 仅 59.09%(170 例合成 37,323 样本);先天缺牙象限分类敏感性仅 0.635(Kim 2024);
- **结论:FDI 牙位级七态缺牙识别无文献先例,是融合层空白;各证据源(骨/序列/对称/阻生/FOV)单独有效但从未被统一建模**。

---

## 5. 对 RE.0 的全景结论

1. L2(分割编号)**直接集成**:TotalSegmentator teeth(CBCT)——许可干净、含修复体类、维护活跃。
2. L3(缺牙判定)**自研为主**:七态引擎已建成,补证据供给侧(CBCT 基座 E1'/E2'/E4'+人工标注)+ Feng 2026 数据评测。
3. L5(修复设计)**集成优先**:Relu API 路线;exocad/3Shape 走生态合作;自研修复 CAD 不现实(开源空白+几何复杂度)。
4. 监管与数据合规是所有路线的共同前置(见许可报告 §8)。
