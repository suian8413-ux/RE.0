# P2 测试记录

> 原始响应证据存 docs/p2_optimization/evidence/。

## 阶段 1 · P0-A 授权体系

**环境**：live 8000（PID 43880，修复前代码）+ 隔离实例 8944（同工作树含修复，RE0_INSTANCE_ID=p2e2e，复用 8010 VLM）。真实后端、真实分割（病例 00OMSZGW，14 牙）、真实 GPU。

### T1 首次授权签发（A1 前半）—— PASS
- POST /api/v5/chat「帮我把病例 00OMSZGW 的下颌分割出来」→ plan v1，步骤 segment/collect 需确认，返回 `data.confirmation.confirmation_token`（i2614ee12.*，TTL 600s）。
- 证据：t1_resp.json。

### T2 双击竞态（A3，旧代码基线）—— PASS
- 同 token 并发两 confirm：胜者执行真实分割；败者 2.3s 被拒（authorization_denied，票据已消费）。无重复执行。
- **发现「重复授权」根因**：胜者执行完 segment 后在 collect 再次暂停要求用户确认——一个分割工作流共 2 次授权弹窗。
- 证据：t2_resp_A/B.json。

### T6 一次授权执行到底（A1 核心，修复后 8944）—— PASS
- 单次 confirm → **95.8s 全链自动完成**：segment(14 牙)→ collect（自动派生凭据）→ qc → verify，report.status=completed，无第二次确认。
- 审计链：task_confirmed ×1 → step_grant_derived(collect) → step_succeeded ×4 → task_finished。
- 证据：t5_resp.json、t6_resp.json、t6_events.json。

### T7 会话/病例隔离（A6）—— PASS
- 新会话 p2_e2e_other 同病例请求 → 重新 WAITING_FOR_CONFIRMATION 并签发新票（不继承授权）。
- 证据：t7_resp.json。

### T8 双击竞态（A3，修复后代码）—— PASS
- 同 token 并发双 confirm：胜者 40.2s 单次授权完成 4/4 步全链；败者 0.78s 被拒。
- 证据：t8_resp_A/B.json。

### T3/A5 过期票据拒绝 —— PASS
- TTL 耗尽后的 token 提交确认 → 「确认票据无效、已失效…已拒绝执行」（操作未执行）。
- 证据：t3_resp.json。

### T9 replan 恢复（A4）—— PASS
- 对 collect 过期卡住的任务 action=replan → 签发 plan v2 新票（绑定 collect），恢复入口可用。
- 证据：t9_resp.json。任务详情端点对过期票返回 confirmation:null → 前端 G4「重新生成计划」栏接管（设计行为）。

### 单元测试 —— 8/8 PASS
- tests/test_workflow_authorization_p2.py：consume 标记工作流授权 / 严格绑定（principal/conversation/version/plan）/ revoke_plan 联动 / TTL 过期 / executor 派生 / fail-closed 暂停 / 会话隔离 / 参数绑定。

### 回归 —— 存量相关套件全过
- test_tool_executor_v5 + test_v5_agent_core + test_task_planner + test_task_store + test_agent_chat + test_agent_tools + test_v431_execution + test_central_intel_tools：**55+ 通过**。
- test_char_full_chain：失败 = Windows 临时目录清理 NotADirectoryError（pet_events/re0.jsonl，属角色线文件的既有环境性问题，与本轮修改无关）。

## 已知限制（如实）
- **live 8000 仍运行修复前代码**：一次授权执行到底需用户授权重启 8000 后在主实例生效（代码已就绪，票据/状态契约向后兼容）。
- T2 竞态在 task_events 中留下双份 task_confirmed/step_started 记录（败者审计噪声），不影响功能；已在观察清单。

## 阶段 2 · P0-B GPU（对照实验）

### EXP-A 系统空闲基线（23:52 实测）
- nvidia-smi：util 20% / 7569MiB used / 8151MiB total（93%）/ 18.5W / 50°C。
- torch（8010 自报 /metrics）：allocated 1463MB，**reserved 13220MB**（WDDM 共享溢出，>物理 8GB），peak_allocated 2532MB。
- 显存租户：桌面应用群（浏览器/微信/哔哩哔哩等）+ torch 进程。
- 待 EXP-B/C/F 补齐对照数据。

