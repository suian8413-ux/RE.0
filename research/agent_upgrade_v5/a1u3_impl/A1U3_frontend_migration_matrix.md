# A1U3 前端迁移矩阵（A1U3_frontend_migration_matrix.md）· v1.0

**日期**：2026-11-06 · **依据**：teeth_viewer_web.html 现场盘点（阶段 0 §3）· **原则**：新前端最终取代旧前端（D7），但本阶段不删除旧前端，teeth_viewer_web.html 保持受保护零改动。

## 1. 功能迁移矩阵（18 项）

| # | 旧功能 | 旧位置（行号/函数） | 新页面归属 | 迁移方式 | 后端依赖 | 测试方式 | 状态 |
|---|---|---|---|---|---|---|---|
| 1 | 双聊天面板（router+agent 模式） | :1368-1394 chatBox/setChatAgentMode | workbench Agent 区 | REDESIGN（单入口走 /api/v5/chat，旧双模式收敛为 V5 主对话） | /api/v5/chat（A1） | 真实请求响应 | 阶段 2 |
| 2 | 手动/自动模式切换 | :1368 setUIMode | workbench 顶部 | REDESIGN（智能工作台/快速分割两模式） | — | 模式切换保持病例/视口 | 阶段 1 |
| 3 | 牙列类型选择（上/下颌） | :1415 jawType | 快速分割面板 + workbench 分割参数 | DIRECT_MIGRATION | /segment 参数 | 真实分割冒烟 | 阶段 3 |
| 4 | AI 分割 / 本地查看路径切换 | :1431 switchPath | workbench 快速分割入口 | REDESIGN | /segment、/segment-enhanced | 冒烟 | 阶段 3 |
| 5 | 分割上传+参数（assumeCrown） | :1437-1452 uploadAndSegment(Enhanced) | 快速分割面板 | DIRECT_MIGRATION | /segment-enhanced | 真实分割 | 阶段 3 |
| 6 | 本地模型查看 | :1468 localObjInput | viewer 页（本地文件入口） | DIRECT_MIGRATION | 无（FileReader） | 本地 STL 加载 | 阶段 3 |
| 7 | 切割预览（12.stl 式） | :1482 preprocInput | TEMPORARY_LEGACY（保留旧入口，新 UI 暂不迁移） | TEMPORARY_LEGACY | — | 旧页回归 | 待评估 |
| 8 | 单牙/全部 STL 下载 | :1522 downloadServerSTL/All | artifacts 页 + viewer | DIRECT_MIGRATION | /api/download-to-desktop | 下载冒烟 | 阶段 5 |
| 9 | 病例列表加载 | :1537 loadSamples/loadSampleTeeth/loadAllTeeth | cases 页 + workbench 病例区 | REDESIGN | 样本发现接口（A1 核对） | 真实病例 | 阶段 3 |
| 10 | QC 查询 | :1556 qcSampleInput/openQcForSample | artifacts 页 | REDESIGN（QC 三态分离） | QC 报告接口（A1） | 真实 QC | 阶段 3 |
| 11 | 任务列表+过滤 | :1574 tasksStatusFilter /api/tasks | tasks 页 | REDESIGN（12 态筛选） | /api/tasks（已有） | 真实任务 | 阶段 2 |
| 12 | 任务卡片+轮询+确认 | :2659-2847 renderTaskCard/startTaskPolling/confirmTask | workbench 任务区 + tasks 页 | REDESIGN（poller.js 统一，2s 周期） | /api/tasks/*、步骤级 confirm（A1） | 真实闭环 | 阶段 2 |
| 13 | 文件卡片操作 | :2563 appendFileCard/runFileAction | cases 页 | REDESIGN | /api/files（已有） | 上传冒烟 | 阶段 3 |
| 14 | 视图控制（线框/旋转/重置/截图） | :1643-1668 toggleWireframe 等 | viewer + workbench 视口工具条 | MODULE_REUSE（viewport_core.js 提取） | — | 交互测试 | 阶段 3 |
| 15 | 服务器连接配置 | :1661 serverIP/connectServer | settings 页 | REDESIGN（同源部署后简化为健康检查） | /api/v5/health（A1） | 健康探测 | 阶段 5 |
| 16 | Plan 步骤渲染 | :2417 renderPlanSteps/routerStatusBadge | workbench 计划卡 | REDESIGN（V5 12 态语义） | /api/v5/chat plan envelope | 真实计划 | 阶段 2 |
| 17 | Toast 通知 | :1897 showToast | 全站 components | REDESIGN | — | 交互 | 阶段 1 |
| 18 | Three.js 视口（Trackball/牙位着色/聚焦） | :1764-2100 | viewer + workbench 视口 | MODULE_REUSE（方案 B 提取，3d 契约 §5） | /output/<path> | 真实模型 | 阶段 3 |

## 2. 分类汇总

| 分类 | 数量 | 项 |
|---|---|---|
| DIRECT_MIGRATION | 5 | 3/5/6/8/13 |
| MODULE_REUSE | 2 | 14/18 |
| REDESIGN | 9 | 1/2/4/9/10/11/12/15/16/17 |
| TEMPORARY_LEGACY | 1 | 7（切割预览） |
| RETIRED | 0 | 无（废弃须用户确认，本阶段无废弃项） |

## 3. 快速分割共享性约束（计划书 §3.4）

智能工作台与快速分割共享：当前病例 / 当前模型 / 三维视口 / 工具能力 / 任务状态 / 产物 / QC 结果——前端 state.js 以单例 store 承载（跨页面 localStorage 同步 case_id），模式切换不清空当前病例与视口。实施验证点登记至阶段 3。

## 4. 旧前端退出条件（本阶段不触发）

按计划书 §3.5 八条件；本阶段全部功能处置结论已登记（本矩阵），退出申请留待 I0 后。
