# INTRAORAL_SEGMENTATION_ROADMAP.md — 分阶段实施路线与资源估算

> 日期:2026-11-28 · 前置:`FINAL_DECISION.md`(选型)、`BENCHMARK.md`(基准)、`INTEGRATION.md`(适配层)。
> 铁律:多 AI 并行(22 worktree)——一切改动先协调;数据授权链不解决,商用训练不启动;NC/ND/无许可资源不进生产链。

---

## 0. 路线总览

```
P0 基准先行(2-3周)      P1 实测决选(3-5周)           P2 集成切换(4-8周)        P3 稳态(持续)
├ 基准集构建+补标        ├ ToothInstanceNet 隔离实测   ├ 适配层落地(网格分割器)  ├ 数据授权链补齐
├ RE.0 基线正式评测      ├ Dentbird/朝厚 样例评估      ├ QC 质量门+评测落盘      ├ 自研恢复路线决策
├ (顺手修工程债)        ├ (可选)MeshSegNet 对照      ├ 生产/增强链路合并       ├ 批量 runner+监控
└ 诊断脚本落盘          └ 决选门:指标+许可+集成成本   └ 双模型路由/回滚开关     └ (CBCT 线另行)
```

原则:**先有统一基准,再谈谁好谁坏**(当前 RE.0 连自己的 per-class 指标都没有,任何「更好」都无从谈起);先隔离实测,再动生产。

## 1. P0 — 统一基准与基线评测(2-3 周,决定一切后续)

