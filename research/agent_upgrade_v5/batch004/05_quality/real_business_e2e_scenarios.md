# 真实业务端到端场景（D004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：D004-01（子件 4/7）｜权限 R0/R1｜状态 **IMPLEMENTED（设计）/ NEEDS_REVIEW**｜证据等级 VERIFIED（数据存在）/ UNVERIFIED（未实跑）
**目标**：定义上传→模型检查→判颌→分割→QC→产物展示→导出的真实闭环；模拟工具只能用于明确标记的模拟测试
**执行内容**：只读 `04_migration/real_segmentation_integration_plan.md`、`03_ui_g1/g1_real_data_acceptance_scenarios.md`、C 线代理链路事实
**测试命令**：无｜**证据路径**：本目录 + `04_migration/`｜**风险**：无 CBCT；真实推理需授权｜**未完成**：实跑｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：单独授权

## 1. 真实数据基线

| 项 | 路径/事实 |
|---|---|
| 输入网格 | `data/raw/inference/0Y047OQK_lower.stl`、`data/raw/train/lower/00OMSZGW_lower.obj`（600 lower + 600 upper OBJ）；白名单 `.obj/.stl/.ply` |
| 标注 | `data/annotations/{lower,upper}/*.json`（`paths.py:98-105`） |
| 模型权重 | `models/finetuned/<jaw>_unet_best.pth`（`segmentation.py:171`） |
| 参考完整产物 | `output/00OMSZGW/`（manifest + 14 颗 `tooth_31..37/41..47.stl/.glb`，`status=success`） |
| QC 负例 | `output/01343APK/`（无 manifest → 诚实 FAIL） |
| **CBCT** | 全仓按文件名/扩展名检索 `*cbct*/.dcm/.dicom/.nii/.nrrd/.mha/.mhd/.vti` **零匹配** → 无体数据；`data/` 下 1206 个 `.npy` 未做内容级扫描（UNKNOWN） |

⚠ 指令要求「真实 CBCT/OBJ 数据」：本仓库只有**数字化牙模表面网格**，端到端按 OBJ/STL/PLY 设计，**不得虚构 CBCT 输入**。

## 2. 主场景 E2E-REAL-01（七步闭环）

| 步 | 操作 | 真实实现 | 预期证据 |
|---|---|---|---|
| 1 上传 | 上传 `0Y047OQK_lower.stl` | `/api/files`(`app.py:386`) 或 `/api/v5/files`(`:220`) | `file_id`、sha256、`validation_status`、落盘路径 |
| 2 模型检查 | `check_mesh` 工具 / `run_input_qc` | `project_tools.py:156-160`、`qc.py:66-103` | 格式/可解析/尺度 |
| 3 判颌 | `detect_jaw` 工具或 `jaw=auto` backend 分支 | `project_tools.py:152-155`、`segmentation.py:89-105` | `jaw` + confidence；`detected` 仅 auto 时写 manifest |
| 4 分割 | `run_segmentation` → `SegmentationBackend` → `predict_single` | `project_tools.py:180-186`、`segmentation.py:178-185`、`predictor.py:1679` | 输出目录、`tooth_<fdi>.stl/.glb`、原子 `manifest.json` |
| 5 QC | `run_quality_control` / `/api/qc/<sid>` + `_verify()` | `qc.py:234-246`、`service.py:383-428` | 四态报告 + 产物验收 ok；**PASS ≠ 医学正确** |
| 6 产物展示 | `/output/<path>` → 3D 视口 + 牙位 + 产物列表 | `app.py:1233-1236` | 14 颗与 manifest 一致、可加载 |
| 7 导出 | `download-to-desktop` / 批量 / zip 报告 | `app.py:1253,1280`、`project_tools.py:543-578` | 文件真实生成、格式、不覆盖其他病例 |

## 3. 真实产物 9 项检查（每步必验）

输出目录存在 / 文件真实存在 / 大小合理 / 格式正确（STL+GLB 成对）/ 牙数与 `fdi_ids` 一致 / 牙位在 11–17、21–27、31–37、41–47 白名单内且无 18/28/38/48 / 模型能被 Three.js 加载 / QC 有四态结果 / 结果能在新 UI 展示。**不得仅凭 HTTP 200 判定成功**。

## 4. 负例与边界场景

| ID | 场景 | 预期 |
|---|---|---|
| E2E-NEG-01 | `output/01343APK/` 无 manifest | `/api/qc` FAIL，`_verify` 把 COMPLETED 改判 FAILED（`service.py:230-236`） |
| E2E-NEG-02 | 不支持格式 / 空文件 / 超大文件 | 400 + 明确错误，不落盘脏数据 |
| E2E-NEG-03 | 输出目录非空且 `overwrite=False` | `FileExistsError("output_exists")`（`segmentation.py:154-159`） |
| E2E-NEG-04 | 跨会话 `file_ids` | 403 `PERMISSION_DENIED`（`v5_agent_api.py:117-120`） |
| E2E-NEG-05 | 快速分割产物无 manifest | QC 可能 FAIL —— **既有真实行为，如实记录**（`MIG-T03`） |
| E2E-NEG-06 | 重复请求 `client_msg_id` | 幂等，不重复执行 |

## 5. 模拟测试的明确边界

| 允许 | 禁止 |
|---|---|
| 阶段 0.5 隔离侧 3 个 mock 工具，仅用于标注「模拟」的单元/恢复测试 | 把 mock 结果作为真实分割/QC 产物证据 |
| A004-02 E1~E4 故障注入用替身 | 把故障注入结果当成真实业务闭环 |
| U2 设计稿截图作为视觉参考 | 把设计稿截图当成实现运行时截图 |

**I0 最终验收不得使用 Mock 冒充真实业务**（手册 §12.4 / Batch 004 §9.2）。

## 6. 授权与隔离边界

- 真实推理会加载权重、占用 GPU、写 `output/` → **需用户单独授权**；实跑前须确认不覆盖已有病例（`segmentation.py:154-169` 保护仅专业版有效）
- 全部测试在隔离 root 运行；生产 `agent_context.db`/`tasks.jsonl`/`plans/` 零写入；运行前后哈希核对
- 当前 G1 侧 3D/产物/QC/导出多为 PLACEHOLDER/NOT_IMPLEMENTED → E2E-REAL-01 目前 **BLOCKED**，不得宣称通过

## 7. 风险与未完成

- 端到端 GPU 分割 UNVERIFIED（遗留 P2）
- 无 CBCT 体数据（内容级扫描未做）
- 浏览器 L4 与真实 E2E L4.5 是两个不同层级，前者通过不能替代后者
- 全部实跑需单独授权；本批次仅场景设计
- 生产数据前后核对：零变化