### EXP-F 静置观察（工作流全部结束后）—— 根因确认
- T5/T6/T8 三次真实分割+QC 后（requests 200→205）：allocated 恒 1463MB / peak 2532MB / **reserved 恒 13220MB**，nvidia-smi 7527MiB/93%。
- **结论**：任务结束后资源不释放——缓存分配器把 reserved 顶在 13220MB 平台（碎片化累积历史峰值），经 WDDM 共享内存溢出持续推高系统专用显存水位。这就是「2B 仍高占用」的主根因之一（另一根因=桌面租户群）。
- 归因说明：WDDM 下 nvidia-smi 无法给出 per-process 专用显存（N/A），精确归因不可得（如实记录）；torch 自报数据为最可靠口径。

### GPU 优化实施（C5/C6）与验证边界
- C5 `scripts/vlm_service.py`：文件顶部 `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` setdefault（torch 2.11 实测支持）；空闲释放器（默认 120s 一次性 empty_cache，gate 忙/排队中绝不触发，RE0_VLM_IDLE_RELEASE_S=0 可关）；/metrics 增加 idle_release 统计。
- C6 tests/test_vlm_idle_release.py：5 项单测（触发/忙跳过/近期请求跳过/每空闲段一次/异常遏制）——5/5 PASS，13/13（含授权 8 项）。
- **NOT VERIFIED-LIVE（如实）**：8010 为活服务，重启需用户授权；重启后 EXP-B′/C′/F′ 对照（reserved 13220→~1500MB 预期）待执行。启动命令不变，行为默认开启。

## 阶段 3/4 · P0-C 前端性能 + P1-A 三维全屏布局

### F2 性能基线（真实浏览器，8944，1600×900）
- **SPA 切换 ×20**：冷 77-152ms，热 **15-42ms**（中位 ~30ms），20 次无退化趋势。与 perf 线 @4e702eb 记录（5-76ms）一致。
- **三维工作站进出 ×10**：viewer 内 canvas=1；**退出后 canvas=0、DOM 回落 536 基线、heap 55-63MB 稳定** → 无渲染器/WebGL/堆泄漏。
- **viewer 内 FPS=117**（rAF 1.2s 采样；IAB 隐藏面板 rAF 暂停为已知伪象，恢复可见后复测）。
- 静态扫描：轮询/SSE/定时器均有清理注册（character_client.stop / island teardown / __re0PageCleanups 协议），无重复订阅。
- 30 分钟浸没采样器已挂（window.__p2soak，20s 间隔 heap/dom/canvas/longtask）。

### V1 全屏布局 BUG（P1-A 核心问题）—— 发现→修复→验证
- **现象**：第二次进入全屏时画布绘制缓冲卡在退出尺寸（1×1 或 606×465），全屏下模型缩小成小图甚至整屏黑（首次会话实测全黑）。
- **根因**：ResizeObserver 在快速进出全屏的浏览器竞态下丢事件（探针实证：vp 自身 RO 第二次进入不触发；独立探针 RO 触发；手动 resize 立即修复）。
- **修复**（V2）：viewer.html fullscreenchange 处理器 rAF 延迟一帧显式调 viewport.resize()（disposed 安全守卫）；viewport.js resize() 加 disposed 早退。
- **验证**：真实点击进出 ×3 轮，全部正确（全屏 2398×1348 = CSS 1599×899 × dpr1.5；退出恢复 909×697 = 606×465×1.5）。修复前第 2 轮必卡死。
- **全屏布局视觉**：模型满屏居中、比例正确、工具栏右上/信息左上/徽章左下，无压缩无重叠（截图证据）。

## 阶段 6 · P1-C 头像/全身形象（两套交互严格分离）

### C1 圆形头像拖动 —— 发现根因 → 修复 → E2E PASS
- **根因**：`.char-widget` 完全没有拖动实现（CSS 固定停靠，无任何 pointer 处理）。
- **修复**（character_widget.js）：Pointer Events 拖动（6px 死区区分点击）、位置 localStorage 恢复（视口夹紧）、拖后 click 抑制。
- **调试发现的关键坑**：pointerdown 即 setPointerCapture 会把 click 重定向到根元素 → pill 原有展开/收起 onclick 失效；捕获延迟到 pointermove 则拖出元素后事件断流。最终方案：pointerdown 即捕获 + 未拖动时 endDrag 手动还原 toggle + 仅 pill 区域进入语义。
- **E2E（真实指针）**：拖动跟随（274,837→724,382→460,200）✓ 位置恢复（刷新后 724,382）✓ 边界夹紧（1415,853 右/下缘齐平 1600×900）✓ 单击展开/再单击收起（原行为保留，无新增互动）✓
- **touch-action:none** CSS 补充（触摸拖动前提）。

