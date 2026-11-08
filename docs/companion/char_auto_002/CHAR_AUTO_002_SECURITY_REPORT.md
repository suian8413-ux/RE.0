# CHAR_AUTO_002_SECURITY_REPORT.md — 安全核查（Phase 4）

> 只记录证据与建议，不擅自越权修改（§8.4）

## 1. 本阶段新增攻击面评估

| 新增面 | 评估 |
|---|---|
| 协议行 tool 字段 | 值域白名单（`^[a-z][a-z0-9_.]{0,63}$` + 截断 64）——工具名为产品功能词汇，无数据/路径/授权语义；RE0_COMPANION_OMIT_TOOL 可关闭。**低风险** |
| detail 启发式提取 | 单向展示用途；误匹配后果仅限气泡词。**低风险** |
| mjs 守卫测试 | 纯静态读源码。**零风险** |
| 新增依赖 | **0**。**零风险** |

## 2. 通信安全核查清单（§8.3 逐项）

| 项 | 现状 |
|---|---|
| 本地文件权限 | 事件目录位于用户 %APPDATA%（继承用户 ACL），Writer 不放宽权限 |
| 通道访问控制 | 单向文件；桌宠只读（官方源码核验）；RE.0 零读回 |
| 路径注入 | Writer 路径白名单（默认官方目录/RE0_COMPANION_EVENTS_DIR），无外部输入拼接 |
| JSONL 内容异常 | 结构白名单重建（序列化成功才落盘）；无解析外部输入路径 |
| 消息长度 | 行 ≤ ~90B（tool 截断 64） |
| 消息伪造/身份伪造 | 同用户权限下无法防御（Windows 无写者身份）——影响=显示层欺骗，无业务后果（桌宠无执行能力）；RE.0 零读回无回注。已登记接受 |
| 重复事件 | 三层去重（manager dedup / 双元变化检测 / 桌宠节流） |
| 敏感信息泄露 | 白名单字段结构上不含 task_id/路径/正文/患者数据；tool 为功能词汇且可关闭 |
| **授权票据** | 事件行与 B005-R02 账本**零交集**（token 只存在于 V5 响应 data.confirmation 与服务端内存账本，grep 复核 pet_channel 无任何 confirmation 引用） |

## 3. B005-R03 调查结论（§8.4）

**V4 链路 confirm 布尔直通仍然存在**（实测代码路径）：
- `POST /agent/v3/chat` 请求体 `confirm: true` → `TaskService.start(plan, confirm=True)` → `execute_plan(confirm=True)` 对计划内全部需确认步骤一次性放行（planner.py:333-338）——一条请求即 D1+D2 式绕过；
- `POST /api/tasks/<id>/confirm` 仅状态门（非 WAITING_FOR_CONFIRMATION→409），确认后同样计划级放行；
- V3 chat "是/确认"关键词 = 会话内授权（单动作粒度，尚可）。

**为何本轮不直接修复**：V4 UI（teeth_viewer_web.html，冻结文件）的确认按钮即依赖 `confirm:true` 单次请求流——服务端单侧改为"必须走 /api/tasks/<id>/confirm 二段式"会破坏冻结 UI 的既有交互；且 `/agent/v3/chat` 的调用方还包括 UI 历史逻辑。属"UI+服务端联动改造"，超出本阶段代码边界（§12.2）。

**迁移方案（B005-R03，待用户裁定后实施）**：
1. V4 确认流对齐 V5 账本：`/agent/v3/chat` 忽略 confirm 布尔 → 计划落库为 WAITING_FOR_CONFIRMATION → 前端改为二段式（先创建后凭据确认）；ConfirmationLedger 直接复用（绑定 plan_id+step 粒度）；
2. `/api/tasks/<id>/confirm` 保留作 V4 入口但改为消费账本 token（task_id → plan 反查 → 签发/校验）；
3. UI 冻结豁免：该改造需触碰 teeth_viewer_web.html 的确认按钮流——需用户对"V4 UI 解冻范围"单独授权；
4. 验收：迁移 test_v431_execution 至凭据流 + 伪造/重放/跨任务矩阵（复用 B005-R02 测试骨架）。

**部署门槛登记（§8.4）**：全系统无认证 + 0.0.0.0:8000——生产部署前必须：① 绑定 127.0.0.1 或置于鉴权反代之后；② 会话/凭据体系引入；③ 审计日志外发加固。本轮未改任何部署配置。

## 4. 结论

本阶段新增面全部低风险/零风险；协议白名单与单向边界保持；B005-R03 完成调查并给出可执行迁移方案（等 V4 UI 解冻授权）。
