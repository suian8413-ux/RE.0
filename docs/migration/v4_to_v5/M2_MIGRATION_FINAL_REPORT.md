# RE.0 V5.0 M2 医学影像核心迁移最终报告

**任务编号**：V5-M2-AUTO-001
**编制日期**：2026-11-08
**执行分支**：`feature/v5-imaging-migration`（隔离 worktree `D:/RE.0_imaging_migration`）
**起始基线**：`824e4e6`（M1 完成）
**执行模式**：连续自主实施 / 自主审查 / 自主修复，未就普通工程问题向用户索取授权
**最终状态**：**`M2_PARTIAL_PASS`** —— 安全允许范围内的 M2-A / M2-B / M2-C 工作全部完成，阻断项与未验证项明确登记

> **状态选择理由**：适配层、契约、隔离测试、浏览器验收均已完成并通过；但 ① 生产工具接入与下载能力受 8 项 P0 阻断未做，② 真实牙颌几何/FDI 语义/分割质量为 `NOT_VERIFIED`。因此既不是「全部 M2 工作完成」（`M2_PASS`），也不是「核心工作无法推进」（`M2_BLOCKED`）—— 核心适配层已可工作。

---

## 1. M2-A 盘点结果

| 交付物 | 内容 |
|---|---|
| `m2a_business_inventory.md` | 12 项业务逐项给出「V4 实现 / 真实调用链 / V5 现状 / 完成度 / 迁移方式 / 依赖安全能力 / 测试方式」 |
| `m2a_migration_matrix.md` | 14 项迁移矩阵、依赖关系图、12 条 M2 新增风险、依赖兼容性结论 |
| `m2b_implementation_plan.md` | 隔离目录、数据契约、模块职责、分割隔离策略、测试计划、验收标准 |

**M0 结论在 M1 后的复核（重点）**：

| # | 复核结论 |
|---|---|
| 1 | ⚠️ **修正**：`QCReport` 并非「不存在」——`src/agent/qc.py:33` 有现成 dataclass（含 `to_dict()`/`finalize()`）。M0 准确含义应为「无持久化表 / 无 API 契约 / 未与 Artifact 关联」。M2-B 因此**复用**而非新建，避免双事实源 |
| 2 | ✅ V5 仍无 `Artifact` 实体：`store.py` 仍只有 5 张表（`files/conversations/tasks/task_events/chat_messages`） |
| 3 | 🆕 **M1 引入新缺口**：`re0.viewport.manifest/v1` 前端契约已实现，但 V5 后端**没有任何生成该 manifest 的能力** → 成为 M2-B 核心适配点 |
| 4 | 🆕 **关键复用点**：`src/agent/backends/segmentation.py:SegmentationBackend.run()` 已完整实现判颌/模式/唯一目录/manifest/FDI 扫描/STL-GLB 配对，且接受显式 `output_dir`，**可在不修改任何保护文件的前提下隔离调用** |
| 5 | ✅ 确认 `RE0_OUTPUT_DIR` 陷阱：全仓仅 `src/agent/io/audit.py:47` 读取，不控制分割输出；隔离必须靠 `SegmentationRequest.output_dir` |
| 6 | ✅ 医学影像业务链在 V5 的迁移完成率**仍为 0%**（M1 只完成承载层）；8 项 P0、V5 上传 `not_validated`、无 SSE 等结论仍成立 |

**M2-A 判定：PASS**（映射 / 矩阵 / 风险 / 实施方案齐备，未重复 M0 静态盘点）。

---

## 2. M2-B 真实实现清单

### 2.1 代码（不是设计文档）

