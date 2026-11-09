# 迁移风险登记表

- **编制日期**：2026-11-07
- **来源**：计划书 §2.3 已有 8 项 + M0 只读审计新增
- **分级**：P0 阻断（必须先解决）｜P1 高（影响验收）｜P2 中（影响体验/工期）｜P3 低（记录待办）
- **状态**：OPEN / MITIGATED / ACCEPTED / CLOSED

---

## 0. 分级与"谁负责"

| 级别 | 含义 | 处置要求 |
|---|---|---|
| **P0** | 已可被利用的安全缺陷，或使整个阶段无法验收的架构断裂 | **不得进入 M2**，必须先有方案 |
| **P1** | 会导致功能验收失败、结果不可信、工期显著超支 | M1 必须给出处置方案 |
| **P2** | 影响体验或维护成本，不阻断阶段推进 | 可进入 backlog |
| **P3** | 记录待办，随功能迭代顺带处理 | 无强制动作 |

所有 P0/P1 项在 M0 报告中必须**逐项给出证据位置**，不得以推测填充。

---

## 1. P0 —— 安全类（唯一可直接被利用的一组）

### R-01｜确认票据从未存在，四个入口全部裸奔

| 字段 | 内容 |
|---|---|
| 编号 | **B005-R02 / M0-R-01** |
| 级别 | **P0** |
| 状态 | **OPEN** |
| 证据 | `confirmation_token` 全仓仅 2 处：`src/agent/tools/protocol.py:160`（字段声明）、`src/agent/tools/unified.py:105`（原样透传）。**零生成、零校验、零消费**。真正门禁是 `src/agent/v5/executor_v5.py:79` 的 `confirm_step != step.step_id` 字符串比较，而 `step_id` 形如 `step_1`，随 `/api/v5/chat` 响应明文返回客户端 |
| 影响 | 任何人只要知道 `task_id`（可从无认证的 `GET /api/tasks` 枚举）+ `step_id`（形如 `step_1`），即可 `POST /api/tasks/<id>/confirm` 触发工具执行 |
| 放大因素 | 服务监听 `0.0.0.0:8000`（`run.py:200`、`app.py:1339`），**局域网内可直连**；`grep before_request\|Authorization\|login_required\|api_key src/server/` → **零命中** |
| 四个入口 | ①`/api/v5/chat` `action=confirm`（`v5_agent_api.py:152`）②`/api/tasks/<id>/confirm`（`app.py:514`，**最严重，无需前端**）③`/agent/v3/chat` `confirm:true`（`app.py:421`）④聊天回"是/确认/ok"（`src/agent/chat/agent.py:24` `_YES`） |
| 现状 | R2-D01 已在前端隐藏按钮，**但后端四个入口一个都没收** —— 隐藏对攻击面零贡献 |
| 处置 | 最小方案（~200 行）：服务端生成票据绑定 `task_id｜plan_id｜plan_version｜step_id` + TTL + 单次消费 + 四入口统一校验。**需独立代码实施授权** |
| 负责 | 用户裁定 → 下一轮实施 |

### R-02｜`_validate_input_path` 无根目录限制（任意路径读取）

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-02 |
| 级别 | **P0** |
| 状态 | OPEN |
| 证据 | `src/agent/tools/project_tools.py:231-241` 只校验「文件存在 + 后缀」，**无根目录约束**。对比 `_validate_sample_id`（`:217`）与 `output_dir`（`:420-425`）均有 `output_root` 限制 —— **不对称** |
| 影响 | 构造 `run_segmentation(input_path="/etc/xxx")` 或 `C:\Windows\...` 可让工具读取任意路径文件。配合 R-01 的无认证确认入口，等于「远程任意文件读取 + 送入推理」 |
| 处置 | 补 `_validate_input_path` 根目录白名单（与 `_validate_sample_id` 对齐）；**属修改工具层，需授权** |
| 备注 | 此项与 R-01 组合后风险等级从"中"升至"P0"，单看任一项都不足以定级 |

