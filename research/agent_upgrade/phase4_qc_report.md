# 阶段四报告：程序化质检系统（V3.0）

> 完成时间：2026-11-05 00:55 ｜ 依据：V3.0 §八 阶段四 ｜ 量化验收：**QC 评测 100%（检出 1.0 / 误报 0.0 / 执行 1.0）≥ 90% 达标**

## 1. 交付

`src/agent/qc.py`：四类质检，统一 `PASS/WARNING/FAIL/NOT_EVALUATED` 四态（overall 取最差检查项）：

| 类 | 内容 | 状态 |
|---|---|---|
| A run_input_qc | 文件存在/格式/可解析/非空/坐标范围合理性 | 新增 |
| B run_result_qc | 牙数一致性（manifest.fdi_ids vs 实际 STL）、缺失/预期外牙位、智齿契约（18/28/38/48 不应出现）、单牙网格健康、STL-GLB 成对 | 新增（复用 metrics 口径，不重复造轮子） |
| C run_output_qc | manifest/metrics/render_summary/renders/reports 存在性（缺 metrics 记 WARNING 而非 FAIL——属"可补跑"） | 新增 |
| D run_task_qc | manifest.status、model 版本、re0_git、mode 记录 | 新增 |

工具暴露：`run_quality_control`（READ 权限，符合任务书权限表"执行只读质检：允许"），注册表 11→12 个。

## 2. 铁律落地

- 检查项严格按真实数据结构：STL 网格用顶点数/可解析性，不虚构体素数；
- 程序质检 PASS ≠ 医学正确——`run_full_qc` 返回值固定携带该声明；
- 无法评估（无 manifest 对照）→ NOT_EVALUATED/FAIL 如实标记，不编造。

## 3. 评测（evals/v3_stage4/，4 案例）

| 案例 | 结果 |
|---|---|
| C1 健康病例 00OMSZGW | 无 FAIL 误报（误报率 0）✅ |
| C2 无 manifest 病例 01343APK | 正确 FAIL ✅ |
| C3 构造缺牙位（删 34） | tooth_count FAIL 且指出缺失 ✅ |
| C4 构造空 STL | tooth_mesh_health FAIL 指出空网格 ✅ |

## 4. 测试

`tests/test_qc_module.py` 14/14（真实病例 + tmp 构造坏 case）；全量回归 26/26。

## 5. 遗留

视觉 QC 未接入（按任务书属可选扩展，需独立模型或人工复核）；QC 报告持久化到病例目录（当前即时返回）待阶段五任务记录串联。
