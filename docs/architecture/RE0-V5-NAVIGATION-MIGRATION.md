# RE.0 V5 旧入口 → 新入口 → 原功能位置映射

**任务编号**：RE0-V5-IA-SIMPLIFICATION-001
**阶段**：第三阶段（Design）　**日期**：2026-11-12
**配套**：`RE0-V5-NAVIGATION-AUDIT.md`、`RE0-V5-NAVIGATION-TARGET.md`

---

## 1. 完整映射表（12 个旧入口，一个不少）

| # | 旧入口（导航项 / URL） | 新一级 | 新二级 | 原功能位置（未变） | 为什么调整 | API 变化 | 数据结构变化 |
|---|---|---|---|---|---|---|---|
| 1 | 工作台总览 `/v5/pages/overview.html` | 智能工作台 | 工作台总览 | `overview.html` 全站图表概览 | 与工作台同为"全局视角"，收拢 | 无 | 无 |
| 2 | 工作台 `/v5/pages/workbench.html` | 智能工作台 | 智能工作台 ★ | `workbench.html` 左结果 + 右过程 | 设为主页面，保留主工作面 | 无 | 无 |
| 3 | 病例管理 `/v5/pages/cases.html` | 病例中心 | 病例管理 ★ | `cases.html` 列表/详情/5 条下游跳转 | 病例是业务核心对象，设为主页面 | 无 | 无 |
| 4 | 文件与产物 `/v5/pages/artifacts.html` | 病例中心 | 文件与产物 | `artifacts.html` 产物/报告图/上传件/下载 | 产物应能从病例维度追溯 | 无 | 无 |
| 5 | 三维工作站 `/v5/pages/viewer.html` | 影像分析 | 三维工作站 ★ | `viewer.html` STL/牙位/QC/产物同屏 | 影像查看专业空间，设为主页面 | 无 | 无 |
| 6 | 分割工作区 `/v5/pages/segment.html` | 影像分析 | 分割工作区 | `segment.html` 上传→计划→授权→执行 | 分割是影像分析业务，但仍独立模块 | 无 | 无 |
| 7 | 任务中心 `/v5/pages/tasks.html` | 任务与质控 | 任务中心 ★ | `tasks.html` 状态/事件/取消/恢复 | 任务状态唯一事实源，设为主页面 | 无 | 无 |
| 8 | QC 质控 `/v5/pages/qc.html` | 任务与质控 | QC 质控 | `qc.html` 四态检查/报告明细 | 与任务关联紧密，但专业空间保留 | 无 | 无 |
| 9 | Agent 工作区 `/v5/pages/agent.html` | 智能助手 | Agent 工作区 ★ | `agent.html` 对话/计划/工具调用/授权 | 统一智能助手入口，设为主页面 | 无 | 无 |
| 10 | Character `/v5/pages/character.html` | 智能助手 | Character | `character.html` 7 Tab 监控/诊断 | 作为 Agent 人格化表现层，不重做状态机 | 无 | 无 |
| 11 | 知识库 `/v5/pages/knowledge.html` | 资源中心 | 知识库 ★ | `knowledge.html` BM25 检索/引用/最近检索 | 知识资源，不与系统配置混 | 无 | 无 |
| 12 | 系统设置 `/v5/pages/settings.html` | 系统管理 | 系统设置 ★ | `settings.html` 健康/身份/能力/MCP/VLM/Character | 系统诊断与配置，不与知识资源混 | 无 | 无 |

★ = 该一级项点击直达的主页面。

**页面文件处置**：12 个 HTML **全部保留、不删除、不重命名、URL 不变**。`mountShell({ active, title, parent })` 的 `active` 值不变（仍为原 12 个 id），仅 `parent` 语义由旧分组名改为新一级名。

## 2. 旧分组 → 新一级 对应关系

| 旧分组（4 组） | 拆/并到新一级（7 个） |
|---|---|
| 临床工作（overview / workbench / cases / viewer） | 智能工作台（overview / workbench）、病例中心（cases）、影像分析（viewer） |
| 智能协作（agent / segment） | 智能助手（agent）、影像分析（segment） |
| 质量与交付（tasks / qc / artifacts） | 任务与质控（tasks / qc）、病例中心（artifacts） |
| 系统（knowledge / settings / character） | 资源中心（knowledge）、系统管理（settings）、智能助手（character） |

