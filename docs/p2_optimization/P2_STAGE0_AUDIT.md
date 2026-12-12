# P2 阶段 0 审计报告 · 环境接管

> 2026-11-17 深夜 审计完成。执行人：P2 唯一主执行 AI。全部结论基于当时代码/进程/DB 的只读实证，未做任何假设。

## 1. Git 状态

| 项 | 值 |
|---|---|
| 分支 | feature/v5-ui-morphicons-001 |
| HEAD | 68ec5f0（灵动岛 Edge 卡顿治理） |
| worktree | **22 个**（D:/RE.0_b005_security … D:/RE.0_visual001） |
| 未提交修改 | 40 文件 +3646/−1992（avatar/voice/assistant 等其他开发线在此工作树的融合遗留，**归属其他线，P2 不回滚不覆盖**） |
| 未跟踪 | 大量 docs/architecture、RE0_LAYER_*、assets、backups 等 |
| 提交授权 | 本轮 P2 **不做任何 git commit/push**（任务书 §13.2），全部改动留在工作区并在 P2_CHANGELOG 逐文件登记 |

## 2. 运行服务（当时实测）

| 服务 | 端口 | PID（实体） | 说明 |
|---|---|---|---|
| run.py 主站 | 8000 | 43880（系统 Python） | 17:10 启动；venv 壳 40656 并存——run.py:61 `os.execv` 在 Windows 上的父子进程语义，**非重复实例** |
| vlm_service | 8010 | 628（系统 Python） | Qwen2-VL-**2B** @ D:\RE.0_vlm_spike\models；**FairGate 已激活**（/metrics 实证：acquired_total=200, timeout=0, uptime≈12.4h）；torch 自报 reserved **13220MB**（WDDM 共享内存溢出） |
| asr/service.py | 8021 | 10448 | CPU 链路 |
| RuiC-2D 渲染器 | 8797 | 37056（node） | 实体目录 **D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\control-poc\ruic2d-lab**（bridge-preload.mjs + server.mjs） |

## 3. GPU 实况（关键发现）

- RTX 5060 Laptop **8GB**；nvidia-smi：7569/8151 MiB（**93%**）、利用率 20%、18.5W、50°C。
- 显存租户：桌面应用群（Edge WebView/微信/哔哩哔哩/Coze/豆包等）+ torch 进程（628）。
- **torch reserved 13220MB > 物理 8GB** —— PyTorch 缓存分配器在 WDDM 下溢出到共享 GPU 内存。这解释「2B 仍高占用」：不是模型大（allocated 仅 1463MB），而是 **reserved 膨胀（碎片化累积）把 Windows 提交量推高，nvidia-smi 的专用显存占用随之走高**。对照实验与治理方案见 P2_PROGRESS 任务 GPU-01。
- GPU 治理线（M0-M9）已有 20 份文档（docs/gpu-governance/），观测/准入/OOM 体系代码已在 src/gpu/。P0-B 在其基础上做**增量**：reserved 膨胀专项 + 对照实验数据补全。

## 4. 数据库（output/agent/agent_context.db 只读）

- 表：files 136 / conversations 57 / tasks 154 / task_events 1524 / chat_messages 779 / task_artifacts 1577。
- 任务状态：COMPLETED 98 / FAILED 23 / CANCELLED 15 / **WAITING_FOR_CONFIRMATION 10 / INTERRUPTED 8**。
- 10 个 WAITING 均为真实等待确认的分割请求（最新 2026-11-17 18:10），**非脏状态**；其中 3 个早于 11-15，属用户放弃的旧确认点（票据 TTL 600s 早已过期，恢复走 G4「重新生成计划」入口，机制已在）。

## 5. 授权体系现状（P0-A 审计起点）

- 内核 `src/agent/v5/authorization.py`（393 行）：服务端签发一次性票据、绑定 principal/conversation/plan/step/tool/参数摘要/TTL、单次消费、幂等签发（find_live，G-P8-02）、重签压制、审计账本。M3-A~D 多轮迭代已固化。
- 执行器 executor_v5.py：needs_confirmation 步骤无有效票据即暂停（waiting_confirmation）。
- API v5_agent_api.py:424-501：action=confirm 需 `confirmation_token`；裸 confirm=True 无效；票据不落库（metadata.confirmation 脱敏）。
- 前端 agent_console.js：确认条字段契约已修（confirmation_token/expires_at）；任务级确认走 `/api/tasks/<id>/confirm`（app.py:738）。
- **结论：代码链路完整。「重复授权/授权无效」需真实 E2E 才能定位剩余断点**——用真浏览器跑完整工作流（阶段 1 第一轮）。

## 6. 前端/角色系统现状（P0-C、P1-A/B/C 起点）

- 17 页面（overview/workbench/cases/viewer/segment/tasks/qc/agent/artifacts/knowledge/missing/restoration/delivery/avatar/character/resources/settings），SPA router + `re0:page-mounted` 广播。
- **圆形头像 = `.char-widget`**（character.css:5 固定定位 left: rail+16/bottom:16）：
  - **无任何拖动实现**（shell.js 只有 cwExpanded 全身层有拖动）→ P1-C「头像无法拖动」根因即**功能缺失**。
  - 现有基础功能：pill 展开/收起卡片、隐藏（cwHide+localStorage）、展开全身（cwExpand FAB）。
- 全身形象 = `#cwExpanded`（iframe 8797/avatar-control.html?embed=1 + cwCatcher 覆盖层）：已具备拖动/图钉/位置恢复/收起/呼出助手。
- **点击互动通路**：渲染器桥已支持 blink/act/setExpression/lookAt/setParams/setView/speak(音素)；但 8797 `/__bridge/command` **不带 ACAO 头**，浏览器从 8000 页直连会被 CORS 拦 → 必须经 RE.0 后端转发（现有先例：/api/v5/character/avatar/reset|switch|state）。
- 灵动岛（agent_island.js）与角色层 z-index/拖动下缘已有边界协议（P1-01）。

## 7. 风险清单（进入实施前登记）

1. 工作树 40 个未提交文件属其他线——P2 修改必须最小补丁，不 revert、不整文件重写。
2. 8000/8010/8797 为用户正在使用的活服务——所有 E2E 测试走真实用户路径但不重启/不杀进程；后端代码改动需用户批准重启后才生效（期间以「代码级+隔离测试」验收并如实标注 NOT VERIFIED-LIVE）。
3. 8GB 显存由桌面租户主导，GPU 对照实验数据受环境噪声影响——用同窗口同时段对照。
4. 渲染器在 RE.0 仓库外（RuiC2D_ABTEST，CC BY-NC-SA 红线禁 AI 训练）——点击互动只通过桥命令触发已有资产，不改渲染资产。
5. tests/ 目录已有既有测试基线，回归时先跑存量。

## 8. 下一阶段入口

阶段 1（P0-A）：真实 E2E 授权链测试 → 定位「重复授权/授权无效」剩余断点 → 最小修复 → 回归。
