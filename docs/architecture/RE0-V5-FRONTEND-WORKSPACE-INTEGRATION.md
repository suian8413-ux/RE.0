# RE0-V5-FRONTEND-WORKSPACE-INTEGRATION

> 任务编号：RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 · 阶段五交付物
> 实施分支：`feature/v5-frontend-performance-001`（b5c19d3 + ac95ebc）

---

## 1. 导航结构：整合前 → 整合后

### 整合前（ia-simplification 596851e，7 组 11 项）

| 一级 | 二级 |
|---|---|
| 智能工作台 | 工作台总览 · 工作台 |
| 病例中心 | 病例管理 · 文件与产物 |
| 影像分析 | 三维工作站 · 分割工作区 |
| 任务与质控 | 任务中心 · QC 质控 |
| 智能助手 | Agent 工作区 · Character |
| 资源中心 | 知识库 |
| 系统管理 | 系统设置 |

### 整合后（本任务目标 IA，7 组 13 项）

| 一级 | href | 二级 |
|---|---|---|
| 智能工作台 | workbench.html | 工作台总览 · 智能工作台 |
| 病例中心 | cases.html | 病例管理 |
| 影像分析 | viewer.html | 三维工作站 · 牙齿分割 |
| **Character** | character.html | 助手工作空间 |
| **质量与交付** | delivery.html | 任务管理 · 质量控制 · 文件与产物 · 异常与恢复 |
| **资源中心** | resources.html | 工具能力 |
| **系统设置** | settings.html | 系统设置 · 知识库 |

三个一级入口撤销：**Agent 工作区**（并入 Character）、**任务与质控**（升级为质量与交付）、独立知识库入口（并入系统设置）。

## 2. 决策 1.1：Agent 工作区与 Character 完全合并

### 功能迁移映射
| 原 Agent 工作区能力 | 现位置 | 实现 |
|---|---|---|
| 多轮对话 | Character → 对话工作台 Tab（默认） | 同一 `createAgentConsole` 组件（character_page.js:250+） |
| 会话历史 | 同页「任务历史」面板 + 全量消息重放 | 同一 `v5_session_re0` 会话键 |
| Agent 思考/计划展示 | 控制台计划卡 | 同一组件，零修改 |
| 工具调用过程 | 控制台步骤行 + 结构化结果 | 同一组件 |
| 授权确认 | 控制台授权条（倒计时/拒绝/授权并继续/调整目标） | **机制原样未动**（一次性凭据 B005-R02） |
| 任务执行进度 | 当前任务面板（onTask 回调） | 同一组件 |
| 结果产物入口 | 结果卡 + 任务详情深链 | 同一组件 |
| 角色配置与表现 | 角色展示/桌宠联动/测试诊断 Tab | 原 character_page 全保留 |

### 架构约束遵守情况
1. **Agent Core 唯一事实源**：Character 侧无第二套任务状态（事件同源 TaskService，`/api/v5/character` 只读镜像）——审计确认 + 本次未引入新状态。✅
2. **Character 异常不影响 Agent Core**：后端旁路设计原样。✅
3. **统一会话**：character/segment/workbench 三处控制台共用 `v5_session_re0`（守卫 IA-15）。✅
4. **授权机制原样**：确认/拒绝/重规划走原端点与凭据语义，`confirmation_token` 未在 shell/router 出现（守卫 IA-25）。✅
5. **刷新恢复不恢复旧凭据**：验证通过（刷新后无授权条，需重新规划）。✅
6. **不能出现两个对话界面**：agent.html 变为兼容跳转页（无 createAgentConsole，守卫 IA-17）；SPA 内路由别名归并（IA-18）。✅
7. **Character 隐藏后 Agent 仍可工作**：workbench/segment 页内控制台照常（SPA 验证 2959 字符渲染）。✅

## 3. 决策 1.2：质量与交付统一工作空间

**delivery.html** 为承载页，四个二级视图经 `embedPageContent` 复用原页面内容模块（数据模型/端点零改动）：

| 目标区（任务书 7.4） | 承载视图 | 来源页面 | 状态 |
|---|---|---|---|
| A 任务管理 | 任务管理 | tasks.html | ✅ 列表/详情/计划步骤/事件时间线/取消，真实数据验证 |
| A 任务历史 | 任务管理页 7 态筛选即历史视图（全部/已完成/已取消/已中断） | tasks.html | ✅（按任务书 7.1 允许的名称微调，不重复造列表） |
| B 质量控制 | 质量控制 | qc.html | ✅ 四态/FDI 检出/检查项分布，`/api/qc` 实时重跑语义不变 |
| C 文件与产物 | 文件与产物 | artifacts.html | ✅ 产物浏览/预览/多选下载；**修复会话附件失效 key bug**（读 v5_session_re0） |
| C 下载与交付 | 文件与产物页下载区（多选下载 + 报告图预览） | artifacts.html | ✅（同上，区域承载不重复实现） |
| D 异常与恢复 | 异常与恢复 | tasks.html（预设失败筛选） | ✅ 深链 `delivery.html?view=recovery` 自动点击 failed 筛选，含事件时间线与重规划入口 |
| E 交付管理 | 交付汇总由产物页统计卡 + 任务详情核验区承载 | artifacts/tasks | ✅ |

核心约束：任务/QC/产物**独立数据模型与服务全部保留**（守卫 IA-19/20 嵌入而非重写；无任何数据表合并）。深链参数 `?task=` `?sample=` 透传给嵌入视图。

## 4. 决策 1.3：系统设置吸收知识库

**settings.html** 重构为四区 Tab：

| 区 | 内容 | 来源 |
|---|---|---|
| 系统状态 | 六层健康（含 model_loaded/gpu）+ Character 运行时 | 原 settings 面板 |
| 常规设置 | 助手身份 + 入口与兼容清单 | 原 settings 面板 |
| 模型与运行配置 | VLM 服务状态 + 模型加载说明（如实声明本机无在线编辑能力，不伪造编辑入口） | 原 settings VLM 面板 |
| 知识库 | **knowledge.html 完整嵌入**（检索/索引状态/最近检索/Agent 调用说明） | knowledge.html 内容模块 |

核心约束：知识库能力零删减（真实检索 E2E：查询"自动判颌" → 5 条引用 · 索引 1790 篇）；Agent 调用管道（chat → project.search BM25）不动；管理侧如实呈现现状（索引重建由工具层支持 + stale 自动重建，页面补管理说明不伪造按钮）。

**资源中心**承接自设置的迁移：工具能力注册表 + MCP 生态 + 本地工具审计日志 → resources.html（settings 同步移除，守卫 IA-23 保证不重复实现）。

## 5. 缺牙分析预留

按任务书 7.1 第 3 条"缺牙分析（页面和服务正式集成后接入）"：导航**未放占位入口**（守卫 IA-24：无 missing.html、导航无引用）。影像分析组的三级扩展点已由 NAV_GROUPS 数据驱动，接入时增补一项即可。

## 6. 页面清单变化

- 新增：`delivery.html`（质量与交付）、`resources.html`（资源中心）。
- 重写：`agent.html`（原 121 行工作区 → 45 行兼容跳转页）、`settings.html`（242 → 300 行四区）、`character.html`（+对话工作台）。
- 保留原样（仅面包屑/导入微调）：overview、workbench、cases、viewer、segment、tasks、qc、artifacts、knowledge。
- **无任何页面删除**（14 个 HTML 全部保留，守卫 P1）。