| 路径 | 职责 | 复用的 V4 代码（只读） |
|---|---|---|
| `src/imaging/__init__.py` | 明确「纯库、非生产入口」 | — |
| `src/imaging/paths.py` | 隔离根约束：`safe_join` / `ensure_within` / `rel_to` / `is_inside`，拒绝绝对路径与 `..` | `_validate_sample_id` 思路 |
| `src/imaging/contracts.py` | `Artifact` / `QCReportRecord` / `ImagingResult` | `schemas.Manifest` 为唯一事实源；`QCReport.to_dict()` |
| `src/imaging/inputs.py` | `validate_input()`：格式白名单 + 真实网格解析 + SHA-256 | `context/upload.py:30 validate_mesh` |
| `src/imaging/fdi.py` | 上下颌 14 类 FDI 只读镜像、合法性与智齿校验 | `predictor.py:45/50 FDI_MAP_*` |
| `src/imaging/artifacts.py` | 产物扫描、`ArtifactStore`（独立 SQLite）、**双向一致性校验** | `schemas.Manifest`、`FDI_PATTERN` 语义 |
| `src/imaging/qc_adapter.py` | 四类 QC 持久化 + `assert_no_downgrade()` 防伪造 | `qc.py` 四函数 + `QCReport` |
| `src/imaging/manifest_adapter.py` | V4 Manifest → `re0.viewport.manifest/v1`，URL 后端给定、非法 FDI 不伪造 | `schemas.Manifest.model_dump()` |
| `src/imaging/adapter.py` | 编排 `validate → scan → register → consistency → qc → viewport manifest` | 上述全部 |

**零修改**：`predictor.py`、`qc.py`、`schemas.py`、`segmentation.py`、`upload.py`、`tools/**`、`server/**`、`teeth_viewer_web.html`、`viewport_core.js`。

### 2.2 隔离环境（`m2_isolated/`）

| 项 | 值 |
|---|---|
| 独立输出 | `m2_isolated/output/<sample_id>/`（统一后满足 `qc.py` 的 `<root>/output/<sid>` 语义） |
| 独立数据库 | `m2_isolated/db/m2_test.sqlite3` |
| 样本 | 4 个公开/生成输入、3 个合成输入（含 2 个负例）、5 组预置产物（正常/缺 GLB/含智齿/无 manifest/任务失败） |
| 服务 | `serve_m2.py` 仅 `127.0.0.1:8100`，业务 API 返回 501 + `ok:false` 如实降级 |
| 声明 | `README.md` 明确「仅测试，非生产执行入口」；`sample_registry.json` 登记来源与 `NOT_VERIFIED` |

### 2.3 关键实现结论

- `SegmentationBackend` 的隔离调用方式已验证可行：显式 `output_dir` + `overwrite=False`，不注册工具、不暴露 HTTP、不设 `confirm=True`、不改 Executor/Registry。
- 真实推理 smoke 全链路跑通 11.54s（权重加载 → 128³ 体素化 → GPU 推理 → 后处理），合成非牙颌网格产出 **0 颗牙**，V4 backend **明确抛 `no_teeth`，输出目录完全为空** —— 这是「不存在伪造成功状态」的直接证据。
- 产物/manifest/QC 契约由预置合成产物完成验证；生成的前端 manifest 能被 M1 视口真实加载。

**M2-B 验收逐条**：

| 标准 | 判定 |
|---|---|
| 独立适配层可工作 | ✅ `run_all.py` 8/8 |
| 文件输入输出契约通过测试 | ✅ T2/T3（5 组正负例 + 路径越界） |
| 产物和 QC 数据契约完整 | ✅ T5/T6（双向一致性 + 四态不降级） |
| manifest 正确描述测试产物 | ✅ T7 + 浏览器 C1–C6 |
| 隔离样本完成允许范围内的处理 | ✅ 全链路 smoke（失败如实记录 F-M2-05）+ 预置产物 + 浏览器验收 |
| 所有失败均有记录 | ✅ `m2_isolated/failure_log.md` F-M2-01~05，8 轮日志保留 |
| 不存在伪造成功状态 | ✅ 合成样本标 `synthetic`、QC `FAIL` 未降级、智齿不进 objects、失败任务标 failed、`no_teeth` 不产假牙 |

**M2-B 判定：PASS（安全允许范围内）。**

