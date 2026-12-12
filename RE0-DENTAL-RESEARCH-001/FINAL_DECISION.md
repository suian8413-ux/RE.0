# FINAL_DECISION.md — 最终推荐方案与选型结论

> 日期:2026-11-28 · 汇总:内审 4 项 + 外部调研 3 项 + 仓库文献综述;所有关键事实经官方原文核验(许可=LICENSE/Zenodo/HF 原文;监管=FDA 库原文;能力=file:line 代码证据)。
> 本文是任务书第八节 8 份报告的收官,直接回答第九节 10 个问题。

---

## 一、总决策(一句话版)

**RE.0 的缺牙识别走「自有七态引擎 + 外部成熟分割编号基座(TotalSegmentator/ToothSeg)+ 自建标注校准」路线;修复设计不自研核心,走「Relu API 商业集成为主 + DentCraft/DQ 开源储备 + exocad/3Shape 文件级协作」;所有路线的共同前置是补齐 RE.0 自有数据的授权链。**

## 二、三分类清单

### 2.1 直接集成(授权、接口、技术条件满足)

| # | 项 | 理由与证据 | 成本 | 风险/前置条件 |
|---|---|---|---|---|
| D1 | **TotalSegmentator `-ta teeth`**(CBCT 分割+FDI 11-48+牙髓+冠/桥/种植体) | 代码+权重均 Apache-2.0 开放组(README 原文);3184★ 活跃维护;CLI 一行部署 | 3-6 周(容器+DICOM 层+证据接合) | CBCT 适配性需实测;建议向维护方邮件确认权重商用留档 |
| D2 | **DentalSegmentator**(颌骨/牙弓 5 类底座) | Apache-2.0 代码+CC BY 4.0 权重(Zenodo 原文) | 2-4 周 | 仅粗类,定位辅助 |
| D3 | **Feng 2026 缺牙 CBCT 数据集**(158 例/501 缺牙位) | CC BY 4.0(论文 Data availability 原文);ScienceDB 公开 | 下载+适配 1 周 | 标注是包围盒非逐牙 mask |
| D4 | DentVoxel / UFBA-425 / CTooth(自训数据补充) | CC BY 4.0(API/页面原文) | 各 1 周 | — |
| D5 | Qwen3-VL-4B(现役 VLM) | Apache-2.0,已在用 | 0 | 复核模型卡留档 |

### 2.2 适配后集成(技术可行,需封装/转换/流程改造)

| # | 项 | 缺口 | 适配成本 | 前置条件 |
|---|---|---|---|---|
| A1 | **ToothSeg**(FDI 逐牙+self-correction) | 代码 Apache-2.0+权重 CC BY 4.0 已核验,但训练数据 ToothFairy2 为 NC-SA(数据→权重链法务定性未决);nnU-Net 格式适配 | 4-8 周 | 权重商用一次书面确认;与 D1 A/B 实测后二选一 |
| A2 | **Relu Automate API**(修复设计) | 公开 REST+OpenAPI,但商务条款/数据出境/credits 成本未定 | POC 2-4 周→生产 6-10 周 | DPA 签署;VPE 域名关系澄清;数据合规评估 |
| A3 | **Dentbird AI API**(边缘线 AI) | 公开 API 入口,条款未公开 | 待谈 2-4 周 | 供应商书面确认 |
| A4 | **exocad / 3Shape**(技工协作) | 无设计 API;开放=文件格式+生态伙伴 | 文件流水线 4-8 周;深度嵌入需商务签约 | 明确「RE.0=上游智能+下游 QC,CAD 保持人工」定位 |
| A5 | ToothFairy2/3 数据(科研验证) | **CC BY-NC-SA:只进科研环境,商用链路物理隔离** | 数据治理 | 法务确认隔离边界 |
| A6 | 领健/牙医管家等国内渠道 | 接口文档不公开 | 商务洽谈 | 待供应商确认 |

### 2.3 必须自研

| # | 项 | 为什么没有现成物 | RE.0 现状(证据) | 工作量 |
|---|---|---|---|---|
| S1 | **七态缺牙判定引擎(融合层)** | 文献 44 篇无一输出牙位级七态;开源无缺牙状态项目;Denti.AI 有能力但无 API | 七态+8 路证据+R0-R8 决策表+置信度融合已实现并接入工具链(`src/missing/`) | P0-P1:3-6 周(合流+校准) |
| S2 | **证据权重校准+人工修正闭环** | 外部基座只给存在性;人工确认是临床安全边界 | 标注版本链已实现(分支);缺 UI 回写+回填机制 | P1:2-3 周 |
| S3 | **缺牙评测集与验收口径** | 公开基准不存在(Gerhardt 99% 不可复现 vs Park 59 mAP) | test fold 90 例从未评测 | P1:100 例标注,4-6 周(2 标注员) |
| S4 | 口扫 14 类分割(保持现有) | 同模态开源替代要么权重不明(MeshSegNet)要么无许可(ToothGroupNetwork) | 已实测(RTX 5060,0.42s/534MB) | 维护性投入 |
| S5 | FDI 状态→设计参数单生成器 + 修复产物 QC | 外部 CAD 不含;与现有 qc.py/七态框架同构 | QC 框架可直接扩展 | 2-3 周 |
| S6 | **修复设计核心(边缘线/就位道/咬合/冠形态)——明确不自研** | 商业 CAD 不开放 API;开源 DentCraft/DQ 已证明可行但非生产级;自研投入产出比极差 | — | 0(走集成);储备:DentCraft/DQ fork(许可干净) |

