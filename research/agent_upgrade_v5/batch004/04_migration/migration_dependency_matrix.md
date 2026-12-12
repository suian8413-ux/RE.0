# 迁移依赖矩阵（C004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：C004-01（子件 2/6）｜权限 R1（设计）｜状态 **IMPLEMENTED（文档）/ NEEDS_REVIEW**｜证据等级 VERIFIED（依赖事实）/ UNVERIFIED（排序建议）
**目标**：给出旧功能迁移的前置依赖、共享接口与阻塞关系，避免并行时互相踩踏
**执行内容**：基于 `legacy_feature_migration_status.md` 真实调用链 + `batch003/00_baseline/file_ownership_conflict_register_v3.md` 所有权
**测试命令**：无｜**证据路径**：`v431_migration_matrix.md`、`adapter_contract` 相关设计
**风险**：共享接口未冻结（G2）｜**未完成**：全部实施｜**权限使用**：R1｜**生产数据前后核对**：零变化｜**下一步**：G2 契约冻结后按序实施

## 1. 依赖图（文字版）

```text
[G2 统一 Adapter 契约冻结]  ← 用户裁定（当前未满足）
        │
        ├─→ [A004-01 RE0ToolAdapter 契约 READY_FOR_REVIEW]  ← 需用户冻结
        │            │
        │            └─→ 真实工具接入（R3）
        │
        ├─→ [3D 共享模块提取] ← 行为测试先行（phase0_3d_viewer_audit.md §3）
        │            │
        │            └─→ LEG-MODEL-001/002、LEG-VIEW-001、LEG-SELECT-001、LEG-FDI-001
        │
        ├─→ [产物/Artifact 数据契约] ← manifest 真实字段（schemas.py:33-45）
        │            │
        │            └─→ LEG-SEG-001/003、LEG-QC-001、LEG-EXPORT-001、产物区展示
        │
        ├─→ [SSE 方案 API-DEC-D05 裁定] ← P0-R2-SSE BLOCKING
        │            │
        │            └─→ LEG-TASK-001/002、任务进度与恢复状态
        │
        └─→ [G1 真实运行验收授权] ← 服务/浏览器（需单独授权）
                     │
                     └─→ 所有 UI 侧迁移项的验收证据
```

## 2. 逐功能依赖表

| 功能 ID | 前置依赖 | 共享接口/文件 | 主责 | 可并行？ | 阻塞项 |
|---|---|---|---|---|---|
| `LEG-FILE-001/002` | 无（已部分实现） | `v5_agent_api.py:220-272`、`FileStore` | C/A | 与 B 并行 | 8 类异常测试、`/api/files/list` 修正（`CF-002`） |
| `LEG-CASE-001/002` | 病例目录扫描契约 | `app.py:972-1017`、CaseState | C/B | 与 A 并行 | 切换病例 6 项清理 |
| `LEG-SEG-001` 快速分割 | **Adapter 契约冻结** + 3D 视口 | `app.py:763-869`（零改动） | C | 否（需先冻结） | 算法/产物语义保护 |
| `LEG-SEG-003` 专业版 | Adapter 契约冻结 | `project_tools.py:180-186`、`executor_v5.py:106-109` | A/C | 与 B 并行 | operation_id、QC FAIL 门禁 |
| `LEG-MODEL-001/002`、`LEG-VIEW-001` | **3D 共享模块 + 行为测试** | `teeth_viewer_web.html`（受保护，只提取） | B/C | 与 A 并行 | CDN 本地化、dispose 缺口（`P1-R7`） |
| `LEG-FDI-001` | manifest 数据契约 | `predictor.py:45-53`、`project_tools.py:381-394` | C/B | 与 A 并行 | 不得改 FDI 规则 |
| `LEG-SELECT-001` | 3D 共享模块 | `teeth_viewer_web.html:3459,3901` | B | 与 A 并行 | 单牙弹窗 `glb_url:null` 缺陷（受保护文件需授权） |
| `LEG-RESULT-001`、`LEG-TASK-001` | 状态词统一 + SSE 裁定 | `states.js`、`app.py:510-570` | B/A/D | 需先裁定 | `CF-001` BLOCKING |
| `LEG-TASK-002` | **SSE 方案裁定** | `app.py:539-569`、`api_client.js:67` | A/B/D | 否 | P0-R2-SSE |
| `LEG-QC-001` | Artifact 契约 + QC 四态保留 | `qc.py:234-246`、`app.py:572` | C/B | 与 A 并行 | 区分算法结果/QC/人工复核/产物验收 |
| `LEG-EXPORT-001` | Artifact 契约 | `app.py:1253,1280` | C/B | 与 A 并行 | 旧缺陷 D-1/D-2（受保护文件需授权） |
| `LEG-LOG-001`、`LEG-SET-001` | 能力页缺失（`04/05/06` 设计页） | `v5_agent_api.py:304-330` | B | 与 A 并行 | 九页面补齐（G5） |
| `LEG-PREP-001` | — | `app.py:1045,1148` | C | — | **DEFERRED**，保留旧入口 |
| `LEG-LEGACY-001/002` | 用户批准 | `teeth_viewer_web.html:1704`、`app.py:254` | 用户 | — | **禁止删除** |

## 3. 共享文件冲突预警（指令第十一章）

| 共享文件 | 涉及线 | 冲突条件 | 处置 |
|---|---|---|---|
| `src/server/app.py` | A/B/C/D | 24 旧路由 + `:113-115` 蓝图注册 + `:539-569` SSE | 统一集成负责人管理；SSE 方案 B 后端零改动最安全；方案 A/C 需红线豁免 + R3 |
| `src/agent/runtime/service.py` | A/C/D | 状态词、终态事件幂等（`S05-R07`） | A 主责，改前通知 C/D 并跑双方测试 |
| `src/agent/context/store.py` | A/C/D | 是否新增 `operation_id` 列 / `graph_thread_map` 表 | G2 契约冻结后单方修改 |
| `src/ui/v5/js/api_client.js` | B/A/D | SSE 消费、`/api/files/list` 修正、7 个 0 调用方法 | B 主责，A/D 协调 |
| `src/agent/tools/*` | A/C | Adapter 不能改工具语义 | A 只读/新增适配层，不改现有工具 |

## 4. 推荐实施顺序（建议，非授权）

1. **先冻结**：G2 统一 Adapter 契约 + `API-DEC-D05` SSE 方案 + 3D 共享模块行为测试
2. **再接入**：Artifact/manifest 数据契约 → 真实分割结果展示 → QC 四态 → 导出
3. **后补齐**：九页面（G5）、工具能力区、任务恢复状态
4. **全程保护**：快速分割保留、`predictor.py`/`teeth_viewer_web.html` 零改动、旧前端不删除
5. **每小批次**：立即回归 + diff 检查 + 生产哈希核对（指令 §7.3）

## 5. 风险与未完成

- G2 未冻结 → 多数迁移项不可实施（**BLOCKED**）
- SSE 阻断 `LEG-TASK-001/002`
- 3D 共享模块提取需行为测试先行，否则 `teeth_viewer_web.html` 受保护无法直接改
- 全部实施需 R3；本批次仅依赖分析
- 生产数据前后核对：零变化
