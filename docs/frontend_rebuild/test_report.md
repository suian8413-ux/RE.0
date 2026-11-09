# RE.0 前端重构测试报告

> 时间：2026-11-09
> 范围：`src/ui/v5/**`（前端）与真实 Flask 服务 `127.0.0.1:8000`
> 原则：构建/语法通过 ≠ 业务验收通过；工程链路通过 ≠ 医学质量通过。

## 1. 静态校验

| 项 | 方法 | 结果 |
|---|---|---|
| ES Module 语法 | Node `vm.SourceTextModule` 解析全部 `js/**/*.js` + 页面内联 `<script type="module">` | 通过（vendor 三文件也可解析） |
| HTML 结构 | 页面可被 Flask 200 返回；浏览器加载无解析错误 | 通过 |
| 资源可达 | 16 个页面/JS/CSS/vendor URL 全部 200 | 通过 |
| 离线依赖 | Three.js 0.160.0 本地 vendor（three.module.js / STLLoader / TrackballControls / LICENSE） | 通过 |

说明：`vm` 解析不执行 import map 解析；模块实际加载由 CDP 浏览器运行验证覆盖。

## 2. API 冒烟

| 端点 | 结果 |
|---|---|
| `GET /api/v5/health` | 200，4 层 ok + 2 层 `not_monitored`（模型/GPU） |
| `GET /api/samples` | 200，47 个含 STL 的样本目录 |
| `GET /api/teeth/<sample>` | 200，13 个 GLB/STL 条目 |
| `GET /api/qc/<sample>` | 200，总体 WARNING；result PASS / output WARNING / task PASS |
| `GET /api/tasks?limit=50` | 200，真实任务记录；含 6 个 INTERRUPTED |
| `GET /api/v5/capabilities` | 200，14 个工具全部 AVAILABLE |
| `GET /api/identity` | 200，AVAILABLE 29 / DEGRADED 4 / NOT_IMPLEMENTED 1 / UNAVAILABLE 2 |
| `GET /api/mcp/status` | 200，stdio `not_applicable`，注册工具 11 个，含审计调用 |
| `GET /agent/vlm/status` | 首次超时；复测 200，返回本地 Qwen3-VL-4B-Instruct 信息 |
| `POST /api/v5/chat` / `files` / confirm | 200，见 `business_validation.md` |

## 3. 浏览器 E2E（真实页面）

| 场景 | 证据 | 结果 |
|---|---|---|
| 工作台：导航/病例/3D/牙位图/无控制台错误 | 3D 13/13 加载、STL 13 颗、下颌、QC 徽标 | PASS |
| 工作台：Agent 发送“查看病例信息” | 消息、助手回复、计划卡渲染 | PASS（无 sample 时会要求补充，符合后端规则） |
| 病例管理：统计/列表/详情/manifest/FDI | 47 例、36 manifest、点击行详情 | PASS |
| 三维工作站：13 牙/选择/QC/产物/报告图 | 13/13 mesh、QC WARNING、27 产物 | PASS |
| 任务中心：列表/详情/步骤/事件/救援 | 44 条任务、6 个 INTERRUPTED 提示、失败任务救援条 | PASS |
| QC：真实 `/api/qc` 四态/明细/牙位 | WARNING + result/output/task 三类 | PASS |
| 分割工作区：上传区/参数/最近任务/Agent | 页面结构与数据 | PASS |
| Agent 工作区：身份/工具/历史/输入 | 29 可用能力、14 工具、历史记录 | PASS |
| 文件与产物：31 产物/STL 筛选/报告图/空态 | 13/31 STL、4 图、会话空态 | PASS |
| 知识库：BM25 检索 | 5 条引用、980 篇索引、path/heading/lines | PASS |
| 系统设置：健康/工具/MCP/VLM/Character | 4/6、14/14、11 MCP 工具、已挂接 | PASS |
| Character：外壳/标签/真实状态 | 7 标签、snapshot/events | PASS |
| **浏览器上传 → 计划 → 点击授权 → 结果** | 计划 2 步、凭据 10:00、任务 `task_20261109_201040_4042a565`、结果卡 | PASS |

浏览器验证通过 Chrome headless + CDP 完成；页面截图见 `screenshots/`。