### R-03｜上传文件 `not_validated` 直达分割入口

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-03 |
| 级别 | **P0** |
| 状态 | OPEN |
| 证据 | `src/server/v5_agent_api.py:261-262`：`validation_status="not_validated"`，注释 "网格校验待分割/检查工具执行"。对比 V4 `/api/files` 走 `save_uploaded_file` 做真实网格解析 |
| 影响 | 任意 `.obj` 后缀文件（含损坏、超大、非网格内容）可直接进入推理链；V4 曾在结项期专门做过"网格校验"防护，V5 入口把它丢了 |
| 处置 | V5 上传入口复用 `save_uploaded_file` 校验；或明确声明"延迟校验"并保证分割工具首次接触时校验 |
| 备注 | 属"迁移时能力回退"的典型样本 |

---

## 2. P1 —— 架构断裂类

### R-04｜三维能力集体缺席，医学功能"看不见结果"

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-04 |
| 级别 | **P1** |
| 状态 | OPEN |
| 证据 | V5 前端**零 three.js 引用**；`workbench.html:183-196` 视口为 CSS 渐变 + SVG 立方体 + emoji，自标"Three.js 视口阶段 3 接入"；`renderTeeth()`（`:456-469`）**硬编码 16 格全 `t-detected`** |
| 影响 | `run_segmentation` 可真实执行、产物真实落盘，但**界面无法展示任何一颗牙**。用户侧感知 = "Agent 说完成了，但我什么也没看到" |
| 量化 | V4 有 10 项成熟三维能力（loading/controls/autoRotate/wireframe/reset/screenshot/分色/单牙/体素/图例），V5 接入 **0 项** |
| 处置 | M2 第一批必做 `M-B14`（本地化）→ `M-B01`（加载）→ `M-B07`（分色）。这是整条依赖链的总闸 |
| 备注 | `renderTeeth` 的假数据同时构成 **R-05** |

### R-05｜牙位图谱把"无病例"渲染成"全部检出"

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-05 |
| 级别 | **P1** |
| 状态 | OPEN |
| 证据 | `workbench.html:456-469`：`else d.className = 'tooth t-detected';` —— 除 18/28/38/48 外全部标青绿"已检出"，**与真实病例完全无关**，且页面加载即执行（`:497 renderTeeth()`） |
| 影响 | 新用户打开工作台，看到 12 颗牙"已检出"，会误以为系统已识别其病例。这直接违反计划书 §3.3「不能把静态 Mock、研究 Harness 或演示数据伪装成正式产品功能」 |
| 处置 | 二选一：①改为空态（无任务时不渲染任何"已检出"）②显著标注"示意图，未连接病例"。**改动 < 10 行，建议 M1 期间即修** |

### R-06｜能力清单对用户说"14 个工具全部可用"，无一次真实探测

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-06 |
| 级别 | **P1** |
| 状态 | OPEN |
| 证据 | `ToolSpec.status` 默认 `ToolStatus.AVAILABLE`；`grep "status=ToolStatus" src/` → **零命中**。`/api/v5/capabilities`（`v5_agent_api.py:304`）直接返回 `registry.capability_report()` |
| 影响 | 模型文件缺失、依赖未装、GPU 不可用时，`capability_report` 仍报 `AVAILABLE`。`CapabilityResolver.describe()` 对用户输出的"可用"清单**没有一次真实探测支撑** —— 直接违反该文件自己的 docstring 承诺（"不把理论上能做的事情宣传为已具备的能力"） |
| 处置 | 为每个工具实现 `probe()`（模型文件存在性、依赖 import、路径可写）；或在 `ToolSpec` 注册时显式声明真实 status |
| 备注 | 这一项决定"Agent 是否对用户说真话"，建议优先级高于任何 UI 美化 |