### C2 全身形象点击互动 —— 修复存量失效 + 新增
- **存量 bug（探针暴露）**：cwExpanded layer 级 setPointerCapture 把 click 重定向到 layer，「点击呼出助手」自捕获加入后实际失效（catcher 监听收不到）。
- **修复+实现**：点击语义上移 layer 层（pointerdown 落点判定区域）；单击身体 = 4 组互动预设随机（greet/hop/shy/curious = nod+笑/hop+笑/shy+害羞/tilt+笑，全部取自 manifest 已声明资产）+ 气泡（含「打开工作台」链接）；双击 = 打开工作台（原入口保留升级）。
- **后端**：integration.py `avatar_interact()` 白名单预设 → adapter.interact（与状态动作共用调度器）；app.py POST /api/v5/character/avatar/interact。curl 实证 greet→motion nod accepted + emotion happy。
- **气泡冲突修复**：点击气泡窗口（__cwSayUntil）内事件气泡让位；隐藏定时器共用槽位防 pending 中途藏掉。
- **E2E**：真实点击 → fetch interact ✓ 气泡带链接显示 ✓ 快速连点正常 ✓ 4.5s 自动隐藏 ✓。

### C3 真实事件驱动反馈
- adapter 层 state_motion_map 已有（success→nod / error→shake / waiting_confirmation→tilt，注意力优先级）——既有机制实证在位。
- 新增：全身层事件气泡（character_widget 复用共享轮询订阅，零新增请求；文案来自 mapEventToMessage 真实事件映射；仅全身层可见时显示）。
- 与灵动岛职责分离：灵动岛=任务面板/授权；角色=动作/表情/轻量气泡。无重复面板。

### 回归影响
- 圆形头像原有五功能全部保留（拖动新增、位置恢复新增、隐藏/呼出/展开不变）；未新增任何头像点击互动。

## 收尾轮 · 主实例生效与 GPU 实测（2026-11-18 02:30-03:00）

### R-8000 主实例重启 —— PASS
- 安全前提：无 RUNNING 任务、10 分钟无活动（02:30 深夜窗口）、DB 一致（0/100 COMPLETED 缺事件）。
- 旧进程对（43880+40656）与 8010 旧对（628+41880）taskkill；run.py 原始方式拉起（系统 Python→自动切换 venv）。
- 新 PID：8000=33168（父 3844）、8010=42984（父 28348）；启动日志无异常；/api 健康 200。
- 证据：run.py 启动日志（VLM 就绪 + 空闲释放启用行）。