> 旧分组是视觉标签，新一级是真实可点击层级；因此不是 4→7 的简单改名，而是按业务对象重新归属。

## 3. 重复内容迁移清单

| 编号 | 原来 | 调整后 | 原功能放在哪 | 如何验证 |
|---|---|---|---|---|
| U-1 | `workbench` / `agent` / `segment` 各用独立 `sessionKey`，三段互不相通的对话 | 三页统一 `v5_session_re0`，共享同一会话历史 | 三页对话能力全部保留；各自 greeting / chips / onTask 回调不变 | 三页源码 `sessionKey` 一致；浏览器在 agent 发消息后切到 segment 仍可见 |
| U-2 | `agent.html` 与 `settings.html` 各渲染「工具能力」「助手身份」，重复调 `capabilities` / `identity` | `agent.html` 改为指向「系统管理 → 系统设置」的入口链接 | `settings.html` 的两个 panel **原样保留**，是唯一权威展示 | `agent.html` 不再调这两个 API；链接可点；settings 两 panel 仍渲染 |
| U-3 | 12 项平铺 | 7 个一级 + 12 个二级，当前组自动展开 | 12 个入口一个不少 | 浏览器 DOM 计数与高亮检查 |
| U-4 | 一级命名与页面名混用 | 一级用业务对象名，二级沿用原页面名 | 页面内 `<h1>` 不变 | 逐页标题核对 |

## 4. 旧路由兼容方案

| 入口类型 | 处理 |
|---|---|
| 12 个 `/v5/pages/*.html` | **URL 完全不变**，静态伺服 `v5_agent_api.py:584` 原样工作；无需重定向 |
| 带参数深链 `?sample=`、`?task=`、`?case=` | 全部保留（cases / tasks / viewer / agent / segment / workbench 均依赖） |
| `/` | `app.py:904` 重定向到 `/v5/pages/overview.html`，不改 |
| `/viewer`、`/v4` | V4 兼容页，`app.py:930/936` 不改 |
| `/v5/`、`/v5` | 门户页，不改 |
| `char-widget` 浮层 → character.html | 不改 |
| 页面内互跳 href（审计 §8 共 12 页网状链接） | **一个不改**，因此不存在因导航重组产生的死链 |

**结论**：本次没有删除或改动任何路由，旧链接 100% 保持可用；"兼容"体现为 URL 不变与深链参数不变，而非新增重定向规则。

## 5. 未来合并预案（不在本次范围）

| 分支 | 现状 | 合并后动作 |
|---|---|---|
| `D:/RE.0_missing`（`feature/v5-missing-tooth-001`） | 有 `missing.html` + `/api/missing/analyze` + `/api/missing/tasks/`；其 `shell.js` 在旧「质量与交付」组加过 `id:'missing'` | 在「影像分析」一级下补二级项「缺牙分析」；**保留其直接读取原始 CBCT 的独立能力**，不依赖牙齿分割成功；解决 `NAV_GROUPS` 合并冲突 |

本次**不**在主仓导航加入 `missing.html`，因为主仓既无该页面也无该接口，加入即死链。

## 6. 每项调整的验证清单

| 调整 | 验证方式 | 判定 |
|---|---|---|
| 7 个一级 / 12 个二级 | 无头 Chrome `--dump-dom` 统计 `.nav-primary` / `.nav-item` 数量 | 7 / 12 |
| 一级点击直达主页面 | 逐个点击并核对 URL | 7/7 |
| 当前组自动展开、高亮正确 | 12 个页面分别渲染，检查展开组与 `.nav-item.active` | 12/12 |
| 旧路由与深链 | 直接访问 12 个旧 URL + `/` + `/viewer` + `/v4` | 全部 200、无死链 |
| 刷新 / 前进后退 | 浏览器刷新与 history 回退 | 选中态不丢 |
| U-1 / U-2 | 源码检查 + 浏览器实测 | 会话连续、重复请求消失 |
| 测试回归 | 4 个 UI 守卫 + 后端现有测试，对比实施前基线 | 不新增 FAIL |
| 视觉约束 | 截图确认无 gooey / metaball / 大面积模糊光晕 | 通过 |

> 实施与验收结果见 `RE0-V5-NAVIGATION-IMPLEMENTATION.md`、`RE0-V5-NAVIGATION-VERIFICATION.md`。