| # | 任务 | 说明 | 产出 |
|---|---|---|---|
| P0-1 | **基准病例集分层抽样** | 从 test fold 90 例按难度分层:全弓 14 类/部分弓(12-13 类)/缺牙例(代码已提及 01M0RWA6/01328DDN)/疑似残根;目标 ≥60 例(若 test fold 中部分弓不足,从 train fold 调剂并冻结) | `benchmark/cases.csv`(病例清单+难度标签) |
| P0-2 | **标注补齐** | 对缺牙位/残根/异常牙做人工复核标注(以 RE.0 逐顶点 JSON 格式为准,天然兼容 3DTeethSeg'22 GT 格式);2 标注员+1 复核 | `benchmark/gt/*.json` |
| P0-3 | **评测 harness 实现**(纯脚本,不动生产) | 指标:tooth-wise Dice/IoU(逐牙实例,匈牙利匹配)、Boundary IoU(3DTeethSAM 口径)、FDI 编号准确率、实例数量准确率、漏分/错分/粘牙/碎片率、完整 vs 部分弓分列、失败案例可视化(渲染 diff);**全部落盘 JSON** | `benchmark/eval.py` + 首份报告 |
| P0-4 | **RE.0 当前模型正式评测** | 在 P0-3 harness 上跑 test fold 基线,得到第一份 per-class/per-case 工件(替代「0.869 注释宣称」) | `benchmark/results/re0_unet_baseline.json` |
| P0-5 | 顺手修工程债(不碰模型) | 诊断/标定脚本落盘(不再只 print);QC 增加 extra-loop/island/非流形质量门(阈值由 P0-4 基线分布定);no_annotation 警告全量透传 | QC v2 |
| P0-6 | 生产/增强链路合并决策 | 评估把锚点过滤等增强参数落生产的回归风险(单独小改,不与换模型耦合) | 决策记录 |

**P0 出口标准**:一份可复现的 RE.0 基线 per-class 报告 + 冻结的基准集 + 可跑任何候选的 harness。

## 2. P1 — 候选实测决选(3-5 周,隔离环境)

环境:独立目录 `D:\RE0_SEG_BENCHMARK\`(仓库外,已确认磁盘 402GB/GPU 8GB/torch 2.11 可用;本会话 shell 网络暂不可用,网络恢复后执行)。

| # | 候选 | 步骤 | 预算 |
|---|---|---|---|
| P1-1 | **ToothInstanceNet**(首选) | git clone nnistelrooij/3dteethland → conda/py3.10 venv → pip install -v -e .(编译 CUDA kernel)→ 下载 Google Drive checkpoints → 按 `STEM_lower/upper.obj` 命名放 RE.0 基准病例 → 推理 → JSON→RE.0 逐顶点格式转换 → P0-3 harness 评测 | 1-2 周(含踩坑) |
| P1-2 | **Dentbird DLL 样例评估**(商业并行) | 联系 Imagoworks 索取评估版+样例数据 → 用相同基准病例跑(输入 STL)→ 同 harness 评测(输出映射回逐面片标签) | 商务 1-2 周(异步)+技术 2-3 天 |
| P1-3 | **CHOHOTECH LingOralCloud POC**(云 API 并行) | 注册→X-ZH-TOKEN→oral-seg 工作流→drc/STL 转换→同 harness;同步谈私有化与数据出境 | 3-5 天 |
| P1-4 | **Rechenraum 评估版**(可选) | 申请 evaluation SDK → 同样跑基准 | 商务异步 |
| P1-5 | **MeshSegNet 对照**(许可干净的下限参照,可选) | conda py3.9 + torch1.13 老栈隔离环境(不污染主 venv)→ VTP 转换 → 评测 | 3-5 天 |
| P1-6 | **3DTeethSAM**(仅科研对照,可选) | 无 LICENSE 只内部研读;若跑,结果不进任何商用材料 | 3-5 天 |
| P1-7 | **决选门** | 按 FINAL_DECISION §评分卡打分:精度(分弓统计)>许可>集成成本>维护>硬件 | 决选记录 |

**统一评测纪律**:相同病例、相同 GT、相同指标实现;逐牙+逐病例报告;失败案例可视化;不同论文指标**只作参考不作排行**。

## 3. P2 — 集成切换(4-8 周,待选型确认后启动)

| # | 任务 | 说明 |
|---|---|---|
| P2-1 | **适配层落地** | `backends/segmentation.py` 扩展为多后端:接口=网格路径(+可选 jaw/标注旁路)→统一输出(per-vertex FDI 标签/逐牙实例);ToothInstanceNet 与商业 DLL 各写一个 adapter(详见 INTEGRATION 报告 §设计草案) |
| P2-2 | 切分导出复用 | 保留 RE.0 的 split/导出/登记/QC 下游;外部模型的实例结果→逐牙 STL/GLB 复用现有导出器(去掉「概率传播」依赖) |
| P2-3 | 双模型路由 | 按病例特征路由(如:有标注+全弓→现模型;无标注/部分弓→新模型);配置开关+一键回滚 |
| P2-4 | QC v2 质量门生效 | 新模型的 extra-loop/island 基线重新标定后,把质量门接入 collect/QC |
| P2-5 | 回归与灰度 | test fold 全量回归+10 例真实生产灰度;v431 管线保留为回滚路径 |
| P2-6 | 商务合同 | Dentbird/朝厚选其一签(若商业胜出):模块范围/OEM/数据驻留/监管属性 |

## 4. P3 — 稳态与长期

- **数据授权链补齐**(并行推进,不可阻塞 P0-P2 的内部评测,但阻塞任何商用训练/商用发布):合同/知情同意/脱敏记录;无法补齐→重建数据或纯外部权重路线。
- 自研恢复路线决策:若外部方案胜出,RE.0 自研 U-Net 降级为「离线对照+教学资产」;若部分场景仍优(如有标注全弓),保留双模型。
- 批量 runner+吞吐监控(多例/进程池,GPU 租约接入)。
- (CBCT 线另行,见 RE0-DENTAL-RESEARCH-001/IMPLEMENTATION_ROADMAP.md,与本路线通过统一 FDI 牙位数据结构汇合。)

## 5. 资源估算

| 项 | 估算 |
|---|---|
| 人力 | P0:1 工程师×2-3 周+2 标注员×2 周;P1:1 工程师×3-5 周+商务 0.3 人月;P2:1-2 工程师×4-8 周 |
| GPU | 8GB 现有即可(ToothInstanceNet 推理显存待实测,预计 <8GB;TGN 需 11GB 不适用);训练 RE.0 基线补评测不需要 GPU 训练 |
| 磁盘 | 候选权重+环境约 20-40GB(现有 402GB 充足) |
| 商务 | Dentbird/朝厚/Rechenraum 询价与样例(0.3-0.5 人月) |
| 许可 | ToothInstanceNet 权重一次书面确认(Radboud);Teeth3DS 仅评估 |

## 6. 风险与止损点

| 风险 | 止损 |
|---|---|
| ToothInstanceNet 实测精度不及预期(部分弓) | 转商业路线(Dentbird/朝厚)主推;或组合路由 |
| Google Drive 权重下载受阻/许可确认无回复 | 朝厚云 API POC 提前;或自研修复路线(合并生产链路+部分弓增广重训——需数据授权先行) |
| 商业 DLL 条款不可接受 | 回落:ToothInstanceNet 自托管 or 双轨 |
| 数据授权链始终无法补齐 | 商用发布冻结,内部科研继续;产品改走「外部权重+本地推理+自建新数据」 |
| 8GB 显存不够新模型推理 | CPU 路线(Dentbird DLL 免 GPU)或云 API |
