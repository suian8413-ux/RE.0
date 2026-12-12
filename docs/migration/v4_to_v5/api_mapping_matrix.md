# V4 → V5 API 映射矩阵

**项目编号**：RE0-V5-MIGRATION-MASTER-001 / Phase M0
**文档编号**：M0-D04
**编制日期**：2026-11-08
**V4 基准**：`9eda6dc5`（结项版）／V4 路由在 `main@83c2897` 中的保留形态
**V5 基准**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**核查环境**：隔离 worktree `D:/RE.0_imaging_migration`
**性质**：只读契约对照。**本文件不新增、不修改任何路由**

---

## 0. 两个必须先纠正的基线数字

### 0.1 V4 路由是 **24 条**，不是 25 条

四代审计文档（M0 / M1 / M1.1 / M1.2 计划书）沿用「V4 25 条路由」，本轮实测纠正：

```bash
$ grep -c "@app.route" src/server/app.py                      → 24
$ grep -c "@bp.route\|@v5_agent.route" src/server/v5_agent_api.py → 10
$ grep -rn "@[a-z_]*\.route" src/ --include=*.py | wc -l     → 34
$ grep -n "Flask(__name__" src/server/app.py
49:app = Flask(__name__, static_folder=None)
```

24 + 10 = 34 ✓。若 `Flask(__name__)` 用默认参数会自动注册 `/static/<path:filename>` 成为第 25 条，但 `:49` 显式 `static_folder=None` 禁用了它。

另有第二个独立错误：M0 清单 `v4_feature_inventory.md §1` 的 R11 与 R25 是**同一条** `/api/download-all-to-desktop`，属重复列项。**本迁移项目一律采用 24 条。**

### 0.2 行号有两套基准，不可混用

| 基准 | 说明 | 例：`/agent/chat` |
|---|---|---|
| V4.3.1 结项版 `9eda6dc5` | `git show 9eda6dc5:src/server/app.py` 的行号 | `:249` |
| `main@83c2897` 中的 V4 保留路由 | 因 V5 提交插入，整体下移约 5 行 | `:254` |

本文件 **§1 采用 `main@83c2897` 实测行号**（与本轮核查环境一致），并在需要处标注结项版差异。引用旧审计文档行号时须注明来源基准。

---

## 1. V4 路由全清单（24 条，`main@83c2897` 实测）

来源：`_source_audit/migration_m1_2/m1_2_api_route_mapping.md` §1 + 本轮 `grep` 复核。

| # | 路由 | 方法 | 行号 | 功能 | 副作用 | 迁移归属 |
|---|---|---|---|---|---|---|
| R01 | `/agent/chat` | POST | 254 | 通用对话（Router/Rule/VLM） | 视工具而定 | M3（**P0：`_YES` 授权语义**） |
| R02 | `/api/identity` | GET | 333 | 助手身份 | 无 | 保留 |
| R03 | `/api/files` | POST | 386 | **上传 + 网格校验** → file_id | 写上传目录 | M2（**校验必须回填 V5**） |
| R04 | `/api/files/<file_id>` | GET | 416 | 文件卡查询 | 无 | M2 |
| R05 | `/agent/v3/chat` | POST | 426 | 专业版：文件→计划→任务→确认→执行 | **可触发分割** | M3（**P0：`confirm=true` 客户端可控**） |
| R06 | `/api/tasks/<task_id>` | GET | 510 | 任务详情 | 无 | M4 |
| R07 | `/api/tasks/<task_id>/confirm` | POST | 519 | 确认并续跑 | **执行工具** | M3（**P0：无票据**） |
| R08 | `/api/tasks/<task_id>/cancel` | POST | 530 | 取消 | 写取消标记 | M4 |
| R09 | `/api/tasks/<task_id>/events` | GET | 539 | **SSE 事件流** | 无 | M1/M4（D-1 裁定） |
| R10 | `/api/qc/<sample_id>` | GET | 572 | 四态 QC 报告 | 无 | M2（**补路径边界**） |
| R11 | `/api/mcp/status` | GET | 583 | MCP 生态真实状态 | 无 | 范围外 |
| R12 | `/api/tasks` | GET | 636 | 任务列表 | 无 | M4（无认证枚举，P1） |
| R13 | `/agent/vlm/status` | GET | 694 | VLM 依赖自检 | 无 | 范围外 |
| R14 | `/` | GET | 744 | 健康检查 JSON | 无 | 保留 |
| R15 | `/viewer` | GET | 750 | 返回 V4 查看器 HTML | 无 | **保护**（V4 旧三维前端） |
| R16 | `/segment` | POST | 763 | 基础分割 → GLB 列表 | 写 `output/` | M2 |
| R17 | `/segment-enhanced` | POST | 872 | 增强分割（顶点+标签） | 写 `output/` | M2（低优先） |
| R18 | `/api/samples` | GET | 972 | 历史样本列表 | 无 | M2 |
| R19 | `/api/teeth/<sample_name>` | GET | 996 | 样本牙齿列表 | 无 | M2（**无路径边界 A-12**） |
| R20 | `/preprocess-view` | POST | 1045 | 预处理可视化 | 无持久化 | M1（辅助区） |
| R21 | `/cut-preview` | POST | 1148 | 牙冠域切割预览 | 写 `output/cut_preview/` | M1（辅助区） |
| R22 | `/output/<path:filepath>` | GET | 1233 | 产物静态服务（`send_from_directory`） | 无 | M1/M2（**已安全，直接复用**） |
| R23 | `/api/download-to-desktop` | POST | 1253 | 单牙 STL 存服务器桌面 | **写桌面** | M2（**P0 目录穿越 F-8**） |
| R24 | `/api/download-all-to-desktop` | POST | 1280 | 整例 STL 存桌面 | **写桌面** | M2（**P0 目录穿越 A-1**） |