---

## 3. M2-C 接口契约

`m2c_interface_contracts.md` 已交付，全部以实际 V5 源码为依据：

| 契约 | 要点 |
|---|---|
| Agent 工具调用契约 | 服从 `ToolSpec`（`registry.py:43-58`）；复核契约符合性仍为 **7 直接 / 2 语义等价 / 2 缺失**（`tool_id` / `output_schema`）；L0/L1/L2 → `READ/SAFE_ACTION/DANGEROUS` 映射 |
| 参数 Schema | 草案 `ImagingSegmentationArgs`：`file_id` 而非路径、`output_dir` 服务端签发、`overwrite=False` |
| 输入文件引用 | `file_id` → `FileStore` → `safe_join` → `validate_mesh`；禁止客户端提交绝对路径 |
| 产物引用 | `artifact_id` + 后端签发 URL；存在⇔记录双向一致；不暴露本地路径 |
| 任务事件映射 | 以生产真实小写事件词为准（`task_created/started/confirmed/cancelled/finished/failed/interrupted`） |
| QC 反馈契约 | 复用 `QCReport`，四态原样，`NOT_EVALUATED` 不升级，QC PASS ≠ 医学正确 |
| 前端刷新恢复 | manifest 由后端注入、`no-store`、空态明确；任务/产物恢复端点归 M4 |

**M2-C 未注册任何工具、未新增任何 HTTP 路由、未修改 Executor / Tool Registry / 确认机制 / 下载接口。判定：PASS（仅契约与依赖分析）。**

---

## 4. 实际 Git 提交

| 项 | 内容 |
|---|---|
| 分支 | `feature/v5-imaging-migration`（隔离 worktree，未推送、未合并 main） |
| 起始 | `824e4e6` |
| 本阶段提交 | 见本报告末尾「提交记录」追加项（提交完成后回填哈希） |
| 提交范围 | `src/imaging/**`、`m2_isolated/**`、`docs/migration/v4_to_v5/m2*.md`、`M2_MIGRATION_FINAL_REPORT.md`；M1 回归日志/截图的重跑差异一并纳入作为证据 |
| 未提交到 | `main`、任何远程、任何其他 feature 分支 |

**并行基线变化（如实登记）**：执行期间主仓 `main` 由 `83c2897` 前进到 `cdaf9ae`，内容为**另一条并行工作线 Character System（桌宠）迁移**，属计划书 §2.3 明确排除范围。核查结论：新增 `src/character/**` 与 `app.py` 可选挂接；`store.py` 仍是 5 张表；**M2 依赖的 `schemas.py`/`qc.py`/`segmentation.py`/`upload.py`/`predictor.py`/`tools/**`/`ui/v5/**` 全部未变**，M2-A 结论仍成立。本迁移 worktree 仍停在 `824e4e6`，未受污染；最终合并时需另行处理分叉（非本阶段工作）。

---

## 5. 测试结果与原始日志

| 测试 | 命令 | 结果 | 原始日志 |
|---|---|---|---|
| M2-B 隔离单元/集成（8 组） | `python m2_isolated/tests/run_all.py` | **`8/8 PASS`，EXIT=0** | `m2_isolated/logs/tests.{json,log}`、`tests_console.log` |
| 样本生成 | `python m2_isolated/make_samples.py` | PASS | `logs/make_samples.log` |
| 前端 manifest 生成 | `python m2_isolated/tests/build_viewport_manifest.py` | PASS（4 objects，QC FAIL 保留） | `logs/viewport_manifest_build.{json,log}` |
| 真实分割调用链 smoke | `python m2_isolated/tests/segmentation_smoke.py` | **`failed / no_teeth`**（预期且诚实，11.54s） | `logs/segmentation_smoke.{json,log}`、`segmentation_smoke_console.log` |
| M2 浏览器验收 | `node m2_isolated/tests/e2e_m2.mjs` | **`16/16 PASS`，EXIT=0** | `m2_isolated/logs/e2e_m2.{json,log}`、`screenshots/m2_viewport.png` |
| M1 全量回归 | `node .../e2e_m1.mjs --phase=all` | **`46/46 PASS`，EXIT=0**（无退化） | `m2_isolated/logs/m1_regression_console.log` |
| 失败记录 | — | F-M2-01~05，8 轮日志全保留 | `m2_isolated/failure_log.md` |

