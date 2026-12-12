# P3 风险台账（P3_RISK_REGISTER）

> 更新：2026-11-18 13:35（Asia/Shanghai）· 状态口径：OPEN（在案跟踪）/ MITIGATED（有防线，残余风险低）/ CLOSED（已消除或不再适用）。
> 原则：不编造状态；无证据的声明一律 NOT_VERIFIED。

| # | 风险 | 等级 | 状态 | 防线 / 证据 | 残余风险 |
|---|---|---|---|---|---|
| R1 | P3 五项修复引入回归（agent_console.js 为并行开发线热点文件） | 高 | **MITIGATED** | 19 断言新增套件 test_p3_workflow_ux.mjs 锁定；192 断言全量回归全绿；E2E 实跑无回退；改动全部最小增量，未触碰 renderConfirmBar 契约（:359/:443）/ ASR mic / errorHint / P1-05 | 未见；后续任何 agent_console.js 改动需复跑 test_p3_workflow_ux.mjs |
| R2 | 一次性授权凭据在整页导航后失效，用户误解为故障 | 中 | **MITIGATED** | G4 恢复条（renderResumeBar）+ replan 路径在真实 E2E 两端验证（B6 专项）；行为为安全契约设计而非缺陷；授权条文案"授权并继续"、resume 条文案明确指引 | 用户教育成本仍在；文案已尽量自解释 |
| R3 | 服务重启后 Character 组件/桥接不自恢复 | 中 | **CLOSED** | §七 重启复验 PASSED：幂等脚本重启后 FAB 位置、LS 五键、frame src、探活（ok:true 5ms/76ms）全部逐值恢复；M-5 探活气泡覆盖 8797 死亡场景 | 无（真实重启场景已实测） |
| R4 | ASR :8021 服务可用性被高估（会话记录曾声称"11:38 起运行"，实际未监听） | 中 | **CLOSED** | 勘误已落盘（CLOSEOUT §七 / P3_TEST_RESULTS §4）；13:27 首次实际拉起并验证 venv + sherpa-onnx 模型在位；启动脚本幂等可随时重拉 | 无；ASR 实际链路（麦克风→识别→填充）本轮未做线上断言，属 P2-1/P2-3 静态防线覆盖范围 |
| R5 | 上传失败静默丢失（P1-1 修复前的原始风险） | 中 | **MITIGATED** | failed Map + failReason 兜底文案 + 失败芯片保留可重试 + 聚合 toast 含分母；§6.2 契约负向用例实测 | 极端网络分区下服务端 5xx 文案透传依赖后端 error 字段质量 |
| R6 | TIMEOUT 豁免误标记（把可能已受理的请求标成未送达） | 低 | **MITIGATED** | W2c 静态锁定 `e?.code !== 'TIMEOUT'`；线上触发场景未出现 → 触发时行为 NOT_VERIFIED，已列入下一阶段观察清单（P3_PROGRESS §3） | 低频；防线为静态断言，线上首证待补 |
| R7 | 交付物/文档夸大完成度（mock/估算混入 PASS） | 高 | **MITIGATED** | 全程"只认 PASS"口径：NOT_VERIFIED/BLOCKED 单列不折算；192/192 为真实退出码 0；浸泡/电池/重启数据全部来自 `__soak`/DOM/LS/网络真值；初轮 FAIL 根因透明记录 | 无；四文档交叉引用可复核 |
| R8 | 医学正确性被误读为已验证 | 高（合规） | **MITIGATED** | 完成率表明确 NOT_VERIFIED；"程序质检 PASS ≠ 医学正确"免责声明在 QC 页面与任务记录双处落盘；工程验收与医学判断边界写入 FINAL_AUDIT | 长期存在：任何对外口径必须保留该免责 |
| R9 | 并行开发线冲突（未提交的 123+ 文件改动 vs 本轮增量） | 中 | **MITIGATED** | 分支 @68ec5f0 全程未 commit/push；本轮仅 agent_console.js/app.css/文档增改；测试初轮 FAIL 已证明另一开发线合法演进（页面 16→17）并被有据吸收 | 合并窗口到来时需整体复跑 10 套件 + E2E 冒烟 |
| R10 | 服务连续性记录失真（历史 PID 与重启后 PID 混用） | 低 | **CLOSED** | CLOSEOUT §浸泡结果加注记（历史值仅声称浸泡窗口）+ §七 单列重启后进程表（8000/26560、8010/24548、8021/17364、8797/39572） | 无 |
| R11 | python 服务（Flask/VLM/ASR）无预警集体终止（14:18:51 后，收口后运维插曲） | 中 | **MITIGATED（根因已定位）** | 幂等重启程序已验证可快速恢复；磁盘持久层零丢失（任务记录 succeeded 37 / needs_review 4 / failed 9 全在）；node 渲染器同窗口未受影响 | **两次复现（11-18 14:18 与 11-20 07:5x）后根因定位**：WER APPCRASH 显示 python.exe 0xc0000005 崩于 **Qt6Core.dll (6.12.0)**——两个 venv 均无任何 Qt 包，该 DLL 为第三方桌面软件注入 python.exe 的全局钩子（机器装有大量此类应用），在 VLM 加载等特定时机触发访问违例。死亡窗口与注入钩子冲突相关，非 RE.0 代码缺陷。缓解：python 服务改用 Start-Process + 日志重定向（logs_flask_*.log / logs_asr_*.log）启动，退出时有迹可查；复发时按同程序恢复；中期可评估注入豁免/看门狗（低频，禁高频轮询） |

## 新发现待观察（非风险，登记防遗忘）

- `sessionStorage.__p3probe`（B4 硬刷新电池计数器，终值 10）残留在测试浏览器会话；对真实用户无影响（sessionStorage 域隔离 + 一次性值）。若后续诊断工具误读可忽略。
- P3-低观察项（console 噪音）：记录不修（P3_WORKFLOW_UX_AUDIT.md §3）。
