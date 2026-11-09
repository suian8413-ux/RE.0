# 07 真实医学业务后端链路审计（Phase 4，重点）

## 全链当日实测（2026-11-09，融合树 8133 隔离服务）

上传(20.6MB 真实 obj) → 判颌(lower) → 计划(segment→collect→qc) →
授权(双确认点票据) → 分割(**真实 U-Net**) → 产物登记(27 件) →
QC(4 类) → Manifest(13 对象) → 任务完成(COMPLETED)

`[裁定] SEGMENTATION_COMPLETED`；边 27/27；四类 QC 记录齐全。
（+ 昨日 5 次真实推理：upper/lower/g3 45s 全 COMPLETED。）

## 专项调查：「真实分割已生成牙齿产物，但执行器却判定 FAILED」

### 逐层判定链核查（HEAD 代码）

| 层 | 判定逻辑 | 现状 |
|---|---|---|
| 后端（冻结） | 真实成功 → status=success + fdi_ids；0 牙 → no_teeth 诊断（输出目录为空） | 不动 |
| collect 工具 | adapter 判 incomplete（含 0 产物/无 manifest）→ ToolExecutionError → 步骤失败 | 诚实失败 |
| V5Executor._evaluate | **牙数三源全认：teeth / tooth_count / fdi_ids**（注释明示：只认前两源会让每次真实分割被误判「未检出牙齿」） | **历史根因已修**（be07e4e 继承，HEAD 在位） |
| V4 planner（TaskService 路径） | 按 tool_result.ok 判定；collect 失败（含 0 产物）→ 步骤失败 | 诚实失败 |
| 服务层 _verify | COMPLETED 前最后防线：output_dir 存在 + manifest 可解析 + **tooth_*.stl 数 == manifest.fdi_ids 数** | 失败→任务 FAILED（诚实） |

### 逐条回答任务书问题

1. **当前 V5 是否仍存在该问题？** 否。三源识别在 HEAD 在位；真实库
   **0 例矛盾**（无任何 segment=succeeded 而任务 FAILED 的记录）；
   今日+昨日共 6 次真实链全部 COMPLETED。
2. **错误来自哪一层（历史）？** V5Executor._evaluate 牙数识别缺
   fdi_ids 源（TRUTH-001 定位）；融合树继承修复并经 G3 41 项锁定。
3. **真实成功/失败的判定依据？** 成功=工具 ok + status=success +
   牙数>0（V5）／tool ok（V4）+ collect 登记成功 + _verify manifest
   一致；任一环真实失败即 FAILED。
4. **结果成功但任务失败的矛盾？** 现存语义下只会因后续环节真实失败
   （collect/QC/manifest 核验）——这是「登记链失败」的诚实报告，
   非误判；此时产物不可经受控端点下载（未登记），状态与产物一致。
5. **任务成功但产物不完整？** 三重防线：collect 拒绝无 manifest/0 产物、
   _verify tooth_count==fdi_ids、G3-40 边表断裂断言。真实库 6 例
   COMPLETED 边数与磁盘 manifest 全一致。

### 结论

不修改医学算法；判定链四层防御闭合；「成功判 FAILED」历史缺陷已修且
被回归锁定（G3-38/39/40 + M5-B 36 场景）。真实成功与失败判定依据明确、
任务状态与真实产物一致。

## 医学边界

- 分割质量/FDI 语义正确性/cut 模式：**NOT_VERIFIED**（工程审计不证明医学）。
- QC overall=WARNING 的真实含义：input 类 NOT_EVALUATED（无输入参考标准）
  ——如实呈现，不降级为 PASS。
