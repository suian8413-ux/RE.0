# 真实分割接入方案（C004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：C004-01（子件 4/6）｜权限 R0/R1｜状态 **IMPLEMENTED（方案）/ NEEDS_REVIEW**｜证据等级 VERIFIED（链路事实）
**目标**：定义真实分割能力在新工作台的接入路径，不改算法/牙位/产物语义
**执行内容**：只读追踪 `run_segmentation` 工具链与 `TaskService` 状态链
**测试命令**：无｜**证据路径**：`legacy_feature_migration_status.md` §1 第 4 行、`04_migration/` 其余文件
**风险**：真实推理涉 GPU/权重与 output 写入｜**未完成**：实施需 R3 + 单独实跑授权｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：G2 冻结

## 1. 真实链路（逐跳 VERIFIED）

```
Planner 步骤 run_segmentation (planner.py:309-314 生成唯一 output_dir)
 → registry.call(step.action, args, confirm) (planner.py:337-338)
 → ToolExecutor.execute (executor.py:46-125；requires_confirmation 门禁 :98-101)
 → ProjectToolbox._run_segmentation (project_tools.py:418-454)
 → SegmentationRequest (schemas.py:7-13) → SegmentationBackend.run (segmentation.py:76-263)
 → 判颌 :89-105 → mode/标注 :109-129 → sample_id :143-151 → 目录保护 :154-169
 → 权重校验 :171-174 → predict_single(... on_missing_anchor="pass") :178-185
 → 磁盘扫描成对 STL+GLB :193-218 → Manifest + 原子 os.replace :220-251
 → 自动 _prepare_report :442-451
 → TaskService._run (service.py:220-245) → _verify :383-428 → 终态/事件 :230-245
```

`requires_confirmation=True`（`project_tools.py:182`）、`timeout_s=RE0_SEG_TIMEOUT` 默认 900(`:185`)。V5 侧 `executor_v5.py:106-109` 硬编码 `confirm=True`（确认门禁在计划层满足）→ Adapter 契约要求校正为显式确认结果。

## 2. 新工作台接入点设计（不实施）

| 层 | 接入方式 | 约束 |
|---|---|---|
| Agent 对话 | 自然语言 → Plan（含 `run_segmentation` + `run_quality_control`）→ 用户确认 → 任务执行 | 现有 `v5_agent_api.py:94-217` 已具备；确认须由 `interrupt()` 产出，不得模型自行置 True |
| 快速分割 | 独立入口 → `POST /segment`（后端零改动） | 见 `legacy_quick_segmentation_preservation.md` |
| 工具执行 | 经 `RE0ToolAdapter` → `UnifiedToolService` → 真实工具 | **不得**绕过 Tool Registry；不得用 mock 冒充 |
| 状态展示 | `GET /api/tasks/<id>` 轮询 / SSE（待 `API-DEC-D05` 裁定） | 12 态映射（`states.js`） |
| 产物展示 | `manifest.json` + `teeth[].stl_path/glb_path` + `/output/<path>` | 前端不得拼本地路径 |
| 3D 视口 | 共享模块加载真实 GLB | 当前 PLACEHOLDER，需先做行为测试 |
| QC | `run_quality_control` 工具 + `/api/qc` + `_verify()` 产物验收 | 四态、三语义区分（见下份文件） |

## 3. 必须保持的业务语义（15 条，摘要）

FDI 14 类白名单（`predictor.py:45-53`）、18/28/38/48 排除（`qc.py:144-147`、`service.py:417-420`）；`.obj/.stl/.ply` 白名单；`jaw_type` lower/upper（auto 仅 Agent/Backend 侧）；上颌 `_upper` 目录后缀；输出目录非空保护；manifest 只收成对产物且原子替换；自定义目录 `sample_id=目录名`；QC 四态取最差且 **PASS ≠ 医学正确**；`_verify` 失败改判 FAILED；重启不自动重跑；`run_segmentation` 必须确认；路径越界防护；`glb_url` 相对 `/output/`；单一 TaskService 事实源；`taskstore.py` 只记 SAFE_ACTION 计划。完整 15 条见 `legacy_feature_migration_status.md` §4 与只读链路报告。

## 4. 真实产物检查（端到端验收 9 项）

输出目录存在 / 文件真实存在 / 大小合理 / 格式正确（STL+GLB 成对）/ 牙数与 `fdi_ids` 一致 / 牙位在白名单内 / 模型能被 Three.js 加载 / QC 有结果（四态之一）/ 结果能在新 UI 展示。**不得仅凭 HTTP 200 判定成功**。

## 5. 测试数据与授权边界

- 输入：`data/raw/inference/0Y047OQK_lower.stl`、`data/raw/train/lower/00OMSZGW_lower.obj`（表面网格，**无 CBCT**）
- 参考产物：`output/00OMSZGW/`（完整 manifest + 14 颗牙）、`output/01343APK/`（QC 负例）
- 真实推理会加载 `models/finetuned/<jaw>_unet_best.pth`（`segmentation.py:171`）并写 `output/` → **需用户单独授权**，且必须验证不会覆盖已有病例
- 本批次**未执行任何真实分割**，未加载权重，未写 `output/`

## 6. 风险与未完成

- 端到端 GPU 分割 UNVERIFIED（`U2_revision_report_v1_1.md:28` 遗留 P2）
- `agent_core.py:38` 未传 audit_logger → V5 工具调用不写 `audit.jsonl`（`B003-OBS`/`A004-U09`）
- `confirmation_token` 主仓无校验点；`executor_v5.py:108` 把 plan_id 塞进 task_id
- 全部实施需 R3；实跑需单独授权；本批次仅方案
- 生产数据前后核对：零变化