**关键实测数值**：M2 视口渲染 1,280 三角形、4 个 FDI 对象投影面积 14,789~17,404、真实拖拽相机 delta 27.87、显隐 1280→960、刷新后重新真实加载；QC 四类 `input=PASS/result=PASS/output=FAIL/task=PASS`，overall **FAIL 原样保留**；零 JS 异常、零外网 CDN。

---

## 6. 真实牙颌数据验证状态

| 项 | 状态 | 说明 |
|---|---|---|
| 真实牙颌几何形态 | **`NOT_VERIFIED`** | 样本规则禁止真实患者/病例；隔离环境仅有公开非患者模型与合成网格 |
| FDI 映射医学正确性 | **`NOT_VERIFIED`** | 预置产物的 FDI 编号用于**契约校验**，不代表真实分割结果 |
| 分割质量（Dice / 牙位召回） | **`NOT_VERIFIED`** | 无真实牙颌样本与逐顶点标注 |
| `cut` 模式（牙冠域切割） | **`NOT_VERIFIED`** | 隔离 worktree 无 `data/annotations/`，只能 `no_cut` + `warnings=["no_annotation"]` |
| 真实推理调用链可达性 | ✅ 已验证 | 合成网格全链路 11.54s，明确 `no_teeth`，未伪造产物 |

**未使用雕像、普通头部模型或任何合成几何冒充牙齿分割验收。** 所有相关 manifest 均带 `sample_kind: "synthetic"` 与 `dental_semantics: "NOT_VERIFIED"`。

---

## 7. P0 阻断清单

8 项 P0 全部维持 `BLOCKED_BY_AUTHORIZATION`（详见 `migration_risk_register.md` §2）：

| # | 漏洞 | 阻断的 M2 工作 |
|---|---|---|
| P0-01 | `download-all-to-desktop` 任意写 | 下载/导出能力 |
| P0-02 | `TaskService.start(confirm=True)` HTTP 直驱 | 生产任务接入 |
| P0-03 | `_YES` 高频词充当授权 | 确认机制 |
| P0-04 | `step_id` 5 元素词表可枚举 | 确认机制 |
| P0-05 | `confirmation_token` 零生成/校验/消费 | 确认机制 |
| P0-06 | `executor_v5.py:109` 硬编码 `confirm=True` | Executor |
| P0-07 | `/api/tasks/<id>/confirm` 跨体系执行 | 确认机制 |
| P0-08 | `download-to-desktop` 任意文件复制 | 下载/导出能力 |

**本阶段未触动任何一项**；未修改 Executor / Tool Registry 授权逻辑 / 确认机制 / 高风险下载接口；未通过 CLI、HTTP 或 `confirm=True` 绕过授权；未把测试工具暴露给正式用户。

审查证据：`git diff --name-only 824e4e6 -- src/server/ src/agent/ src/inference/ scripts/ run.py src/ui/teeth_viewer_web.html` 为**空**；5 个保护文件 blob 哈希与 M0 记录逐字节一致；测试服务仅 `127.0.0.1`；无残留监听；主仓 `src/` 工作区 diff 为空。

---

## 8. 遗留问题

