# 12 已知问题与技术债清单

## 本任务新登记

| ID | 级别 | 内容 | 建议 |
|---|---|---|---|
| K-I01 | P3 | test_intent_routing F04：训练类问句被权限规则过宽拦截（blocked），基线同样失败；fail-closed 安全方向 | 细化训练意图与训练问句的判别 |
| K-I02 | P2 | /api/tasks/<id>/confirm 的票据绑定用 task_id 兜底（`pending_step_id` 全仓零生产者），粒度粗于 chat 步骤级票据；两侧同一兜底逻辑自洽且 task_id 绑定防跨任务 | 统一为真实 waiting step 绑定（两侧同步改） |
| K-I03 | P2 | 启动恢复报告进程级缓存：服务运行中新产生的 WAITING 任务不在报告内（?recheck=1 可强制重查） | 恢复入口改为实时查询或前端带 recheck |
| K-I04 | P3 | 无跨请求推理缓存：同输入重复推理全额 23s（TRUTH-001「npz 缓存」不可复现） | 如需缓存按输入内容哈希设计，另行授权 |
| K-I05 | P3 | IAB 截图通道在 WebGL 画布页超时（3s 预算）；浏览器视觉验收以 DOM/ARIA 证据替代 | E2E 视觉验收可在有头环境补截图 |
| K-I06 | P3 | 页面轮询重渲染窗口内 Playwright locator 点击竞态（workbench/tasks 通用） | 自动化脚本用页面内 click 或增加稳定性等待 |

## 继承登记（imaging/main 线既有，本任务未扩大）

| ID | 内容 |
|---|---|
| 无真实认证 | 0.0.0.0/局域网部署风险为部署层职责；票据把攻击面收缩到本机可达者（M1 §6.4 原文有效） |
| 账本进程内存态 | 重启=票失效，任务 WAITING 重新签发恢复（语义正确，已实测） |
| symlink 文件级 2 条 SKIP | Windows 需特权，换环境复验（A5） |
| TOCTOU 残余 | 同句柄读保证，不防同 inode 原地改写（A5 注释） |
| predictor 按路径传参 | 冻结文件限制，残余窗口已注释（M2/A5） |
| GUI 医学正确性 | 分割质量/FDI 语义/cut 模式 NOT_VERIFIED（非工程问题） |
| GPU/模型健康监测 | health 端点如实声明无检测接口（不伪造） |

## 技术债清偿记录（本任务）

- ✅ M3-D R-2「CLI 路径不可用」债：planner 回调→票据链打通（29 项）
- ✅ B005-R02 四入口收口的最后两口（skills、任务级 confirm 循环）
- ✅ B006-R01 状态词双形（states.js + renderPlan）
- ✅ M4-A2 task_artifacts「表是真的、边是假的」在任务级路径的最后一公里