### R-07｜双计划事实源导致状态漂移

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-07 |
| 级别 | **P1** |
| 状态 | OPEN |
| 证据 | 内存 `context.current_plan`（`context.py`）与 DB `tasks.plan`（`agent_core.py:206 _persist_task_state`）双写。V4 的 `/api/tasks/<id>/confirm` 走 `TaskService.confirm` → 只更新 DB，**V5 内存不动**（第四轮已实证） |
| 影响 | 同一次任务，DB 显示已执行完，`context.current_plan` 仍停在 `needs_confirmation`；用户再点确认会重复执行 |
| 处置 | M1 定：`tasks.plan` 为唯一事实源，内存仅作缓存且每次请求从 DB 刷新 |

### R-08｜双状态通道（SSE vs 轮询），且都不满足 900s 任务

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-08 |
| 级别 | **P1** |
| 状态 | OPEN |
| 证据 | ①V5 蓝图**无 SSE 端点**，前端 2000ms 轮询 `api.task()`（`workbench.html:452`）②V4 SSE 在 `app.py:534`，`grep EventSource` 全仓**零命中** → 无人消费 ③`api_client.js` `DEFAULT_TIMEOUT=15000`，分割实测 25.2s ④`run_segmentation` 超时 900s > SSE deadline 600s |
| 影响 | 真实分割（25.2s）在默认 15s 超时下必失败；即便改用长超时，SSE 也会在 600s 断开而工具还在跑 |
| 处置 | M1 定单一通道 + 超时分层策略（见矩阵冲突点 D-1） |

### R-09｜three.js 走 unpkg CDN（V4 遗留，迁移时未解）

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-09 |
| 级别 | **P1** |
| 状态 | OPEN |
| 证据 | `src/ui/teeth_viewer_web.html` 的 three.js 0.160.0 来自 `unpkg.com`；`grep -oE "https?://"` 命中 |
| 影响 | 断网、内网隔离、CDN 被墙 → 整个三维功能不可用。医疗软件不应依赖公网 CDN |
| 处置 | M2 第一步做本地化（`M-B14`），离线可用 |

### R-10｜手动精修与身份认证被当作"迁移"，实为"从零新建"

| 字段 | 内容 |
|---|---|
| 编号 | M0-R-10 |
| 级别 | **P1（工期风险）** |
| 状态 | OPEN |
| 证据 | 计划书 §4.4 F 节列 6 项手动精修；`grep -inE "精修\|brush\|eraser\|sculpt\|pen"` → 仅 4 处 `dragover`（拖拽上传）。身份认证：`grep before_request` 零命中 |
| 影响 | 若按"迁移"立项，会低估 3~5 倍工作量，且无法复用任何 V4 代码 |
| 处置 | 两者均**单独立项**，不进 M2/M3；由产品决策是否做、何时做 |

---

## 3. P2 —— 体验与维护类

| 编号 | 风险 | 级别 | 证据 | 影响 | 处置 |
|---|---|---|---|---|---|
| M0-R-11 | 双前端并存，功能归属不清 | P2 | `teeth_viewer_web.html` 4503 行（完整）vs `workbench.html` 502 行（缺失） | 用户在两界面看到同一病例不同状态 | M1 出"功能归属表" |
| M0-R-12 | 三个页面纯占位 | P2 | `viewer.html` 11 行、`tasks.html` 12 行、`settings.html` 28 行 | 导航可点入空页 | 要么实现，要么从导航移除 |
| M0-R-13 | 12 个历史任务无法在 V5 展示 | P2 | `tasks.html` 占位；`workbench.html` 不读 DB 渲染 | 生产库 12 条 `WAITING_FOR_CONFIRMATION` 任务在 V5 完全不可见 | `M-G03` 任务列表页 |
| M0-R-14 | `conversation_id=""` 绕过文件归属 | P2 | `v5_agent_api.py:117` `not in ("", session_id)` | 空 `conversation_id` 的文件可被任意会话引用 | 上传时强制写入非空 `conversation_id` |
| M0-R-15 | `/api/v5/plans/<plan_id>` 线性扫 200 任务 | P2 | `:294-301` `tasks.list(limit=200)` 后遍历 | 任务数增长后性能线性下降 | 加 `plan_id` 索引或独立表 |
| M0-R-16 | 分割在请求线程内同步执行 | P2 | `agent_core.handle` 直接调 `executor.execute`，无任务队列 | 一个分割阻塞一个请求线程；Flask 默认多线程但无隔离 | 引入后台执行 + 事件回读 |
| M0-R-17 | 文档滞后（工具数 11 vs 实际 14） | P2 | `docs/agent/project_map/api_and_tools.md` 基准 `f45e21b` | 迁移设计会漏 3 个工具（`check_mesh`/`run_quality_control`/`query_task_history`） | M1 前更新 |
| M0-R-18 | 无 pytest，无统一测试运行器 | P2 | `.venv` 无 pytest；36 个测试均为自执行脚本；无 `run_all.py` | 无法一键回归，M2 后回归成本高 | M1 决定是否引入 pytest（需授权装依赖） |
| M0-R-19 | `/api/download-to-desktop` 写服务器本机桌面 | P2 | `app.py:1248/1275` | 服务端多用户场景语义错误；无认证下可被滥用写文件 | V5 不应接该端点，改用浏览器下载 |
| M0-R-20 | 双上传通道语义不一致 | P2 | V4 `/api/files`（校验）vs V5 `/api/v5/files`（不校验） | 两套 `FileStore` 记录，`conversation_id` 语义不同 | M1 统一 |

