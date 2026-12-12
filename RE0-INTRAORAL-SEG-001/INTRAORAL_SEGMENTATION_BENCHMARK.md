# INTRAORAL_SEGMENTATION_BENCHMARK.md — 统一评测基准设计与真实测试方案

> 日期:2026-11-28 · 状态:**基准设计与数据盘点完成;候选实测尚未执行**(shell 层网络暂不可用,隔离环境与执行命令已就绪,见 §7)。不编造任何测试结果。
> 本报告同时披露一项决定性事实(§1):RE.0 数据资产与公开数据集的关系已查明。

---

## 1. 决定性发现:RE.0 的数据就是 Teeth3DS 本体

**核验过程(只读)**:
- RE.0 train fold 的 `01F4JV8X_upper.json` 与 OSF 官方 sample(`osf.io/e53qr`)的 `01F4JV8X/01F4JV8X_upper.json` **SHA-256 完全相同**;对应 OBJ 亦逐字节一致(v 120,522 / f 240,900)。
- RE.0 1200 个扫描(600 例×上下颌)= 3DTeethSeg'22 挑战赛 **public training split 全集**(官方 split 交集实测:train 840+val 180+test 180=1200;与挑战赛 private test 交集 **0**)。
- 标注 JSON 与挑战赛 GT **逐字段同构**(id_patient/jaw/labels/instances,per-vertex,0=牙龈,FDI 编号)——**无需任何格式转换**。
- `data/splits` 的 420/90/90 划分是对该 1200 扫描按患者的 70/15/15 重划分(与 ToothGroupNetwork 仓库 split 文件命名一致);600 id 互不相同、无跨 fold 患者泄漏。

**三重后果**:
1. **许可**:RE.0 整条数据链与现有自研权重的训练数据 = **CC BY-NC-ND 4.0**(OSF xctdy 根目录 license.txt 全文已核;挑战仓库声明「Commercial use requires a separate license; enquiries to contact@udini.ai」)。**当前 RE.0 自研模型权重不能商用**——此前「数据授权链空白」修正为「来源已明确但许可非商用」。商用需向 contact@udini.ai 谈判授权,或换训练数据。
2. **横向可比性**:RE.0 模型与 ToothGroupNetwork/3DTeethSAM 等挑战生态模型**训练数据同源**(public train),其评测结果可与挑战生态直接对话——但 RE.0 把智齿清零、14 类先验,与挑战全牙列口径有系统差异。
3. **ND 义务**:不得把重划分的基准集连 OBJ 公开分发;合规做法=公开病例名单+统计元数据+评测代码,数据让使用方自行从 OSF 下载(7 分卷约 8.9GB)。

## 2. 可用数据集清单

| 数据集 | 规模/标注 | 许可 | 基准角色 |
|---|---|---|---|
| **Teeth3DS**(=RE.0 数据) | 1800 扫/900 患者/23,999 牙,per-vertex FDI+instance | **CC BY-NC-ND 4.0** | 内部基准(test fold 90)+外部对照(private test 600 不重叠) |
| 3DTeethLand | 340 扫/30,536 landmarks(6 类) | 同 NC-ND(OSF um96h) | 可选:landmark 辅助评测 |
| ODD(Sci Data 2024) | 1060 对正畸模型,FDI+binary STL,含拔牙病例 | Zenodo 11392406 **申请制+DUA**;文章 NC-ND | 备选外部对照(真实拔牙人群;申请周期不可控) |
| Bits2Bites | 200 对配准上下颌;**无逐牙标注** | CC BY-NC-SA | 不适用分割基准 |
| EMBC 2023 部分扫描协议 | 平面裁剪模拟 8 档(Half Jaw/Front/Single Tooth…) | 方法开源(arXiv:2305.00244) | **部分弓压力测试的模拟协议**(叠加在基准病例上) |
| RE.0 生产上传(data/processed/v5_uploads 等) | 真实临床上传,无 GT | 项目自有 | 定性压力测试集(无 GT,只能做失败案例分析) |

