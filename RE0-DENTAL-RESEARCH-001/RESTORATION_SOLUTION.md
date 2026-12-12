# RESTORATION_SOLUTION.md — 补牙与牙齿修复技术路线

> 日期:2026-11-28 · 依据:商业调研(Relu/exocad/3Shape/FDA 编号)+ 修复 CAD 开源调研(DentCraft/DQ/ODC/ToothCraft)+ RE.0 内审。
> 任务书红线:**不要把普通牙齿分割模型误认为修复设计系统**;exocad/3Shape 的集成边界按公开证据说话。

---

## 1. 结论先行

1. **修复设计 = RE.0 完全空白的能力**(内审 §7.3:reserved 工具占位+诚实拒答,无一行 CAD 代码)。
2. **开源世界已出现真正可用的修复 CAD**:DentCraft(单冠端到端,MIT/Apache-2.0)与 DQ Dental CAD(冠/嵌体/桥+边缘线自动检测+QC 门槛,Apache-2.0)。两者都不含 AI 权重、都自认未达生产/未认证——但它们证明了「单冠全流程的几何管线」不再是从零自研的命题。
3. **商业 API 化只有一个真选项**:Relu Automate(公开 REST API+OpenAPI+iframe 嵌入,CE MDR 种植规划);Dentbird 有公开 AI API 入口(AI margin line)待谈;exocad/3Shape **没有公开设计 API**,集成边界是文件格式与伙伴生态。
4. **推荐主路线:A 线商业集成为交付主力,B 线开源为技术储备与成本杠杆**,自研只做「FDI 状态→设计参数单」与 QC 环节——修复 CAD 核心(边缘线/就位道/咬合/厚度)不自研。

---

## 2. 需求拆解(任务书 C 部分 → 能力项)

| 能力项 | 开源覆盖 | 商业覆盖 | RE.0 现状 |
|---|---|---|---|
| 直接充填(树脂) | ✗(无开源;CAD 一般不做直接充填) | ✗(属临床操作,非 CAD) | 无 |
| 嵌体/高嵌体(inlay/onlay) | DQ:✅(同冠流程) | Relu/exocad/3Shape ✅ | 无 |
| 贴面(veneer) | ✗(均 roadmap) | Relu/exocad ✅ | 无 |
| **单冠(crown)** | **DentCraft ✅ 端到端;DQ ✅** | Relu Automate ✅/exocad ✅ | 无 |
| **固定桥(bridge/pontic/connector)** | **仅 DQ ✅**(DentCraft roadmap) | Relu ✅/exocad ✅ | 无 |
| 种植修复(abutment/冠) | ✗(开源无;规划类 BDENTAL 仅导板) | Relu ✅(种植规划+CE)/3Shape Implant Studio ✅ | 无 |
| 边缘线识别(margin line) | DentCraft(描迹+测量)/DQ(**自动检测+手动编辑**) | Dentbird AI API(公开入口)/3Shape 2025 内置 AI | 无 |
| 就位道+倒凹(insertion path/undercut) | DentCraft ✅(轴选择+倒凹报告)/DQ ✅(热图) | Relu/exocad ✅ | 无 |
| 粘接剂间隙(cement gap) | DentCraft ✅(可配置+margin seal)/DQ ✅(intaglio 间隙面) | ✅ | 无 |
| 解剖形态/牙形库 | DentCraft(参数化+**用户 STL 牙形库导入**)/DQ(RBF 变形) | ✅(商业库) | 无 |
| 邻接/咬合检查 | DentCraft ✅(距离图)/DQ ✅(QC 门槛含连接体截面积) | ✅ | 无 |
| 厚度检查(材料最小厚度) | DentCraft ✅(材料预设:氧化锆/二硅酸锂/PMMA/蜡)/DQ ✅ | ✅ | 无 |
| STL/CAD 数据输出 | DentCraft ✅(STL/PLY/OBJ+headless CLI)/DQ ✅(QC 不过禁止导出) | ✅ | 无(有单牙 STL 分割导出,非设计) |
| CAM/人工审核 | hyperDENT/vhf 开放 CAM 架构(文件级) | ✅ | 无 |
| 人工审核闭环 | — | 技工所流程 | RE.0 有 QC/审核框架可复用 |

