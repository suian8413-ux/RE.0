# 功能迁移进度（migration_progress）

**最后更新**：2026-11-06 21:10　**批次**：`V5-BATCH-20261106-001`
**基线**：V4.3.1　**权威清单**：`phase0_v2/phase0_legacy_feature_inventory.md`
**状态词**：手册 §1.3 十态

## 总体

| 分类 | 数量 | 说明 |
|---|---:|---|
| A_KEEP 原样保留 | 3 | 模型导出、日志、V5 入口 |
| B_ADAPT 适配迁移 | 13 | 主要工作量 |
| C_REFACTOR 重构迁移 | 2 | CDN 本地化、900ms 轮询 |
| D_DEFER 暂缓 | 1 | 预处理/切割预览（有真实实现，`TEMPORARY_LEGACY`） |
| E_DEPRECATION_CANDIDATE | 2 | `/simple` 死链；`/agent/chat`（**仅标记，禁止删除**） |

## 功能 ID 与迁移状态

| 功能 ID | 类别 | 旧入口（真实） | 新 UI 现状 | 状态 | 备注 |
|---|---|---|---|---|---|
| `LEG-FILE-001` | 文件管理 | `TVW:1417-1419,1462` / `POST /api/files` | `POST /api/v5/files` + 拖拽/选择已实现 | **IMPLEMENTED** | 缺上传进度展示、刷新后重查、8 类异常测试；`api.files()` 指向不存在的 `/api/files/list` |
| `LEG-CASE-001` | 病例管理 | `TVW:1562-1571` / `GET /api/samples` | `04_case_files.html` **缺失** | NOT_STARTED | 切换病例 6 项清理未实现 |
| `LEG-MODEL-001` | 模型加载 | `TVW:3569,4172` / `GET /output/{path}` | `viewer.html` 11 行占位 | NOT_STARTED | Three.js r160 CDN |
| `LEG-VIEW-001` | 三维交互 | `TVW:1975-2037` | 3D 视口为占位容器（`WB:183-195`） | NOT_STARTED | 需先做行为测试再提取共享模块 |
| `LEG-SEG-001` | 牙齿分割 | `TVW:1482` / `POST /segment`；工具层 `SEGB:76` | 快速分割入口卡标注「阶段 3」 | NOT_STARTED | 快速分割与 Agent 分割须共用同一工具层 |
| `LEG-FDI-001` | 牙位显示 | `TVW:3439-3465` | `WB:455-469` 硬编码示意网格 | NOT_STARTED | 非真实 QC 数据 |
| `LEG-SELECT-001` | 牙齿选择 | `TVW:3459 openToothModal` | 无 | NOT_STARTED | 新 UI 无单牙选择 |
| `LEG-RESULT-001` | 结果展示 | `TVW:2442,2684` | `WB:389 renderPlan()` 已接真实 Plan | **IMPLEMENTED** | 牙位图谱为示意；stepper 已由真实计划更新 |
| `LEG-EXPORT-001` | 模型导出 | `APP:1253,1280` | 无 | NOT_STARTED | 旧版两个下载按钮恒 disabled（缺陷 D-1） |
| `LEG-QC-001` | QC | `TVW:1573-1589` / `GET /api/qc/{sid}` | `05_artifacts_qc.html` **缺失** | NOT_STARTED | 需区分算法结果/QC 结果/人工复核/验收结果 |
| `LEG-TASK-001` | 任务管理 | `APP:636,510,519,530` | `tasks.html` 12 行占位；`WB:441-453` 2s 轮询真实 | **IMPLEMENTED**（部分） | 暂停/恢复无 API；SSE 前端未接 |
| `LEG-LOG-001` | 日志 | `TVW:1613-1627` / `GET /api/mcp/status` | `06_tool_capability.html` **缺失** | NOT_STARTED | A_KEEP |
| `LEG-ERR-001` | 错误提示 | `TVW:1922` / `{code,msg}` | `APIJS:24-40` 统一 envelope | **IMPLEMENTED**（部分） | 新旧两套协议不统一 |
| `LEG-SET-001` | 设置 | `TVW:1676-1698` | `settings.html` 仅健康六层 | **IMPLEMENTED**（部分） | `gpu`/`model_loaded` 如实 `not_monitored` |
| `LEG-OTHER-001` | 其他（V5 入口/双聊天/预处理/CDN/轮询） | 见清单 #15 | 部分 | D_DEFER / C_REFACTOR / E 混合 | 详见 `phase0_legacy_feature_inventory.md` |

