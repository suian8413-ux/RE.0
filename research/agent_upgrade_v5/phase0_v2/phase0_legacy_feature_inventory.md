# 操作 0-5｜既有功能全量盘点（V4.3.1 基线）

**批次**：`V5-BATCH-20261106-001`　**性质**：只读
**纪律**：每项均需真实 UI + API + 后端函数 + 数据输出证据；**禁止未经核对归入 D_DEFER / E_DEPRECATION_CANDIDATE**；旧缺陷单独登记，不与迁移混同。

**缩写**：`TVW`=`src/ui/teeth_viewer_web.html`；`APP`=`src/server/app.py`；`PRED`=`src/inference/predictor.py`；`QC`=`src/agent/qc.py`；`SEGB`=`src/agent/backends/segmentation.py`；`PT`=`src/agent/tools/project_tools.py`；`WB`=`src/ui/v5/pages/workbench.html`。

## 15 类功能盘点表

| # | 类别 | 真实 UI | 真实 API | 后端函数（文件:行） | 真实数据输出 | 测试 | 已知缺陷 | 分类 |
|---|---|---|---|---|---|---|---|---|
| 1 | 文件管理 | `TVW:1417-1419,1462,1493,1507,1527`；文件卡 `2588-2620` | `POST /api/files`、`GET /api/files/{id}`、`POST /api/v5/files` | `APP:386,416`；`V5:220`；`context/upload.py:66`；`store.py:123` | `files` 表 + `data/processed/{agent_uploads,v5_uploads}/` | `test_v42_upload.py`；`test_v5_agent_core.py:159` | 只登记原始上传文件不登记产物(`TD-06`)；三处白名单不一致(`TD-17`)；`GET /api/files/{id}` 前端 0 消费；`/api/files/list` 无路由 | **B_ADAPT** |
| 2 | 病例管理 | `TVW:1562-1571,3391`；任务卡 `2940-2946` | `GET /api/samples`、`GET /api/teeth/{s}` | `APP:972,996` | `OUTPUT_DIR` 子目录名+`.stl` 计数 / `.glb` 列表 | `test_agent_chat.py:122`、`test_split_export.py` | 仅文件系统扫描，无 DB 索引/元数据(`v4_module_inventory.md:211`)；连接失败静默 Toast；新 UI 无 `04_case_files` | **B_ADAPT** |
| 3 | 模型加载 | `TVW:1711-1772,3468,3569,3901,4172` | `GET /output/{path}` | `APP:1233`；`APP:826-838`；`PRED:511` | `tooth_*.stl`+`*.glb`；增强版内存 `verts/faces/vertex_labels` | `test_crown_input.py`、`test_auto_jaw_backend.py` | Three.js r160 走 unpkg CDN(`TD-14`)；`loadServerTooth` 孤儿函数；GLB 缺法线需 `computeVertexNormals` | **B_ADAPT** |
| 4 | 三维交互 | `TVW:1666-1671,1720-1727,2042,3937-3993` | 无（纯前端 Three.js） | `resetView:1975`、`toggleWireframe:2004`、`toggleAutoRotate:2017`、`exportScreenshot:2026`、TrackballControls `:1837` | 相机/材质状态、`teeth_screenshot.png` | `research/agent_upgrade_v431/browser_e2e_report.md`（一次性脚本） | 无独立交互自动化测试(`TD-28`)；`viewport_core.js` 规划未实现 | **B_ADAPT** |
| 5 | 牙齿分割 | `TVW:1482,1555,1477,1440`；计划卡 `2442` | `POST /segment`、`/segment-enhanced`、`/agent/v3/chat` | `APP:763,872,426`；`PRED:1679,1832`；`SEGB:76→179`；`PT:180,418` | `OUTPUT_DIR/<sample>/`（14 STL+14 GLB+manifest）；`{cut:{applied,warning}}` | `test_v431_execution.py`、`test_agent_tools.py`、`evals/v431_stage_e2e/http_e2e.py` | `/segment*` 绕过工具层/权限/审计(`A25`,`TD-26`)；900s 超时线程不可强杀(`TD-10`)；增强版不刷新历史记录 | **B_ADAPT** |
| 6 | 牙位显示 | `TVW:3439-3465,1656-1660,3656-3667`；`WB:246-254` | `GET /api/teeth/{s}`、`GET /api/qc/{s}` | `APP:996`；`QC:234`；`renderEnhancedMesh:3881` | `TOOTH_COLORS` 16 色；FDI 标签；`teeth_info[{name,fdi_id,vertex_count}]` | `test_label_nearest.py`、`test_voxelizer_remap.py` | 旧页无「待处理/未识别」状态分区；新页牙位图谱为**硬编码示意网格**(`WB:455-469`)；`fdi_id` 来自模型 14 类标签 | **B_ADAPT** |
| 7 | 牙齿选择 | 列表 `onclick=openToothModal(index)` `TVW:3459`；高亮 `3478-3480` | 无（复用 `/output/{path}`） | `openToothModal:3901`、`closeToothModal:3996` | 独立 `modalScene/Renderer/Camera/Controls` (`3921-3926`) | 同 #4 | **增强模式 `glb_url:null` → 弹窗加载失败**；`loadServerTooth` 从未调用；新 UI 无单牙选择 | **B_ADAPT** |
| 8 | 结果展示 | `TVW:1539-1559,1638-1652,2717-2749`；`WB:226-255` | `/api/samples`、`/api/teeth/{s}`、`/api/tasks/{id}` | `renderServerTeethList:3439`、`renderTaskCard:2684`、`renderPlanSteps:2442`、`WB:389` | 顶点/面片/牙齿数、Plan/Step 进度、kv 面板 | `test_v431_execution.py`、`test_v5_agent_core.py:198` | `style2=` 无效属性、重复 `style`；多处 `innerHTML` 未转义（潜在 XSS） | **B_ADAPT** |
| 9 | 模型导出 | `TVW:1547,1550,4459,1670` | `POST /api/download-to-desktop`、`/api/download-all-to-desktop`、`GET /output/{path}` | `APP:1253,1280`；`exportScreenshot:2026` | `~/Desktop/牙齿分割结果/<sample>/*.stl`；`cut_preview/*.obj`；`teeth_screenshot.png` | 无直接单测；`evals/v431_stage_e2e/http_e2e.py` | **两个下载按钮恒 `disabled`（D-1）**；fetch 相对路径未拼 `serverBase`；桌面路径硬编码 | **A_KEEP**（接口/产物格式保留，缺陷单独修） |
| 10 | QC | `TVW:1573-1589,2485,2731,2942` | `GET /api/qc/{sample_id}` | `APP:572`；`QC:234`（`run_input_qc:66`/`run_result_qc:109`/`run_output_qc:175`/`run_task_qc:207`） | 四态 `PASS/WARNING/FAIL/NOT_EVALUATED` + `reports[].checks[]` + note | `test_qc_module.py` | `QCReport` 内存态，无落库、不绑定 task/artifact(`TD-07`)；`missing_teeth` 语义陷阱(`TD-20`)；新 UI 无 `05_artifacts_qc` | **B_ADAPT** |
| 11 | 任务管理 | `TVW:1591-1611,2684-2784,2709-2714,2793`；`WB:389-453` | `/api/tasks`、`/api/tasks/{id}`、`/confirm`、`/cancel`、`/events`(SSE)、`/api/v5/chat` | `APP:636,510,519,530,539`；`V5:94`；`service.py:137,158,171,256,434-471` | SQLite `tasks`/`task_events`；JSONL 回退；`plan/task_id/task_status` | `test_task_store.py`、`test_task_planner.py`、`test_v431_execution.py`、`test_v431_recovery.py`、`test_v5_agent_core.py`、`test_tool_executor_v5.py` | 900ms 轮询无退避、无 SSE 消费(`TD-13`)；两套任务事实源(`TD-01`)；状态机无约束(`TD-08`)；`plan_version` 恒 1(`TD-02`)；暂停/恢复无 API；`tasks.html` 占位 | **B_ADAPT** |
| 12 | 日志 | `TVW:1613-1627,2967` | `GET /api/mcp/status` | `APP:583-633`（读 `output/_agent/audit.jsonl`） | MCP 工具清单、`local_tools_recent_calls`、诚实 `connection_state=not_applicable` | `test_mcp_status.py`、`test_mcp_server.py` | 审计日志未与 `task_id/step_id` 关联(`TD-07`)；MCP stdio 按需拉起、无常驻连接；新 UI 无 `06_tool_capability` | **A_KEEP** |
| 13 | 错误提示 | `TVW:1748/1922,1486-1488,3143`；`WB:358-360` | 各 API `code!==0` / HTTP !ok | `showToast:1922`；`APP` 各路由 `{code:1,msg}`；`V5:66-68 _err()`；`APIJS:38-40` | 旧 `code/msg/detail`；新 `error_code/error_message/detail` | 无前端错误注入测试(B4) | 断网/500 时 loading 清理未验证；**两套错误协议不统一**；旧页 `innerHTML` 未转义 | **B_ADAPT** |
| 14 | 设置 | `TVW:1676-1698,1390-1397,1403-1407` | `GET /`、`/api/identity`、`/api/v5/health` | `connectServer:2118`、`getServerUrl:2106`；`V5:311-330`；`settings.html:14-27` | `serverBase` 内存态；`sessionStorage` 模式/会话；`localStorage v5_current_case` | 无直接测试 | 旧设置仅服务器地址一项，与两个下载 API 相对路径冲突；新 `settings.html` 只有健康六层；`gpu`/`model_loaded` 如实 `not_monitored` | **B_ADAPT** |
| 15 | 其他 | ①V5 入口 `TVW:1347-1370`；②双聊天面板 `1400-1425,2219-2334`；③手动/自动 `2389`；④预处理/切割 `1506-1523,4290-4462`；⑤`/simple` `1704`；⑥CDN `1786-1793`；⑦900ms 轮询 `2820` | ①`/v5/pages/workbench.html`；②③无；④`/preprocess-view`、`/cut-preview`；⑤`/simple`（无路由）；⑥unpkg；⑦`/api/tasks/{id}` | ①`V5:338`；②`APP:254,426`；④`APP:1045,1148`；⑦`APP:510` | ④`output/cut_preview/*.obj`；②会话记忆 `ChatMemory`；①`src/ui/v5/` | ②`test_agent_chat.py`、`test_vlm_router.py`；④端到端未单独验证 | ⑤**死链**；④`TEMPORARY_LEGACY`；⑥CDN 离线不可用(B8)；②两套聊天管线可独立触发真实分割(`TD-16`) | ①**A_KEEP** ②③**B_ADAPT** ④**D_DEFER** ⑤**E** ⑥⑦**C_REFACTOR** |

