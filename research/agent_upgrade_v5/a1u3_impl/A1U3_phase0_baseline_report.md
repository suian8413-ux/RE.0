# A1U3 阶段 0 基线报告（A1U3_phase0_baseline_report.md）

**日期**：2026-11-06 · **阶段**：第三道门·阶段 0（基线冻结与实施准备）

## 1. 第二道门契约核对（十份全部在场）

`research/agent_upgrade_v5/a1u3_contracts/` 十份文档齐备（gate2 报告自检通过、一致性矩阵 C1-C5 矛盾已消除）。交叉矛盾：**无**。

## 2. 四项 P2 决策现场复核（本计划采用推荐方案）

| 决策 | 采用方案 | 现场复核结果 |
|---|---|---|
| WAITING_USER | 对话级语义，不落 tasks.status | ✅ 代码现状支持：V5 `_clarify` 直接返回不建 Task（agent_core.py:79-81），无冲突 |
| PLANNING | 同步规划不强制写入 | ✅ `_recover_stale` 已预留识别词（service.py:55），写入端留空即可 |
| GPU 健康 | `not_monitored` 如实降级 | ✅ 无 GPU 检测代码，health 端点按契约返回 not_monitored |
| 牙位六态 | 纳入 A1 配套 | ✅ qc.py:143 no_wisdom 契约为实现基线；阶段 3 实施 |

现场代码与契约不符项：**无**。

## 3. D7 旧前端功能盘点结论

`teeth_viewer_web.html`（4478 行，/viewer 伺服）18 项功能域盘点完成：双聊天面板（router+agent 模式）、手动/自动模式、牙列类型选择、AI 分割/本地查看双路径、分割上传与参数（assumeCrown）、本地模型查看、切割预览、单牙/全部 STL 下载、病例列表、QC 查询、任务卡片+900ms 轮询+确认、文件卡片操作、视图控制（线框/旋转/重置/截图）、服务器连接配置、Plan 步骤渲染、Toast、Three.js 视口。详见 `A1U3_frontend_migration_matrix.md`。

## 4. 实施工作区与隔离方案

| 项 | 值 |
|---|---|
| 实施分支 | `feature/v5-phase3-implementation`（自 cfdd114 新建） |
| worktree | `D:/RE.0_v5_phase1_2`（代码实施全在此；提交链延续） |
| 测试隔离原理 | app.py `_PROJECT_ROOT` 由文件位置推导（app.py:27-28）→ **worktree 内启动服务时，output/ 均落在 worktree**，与生产 `D:/RE.0/output/` 物理隔离（R0 方案 A） |
| 测试端口 | **8021**（netstat 复核：8000/8010/8021 均未占用）；启动方式 `python -c "from src.server.app import app; app.run(port=8021)"`——不改 app.py 的 8000 硬编码 |
| 模型加载 | 启动时 get_model 预加载（上下颌）；worktree 缺模型文件时打 WARN 不崩溃（app.py main 段 try/except）——阶段 1 不依赖真实分割 |
| 双哈希纪律 | 每阶段开始/结束核对生产 tasks.jsonl（66 行 `38ea2509…`）与 agent_context.db（`247fc0a7…`） |

## 5. 生产数据保护方案（阶段门禁项）

1. 全部代码实施在 worktree；主工作区 D:/RE.0 代码零改动。
2. 测试服务仅 worktree 启动（ROOT 推导隔离）；测试数据全部落入 worktree output/。
3. 生产 tasks.jsonl / agent_context.db / plans/ 只读；每阶段双哈希核对并记录。
4. GAP-D1 继续登记，不声称补齐。
5. 受保护文件（predictor.py / teeth_viewer_web.html）零改动。

**门禁判定：通过，允许进入代码实施。**