**全仓零身份认证**：`grep -rn "before_request\|Authorization\|api_key\|login_required" src/server/` → 零命中；服务监听 `0.0.0.0:8000`（`run.py:200`、`app.py:1339`）。

---

## 2. V5 端点全清单（10 装饰器 / 8 逻辑端点）

| # | 路由 | 方法 | 行号 | 功能 | 副作用 |
|---|---|---|---|---|---|
| V01 | `/api/v5/chat` | POST | 94 | 对话主入口（含 `action=confirm/reject/replan`） | **可触发工具执行** |
| V02 | `/api/v5/files` | POST | 220 | 文件上传 | 写 `data/processed/v5_uploads/` |
| V03 | `/api/v5/sessions` | GET | 275 | 会话列表 | 无 |
| V04 | `/api/v5/sessions/<session_id>/messages` | GET | 280 | 会话消息分页 | 无 |
| V05 | `/api/v5/plans/<plan_id>` | GET | 292 | 按 plan_id 反查任务 | 无 |
| V06 | `/api/v5/capabilities` | GET | 304 | 能力清单 | 无 |
| V07 | `/api/v5/health` | GET | 311 | 分层健康检查 | **构造 TaskService（建表+恢复）** |
| V08a/b/c | `/v5/`、`/v5`、`/v5/<path:filename>` | GET | 333/334/338 | 工作台首页 + 静态资源 | 无 |

`/v5` 与 `/v5/` 是同一逻辑端点的两个装饰器（避免尾斜杠重定向），故 10 装饰器 = 8 逻辑端点。

---

## 3. V4 → V5 映射关系

### 3.1 已有直接对应（4 组）

| V4 | V5 | 契约差异 | 处置 |
|---|---|---|---|
| R03 `/api/files` | V02 `/api/v5/files` | **V4 有网格校验；V5 `:261` 写死 `not_validated`** | M2 回填 `save_uploaded_file` 校验；不得沿用 V5 现状 |
| R06 `/api/tasks/<id>` | V01 `action=` 内部 / `api.task()` 轮询 | V5 **无独立任务详情端点**，前端靠 `/api/tasks/<id>`（V4 路由） | M4 明确唯一入口 |
| R12 `/api/tasks` | V05 `/api/v5/plans/<plan_id>`（反查，遍历 200 条） | 语义不同：列表 vs 反查 | M4 补齐任务列表 |
| R01 `/agent/chat` | V01 `/api/v5/chat` | V5 走 `V5Agent.handle()` 全链；V4 走 Router/VLM | 保留两条；M3 统一工具入口 |

