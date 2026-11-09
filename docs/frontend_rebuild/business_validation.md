# RE.0 真实业务链路验证报告

> 验证时间：2026-11-09 19:56–20:10（Asia/Shanghai）
> 环境：Windows，`D:\RE.0\.venv\Scripts\python.exe`，Flask `127.0.0.1:8000`，`RE0_VLM_AUTOSTART=0`
> 结论口径：只记录真实请求、真实任务 ID、真实产物与 QC；“程序质检 PASS ≠ 医学正确”。

## 1. 主链路（HTTP 层，完整）

与前端调用完全相同的端点与顺序：

```
POST /api/v5/files → POST /api/v5/chat（生成计划）
→ POST /api/v5/chat {action:confirm, confirmation_token}
→ GET /api/tasks/<id> 轮询 → GET /api/qc/<sample> → GET /output/<sample>/*
```

| 项 | 真实值 |
|---|---|
| 会话 | `e2e_ui_20261109_195608` |
| 输入文件 | `72a55394_00OMSZGW_lower.obj`，20,644,191 B |
| SHA256 | `b13261f8f5dbadfd0bf99073c6ec20f2ee20ee7f1cc6a093b9c4187faf950a21` |
| file_id | `file_9785a72e467949ce` |
| 计划 | `plan_20261109_195608_6f1420` v1，2 步（run_segmentation → run_quality_control） |
| 任务 | `task_20261109_195608_a54b662f` |
| 授权 | `data.confirmation` 下发一次性 token，`expires_in_s=600`；confirm 携带 token 成功 |
| 任务终态 | `FAILED`，error=`分割完成但未检出牙齿` |
| 输出目录 | `output/fe747fd4_72a55394_00OMSZGW_v431_20261109_195608` |
| manifest | `status=success`，`jaw=lower`，`mode=no_cut`，`re0_git=755c84e`，13 颗牙：31,32,33,34,35,37,41,42,43,44,45,46,47；warning=`no_annotation` |
| 产物 | 13 个 STL + 13 个 GLB + manifest；`agent/metrics.json`、`agent/render_summary.json`、4 张 overview PNG |
| QC | 总体 `WARNING`；result `PASS`（5/5），output `WARNING`（agent/reports/ 未导出），task `PASS`（manifest.status=success） |

### 1.1 关键事实：后端误判失败（主仓已知缺陷）

执行器把 `run_segmentation` 的成功结果判定为失败（错误文案“分割完成但未检出牙齿”），但：

- 输出目录真实存在；
- manifest 真实存在且 `status=success`；
- 13 个 STL/GLB 成对；
- QC 的 result/task 均为 PASS。

这与 `.workbuddy/memory/2026-11-08.md` 记录的 TRUTH-001 结论一致：主仓执行器只认 `teeth/tooth_count`，缺 `fdi_ids` 字段，导致“真实成功被误判失败”。**本轮未修改后端核心语义**（属于受保护业务契约），只在前端做安全适配：

- `js/data/cases.js → sampleFromTask()`：从 `plan.steps[].args.output_dir` 推导真实输出目录名；
- Agent 结果卡 / 任务详情展示黄色“产物存在，需人工复核”提示 + 输出目录 + 三维/QC/产物入口；
- 不改任务状态、不自动重跑、不伪造成功。

## 2. 浏览器层：上传 → 计划 → 点击授权（完整 UI）

用 Chrome CDP 驱动真实页面 `agent.html`，通过页面文件输入上传真实 STL（`tooth_31.stl`），在 UI 内发送目标并点击“授权并继续”：

| 项 | 真实值 |
|---|---|
| 注入附件 | 1 个（`e2e_tooth_31.stl`） |
| 计划卡 | 出现，v1，2 步：`run_segmentation`（待确认）→ `run_quality_control` |
| 授权条 | 出现：步骤 `segment`、写操作提示、凭据 10:00 倒计时、拒绝/授权并继续 |
| 点击授权 | 成功（只点击一次） |
| 任务 | `task_20261109_201040_4042a565` |
| 终态 | `FAILED`（单牙输入，真实业务失败） |
| 结果卡 | 出现“牙齿分割 · 失败”、错误、黄色救援提示、输出目录 `c2a7e570_e2e_tooth_31_v431_20261109_201040`、三维/QC/病例入口 |
| 证据 | `screenshots/ui_confirm_plan.png`、`screenshots/ui_confirm_result.png`、`output/_ui_confirm_e2e.json` |

> 本次使用单牙 STL 作为输入，业务结果失败是合理的；该测试验证的是“上传 → 计划 → 服务端凭据授权 → 执行 → 结果呈现”的 UI 链路，不是分割精度。

## 3. 页面级真实数据验证

| 页面 | 真实数据证据 | 结果 |
|---|---|---|
| 工作台 | `/api/samples` 选中 `fe747fd4...`（下颌/13 颗）；3D 加载 13 个 mesh；QC 徽标；牙位图谱 13 颗 | PASS |
| 病例管理 | 47 例、36 例 manifest、上颌 2、下颌 34；点击行显示 manifest/FDI/报告图/产物 | PASS |
| 三维工作站 | 13 颗牙、13/13 加载；逐牙列表、QC、27 个产物、4 张报告图 | PASS |
| 任务中心 | 44 条真实任务；详情含步骤/事件；6 个 INTERRUPTED 提示；失败任务救援 | PASS |
| QC | 真实 `/api/qc` 200；四类/三类报告逐项 check；FDI 状态 | PASS |
| 分割工作区 | 上传区、真实参数、最近任务、Agent 控制台 | PASS |
| Agent 工作区 | 身份 AVAILABLE 29/DEGRADED 4/NOT_IMPLEMENTED 1/UNAVAILABLE 2；14 工具；历史 | PASS |
| 文件与产物 | 31 个产物；STL 筛选 13/31；4 张报告图；会话空态 | PASS |
| 知识库 | 查询“自动判颌”返回 5 条引用、索引 980 篇、path/heading/lines | PASS |
| 系统设置 | 4/6 健康正常；14/14 工具；MCP 11 工具；VLM 可用；Character 已挂接 | PASS |
| Character | 全站导航 + 7 个标签页 + 真实 snapshot/events | PASS |

## 4. 医学质量声明

- 本轮验证的是**工程链路、数据映射、授权语义、产物可访问性**。
- QC 是程序性质检（牙数/缺失/孤岛/STL-GLB 成对/manifest 状态），**不能证明分割在医学上正确**。
- 单牙输入导致的真实业务失败被如实展示，未包装为成功。
- 未进行放射科医师阅片或金标准对照。
