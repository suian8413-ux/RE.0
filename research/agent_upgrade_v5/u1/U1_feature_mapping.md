# U1 功能映射表（信息架构 × 真实能力）

**用途**：U2 设计稿的逐功能验收清单——设计稿中出现的每个功能必须能在本表找到真实锚点。

---

## 一、逐导航项功能映射

### 1. 智能工作台

| 功能 | 真实锚点 | 后端就绪 | 备注 |
|---|---|---|---|
| 对话（双模式） | `/agent/chat`、`/agent/v3/chat` | ✅ | 模式切换保留 |
| 身份/寒暄/能力问答 | `/api/identity` + V5Agent | ✅（A1 接入后） | U2 稿可展示 |
| 澄清追问 | V5Agent intent | ✅ | |
| 计划卡片（steps/依赖/确认） | TaskPlan / TaskStep 模型 | ✅ | 前端新增渲染 |
| 确认/拒绝计划 | `/api/tasks/<id>/confirm`、cancel | ✅ | |
| 附件上传 | `/api/files` 白名单 obj/stl/ply | ✅ | |
| 文件上下文识别 | conversations/files 表关联 | ✅ | |

### 2. 三维影像分析

| 功能 | 真实锚点 | 后端就绪 |
|---|---|---|
| 样本切换 | `/api/samples` | ✅ |
| 整体/单牙查看 | `/api/teeth/<s>` + modal | ✅ |
| 预处理切片 | `/preprocess-view` | ✅（UNVERIFIED 端到端） |
| 切割预览 | `/cut-preview` | ✅ |
| 统计/图例 | 现有 sidebar 数据 | ✅ |
| 快捷分割入口 | `/segment`、`/segment-enhanced` | ✅（快速分割模式） |

### 3. 任务中心

| 功能 | 真实锚点 | 后端就绪 |
|---|---|---|
| 任务列表+过滤 | `/api/tasks` | ✅ |
| 详情+事件流 | `/api/tasks/<id>`、`/events` | ✅ |
| 确认/取消 | confirm/cancel | ✅ |
| **JSONL 历史任务** | TD-01：66 条不可见 | ⚠️ P3 后补全——UI 不承诺 |
| 暂停/恢复 | 无 API | ❌ 设计稿标"规划中" |

### 4. 文件与产物

| 功能 | 真实锚点 | 后端就绪 |
|---|---|---|
| 上传/列表 | `/api/files` | ✅ |
| QC 报告 | `/api/qc/<s>` | ✅ |
| 产物浏览/下载 | `/output/<p>`、download ×2 | ✅ |
| 产物版本 | 无 | ❌ 标"规划中"（ArtifactStore 后续） |

### 5. 工具能力

| 功能 | 真实锚点 | 后端就绪 |
|---|---|---|
| 八工具四态 | capability.list | ✅（A1 暴露 HTTP） |
| MCP 状态 | `/api/mcp/status` | ✅ |

### 6. 设置与运行状态

| 功能 | 真实锚点 | 后端就绪 |
|---|---|---|
| 身份声明 | `/api/identity` | ✅ |
| VLM 状态/切换 | `/agent/vlm/status` | ✅ |
| 服务健康 | 现有端点组合 | ✅ |

## 二、牙位图谱功能映射

| 状态 | 推导来源（真实） |
|---|---|
| 已分割（绿色系） | `tooth_<fdi>.stl` 存在于样本产物 |
| QC 通过（含指标） | `/api/qc/<s>` verdict=PASS |
| QC 未通过/需复核 | verdict=FAIL / manifest NOT_EVALUATED |
| 未识别/待处理 | fdi_expected 集合 - 已分割集合（qc.py 规则） |

**红线**：fdi_expected、上下颌规则完全以 `qc.py` 现行规则为准，UI 不新增牙位逻辑。

## 三、明确排除项（设计稿不得出现）

- 产物版本管理 UI（后端无 ArtifactStore）。
- 实时推送动画承诺（A0 决策前）。
- 多病例并行分割队列编排（后端 max_workers=1）。
- 任何虚构医学指标（骨密度、龋齿检测等 Phase 4/5 能力）。