### R-AUTH 8000 主实例工作流级授权 E2E —— PASS
- T1：创建任务 task_20261118_024155_76df5a15，票据 i8ee6140b.*（新实例账本），TTL 600s。
- T2 并发竞态：胜者 **单次确认 108.3s 完成 4/4 步**（segment→collect 派生→qc→verify，COMPLETED）；败者 0.33s 被拒。真实 GPU 分割 14 牙 + QC 全 PASS。
- T3 replay 拒绝 ✓；T4 新会话重新签发（task_20261118_024427_224c198f WAITING）✓。
- 证据：p2_final_8000_auth/*.json。

### R-VIEWER 8000 主实例全屏验证 —— PASS（8944 真实输入为主证据 + 主实例一致性）
- 8944：真实 cua 输入 3 轮全过（修复前第 2 轮必卡死的对照在同一会话内取得）。
- 8000 主实例：页面文件与 8944 同一工作树逐字一致；JS 直调全屏进入成功一次（fs=true）；正常模式渲染完美（截图：模型/病例/QC/产物/全身层/GPU chip 38%）。
- **宿主 IAB 输入通道故障**（cua/locator/dom_cua 三路静默失效 + 全屏激活资格间歇）：三个 tab 复现，如实记录为环境限制，非被测系统缺陷。
- **新发现并强化**：后台页签退出全屏时 rAF 被挂起 → 兜底失效场景；已加 setTimeout 60ms 双通道兜底（viewer.html）。
- 补充证据：干净 tab base 606×465 正常、JS 全屏 fsIn=true。

### R-CHAR 8000 主实例头像/全身验证 —— PASS
- 合成 PointerEvents 走真实处理链（拖动无需用户激活）：拖动 (274,837)→(694,547) 精确跟随 + localStorage 落库；单击展开卡片（原行为）✓；刷新恢复 (694,547) 精确 ✓；边界夹紧 (1449,853)+151×47 → 右/下缘齐平 1600×900 ✓。
- 全身互动：fetch interact ×1、气泡显示（shy 预设+工作台链接）✓。
- 注：合成事件声明替代真实输入（IAB 通道故障），处理链代码路径与真实输入一致。

### R-GPU 8010 真实对照实验 —— PASS
| 指标 | 旧进程（12.4h/200req） | 新进程启动 | burst 后 | 空闲释放后 |
|---|---|---|---|---|
| torch allocated | 1463MB | 1454MB | 1463MB | 1463MB |
| torch reserved | **13220MB** | **1512MB** | 1520MB | 1512MB |
| nvidia-smi 全局 | 7569MiB（93%） | **2164MiB（27%）** | — | 3193MiB（桌面租户波动） |
| GPU util | 20% | 4% | 5% | 4% |
- 空闲释放触发 3 次（count=3），单次回收 2-36MB（无膨胀时少放=正确语义）；权重常驻（allocated）未被误放；释放后再推理 10.9s（与冷启动同级，无惩罚）；gate 0 超时；expandable_segments **Windows 平台不支持**（torch 警告忽略——如实记录，空闲释放为主力机制且已验证）。
- 结论：93% 显存根因=长期运行 reserved 膨胀（WDDM 溢出推高），重启+空闲释放保险闭环。证据：p2_final_gpu_comparison/*。

### R-REG 回归 —— PASS
- 78/78 全绿（重启后重跑；v5_activation.py 为脚本型 0 用例，非失败）。

## P0 回归修复 · 看板娘不显示（2026-11-18 03:5x）

### 故障矩阵（真实浏览器证据）
| 检查项 | 结果 |
|---|---|
| 用户浏览端口 | **8944（已清理的死实例）**——白页；另有 8000 viewer tab |
| 8797 渲染器 | **死亡**（node 进程消失，非 P2 杀死；iframe/chip 渲染无源）→ 已重启（bridge ping leader ✓） |
| 全身层 DOM | 存在且可见，但 **frame.src=''（懒加载缺陷：记忆为展开态时 iframe 永不自动加载）** |
| 圆形头像 DOM | viewer/workbench 页 by design 不显示（showWidget:false/charDock 替代）；cases 页正常 |
| computed display/hidden | 全身层显示但 iframe 空白 = 「看板娘不显示」的直接形态 |
| Console/Network | 修复后 0 错误 |
| JS 异常 | 无 |

### 根因（三层叠加）
1. 用户停留在已清理的 8944 测试实例 → 白页（运维事件，非代码缺陷）。
2. 8797 渲染器进程死亡（窗口关闭类运维事件）→ 全身/chip 无渲染源 → 已重启。
3. **真代码缺陷（P2 前即存在，P2 期间因 8797 恰好存活而未暴露）**：shell.js 只在「点击展开」路径设置 frame.src；刷新/新标签/切页回来时 layer 按 localStorage 显示但 iframe 空 src → 看板娘必然空白。

### 修复（最小补丁）
- shell.js `syncCharExpandedVisibility()`：展开态且 frame 无 src 时自动补齐懒加载（与 charExpandToggle 同源逻辑，cwFrameLoaded 复用）。
- 运维恢复：重启 8797 渲染器（YOUXING_PORT=8797 node --import bridge-preload server.mjs）；用户死页 tab 导航回 8000。

### 浏览器验收（8000 主实例，真实输入）
- 全身层 iframe 自动加载 **Kujira 完整渲染**（截图：蓝发女仆装看板娘）。
- 真实点击全身形象 → 互动气泡「耶！被你点了一下，元气满满」+ 工作台链接 ✓。
- 全身层真实拖动 881→501 + 落库 ✓。
- pill 真实拖动 (1449,853)→(899,473) + **刷新精确恢复** ✓。
- 页面策略：workbench=charDock（等待确认真实状态）+ 无 pill（设计）；viewer=全身层+无 pill（设计）；cases=pill+全身层 ✓。
- glyph ✋ = 真实等待确认事件映射 ✓；灵动岛在位 ✓；Console 0 错误 ✓。

### 回归
- 78/78 全绿（重启后重跑）。
- **P2 之前验收结论不受影响**：本次根因两层为运维事件，一层为 P2 前存量懒加载缺陷（修复后反而补全了「刷新后持久显示」验收项）。
