# INTRAORAL_SEGMENTATION_FINAL_DECISION.md — 最终推荐与替换决策

> 日期:2026-11-28 · 汇总:失败模式深挖 + 开源/商业调研 + 数据集核验 + 集成架构审计 + 基准设计。
> 证据纪律:全文区分五个层次——**①论文表现优秀 / ②代码可运行 / ③权重可用 / ④商业许可允许 / ⑤真实病例验证通过**;⑤在本阶段为零(基准未执行),所有跨模型精度结论均为条件性,以 P0-P1 实测为最终裁决。

---

## 一、总决策(一句话)

**替换,且是合规必需**:RE.0 当前模型的训练数据已证实为 Teeth3DS(CC BY-NC-ND 4.0),**现有权重商用即违规**;同时其在真实生产分布(32.5% no_cut、~58% 部分弓)上系统性失守。生产架构改为「**适配层+按病例路由**」:开源主线=ToothInstanceNet(MIT,专为完整/部分牙弓设计,权重许可待一次书面确认),商业主线=Dentbird 本地 DLL(CPU 免 GPU、FDI+边界、缺牙容错),并行 POC 后以统一基准实测决选;当前模型保留为对照基线与(若授权谈成)全弓域的可选路由。

## 二、五方案分层定性(五层次矩阵)

