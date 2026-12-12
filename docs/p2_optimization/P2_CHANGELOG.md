# P2 变更记录

> 每次代码修改逐条登记。本轮不做 git commit，全部改动留在工作区（与其他线未提交改动并存，均为最小补丁）。

## 2026-11-17 · 阶段 1（P0-A 一次授权执行到底）

### C1. src/agent/v5/authorization.py
- **原因**：T2 实证同一计划内多需确认步骤（segment→collect）要求用户确认两次 = 「重复授权」根因。
- **修改**：
  1. 新增 `WORKFLOW_TTL_S=1800`、`_WorkflowAuth` 数据类、`_wf_auths` 账本；
  2. `consume()` 成功消费即登记 (plan_id, plan_version) 工作流整体授权（绑定 principal/conversation/task），审计 action=authorize；
  3. 新增 `workflow_authorized()` 严格校验 principal+conversation+plan+version，过期清扫；
  4. `revoke_plan()` 联动撤销工作流授权。
- **原行为**：票据只绑定单步，每个需确认步骤都要用户重新确认。
- **新行为**：用户确认一次 = 该计划版本全部需确认步骤授权；换会话/换病例/重规划换版本不继承；撤销即刻失效。
- **影响**：授权内核向后兼容（consume 签名不变；新增查询方法）。

### C2. src/agent/v5/executor_v5.py
- **修改**：暂停分支前置 `_derive_workflow_grant()`——工作流已授权时服务端自动签发内部票据继续执行并广播 `step_grant_derived` 事件；`grants` 改为本地拷贝避免污染调用方；构造器支持注入 authority（测试隔离）。
- **原行为**：needs_confirmation 且无票据 → 一律暂停等用户。
- **新行为**：fail-closed 保留（未授权/派生失败仍暂停）；已授权自动续跑。
- **影响**：agent_core/TaskService 两条确认路径同时受益（TaskService 有自身 _authorized_tasks 机制，不受影响）。

### C3. src/agent/v5/agent_core.py
- **修改**：`_await_confirmation` 文案追加「确认一次后，本计划内的后续需确认步骤将自动执行，无需重复确认」。
- **影响**：仅提示文案，无逻辑变化。

### C4. tests/test_workflow_authorization_p2.py（新增）
- 8 项单元测试（授权语义 4 + executor 派生 4），8/8 PASS；存量相关套件回归通过。

### 未提交说明
- 以上改动在工作区生效；**live 8000 重启需用户授权**（规则 §13.2）。重启后生效，无需迁移（进程内账本，重启自然清空）。

## 2026-11-17 · 阶段 2（P0-B GPU 显存治理）

### C5. scripts/vlm_service.py
- **原因**：EXP-A/F 实证 reserved 13220MB > allocated 1463MB（WDDM 溢出），任务结束不释放，推高系统显存至 93%。
- **修改**：
  1. 顶部（torch 初始化前）`os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")`；
  2. 新增 `_idle_release_tick()` + `_start_idle_releaser()`：空闲 ≥120s 且 gate 空闲时一次性 `torch.cuda.empty_cache()`，新请求复位标记；异常遏制；
  3. `/metrics` 增加 `idle_release` 统计；`--idle-release`/`RE0_VLM_IDLE_RELEASE_S`（默认 120，0=关闭）。
- **原行为**：缓存分配器 reserved 只增不减（M2 已否决每请求清缓存——本机制为空闲期一次性，不冲突）。
- **新行为**：任务结束后 2 分钟自动归还 reserved 给驱动；预期 reserved 13220→≈1500MB（待 8010 重启实证）。
- **影响**：HTTP 契约零变化；8010 重启后生效（待用户授权）。

### C6. tests/test_vlm_idle_release.py（新增）
- 5 项单测全过；不碰真实 GPU。

## 2026-11-18 · 阶段 4+6（P1-A 全屏布局 / P1-C 头像与全身形象）

### C7. src/ui/v5/pages/viewer.html + src/ui/v5/js/viewport.js
- **原因**：ResizeObserver 快速进出全屏丢事件 → 画布绘制缓冲卡死（全屏黑屏/小图）。
- **修改**：fullscreenchange 处理器 rAF 后显式 viewport.resize()（disposed 守卫）；resize() 加 disposed 早退。
- **验证**：3 轮快速进出全屏，尺寸全部正确（2398×1348 ↔ 909×697）。

### C8. src/ui/v5/js/character_widget.js
- **修改**：①圆形头像拖动（Pointer Events + 6px 死区 + localStorage 位置恢复 + 夹紧 + 拖后 click 抑制 + pointerdown 即捕获与 toggle 手动还原）；②全身层真实事件气泡（复用共享轮询；让位窗口；共享隐藏定时器槽位）。
- **约束遵守**：未给圆形头像新增任何点击互动。

### C9. src/ui/v5/js/shell.js + src/ui/v5/css/character.css
- **修改**：①全身层点击互动（单击=4 组预设随机+气泡含工作台链接；双击=打开工作台；点击语义上移 layer 层修复存量 capture 重定向失效）；②气泡 DOM+CSS（含 reduced-motion 降级）；③char-widget touch-action:none。
- **影响**：原「点击呼出助手」升级为「单击互动 + 双击/气泡链接进工作台」，功能入口未删除。

### C10. src/character/avatar/integration.py + src/server/app.py
- **修改**：avatar_interact() 白名单预设（greet/hop/shy/curious，动作+表情组合全部取自 manifest 已声明资产）；POST /api/v5/character/avatar/interact 路由。
- **验证**：curl greet → motion nod accepted + emotion happy。

## 2026-11-18 · 收尾轮（主实例生效 + GPU 实测）

### C11. src/ui/v5/pages/viewer.html（强化）
- **原因**：实测后台页签退出全屏时 rAF 被挂起 → 兜底 resize 延迟，attr 卡中途尺寸。
- **修改**：fullscreenchange 兜底改 rAF + setTimeout 60ms 双通道。
- **验证**：干净 tab base 正常 + JS 全屏进入成功（fs=true）；真实前台场景由 8944 三轮真实输入覆盖。

### 服务操作记录（非代码变更）
- 02:31 重启 8000（run.py 原始方式；新 PID 33168，日志无异常）。
- 02:32 run.py 自动拉起 8010（新 PID 42984；启动日志含「空闲释放：已启用（阈值 120s）」）。
- 03:0x 清理 8944 隔离实例（使命完成）。

## 2026-11-18 · P0 回归修复（看板娘不显示）

### C12. src/ui/v5/js/shell.js
- **原因**：frame.src 仅在点击展开路径设置；localStorage 记忆展开态时刷新/切页回来 iframe 永远空 src → 看板娘空白（存量缺陷，P2 前即存在）。
- **修改**：syncCharExpandedVisibility() 展开态自动补齐 iframe 懒加载（cwFrameLoaded 复用，失败自然空白不阻塞）。
- **验证**：刷新后 iframe 自动加载 8797 渲染器，Kujira 完整渲染（截图）；Console 0 错误。

### 运维操作（非代码）
- 重启 8797 RuiC-2D 渲染器（原命令；bridge ping leader）。
- 用户死页 tab（8944）导航回 8000 主实例。