---

## 3. 路线 A:复用成熟商业 CAD/CAM(交付主力)

### A1. Relu Automate(唯一公开 API,首选对接对象)

- **证据**:公开开发者文档 docs.relu.ai + OpenAPI 规范(api.automate.relu.ai/redoc);按实验室发放 API key;FDI(ISO 3950)牙位;4 种集成路径(API 下单/Inbox 拉取/iframe 嵌入查看器/Agents 规则化下单);覆盖冠桥模型、托盘、夜磨牙垫、正畸模型、**CBCT 分割、种植规划**;CE MDR 种植规划认证(2025-10);按 credits 计费、无席位费。
- **对接方式**:RE.0 出「病例 STL/扫描数据+缺牙七态报告+设计参数单」→ Relu API 下单设计 → iframe 嵌入 Relu 查看器供医生/技工审核 → STL 回流 RE.0 QC → 交付。
- **风险**:商用 API 条款细则未公开(待供应商确认);文档域名重定向到 eu.virtualpatientengine.com(与 VPE 关系需澄清);**患者数据出境/云处理合规**需评估;credits 成本模型需按量测算。

### A2. Dentbird(韩国,待谈的 AI margin line API)

- 公开 AI API 入口(dentbird.com/business/ai-api,面向集成伙伴,浏览器端 AI 设计冠);AI 边缘线检测是其卖点。
- 定位:若只需要「AI 边缘线+冠设计」点状能力而非全流程外包,比 Relu 更轻。条款/定价/监管待确认。

### A3. exocad / 3Shape(文件级集成,生态合作)

- **公开证据边界**:exocad 无公开 API/SDK(开放=文件格式 STL/XML/DICOM 导入+CAM 互操作+OEM 插件不对公众);3Shape 有 PMSWEB REST API(面向 PMS 对接,非设计能力),Unite 应用生态需伙伴签约。
- **可行集成模式**(不假设未公开接口):RE.0 生成「病例包(扫描 STL+缺牙报告+设计参数单)」→ 技工所在 exocad/3Shape 内设计(人工)→ 设计 STL 回流 RE.0 做 QC(水密/厚度/接触点核对)→ 归档。**RE.0 的价值位=上游智能分诊+下游 QC 归档,CAD 保持人工。**
- 若未来要深度嵌入,走 exocad 整合伙伴/3Shape Unite 应用计划(商务门槛,待供应商确认)。

### A4. Dentsply DS Core(平台级备选)

- open.dscore.com 平台 API(伙伴登录墙后)+ 完全公开的 3 份 Imaging OpenAPI(非 DICOM);已验证第三方 AI(Pearl)经 DS Core 集成的先例。适合与 Dentsply 设备生态绑定的场景。

## 4. 路线 B:开源修复 CAD 作为自研基础(技术储备)

### B1. 候选对比

| 项 | DentCraft(elnajar1) | DQ Dental CAD(ZoliQua) | ODC(patmo141) | ToothCraft(ikarus1211) |
|---|---|---|---|---|
| 许可 | **MIT OR Apache-2.0(双许可自选)** | **Apache-2.0** | **无许可声明(不可用)** | 代码 AGPL-3.0(可购商业授权);**权重 CC BY-NC 4.0** |
| 功能 | 单冠端到端(margin/就位道/间隙/牙形库/邻咬/厚度/导出+headless CLI) | **冠+嵌体+桥**;边缘线自动检测+编辑;就位道热图;QC 门槛(水密/壁厚/连接体截面积/margin fit 不过禁止导出);Web 端 | Blender 插件:底座/倒凹/夹板;无冠设计 | **AI 冠补全**(SDF 扩散,邻牙+对颌上下文) |
| 形态 | 桌面 .exe+CLI | Web(React+Three.js+manifold WASM) | Blender 2.8 | Python+HF 权重 |
| 成熟度 | v0.2.1,137 commits,自认「未达生产、非认证器械」 | MVP beta,248 commits,合成 fixtures+少量真实扫描 | **2021 停更** | 论文级(VISAPP 2026) |
| 商用判定 | ✅ 可商用(宽松双许可) | ✅ 可商用(署名) | ❌ 避免 | ⚠️ AGPL 传染+权重 NC(90 天内部测试例外) |