| 方案 | ①论文优秀 | ②代码可运行 | ③权重可用 | ④许可允许(商用) | ⑤RE.0 病例验证 |
|---|---|---|---|---|---|
| RE.0 UNet3D(现役) | —(无论文) | ✅ | ✅(本地) | ❌ **训练数据=Teeth3DS NC-ND,商用违规** | ⚠️ 仅网格质量指标(watertight 0%/碎片集中 FDI 42),无 GT 精度工件 |
| **ToothInstanceNet** | ✅(MICCAI 2024+Int Dent J 2025,TLA .9945/TSA .9862/TIR .9803;唯一专做部分弓并定量披露缺牙/残根误差) | ✅(2026-08 仍维护,Docker+多卡) | ✅(Google Drive 官方 ckpt) | ⚠️ 代码 MIT✅;权重训练数据=自有 600 例(自述),**需一次书面确认** | ❌ 待实测 |
| **Dentbird DLL**(Imagoworks) | —(闭源;官网明示缺牙/附件/无色容错) | —(供应商样例评估) | ✅(C++ x64 DLL,CPU 免 GPU) | 🤝 商业授权待谈判 | ❌ 待样例评估 |
| 3DTeethSAM | ✅(AAAI 2026,T-mIoU 91.90 口径) | ✅ | ✅(Google Drive) | ❌ **无 LICENSE**(基座 SAM2 Apache-2.0 但微调 ckpt 未声明) | ❌ |
| ToothGroupNetwork | ✅(挑战赛冠军 .9539) | ✅(但 11GB 显存 batch=1、RTX40 报错) | ✅(Google Drive) | ❌ 无 LICENSE,3 个许可 issue 作者零回复 | ❌(+真实缺牙扫描崩塌实锤 issue #49) |
| MeshSegNet | ⚠️(TMI 2020 经典,14 颗牙上限) | ✅(torch1.13 老栈) | ✅(repo 内,自有 36 例训练) | ✅ **MIT 三链最干净** | ❌ |
| CHOHOTECH 云 API | — | ✅(公开文档+Gitee 样例) | ✅(云服务) | 🤝 合同制;私有化/数据出境待谈 | ❌ |
| TSegLab / PMTSeg / TCATSeg / CrossTooth 等 | 各有论文 | ❌/无权重/无 LICENSE | ❌ | ❌ | ❌ |

## 三、A/B/C/D/E 分类

### A. 可以直接集成(条件满足即动手)
| 方案 | 条件 |
|---|---|
| **ToothInstanceNet** | 权重训练数据一次书面确认(Radboud);集成可立即开始(适配层+基准实测),不阻塞 |
| DCBIA-OrthoLab 挑战模板(Apache-2.0 含 reference model) | 仅作格式适配层参考与冒烟对照,能力不足以生产 |

### B. 适配后可以集成
| 方案 | 缺口 |
|---|---|
| **Dentbird DLL** | 商务条款/样例评估/OEM;技术适配面清晰(ctypes/子进程+FDI 映射) |
| **CHOHOTECH LingOralCloud** | 私有化部署/数据出境/drc 格式转换;POC 3-5 天可启动 |
| Rechenraum SDK | 评估版→条款 |
| Medit Open API | Partner 签约;关键问题=内嵌分割结果可否导出 |
| exocad OEM / 3Shape Unite | 重方案(整引擎/生态),非单点分割 |

### C. 只适合科研验证(许可或产物不满足生产)
3DTeethSAM(无 LICENSE)、ToothGroupNetwork(无 LICENSE+缺牙崩塌+停更)、TSegLab(无产物)、PMTSeg(Apache 但无权重)、TCATSeg/CrossTooth/DBGANet(无 LICENSE)、IOSSAM/TSegFormer/SAMTooth(MIT 无权重)、一切 Teeth3DS 训练权重进商用链(含 RE.0 现役)。

### D. 商业软件/SDK 合作
Dentbird(首选)、Rechenraum(次选)、CHOHOTECH(国内云,可私有化谈判)、Medit/exocad/3Shape(合作制)。**统一 10 问清单见 RESEARCH §3.3。**

### E. 不推荐(否决理由)
ODC(无许可+2021 停更)、VBCD(无许可文件)、DentalCraft-dnviti(PolyForm NC)、PyMeshLab/CGAL 进闭源(GPL)、把 3DTeethSAM/TGN 权重直接商用(许可)、MovumStudio 集成(无 API,仅作基准对比工具)。

## 四、十个问题的明确回答

**1. 当前 RE.0 模型是否应该保留?**
**不保留为生产主力,保留为对照基线。** 两个独立理由任一即成立:①合规——训练数据=Teeth3DS NC-ND,现有权重商用违规;②结构——no_cut(占生产 32.5%)是训练域外分布、部分弓(~58%)无专门处理、体素缝盲导致切缝碎条(FDI 42 最重)、评测缺失导致水平不可知。若商用授权谈成且基准实测显示其在「有标注+全弓」域仍优,可保留为该域的可选路由;否则降级为离线对照+教学资产。

**2. 最值得部署测试的前 3-5 个候选?**
① **ToothInstanceNet**(开源主线,MIT,部分弓专做);② **Dentbird DLL**(商业主线,本地 CPU);③ **CHOHOTECH oral-seg**(国内云,公开文档可立即 POC);④ **Rechenraum SDK**(欧洲本地,评估版);⑤ **MeshSegNet**(许可最干净的对照下限,可选)。

**3. 最佳纯开源方案?**
**ToothInstanceNet**(nnistelrooij/3dteethland)——唯一同时满足:MIT 代码+权重真实可下载+STL/PLY/OBJ 输入+FDI 直出(DP 编号后处理可单独移植)+专为完整/部分牙弓设计+残根/缺牙误差定量披露+2026 仍维护。悬点仅一个:权重训练数据书面确认。

**4. 最佳商业方案?**
**Dentbird AI API(Imagoworks)**——官网原文级证据:C++ x64 Windows DLL、CPU 免 GPU/服务器、FDI+边界输出、"Segments individual teeth even when teeth are missing, attachments are present, or color information is unavailable";本地嵌入=数据不出境。次选 Rechenraum(欧洲本地 SDK)。

**5. 最适合 RE.0 现有硬件(单卡 RTX 5060 8GB,与 VLM 共享)的方案?**
**Dentbird DLL(CPU,零 GPU 占用)——硬件维度最优解。** ToothInstanceNet 推理显存待实测(依赖轻于 TGN,预计可入 8GB,但共享显存治理窗口需实测);3DTeethSAM/TGN(11GB+)不适用。

**6. 完整牙弓与部分牙弓的最佳方案?**
- 完整牙弓:论文口径 3DTeethSAM(T-mIoU 91.90)最高但许可不可;**可用许可内:ToothInstanceNet(TLA .9945/TSA .9862/TIR .9803)与 Dentbird 待实测分胜负**;MeshSegNet 为下限参照。
- 部分牙弓:**开源唯一正面解决方案是 ToothInstanceNet 2025 期刊版**(部分弓增广+DL 对齐+FDI 感知后处理+真实部分弓入训;EMBC 2023 证明其他全弓假设方法在部分扫描上 DSC 0.89→0.22 崩塌);商业侧 Dentbird 官网明示缺牙容错。**这正是 RE.0 生产分布(~58% 部分弓)的命门,当前模型在此域系统性失守。**

**7. 是否需要多模型组合?**
**是,推荐组合路由而非单一模型**:按病例特征路由(有标注+全弓→任选最优;无标注/部分弓/缺牙→ToothInstanceNet 或 Dentbird);统一适配层输出契约,路由显式可配(RE0_SEG_MODEL),禁止静默 fallback。单模型方案在「许可×精度×部分弓×硬件」四维上无全胜者。

**8. 最终推荐的生产架构?**
```
上传网格 → SegmentationBackend(入口契约不变)
             ├ resolve_adapter(RE0_SEG_MODEL 显式选择)
             ├   A: legacy UNet3D(对照/授权后全弓域)   ├ B: ToothInstanceNet 适配器
             ├   C: Dentbird DLL 适配器(CPU)           └ D: CHOHOTECH 云适配器(预留)
             ├ 统一输出:per-vertex FDI → weld→fill_holes→filter→split 导出(复用现有)
             ├ manifest.model.source 显式溯源(禁伪装/禁静默 fallback)
             → 既有下游零改动:登记/QC(加质量门)/渲染/导出/七态缺牙引擎/Agent 工具链
             → 与 CBCT 线经统一 FDI 牙位数据结构汇合(证据 kind 扩展注入七态引擎)
```
改动面 ≈6 文件(适配器框架+路由分支+GPU 常量+守卫改写),4-6 周工程。

**9. 模型替换和迁移成本?**
基准构建+基线评测(P0)2-3 周+2 标注员;候选实测决选(P1)3-5 周(商务异步并行);集成切换(P2)4-6 周工程;合计 **8-12 周到新架构灰度**。下游业务系统(登记/QC/缺牙/导出)零重写——适配层保证「换引擎不动车身」。

**10. 尚未解决的许可证、数据和技术风险?**
| # | 风险 | 等级 |
|---|---|---|
| R1 | **RE.0 现有权重训练数据=Teeth3DS NC-ND,商用即违规**(已证实) | 极高——选型第一权重;出路:udini 授权/换数据重训/外部方案 |
| R2 | ToothInstanceNet 权重训练数据未声明 | 中——一次书面确认(Radboud 响应记录良好) |
| R3 | **跨模型精度对比为零**(基准未执行,本会话 shell 网络受阻) | 高——所有「更好」结论是条件性的;P0-P1 实测是最终裁决;禁止跳过实测直接切换 |
| R4 | 部分弓/缺牙的公开 GT 稀缺(Teeth3DS 天然分布+EMBC 模拟是唯一来源) | 中——基准集以元数据补齐+人工抽查 |
| R5 | 商业条款(价格/OEM/数据驻留/监管属性)全部待谈判 | 中 |
| R6 | 商用路由若含现役模型(授权谈成前) | 高——路由默认值必须指向许可干净模型 |
| R7 | 多 AI 并行的分支管理(主树 149 条未提交变更) | 中——集成动工前协调归属 |

## 五、给决策者的三个选项(供选型确认)

| 选项 | 内容 | 适用 |
|---|---|---|
| **甲:双主线实测决选(推荐)** | P0 基准(2-3 周)→ P1 ToothInstanceNet + Dentbird + 朝厚三线实测(3-5 周)→ P2 按数据切换(4-6 周);商务同步启动 udini 授权询问 | 有 8-12 周窗口,追求自主可控+备份 |
| 乙:商业优先快切 | 跳过开源实测,Dentbird 样例评估→合同→集成(适配器 B),6-8 周上线;开源作后备 | 时间紧,接受外部依赖与谈判成本 |
| 丙:自研修复 | 不换模型:合并生产/增强链路+部分弓增广重训+QC 质量门 | **被否决**:不解决 NC-ND 合规问题,且部分弓域缺数据画像;仅当 udini 授权谈成且实测显示差距可弥补时部分采纳(合并链路部分独立有价值) |