### 3.2 V5 完全缺失、需迁移或新建（按阶段）

| V4 路由 | V5 现状 | 归属 | 目标形态（设计，非已实现） |
|---|---|---|---|
| R10 `/api/qc/<sample_id>` | 无 V5 端点；`run_quality_control` 工具存在 | M2 | QC 结果查询 + 四态呈现；**必须先补路径边界** |
| R18 `/api/samples` | 无 | M2 | 产物列表（走 Artifact 登记） |
| R19 `/api/teeth/<sample_name>` | 无 | M2 | 单牙产物列表；**补路径边界** |
| R22 `/output/<path>` | 无 V5 包装，但 V4 路由仍在且已安全 | M1 | **直接复用**，前端不自行拼路径（`viewer.html:10` 已有此约定） |
| R23 / R24 下载 | 无 V5 端点 | M2 | **先修 P0 穿越**，再提供受控下载（根约束 + 规范化 + 权限） |
| R09 SSE | V5 蓝图无 SSE，前端 `EventSource` 命中 = 0 | M1/M4 | D-1 裁定单一通道 |
| R20 / R21 预览 | 无 | M1（辅助区） | 低优先，真实响应才渲染 |
| R16 / R17 分割 | V5 走工具链 `run_segmentation`，无 HTTP 端点 | M2 | **不新增重复 HTTP 入口**，统一走 Tool Registry（计划书 §3.2） |

### 3.3 必须保持冻结的 V4 路由

| 路由 | 原因 |
|---|---|
| R15 `/viewer` + `src/ui/teeth_viewer_web.html` | 计划书 §12.3 关键代码保护：V4 旧三维前端默认不得修改 |
| 全部 24 条 V4 路由的路径 / 方法 / 请求响应格式 | 计划书 §2.4 V4 冻结、§12.1 不得破坏 V5 现有稳定功能；V4 代码在 main 中一份未删 |

> 迁移策略是**在 V5 Blueprint / V5 前端 / 工具层适配**，不是改 V4 路由去适配 V5。

---

## 4. 契约差异清单（M1–M4 必须逐项关闭）

| # | 差异 | V4 | V5 | 风险 | 归属 |
|---|---|---|---|---|---|
| C-01 | 上传校验 | `save_uploaded_file` 真实网格解析 | `not_validated`（`:261`） | **P0 R-03** | M2 |
| C-02 | 会话归属 | 无 conversation 概念 | `conversation_id not in ("", session_id)` → **空串放行** | P1 | M2 |
| C-03 | 确认机制 | `confirm=True` 客户端可传 | `action=confirm` 客户端可传 | **P0 R-01 / B-7** | M3（§12.3 保护） |
| C-04 | 状态通道 | SSE(`:539`) 但零消费 | 2000ms 轮询，无 SSE | P1 R-08 / D-1 | M1/M4 |
| C-05 | 超时 | 分割实测 25.2s，工具上限 900s | `DEFAULT_TIMEOUT=15000`（`api_client.js:4`）、`chat()` 30s | **P1，真实分割必超时** | M1 |
| C-06 | 计划事实源 | DB `tasks.plan` | 内存 `context.current_plan` + DB 双写 | P1 R-07 / D-2 | M1 |
| C-07 | 下载路径 | 两条 `os.path.join` 不防穿越 | 无 V5 端点 | **P0 ×2** | M2 |
| C-08 | 产物静态访问 | R22 `send_from_directory` 已安全 | 前端未接 | 低 | M1 |
| C-09 | 能力清单 | `/api/mcp/status` 如实降级 | `/api/v5/capabilities` 全默认 `AVAILABLE` | P1 R-06 | M3 |
| C-10 | 错误语义 | 400/422/500 分类 | V5 未定义统一 errorhandler | P1（M1.2 D11 要求） | M2 |
| C-11 | 产物业务记录 | `manifest.json` 文件 | **无 Artifact 表/实体** | 违反计划书 §3.4 原则 5/6 | M2 |
| C-12 | QC 报告实体 | `qc.py` 返回 dict | 无 `QCReport` 实体 | 同上 | M2/M3 |

---

## 5. ToolSpec 契约字段对照（计划书 §8.2）