## 三、被否决的选项(附理由)

| 选项 | 否决理由 |
|---|---|
| U-Mamba2(TF3 冠军)做商用分割 | 代码即 CC BY-NC 4.0,禁商用 |
| OralSeg | 代码 Apache 但权重 CC BY-NC 4.0,商用被权重卡死 |
| Cui 2022 | 权重因商业原因不发布(README 原文)+仓库无 LICENSE+停更 |
| ToothGroupNetwork | 无 LICENSE(默认版权保留)+checkpoint 渠道非正式 |
| ODC(patmo141) | 无许可声明+2021 停更 |
| VBCD | 无许可文件 |
| 把 ToothFairy 系数据用于商用训练 | CC BY-NC-SA,且 SA 有传染风险 |
| PyMeshLab/CGAL 进闭源产品 | GPL 传染/商业许可费;用 Open3D/trimesh/libigl 替代 |
| 用 VLM 独立判断缺牙 | RE.0 validators 架构已证明几何+校验器解耦更可靠;VLM 只做解释 |
| 假设 exocad/3Shape 有开放设计 API | 公开证据明确:无公开 API/SDK,只有文件格式与伙伴生态 |

## 四、任务书第九节:十个问题的明确回答

**Q1 RE.0 当前已经真正具备什么能力?**
1. 口扫表面网格→15 类(背景+每颌 14 颗 FDI)3D U-Net 分割→FDI 编号→逐牙 STL/GLB 导出→QC(牙数/智齿禁出/STL-GLB 成对)→SQLite 登记/导出的完整工程链,实测工件在案(166 病例、890+890 登记记录、RTX 5060 0.42s/534MB 基线);
2. 判颌分类器(val n=240 acc 1.0,规模小需谨慎);
3. **七态缺牙证据引擎 v1**(8 路证据+R0-R8+置信度+版本化标注,已接 Agent 工具链;分支上骨证据 v2+写入 API+三维工作台,32 回归绿,未合流);
4. 25 工具统一注册表+票据授权+规划→执行→QC→verify→交付的 v5 工作流;
5. VLM(Qwen3-VL-4B)路由与渲染图 QC 解释,与确定性指标矛盾即丢弃。
**注意**:分割精度数字(0.87)只是代码注释宣称,无 per-class 工件;数据许可链条空白。

**Q2 哪些成熟方案可以直接拿来使用?**
TotalSegmentator teeth 任务(CBCT 分割+FDI+修复体类,Apache-2.0 双许)、DentalSegmentator(颌骨底座)、Feng 2026/DentVoxel/UFBA-425/CTooth 数据集(均 CC BY 4.0)、Qwen3-VL(现役)。

**Q3 哪些方案值得下载、独立部署和实测?**
① TotalSegmentator teeth vs ② ToothSeg(CBCT 逐牙 A/B 实测,二选一进生产);③ DentalSegmentator(快速验证 DICOM 接入层);④ Feng 2026 数据(缺牙评测种子);⑤ DentCraft v0.2.1(单冠 CLI 评估自研储备价值);⑥ ToothCraft 权重(90 天内部评测 AI 冠补全上限,NC 例外条款内)。

**Q4 哪些方案虽然优秀,但因许可证不能用于商业产品?**
ToothFairy 全系数据(CC BY-NC-SA)、U-Mamba2(代码 NC)、OralSeg 权重(NC)、ToothCraft 权重(NC,90 天评测例外)、DentalCraft-dnviti(PolyForm NC)、VBCD/ODC/ToothGroupNetwork(无许可)、Cui 2022(权重不发布)、DENTEX(许可矛盾未澄清前按 NC-SA 处理)、PyMeshLab/CGAL(GPL 闭源限制)、AKUDENTAL(NC-SA)。

