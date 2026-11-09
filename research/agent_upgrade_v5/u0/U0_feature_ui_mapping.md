# U0 功能—UI 映射表

**用途**：U1 信息架构与 U2 设计稿的真实功能锚点。每项 UI 设想必须对应到真实后端能力，禁止虚构。

---

## 一、五大工作区 × 真实能力映射

### A. Agent 智能交互区

| 设想 UI 元素 | 真实能力锚点 | 状态 |
|---|---|---|
| 自然语言输入 | `/agent/chat`、`/agent/v3/chat` | IMPLEMENTED |
| 身份问答 | `/api/identity` + V5Agent intent | IMPLEMENTED（V5Agent 待 A1 接入） |
| 意图澄清 | V5Agent `intent.clarify` | IMPLEMENTED（待 A1） |
| 计划说明卡片 | V5Agent TaskPlan（steps/deps/确认节点） | **前端缺失，U2 新增设计** |
| 失败原因说明 | executor_v5 失败即停 + 原因文本 | IMPLEMENTED（待 A1） |

### B. 任务规划与执行区

| 设想 UI 元素 | 真实能力锚点 | 状态 |
|---|---|---|
| Plan/Step 树展示 | TaskPlan.steps（step_id/action/depends_on/status） | **前端缺失，U2 新增** |
| 当前/已完成/失败步骤 | PlanStep.status（pending/running/succeeded/failed/skipped/needs_confirmation） | 数据就绪，前端缺失 |
| 等待确认 | `/api/tasks/<id>/confirm` | IMPLEMENTED |
| 取消 | `/api/tasks/<id>/cancel` | IMPLEMENTED（协作式，步骤边界生效——UI 文案须如实） |
| Plan Version 展示 | plan_version + context 历史 | 数据就绪，前端缺失 |
| 暂停/恢复 | **后端无 API** | PLANNED（A0 决定是否纳入） |

### C. 三维医学影像工作区

| 设想 UI 元素 | 真实能力锚点 | 状态 |
|---|---|---|
| 原始模型/上下颌 | `/api/samples`、`/segment`、`/cut-preview` | IMPLEMENTED |
| 分割结果（tooth_*） | `/api/teeth/<sample>` | IMPLEMENTED |
| 单牙查看 | tooth detail modal | IMPLEMENTED |
| 旋转/缩放/平移 | Three.js | IMPLEMENTED |
| 切片视图 | `/preprocess-view` | IMPLEMENTED / UNVERIFIED |
| 显示控制（legend/统计） | sidebar 模型信息区 | IMPLEMENTED |

### D. 工具能力区

| 设想 UI 元素 | 真实能力锚点 | 状态 |
|---|---|---|
| 八工具清单+四态 | `capability.list` / `capability_report()` | 后端就绪，**前端缺失，U2 新增** |
| MCP 生态状态 | `/api/mcp/status`（sidebar 已有折叠区） | IMPLEMENTED |

### E. 文件与产物区

| 设想 UI 元素 | 真实能力锚点 | 状态 |
|---|---|---|
| 上传/文件信息 | `/api/files`（白名单 obj/stl/ply） | IMPLEMENTED |
| 关联任务 | SQLite files 表 file_id 关联 | IMPLEMENTED |
| 分割产物/QC 报告 | `/api/qc/<s>`、`/output/<p>` | IMPLEMENTED |
| 导出 | `/api/download-to-desktop`、`-all-` | IMPLEMENTED |
| 产物版本 | **无版本机制** | PLANNED（ArtifactStore 属后续阶段，UI 不得虚构） |

### 牙位图谱

| 设想 UI 元素 | 真实能力锚点 | 约束 |
|---|---|---|
| FDI 牙位分区着色 | `tooth_*.stl` 存在性 + manifest teeth + QC missing_teeth | 牙位体系以 `qc.py`/`fdi_expected` 真实规则为准，**UI 不得扩展牙位规则** |
| 已分割/待处理/未识别/QC 未通过/需人工复核 | QC verdict + manifest + 文件存在性可推导 | 状态分区为 U2 新增设计，数据源真实 |

## 二、设计红线（来自真实代码）

1. 状态词展示沿用现有映射层（`app.py:648-660` 展示词），V5 新态展示词属 U-01 待核定，U2 设计稿用中性文案。
2. 轮询模型（900ms）在 A0 决策前，设计稿不承诺实时推送效果。
3. 暂停/恢复、产物版本等后端未有能力，设计稿标注"规划中"而非默认存在。
4. 所有医学数据示例使用 Phase 1.1 已知真实样本（00OMSZGW / 01343APK）形态，不虚构牙位数值语义。