## 分类结论

| 分类 | 覆盖 | 判定依据 | 处置 |
|---|---|---|---|
| **A_KEEP** | #9 模型导出、#12 日志、#15① V5 入口 | 接口/产物格式真实且经 V4.3.1 浏览器闭环验证；`A1U3_frontend_migration_matrix.md:16` 判 `DIRECT_MIGRATION` | URL/响应字段不变；#9 的 D-1 属修 bug，非改契约，需单独记录 |
| **B_ADAPT** | #1~#8、#10、#11、#13、#14、#15②③（13 项） | 全部有真实 UI+API+后端函数+数据输出，但需适配 V5 会话模型、12 态语义、ArtifactStore、统一错误 envelope、单入口对话 | 按迁移矩阵阶段 2/3/5 渐进；`#5` 保留 `/segment*` 接口，仅收敛内部调用路径到 `segmentation.run`（`v5_migration_map.md:A25` 明确阶段 1 不删除） |
| **C_REFACTOR** | #15⑥ Three.js CDN 本地化、#15⑦ 900ms 轮询 | `TVW:1789-1790` unpkg importmap；`:2820 setInterval(tick,900)` 且 0 命中 `EventSource`；`TD-13/TD-14` 已登记 | 提取 `viewport_core.js`、本地化 three、改事件驱动；不改业务接口 |
| **D_DEFER** | #15④ 预处理查看 / 切割预览（**唯一**） | 真实存在（`APP:1045,1148`）且产出 `output/cut_preview/*.obj`；但 `U0_frontend_audit.md:43`、`U0_backend_capability_map.md:20` 标 `IMPLEMENTED/UNVERIFIED`，`A1U3_frontend_migration_matrix.md:15` 明确 `TEMPORARY_LEGACY`「保留旧入口，新 UI 暂不迁移…待评估」 | 仅登记暂缓，保留旧入口；**不是未实现，也不是废弃** |
| **E_DEPRECATION_CANDIDATE** | ①`/simple` 死链(`TVW:1704`)；②`/agent/chat` 第二套聊天管线(`APP:254`) | ①34 条路由全量枚举无 `/simple`，无后端函数/测试/数据输出，确证不可达；②`v5_migration_map.md:A23`、`TD-16` 明确「保留为兼容端点并标记 deprecated」，§5 红线 8「禁止直接删除」 | ①可移除链接；②**仅标记候选，禁止删除**——它是唯一 LLM 结构化工具选择实现与可回归的第二条真实分割链（`test_agent_chat.py`、`test_vlm_router.py`） |