### B2. B 线的正确用法

1. **自研底座**:以 **DentCraft(单冠 CLI 最干净)+ DQ(桥/QC 门槛参考)** 的架构为参照,MIT/Apache 许可允许直接 fork 改造且闭源商用——这是合法的。
2. **AI 冠生成实验位**:ToothCraft 权重 NC 只允许 90 天内部测试——可用于验证「AI 冠补全」在 RE.0 数据上的效果上限;若验证通过,自训(合成预备体数据)或购买商业授权是两条后续路径;VBCD 无许可文件,仅论文参考。
3. **牙形库**:DentCraft 支持导入用户 STL 牙形库并保持毫米尺度——RE.0 的 600 例逐牙 STL 恰是现成的「真实牙形库」原料(许可补齐后)。
4. **明确不做**:把开源修复 CAD 直接当生产工具(双方自认非认证器械),或把 ODC(无许可+停更)引入任何链路。

### B3. 几何库选型(若 B 线自研)

| 库 | 许可 | 商用 |
|---|---|---|
| Open3D / trimesh | MIT | ✅(RE.0 已在用 trimesh) |
| libigl | MPL-2.0 | ✅(文件级 copyleft) |
| CGAL | GPL/LGPL+商业双轨 | 闭源需购买 |
| PyMeshLab | GPL-3.0 | ❌ 闭源传染,避开 |

## 5. 推荐组合(具体到交付形态)

```
RE.0(缺牙七态+FDI 状态+QC 框架)
  │ ①病例分诊:七态报告→「可修复位清单+设计参数单」(自研,轻)
  │ ②设计主力:Relu API(冠/桥/种植规划)或 Dentbird AI(边缘线点状)
  │            exocad/3Shape=技工所人工文件流(非 API)
  │ ③AI 实验:ToothCraft 90 天内部评测(权重 NC 例外)→决定是否自训
  │ ④回流 QC:设计 STL→RE.0 QC(水密/厚度/接触)+人工审核(现有框架)
  │ ⑤储备:DentCraft/DQ fork 改造(许可干净)作为自研底座
  └ ⑥交付:STL/PLY→CAM(hyperDENT 文件流)或直接技师
```

**「必须自研」清单(修复方向)**:①FDI 状态→设计参数单生成器(缺牙位/材料建议/对颌信息);②修复产物 QC(与现有 qc.py 框架同构);③多系统适配层(Relu/exocad 文件格式归一)。**不自研**:边缘线检测、就位道、咬合调整、冠形态生成。

## 6. 直接充填与多模态补充说明

- 直接充填(树脂)不属于 CAD/CAM 设计范畴,开源与商业 API 均无此能力——RE.0 应把「充填」定位为**牙位状态标注**(现有修复体识别缺失),而非设计功能。
- 种植修复的规划能力:Relu(CE MDR 认证)是唯一 API 化选项;3Shape Implant Studio 需生态合作;开源仅 BDENTAL(导板向)。
- 嵌体/贴面:开源仅 DQ(嵌体);贴面开源无——商业路线覆盖。

## 7. 风险登记

| 风险 | 缓解 |
|---|---|
| Relu 商务条款/数据出境 | POC 前签 DPA;条款书面化;备选 Dentbird/文件流 |
| 开源 CAD 非认证器械 | 定位为「研发底座/内部工具」,产品交付走商业 CAD+人工审核 |
| AGPL/NC 误用 | ToothCraft 仅限 90 天内部评测并记录;VBCD 不引入代码 |
| 监管(SaMD) | 修复设计输出若进入临床决策链,按目标市场注册路径单独立项(许可报告 §8 R7) |
| 牙形库来源 | RE.0 自有 600 例逐牙 STL(许可补齐后)或商业库授权 |