补充：最终全页 CDP 回归（`output/_ui_smoke.json`）验证了工作台 13 mesh、查看器 13 牙、任务详情 2 步、QC 3 类报告、Agent 14 工具、产物 31 项、Character 7 标签页；控制台无 JS 异常。网络层仅存在旧样本缺少 `manifest.json` 的可选探测 404（页面已 catch 并显示“旧样本”），以及已补充的 favicon；不存在 JS/CSS 模块 404。

### 3.1 全站背景一致性审计

- 11 个 V5 页面与入口页全部为 `body.app-bg`，统一使用 `tokens.css + components.css + app.css`。
- 深色仅存在于：三维视口 `.vp-stage`、病例/报告图片预览与图片 matte、深色 Toast；均为局部影像/浮层，不构成页面主题。
- Character 页原深色 `.char-stage` 已改为浅色舞台；胶囊渐变 Tab 改为下划线 Tab；卡片补齐边框与统一标题字重。
- 旧 `/viewer` 路由为 V4 遗留深色界面，已从入口页与设置页移除可点击链接，仅保留路由兼容并标注“不属新 UI”。

## 4. 本次发现并修复的缺陷

| # | 缺陷 | 根因 | 修复 |
|---|---|---|---|
| 1 | 视口加载遮罩永不消失 | `.vp-loader{display:flex}` 覆盖了 `hidden` 属性的 UA 样式 | `components.css` 增加 `[hidden]{display:none!important}` |
| 2 | Agent 消息气泡出现大块空白 | 旧 `.msg{white-space:pre-wrap}` 作用于整个消息，模板缩进被保留 | `.agent-console .msg{white-space:normal}`，仅 `.msg-text` 保留 pre-wrap |
| 3 | 默认病例是单牙/冒烟样本 | 直接取 `/api/samples` 字典序第一项 | 新增 `pickPreferred()`；工作台优先 manifest success 且牙数 ≥ 8 |
| 4 | 后端误判 FAILED 时看不到已生成产物 | 前端只读 `result.sample_id`，该字段为空 | `sampleFromTask()` 从 `plan.args.output_dir` 救援，显示“需人工复核”与入口 |
| 5 | Agent 快捷词“查看病例信息”缺上下文 | 消息不含 sample_id，后端要求补充 | 病例加载后快捷词自动携带真实 sample_id，并显示当前病例上下文条 |
| 6 | Character 浮层遮挡左侧导航 | `character.css` 的 `left:16px` 覆盖 app.css | 统一为 `calc(var(--rail-w) + 16px)` |
| 7 | Agent 页底部输入区被裁切 | 布局高度按 108px 预留，实际页头更高 | 调整为 `calc(100vh - 200px)` |

## 5. 未验证 / 受限项

| 项 | 状态 | 原因 |
|---|---|---|
| 浏览器内整颌分割成功用例 | NOT VERIFIED | 浏览器自动化无法直接提供 20MB 本地文件路径；已用 HTTP 同端点完成整颌真实链路，并用浏览器完成“上传小文件 → 授权 → 执行 → 结果”全 UI 链路 |
| SSE 长连接事件流 | NOT VERIFIED | 测试期间无长任务；代码已实现 SSE 优先 + 2.5s 轮询降级，未观察到长连接全过程 |
| 移动端 375px 真机布局 | NOT VERIFIED | 仅做桌面 1600×1000 与 CSS 断点检查 |
| VLM 推理质量 | NOT VERIFIED | 仅验证状态端点；未做视觉问答推理 |
| CBCT / DICOM / MPR | 不适用 | 后端不存在该管线 |
| 医学正确性 | 不适用 | 需独立医学评价流程；QC PASS 不等于医学正确 |
| 多用户/权限 | 不适用 | 后端无账户体系 |

## 6. 复现命令

```powershell
# 启动服务（不自动拉起 VLM、不自动开浏览器）
$env:RE0_VLM_AUTOSTART='0'
& "D:\RE.0\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0,'d:/RE.0'); sys.path.insert(0,'d:/RE.0/src'); from server.app import create_app; create_app().run(host='127.0.0.1', port=8000)"

# 静态语法
node --experimental-vm-modules "$env:TEMP\re0_check.mjs"

# 浏览器 E2E（上传→计划→授权→结果）
node "$env:TEMP\re0_cdp.mjs"
```

测试产物：`output/_ui_e2e_result.json`、`output/_ui_confirm_e2e.json`。