---

## 4. P3 —— 记录待办

| 编号 | 风险 | 证据 | 备注 |
|---|---|---|---|
| M0-R-21 | SSE 事件历史 `LIMIT 300` 截断 | `store.py:315-340` | 长任务事件可能被截断；当前无消费方，暂不触发 |
| M0-R-22 | 无 Last-Event-ID / heartbeat | `app.py:530-575` | SSE 改造时一并做 |
| M0-R-23 | Character System 未集成 | `main` 无 `src/character/`；`workbench.html` 零 `character` 命中 | 分支 `UNIT_TESTED`，合并后需重新验收 |
| M0-R-24 | 双模块名加载风险 | `paths.py:67-68` 隐式 `sys.path.insert` | 已实测 `src.character.models is character.models` → False；已加静态守卫 |
| M0-R-25 | `_validate_input_path` 与 `_validate_sample_id` 风格不一致 | `project_tools.py:217` vs `:231` | 与 R-02 同源，修 R-02 时统一 |
| M0-R-26 | 无 `src/__init__.py` | `ls src/__init__.py` → 不存在 | 依赖命名空间包，需保持 `sys.path` 纪律 |

---

## 5. 风险与迁移批次的对应关系

| 批次 | 必须先关闭的风险 | 否则 |
|---|---|---|
| **M1（设计）** | R-07（事实源）、R-08（通道）、R-11（双前端）、R-10（新建 vs 迁移） | 设计出来的契约会建立在错误前提上 |
| **M2（低风险迁移）** | R-04（三维总闸）、R-09（CDN）、R-05（假数据）、R-06（能力谎报）、R-03（上传校验） | 迁完也"看不见" |
| **M3（分割）** | R-01（票据）、R-02（路径边界）、R-16（同步阻塞） | L2 操作在无授权下可执行 |
| **M4（产物/精修）** | R-13（任务列表）、R-19（桌面写入） | 产物无法追溯 |
| **M5（Agent 闭环）** | R-01、R-07、R-08 全部关闭 | "可追溯、可恢复、可解释"三条全不成立 |

---

## 6. 一句话总结

**M0 审计后，P0 有 3 项、P1 有 7 项、P2 有 10 项、P3 有 6 项，共 26 项。**

三项 P0 全部集中在"确认与输入校验"这一条线上，且**互相放大**：
- R-01（无票据确认）让攻击者能触发执行
- R-02（路径无边界）让执行能读任意文件
- R-03（上传不校验）让恶意文件能进管道

**单看任一项是"中"，三项叠加是"可从局域网无认证触发任意文件读取并送入推理"。** 这是本轮审计最重要的结论，也是建议在 M1 之前先处理的原因。
