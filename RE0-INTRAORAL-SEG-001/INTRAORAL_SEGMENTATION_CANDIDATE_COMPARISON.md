# INTRAORAL_SEGMENTATION_CANDIDATE_COMPARISON.md — 候选实测对比

> 状态:基线与 TIN 实测进行中(本文件随实测结果更新)。统一病例=38 例 test fold 分层(76 颌);统一指标见 `INTRAORAL_SEGMENTATION_BENCHMARK.md` §3;评测实现复用 TIN 官方 TLA/TSA/TIR(逐行复刻其 CUDA 语义)。
> 证据纪律:实测数字全部来自本目录 `D:\RE0_SEG_BENCHMARK\results\` 的逐例 JSON;禁止把论文数字与本表并列排行。

---

## 1. 参测候选与准入状态(许可=硬门槛)

| 候选 | 类型 | 参测条件 | 许可状态(2026-11-28) | 准入判定 |
|---|---|---|---|---|
| **A. RE.0 现役 UNet3D** | 本地 GPU | cut(有标注)+ nocut(无标注)双口径 | ❌ **训练数据=Teeth3DS CC BY-NC-ND 4.0(OSF license.txt 原文核验)——不可商用** | 仅基线对照;不进商业生产 |
| **B. ToothInstanceNet** | 本地 GPU(torch 2.8+cu128 + 官方 ckpt) | full(无需标注) | ⚠️ 代码 MIT✅;**权重许可未确认**——issue #8(2026-11-19)第三方问商用、**作者未回复** | 技术评估✅;商业生产=待作者确认或授权谈判 |
| **C. Dentbird DLL** | 本地 CPU DLL | **阻塞:需供应商评估版+授权** | 🤝 商业谈判制 | 阻塞项见 §4 |
| **D. CHOHOTECH 朝厚云 API** | 云 API | **阻塞:需 X-ZH-TOKEN 凭据+合同**;上传真实病例涉数据出境授权(任务书 §九.3) | 🤝 合同制(文档公开) | 阻塞项见 §4 |
| **E. Rechenraum SDK** | 本地 SDK | **阻塞:需评估版申请** | 🤝 商务沟通制 | 阻塞项见 §4 |

**TIN 实测前风险实测记录(环境级)**:
- RTX 5060(Blackwell sm_120)不支持官方要求的 torch 2.3+cu121 → 实测环境=torch 2.8.0+cu128(自建 venv)
- 官方 pointops 为 CUDA 扩展,无 nvcc/MSVC → 实测环境=自写纯 torch shim(逐行对照 CUDA 源码:`kNNQuery/ballQuery` 逐点 ks 布局+`-1` 填充语义、`farthestPointSampling` 批尾随机种子、`stratifiedQueryKeyPairs` 降采样代表+对角自环+unique 排序、CRPE logits/aggregate 逐项公式);**shim 仅限基准,不进生产**
- **issue #9 实证风险:公开 checkpoint 可能与公开代码不匹配**(instseg 7/8 vs 12 类、align 引用私有模块 lingualsystems、作者零回复)——实测中如实记录装载结果
- 依赖修正:pymeshlab(GPL-3.0)为推理必需(数据装载);open3d 仅可视化脚本使用,实测环境跳过。GPL 组件以独立进程/独立 venv 隔离使用,不进 RE.0 闭源分发

## 2. 统一评测协议(实际执行口径)

- 病例:test fold 90 例分层抽样 38 例(全弓 15/轻度部分弓 10/重度部分弓 12/智齿特例 1),76 颌;互斥独立(420/90/90 按患者划分,P0 复核)
- GT:官方 per-vertex FDI+instances(官方语义归一化:<30 顶点实例清零)
- 指标:TLA/TSA/TIR(官方复刻)+ tooth-wise Dice/IoU(macro per-FDI、micro)、B-IoU(kNN k=10)、FDI 顶点准确率、牙龈误分率、错分率、实例精确率/召回/F1(IoU≥0.5 匈牙利)、实例数精确率、粘牙(≥20% 覆盖≥2 GT 牙)、碎片、逐牙拓扑(watertight/额外环/岛,生产同款导出)、墙钟/显存
- 分层报告:full/light/heavy/special 分列,不给整体平均掩盖部分弓失效
- 对齐:两候选输出统一映射回 OBJ 全网格顶点序(KDTree,映射距离≈0 已记录)——cut 模型域为切割子网格,TIN 可能均匀降采样,均如实记录映射

## 3. 实测结果(2026-11-28 完测)

### 3.1 RE.0 现役基线(76 颌全量,0 失败)

| 指标 | cut(有标注) | nocut(无标注,生产 32.5%) |
|---|---|---|
| TIR / TSA / TLA | 0.989 / 0.961 / 2.12 | **0.00094 / 0.608 / 1244** |
| Dice(macro)/ IoU | 0.931 / 0.883 | **0.041 / 0.021** |
| B-IoU | 0.356 | 0.102 |
| FDI 顶点准确率 / 牙龈误分 | 0.960 / 9.4% | **0.050 / 64.6%** |
| 实例 F1 | 0.990 | 0.0 |
| 分层(full/light/heavy) | TIR 1.0/0.97/1.0 | 全层 ≈0 |
| 智齿特例(2) | **TIR 0.867 / Dice 0.707** | — |
| 墙钟/显存/失败 | 12-16s,571MB,0/152 | 15-50s,0/152 |

详见 BASELINE_RESULTS.md;逐例 JSON 在 results/baseline/。

### 3.2 ToothInstanceNet(实测终点)

- **已打通**:Windows+Blackwell 运行时(torch 2.11+cu128)、纯 torch pointops shim(6 算子单测全绿+流式分块)、lenient 权重装载(**实例分割主干 406/406 全匹配**,键名翻译修复 issue #9 根因=ckpt 为旧代码版本训练)、GPU 前向全链跑通(2 例 ~57s/颌)
- **终点障碍(4 项实证)**:fdi_model 编号头 7 vs 16 不匹配→FDI 编号不可用;align 头缺 2 键;实例聚类输出空;**权重商用许可未确认(issue #8 作者零回复)**
- **判定:不满足生产准入;真实精度数字无法给出(不冒充论文指标)**

### 3.3 全量对比表

| 指标 | RE.0 cut | RE.0 nocut | TIN full | Dentbird | 朝厚 | Rechenraum |
|---|---|---|---|---|---|---|
| TIR | 0.989 | 0.0009 | N/A(编号头缺失) | 阻塞 | 阻塞 | 阻塞 |
| Dice(macro) | 0.931 | 0.041 | N/A | 阻塞 | 阻塞 | 阻塞 |
| B-IoU | 0.356 | 0.102 | N/A | 阻塞 | 阻塞 | 阻塞 |
| 实例 F1 | 0.990 | 0.0 | N/A | 阻塞 | 阻塞 | 阻塞 |
| 失败率 | 0/152 | 0/152 | 语义 0/2 | — | — | — |

**候选 C/D/E 全部为供应商阻塞项(§4 清单),等待用户行动。**

## 4. 供应商阻塞项清单(任务书 §十一.1 需用户行动)

| 供应商 | 需要什么 | 联系渠道 | RE.0 侧前置 |
|---|---|---|---|
| Imagoworks(Dentbird) | 评估版 DLL+头文件+样例数据;tooth_segmentation 单模块报价;OEM/白标条款;监管属性声明 | dentbird.com/business/ai-api 表单 | 明确年调用量预估;数据不出境要求书面化 |
| CHOHOTECH 朝厚 | X-ZH-TOKEN 测试凭据;oral-seg 工作流配额;私有化部署报价+硬件清单;数据驻留地与出境合规 | docs.lingoral.com / chohotech.com | 数据出境授权(任务书 §九.3 需单独批准);drc↔STL 转换验证 |
| Rechenraum | teeth segmentation SDK 评估版;授权模式;支持的扫描仪数据列表 | rechenraum.com/en/dental.html(电话 +43 1 928 9485-0) | 与 Dentbird 二选一的商务对比 |
| Radboud(TIN 作者) | 权重商用书面确认(issue #8 同款问题) | GitHub issue #8 / 期刊通讯作者 | issue #8 已有第三方问询在先,可附议 |
| udini(Teeth3DS 数据) | RE.0 现有数据与现役权重的商用授权 | contact@udini.ai | 若走「保留现役模型」路线才需要 |

## 5. 决选权重(任务书 §五,许可为硬门槛)

分割质量 30% / FDI 准确率 20% / 部分弓缺牙 15% / 稳定性 10% / 部署性能 10% / **许可与合规(硬门槛,不计分)** / 集成成本 5%。任一候选许可不合格 → 不得进入商业生产,无论其他分数。