**分类纪律说明**：未把任何有真实 UI+API+后端函数+数据输出的项归入 D/E；`D_DEFER` 仅用于迁移矩阵已明示 `TEMPORARY_LEGACY` 的切割预览；`E` 仅 2 项且②附「禁止删除」约束。**无一项因「看起来旧」被归 D/E**。

## 旧缺陷独立登记（修复与迁移分离）

| 缺陷 ID | 说明 | 修复是否触碰保护边界 |
|---|---|---|
| `LEG-BUG-01` | 下载按钮恒不可用（D-1） | 否（仅 `teeth_viewer_web.html` JS，**但该文件受保护 → 需单独授权**） |
| `LEG-BUG-02` | 下载相对路径未拼 `serverBase` | 同上，需单独授权 |
| `LEG-BUG-03` | 增强模式弹窗 `glb_url:null` | 同上，需单独授权 |
| `LEG-BUG-04` | `innerHTML` 未转义潜在 XSS | 同上，需单独授权 |
| `LEG-BUG-05` | QC 无持久化、不绑定 task/artifact | 否（后端扩展，允许） |
| `LEG-BUG-06` | 两套错误协议 / 两套任务事实源 | 否（后端与契约层，允许） |

⚠ 依手册 §16，`teeth_viewer_web.html` 属不可越权文件。上述 4 个前端缺陷**只登记、不修复**，需提交证据 + 影响 + 方案 + 回滚后等待单独授权。

## 未知项

1. 15 类的「已知缺陷」多为静态代码 + 历史文档结论，本批次未启动浏览器/服务实跑 → 运行态行为 UNKNOWN
2. `output/` 真实产物数量与 `service.py:112-116` 的 manifest 内容未逐个复核 → UNKNOWN
3. `evals/` 下各阶段端到端报告的当前有效性未复跑 → UNKNOWN
4. 设计稿 `u2/U2_high_fidelity_design/v1_0/` 与 v1.1 差异未比对 → UNKNOWN