**统计**：NOT_STARTED 10 / IMPLEMENTED 5（含部分）/ DEFER 1 / BLOCKED（受保护文件缺陷）1。
⚠ 按手册纪律，所有 `IMPLEMENTED` **均未标 `ACCEPTED`**——缺浏览器测试、API 契约测试与产物内容检查。

## 迁移必须先修的前置项

| # | 前置 | 关联 | 阻塞原因 |
|---|---|---|---|
| 1 | G0 门禁 4 项用户决策 | 全部 | 停在审查门禁 |
| 2 | 契约与实现偏差处置（P0-R2） | `C-02`、`C-04`、`C-09` | 接口结构未定，Adapter 无法设计 |
| 3 | 统一错误 envelope / 状态映射（P1-R4） | `C-02`、`B-06` | 新旧两套语义 |
| 4 | 测试体系 D-04 + HTTP 层 D-05 | 全部验收 | 无统一回归能力 |
| 5 | 受保护文件修复授权 | 旧缺陷 `LEG-BUG-01~04` | 手册 §16 |

## 迁移纪律

- 优先复用既有业务函数，不复制旧逻辑再改（`§6.2`）
- 旧 API 与新 UI 结构不同时**优先新增 Adapter**，不破坏旧 API（`§6.4`）
- 两种分割入口（快速 / Agent）共用同一专业工具层，差异只在任务组织方式（`§8.4`）
- 不得仅凭 HTTP 200 判定上传成功；产物需逐项检查目录/文件/大小/格式/牙数/牙位/可加载/QC/展示（`§7.1`、`§8.3`）
- A 病例产物不得显示在 B 病例（`§7.2`）
- 每完成一项立即回归，不把所有迁移堆到最后（`§17` 第七步）

---

## 批次 `V5-BATCH-20261106-002`：完整迁移矩阵交付（G2）

**权威文件**：`phase0_v2/v431_migration_matrix.md`（20 项 feature × 20 字段逐项填齐）

| 项 | 结果 |
|---|---|
| feature 数 | **20**（15 类功能拆解 + 2 项重构 + 2 项废弃候选 + 1 项 V5 新增兼容登记） |
| 每项字段 | 20/20 全填（feature_id、旧入口、事件处理、API、后端函数、算法依赖、输入/输出、产物路径、DB 副作用、权限确认、进度取消、错误处理、QC、新 UI 位置、Adapter、一致性测试、状态、证据） |
| 五类分类 | 原样迁移 3 / 适配迁移 12 / 需要重构 2 / 暂缓迁移 1 / **经用户批准后才能废弃 2** |
| 占位页面/静态按钮 | 显式标注不计入已迁移（`LEG-CASE-001`、`LEG-FDI-001`、`LEG-RESULT-001`、`LEG-SEG-001`） |
| SSE 阻断项 | `LEG-TASK-002` 标 **FAILED + BLOCKING**，状态不得高于 `TESTING` |
| 受保护文件缺陷 | 4 项单独登记，需用户授权（`LEG-EXPORT-001`、`LEG-SELECT-001`、`LEG-SEG-002`） |
| 禁止删除已有功能 | 全部 KEEP/ADAPT/REFACTOR/DEFER 项均保留；2 项废弃候选明令「经用户批准后才能废弃」，`/agent/chat` 附「禁止删除」（唯一 LLM 结构化工具选择实现 + 第二条可回归分割链） |

**G2 验收条件状态**：矩阵 6/7 项满足；第 6 项「统一 Adapter 契约冻结」与第 7 项「用户确认矩阵冻结」**待用户**。故 G2 = `IN_PROGRESS`，不标 `ACCEPTED`。

**与阶段 0.5 的关系**：迁移矩阵中的 `LEG-TASK-002`（SSE）与 A 线 G7 阻断项联动；`LEG-SEG-003`（Agent 分割经工具层）的「不得产生第二任务事实源」已由 T07 在隔离环境验证。

**待用户裁定**：统一 Adapter 契约的输入/输出/错误/状态/路径/兼容转换规则（矩阵各节第 17 项已逐项给出草案）。