本轮实测 `src/agent/tools/registry.py:43-58`。

| 计划书要求字段 | V5 实际 | 判定 |
|---|---|---|
| `tool_id` | 无；以 `name` 作唯一键（`register()` 查重） | ❌ 缺失 |
| `name` / `description` / `version` / `status` | 均有（`version="1.0.0"`, `status=AVAILABLE` 默认） | ✅ |
| `input_schema` | `arguments_model: type[BaseModel]`（pydantic） | ⚠️ 语义等价 |
| `output_schema` | 无 | ❌ 缺失 |
| `permissions` | `permission: PermissionLevel` + `requires_confirmation` | ⚠️ 语义等价 |
| `timeout_s` / `side_effects` / `dependencies` | 均有 | ✅ |
| 额外字段 | `handler`、`tags`、`status_reason`、`audit_logger`、`allow_dangerous` | V5 自有 |

**7 项直接对应 / 2 项语义等价 / 2 项缺失。** M3 注册医学影像工具时，须在 `agent_tool_integration.md` 中声明偏离与理由；若决定补 `registry.py` 字段，因该文件属 §12.3「Tool Registry 权限机制」保护范围，须先走单独授权流程。

**权限分级对照**：V5 实际用 `PermissionLevel`（`READ` / `SAFE_ACTION` / `DANGEROUS`），与计划书 §8.5 的 L0 只读 / L1 普通计算 / L2 高风险并非同一枚举。M3 需建立映射表，不得硬编码确认通过、不得伪造票据消费。

---

## 6. 数据契约映射（计划书 §3.4 / §5.4「数据契约有映射」）

| 业务对象 | V4 | V5 | 映射结论 |
|---|---|---|---|
| Conversation | 无独立表 | `conversations` 表 | V5 原生，无需迁移 |
| Task | `tasks` 表 / `tasks.jsonl` 双轨 | `tasks` 表（SQLite 优先） | **停写 JSONL 为待裁定项**（M1.2 A-1） |
| Plan | `tasks.plan` | `tasks.plan_json` 内嵌 | 需统一为唯一事实源（D-2） |
| Step | `plan_json` 内嵌 | `plan_json` 内嵌 | **无独立 `steps` 表**，契约须如实声明 |
| Event | `task_events` 表 | `task_events` 表 | 直接复用 |
| ToolCall | 无 | 无 | 均缺失，M3 决定是否需要 |
| Artifact | `output/<sample>/` + `manifest.json` | **同左，但无业务记录** | M2 补 `artifacts` 元数据登记，不建第二套事实源 |
| QCReport | `qc.py` 返回 dict | 同左 | M2 决定是否实体化 |
| 大型文件 | 文件系统 | 文件系统 | ✅ 符合「SQLite 管元数据、FS 管大文件」原则 |

**缺口结论**：计划书 §3.4 原则 3/5/6 当前**无法被满足**，因为 `Artifact` 实体缺失且存在双计划事实源。这是 M2 的设计前置，不是命名问题。

---

## 7. 本轮实测命令（复核用）

```bash
cd /d/RE.0_imaging_migration
grep -c "@app.route" src/server/app.py                          # 24
grep -c "@bp.route\|@v5_agent.route" src/server/v5_agent_api.py  # 10
grep -rn "@[a-z_]*\.route" src/ --include=*.py | wc -l           # 34
grep -n "Flask(__name__" src/server/app.py                      # 49: ... static_folder=None
grep -n "not_validated\|validation_status" src/server/v5_agent_api.py  # 261
grep -n "status: ToolStatus" src/agent/tools/registry.py        # 55
grep -rn "status=ToolStatus" src/ --include=*.py | wc -l         # 0
grep -ric "EventSource" src/ui/v5/                               # 0
grep -n "DEFAULT_TIMEOUT" src/ui/v5/js/api_client.js             # 4: 15000
```

---

**结论**：V4 24 条路由全部保留在 main，V5 8 个逻辑端点独立成 Blueprint。迁移的契约工作集中在 **12 项差异**（C-01~C-12），其中 3 项涉及 P0 安全缺口、2 项涉及统一业务对象缺失。**所有差异均为设计与后续阶段工作，本阶段未修改任何接口。**