**行业事实**:不存在「原生临床部分弓扫描+FDI 标注」的公开数据集;Teeth3DS 天然含 ~57% 非全弓扫描(见 §4),是唯一现成来源。

## 3. 统一指标定义(引官方原文,跨论文口径差异见 §5)

| 指标 | 定义 | 来源 |
|---|---|---|
| **TLA**(Tooth Localization Accuracy) | GT 牙质心与最近预测质心的归一化欧氏距离均值(按 GT 牙尺寸归一化);缺失输出按 5×牙尺寸罚分 | 挑战论文 arXiv:2305.18277 §3.2 |
| **TSA**(Tooth Segmentation Accuracy) | 逐牙实例点云 F1 的平均(2PR/(P+R)) | 同上 |
| **TIR**(True Identification Rate) | 「最近检出质心距 GT 质心 < 半个 GT 牙尺寸 **且** FDI 标签正确」的比例——**这就是 FDI 编号准确率的官方口径** | 同上 |
| Tooth-wise Dice/IoU | 对 GT 中出现的每个非零类算 Dice/IoU 再平均 | 3DTeethSAM evaluate_metrics.py(注意:其实现把 FDI 折叠为 16 类「上下颌×左右象限×8 位」——统一基准应以 FDI 级为主口径,16 类口径仅作对照) |
| **B-IoU**(Boundary IoU) | kNN(k=10)判定边界顶点集合,取 \|GT∩pred\|/\|GT∪pred\|;**必须在原始网格逐顶点计算**(下采样改变边界集合) | 3DTeethSAM 实现 |
| 漏分/错分/粘牙/碎片率 | 漏分=GT 牙无对应预测实例;错分=实例存在但 FDI 错(与 TIR 互补);粘牙=一个预测实例覆盖 ≥2 颗 GT 牙;碎片=一个 GT 牙对应 ≥3 个预测实例或 island_face_ratio 超阈 | 本基准定义(RE.0 metrics.json 已有 island/loop 统计可复用) |
| 实例数量准确率 | \|pred instances\|=\|GT teeth\| 的病例比例 | 本基准定义 |
| 工程指标 | 单例墙钟、峰值显存、CPU 占用、批处理吞吐 | 计时器+torch.cuda |

**RE.0 基线既有证据(未复跑,来自资产审计)**:120 病例/1538 牙 watertight 0%、252 颗额外环、FDI 42 碎片化最重、no_cut 32.5% 且最差病例集中于此——作为定性基线;P0 阶段用 harness 产出正式 per-class 工件替换。

## 4. 基准集构建(RE.0 test fold 90 例,实测分层)

**test fold 90 例天然难度分布(python -I 全量只读统计)**:
- 全弓 14+14 牙:**37 例(41.1%)**
- 轻度部分弓(26-27 牙):25 例(27.8%)
- 重度部分弓(≤25 牙):27 例(30.0%)
- 「至少一颌 <14 牙」:**52/90(57.8%)**
- 含智齿:仅 1 例(013NUWYR);未发现疑似残根小实例(阈值:<50 顶点或 <同颌最小牙 2%)
- 缺牙频次(600 例):智齿位≈全员缺(592-599)≫ 第二磨牙 17/27/37/47(191-237)≫ 尖牙 13(53)/23(46)——尖牙缺失疑正畸拔除人群
- 缺牙高度对称:99.5% 病例存在左右对位成对缺失

**建议基准集(40 例核心,从 test fold 分层)**:
| 层 | 抽样 | 目的 |
|---|---|---|
| 全弓层 | 37 选 15 | in-distribution 主档 |
| 轻度部分弓 | 25 选 10(单缺 45/37/23 等) | 邻牙边界泛化 |
| 重度部分弓 | 27 选 12(如 019NTT78/6VX3OJFR/H8RSX6T2/TVSR5QBQ) | EMBC「Half Jaw」级临床场景 |
| 特例层 | 3(013NUWYR 智齿;>28 牙病例 2 例) | 类别长尾 |