| # | 问题 | 级别 | 归属 |
|---|---|---|---|
| U-01 | 生产工具接入（Agent → Registry → `run_segmentation`）未做 | P0 | 需单独授权（M3） |
| U-02 | 下载 / 导出能力未做 | P0 | 需单独授权（M2/M3） |
| U-03 | V5 后端无 manifest HTTP 注入端点，产品入口仍为真实空视口 | P1 | M4（需后端改动授权） |
| U-04 | V5 上传 `not_validated` 未修（M2-B 只在适配层补校验） | P1 | M4 / P0 R-03 邻接 |
| U-05 | 真实牙颌语义、FDI、分割质量、`cut` 模式 | P1 | 需合规样本与授权，`NOT_VERIFIED` |
| U-06 | V5 无产物/任务列表端点、无 SSE，刷新恢复任务与产物未接 | P1 | M4（D-1 单一通道裁定） |
| U-07 | 44 项待裁定决策、21 个实施 Step 未执行 | P1 | M1/M2/M3 门禁 |
| U-08 | `registry.py` 缺 `tool_id` / `output_schema`，补字段属 §12.3 保护范围 | P2 | M3 需单独评估 |
| U-09 | 主仓并行 Character 分支造成基线分叉 | P2 | 最终合并时处理（非本阶段） |
| U-10 | 非 Chrome 浏览器、长任务 900s、并发与重启恢复未测 | P2 | M5 |

---

## 9. 下一阶段依赖关系

```
M2_PARTIAL_PASS（当前）
   │
   ├─▶ [A] P0 单独授权 → 关闭 8 项 P0 → 生产工具接入 / 下载能力（M3）
   │        └─ 前置：确认票据机制、Executor、下载接口的最小变更方案
   │
   ├─▶ [B] 合规真实牙颌样本 + 使用授权 → 补验 FDI / Dice / cut 模式
   │        └─ 前置：独立样本、独立输出、独立库（本阶段隔离设施可复用）
   │
   └─▶ [C] 不受 P0 阻断、可继续自主推进的工作（M4 前置）
            ├─ 后端 manifest 注入端点 / 产物查询端点（需后端改动授权）
            ├─ 任务-产物-Artifact 联动与刷新恢复
            ├─ D-1 单一状态通道与超时分层
            └─ 44 项决策门禁与 21 个实施 Step 裁定
```

**本阶段未执行任何被 P0 阻断的生产工具调用路径。**

---

## 10. 完整验收结论

| 阶段 | 判定 |
|---|---|
| M2-A 医学影像业务全面盘点 | **PASS**（12 项调用链 / 14 项矩阵 / 12 条风险 / 实施方案） |
| M2-B 隔离适配 | **PASS（安全允许范围内）**（8/8 单测集成 + 16/16 浏览器 + 全链路 smoke 诚实失败 + 46/46 M1 回归） |
| M2-C 接口契约与依赖分析 | **PASS**（仅契约，未执行阻断路径） |
| 总体 | **`M2_PARTIAL_PASS`** |

**明确声明**：M2 的完成**不代表** V4 医学影像能力已完整迁移至 V5 —— 分割、单牙产物、QC、导出、Artifact 登记的生产链路仍未接入 V5 业务入口；真实牙颌分割质量仍 `NOT_VERIFIED`；8 项 P0 仍阻断。距计划书 §16 的最终完成判定仍远。

---

## 提交记录

| 提交 | 分支 | 内容 |
|---|---|---|
| `f61c422` | `feature/v5-imaging-migration` | M0 交付 |
| `7ae4649` | 同上 | M0 计数纠正 |
| `824e4e6` | 同上 | M1 交付（起始基线） |
| **`680b618`** | 同上 | **M2 全部交付**：`src/imaging/**`、`m2_isolated/**`、M2-A/B/C 四份文档、`M2_MIGRATION_FINAL_REPORT.md`、M1 回归证据更新 |
| `1344b45` | 同上 | 回填本报告的实际提交记录（后续纯文档修订不逐一列出） |

- 全部为**本地提交**，未推送远程、未合并 `main`、未改动其他 feature 分支。
- 提交后 `git status --porcelain` 为空（工作区干净）。
- 主仓 `main` 的并行变化（`83c2897 → cdaf9ae`，Character System）**不属于本分支**，未纳入、未评价、未修改。