**Q5 缺牙识别最可靠的技术架构是什么?**
「**多证据融合状态机**」:外部成熟分割编号基座输出 FDI 实例集(E1')+CBCT 骨证据(E2')+修复体类(E4')+口扫质心/间隙/对称(E1/E3/E8)+阻生几何(E5)+FOV 几何(E6)+人工标注 → 统一注入七态状态机(8 路加权+矛盾惩罚+R0-R8 决策+置信度 clamp+UNDETERMINED 兜底)→ 人工修正闭环回灌校准。**单分割差集绝不直接判缺牙**(Zhou 2025 错例:漏检误判残根;Park 2022 全景缺牙 mAP 仅 59)。RE.0 已实现该架构 80%,这是文献与开源双重空白中的差异化位置。

**Q6 补牙、嵌体、牙冠、桥体应该如何复用成熟技术?**
- 冠/桥/嵌体/种植设计:**Relu Automate API**(唯一公开 REST+OpenAPI+iframe,CE MDR)为交付主力;Dentbird AI API(边缘线)为点状备选;
- exocad/3Shape:技工所人工文件流(STL 包+设计参数单+回流 QC),不假设 API;
- 充填:定位为牙位状态标注,非设计功能;
- 自研只做「FDI 状态→设计参数单」+「修复产物 QC」;储备底座=DentCraft(MIT/Apache-2.0,单冠端到端)+DQ(Apache-2.0,含桥+QC 门槛)。

**Q7 哪些能力必须由 RE.0 自己开发?**
① 七态缺牙判定融合引擎的供给侧升级与校准;② 人工修正闭环(UI 回写+回灌);③ 缺牙评测集与验收;④ DICOM/NIfTI 接入层(从零);⑤ FDI→设计参数单生成器;⑥ 修复产物 QC 扩展;⑦ 商用训练数据链(许可补齐/自建)。修复 CAD 核心与 CBCT 分割编号**不**自研。

**Q8 下一阶段最值得优先做的三件事?**
① **合流缺牙分支**+E2 骨证据进主树+E5 阻生几何规则(P0,1-2 周,零训练,工程收口);
② **人工标注闭环+权重校准+100 例七态评测集**(P1,3-6 周,把「自研七态引擎」从无标定变成有验收);
③ **TotalSegmentator teeth 容器试装 A/B ToothSeg + Relu API 商务 POC**(P1-P2 并行,锁定 CBCT 基座与修复集成两大外部依赖)。
贯穿红线:**数据授权链排查(P0-6)不解决,任何商用训练不启动。**

**Q9 预计需要哪些 GPU、数据、人员和开发成本?**
- GPU:现有 RTX 5060 Laptop 8GB 够推理(TotalSegmentator/ToothSeg 典型 <8GB)与合成训练;若复训/自训缺牙感知模型,租 24GB(A100/4090)按需 2-4 周;
- 数据:下载约 10-20GB(Feng2026+DentVoxel 等);自建标注 200 例(口扫 100+CBCT 100),2 名牙科背景标注员 4-6 周;
- 人员:P0-P1=1-2 工程师×6 周;P2=1-2 工程师+1 算法×12 周;商务 0.5 人月(Relu/exocad 询价);
- 不可控成本:数据授权链(若需重新采集则重估)与 Relu credits 用量(POC 后测算)。

**Q10 有哪些尚未解决的关键风险?**
① **RE.0 数据授权链空白**(最高优先级,不可控);
② ToothSeg「数据→权重」链的法务定性(CC BY 4.0 权重 vs NC-SA 训练数据)未决;
③ 缺牙判定无公开基准,精度只能靠自建评测背书;
④ Relu 商务条款/数据出境未定(且文档域名出现 VPE 重定向待澄清);
⑤ 监管路径(SaMD/医疗器械注册)未立项——Denti.AI K222054/Diagnocat K251072 证明可行,但 RE.0 未启动;
⑥ 多 AI 并行开发的分支管理(缺牙线未合流、主树 148 条未提交变更);
⑦ CBCT 场景下 TotalSegmentator 的实测鲁棒性(任务基于 TF3/CT)。

---

## 五、8 份报告索引

| 文件 | 内容 |
|---|---|
| DENTAL_AI_RESEARCH_OVERVIEW.md | 国内外方案全景(开源五层+商业+文献) |
| RE0_INTERNAL_ASSET_AUDIT.md | RE.0 能力与资产审计(15 章,file:line) |
| MISSING_TOOTH_SOLUTION.md | 缺牙识别技术路线(七态+证据升级) |
| RESTORATION_SOLUTION.md | 修复设计路线(A 商业/B 开源) |
| LICENSE_AND_COMMERCIAL_RISK.md | 三重许可审计+风险登记册 |
| INTEGRATION_COMPARISON.md | 对比矩阵+三分类 |
| IMPLEMENTATION_ROADMAP.md | P0-P3 路线+资源估算 |
| FINAL_DECISION.md | 本文 |