**标注补齐**:缺牙位无需补标网格(牙体不存在),需生成**元数据**(missing_fdi 清单+jaw_teeth_count,脚本一键产出);人工检查仅两类:①尖牙缺失病例的邻界(13/53 例);②10 例智齿病例边界抽查。评测按 GT 实际出现类别计算 tooth-wise 指标,避免把「未检出已缺失牙」计为漏检。预标注工具链:候选模型推理→CloudCompare 逐顶点校改→两级审核(挑战赛式)。

**泄漏警告**:RE.0 train/val/test 有 293/73/60 扫描落在 Teeth3DS 官方 test split 内——**用 RE.0 test(90 例)评测内部干净;与官方 test 对照时必须声明协议差异或重划分**。

## 5. 公平性规则(不做排行榜)

1. **逐顶点、原始网格上评估**(与 GT per-vertex 对齐);方法内部的下采样/重采样只属于实现,不进入指标口径。
2. 论文指标(TGN Score 0.9539、3DTeethSAM T-mIoU 91.90 等)只作参考量级,不与本基准并列排行——数据划分/点数/类别折叠口径全部不同。
3. 全弓与部分弓**分列统计**;每例结果落盘;失败案例渲染可视化(整牙漏失/粘牙/碎片三类最优先)。
4. 全弓/部分弓分别报告 + EMBC 裁剪协议可选叠加。
5. 防指标失真(EMBC 警告):类别极少时「全标一类」可刷高 DSC——必报 TIR 与实例数量准确率对冲。

## 6. RE.0 基线 vs 候选的评测矩阵(待执行)

| 候选 | 权重 | 预期适配点 | 状态 |
|---|---|---|---|
| RE.0 UNet3D(基线) | 本地 .pth | 无(harness 直接吃其输出) | **待 P0 正式评测** |
| ToothInstanceNet | Google Drive 官方 ckpt | 文件名 STEM_(lower\|upper);输出 JSON→逐顶点转换 | **待 P1-1** |
| Dentbird DLL | 商业评估版 | STL 输入→逐面片标签→映射回顶点 | 待商务 |
| CHOHOTECH oral-seg | 云 API | drc 网格传输→seg_labels 逐面片 | 待 POC |
| MeshSegNet | repo 内 models/ | VTP 转换→per-face 14 类→连通域+FDI 映射 | 待 P1-5(可选) |
| 3DTeethSAM | Google Drive | per-vertex txt→JSON;无 FDI 需补编号(可移植 ToothInstanceNet DP 编号器) | 仅科研对照 |

## 7. 执行就绪包(网络恢复即可跑)

```bash
# 环境已确认:D 盘 402GB 空闲;RTX 5060 8GB;D:\RE.0\.venv torch 2.11.0+cu128 CUDA 可用
# 隔离目录(仓库外):D:\RE0_SEG_BENCHMARK\

# P1-1 ToothInstanceNet
git clone https://github.com/nnistelrooij/3dteethland.git
conda create -n tin python=3.10 && conda activate tin
pip install -v -e .            # 编译 CUDA kernel
# 权重:README 指向 Google Drive checkpoints(下载后入 ckpts/)
# 推理:按 <ID>_lower.obj / <ID>_upper.obj 命名放置基准病例(从 data/raw/train 软链)
# 输出 JSON → 转换脚本(逐顶点 labels/instances 与 GT 同构)→ eval.py
```
harness(评测脚本)规格:`benchmark/eval.py --gt <json> --pred <json> --mesh <obj> --report out.json`,输出 §3 全部指标+逐例明细+失败可视化清单。所有命令/日志/模型版本/病例清单存 `D:\RE0_SEG_BENCHMARK\logs\`。

**诚实声明**:本报告 §4-6 的统计与设计均已实测/定稿;**跨模型对比数字为零**——在 P0/P1 执行前,任何「X 比 RE.0 好」的结论都是不成立的,最终决策(另文)以「许可+适配成本+文献级证据」给出**条件性推荐**,以实测结果为最终裁决。
