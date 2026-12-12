# 操作 0-6｜三维 Viewer 专项只读检查

**批次**：`V5-BATCH-20261106-001`　**性质**：只读
**对象**：`src/ui/teeth_viewer_web.html`（4503 行，★受保护文件）　**本批次零改动确认**：`git status --short` 无 `M` 标记。

## 一、16 项能力检查表（真实函数位置与调用关系）

| 项 | 真实位置 | 内容 |
|---|---|---|
| Three.js 版本 / CDN | `:1786-1793` importmap；`:1789-1790` | `three@0.160.0` via `https://unpkg.com/`，`three/addons/` 同版本；`:1795-1797` ESM 入口。动态 import：GLTFLoader(`:3487,3589,3948`)、PLYLoader(`:4196`)、STLLoader(`:4207`)、TrackballControls(`:3937`)。**唯一外部依赖，无本地打包、无 SRI、无锁文件**（`v5_technical_debt.md:75` B8 登记离线兼容待办） |
| Renderer | `:1808-1820` 主；`:3895-3899,3923-3926` 弹窗 | `WebGLRenderer({antialias,alpha,preserveDrawingBuffer:true})`；`setPixelRatio(min(dpr,2))`；`ACESFilmicToneMapping`/`SRGBColorSpace`/`PCFSoftShadowMap`；`:1820` 挂 DOM。截图 `:2026-2033` `toDataURL('image/png')`。⚠ **主 `renderer.dispose()` / `controls.dispose()` / `cancelAnimationFrame` 全文不存在** |
| Scene | `:1803-1805`、`1866-1897`、`:3921,3929-3934` | 主 scene 背景 `#1e4a34`；5 灯光（Ambient 2.5 / Hemisphere 1.5 / key Directional 4.5+2048 阴影 / fill 2.0 / rim 2.5）；`:1900-1908` 记录 2026-10-07 移除地面板+PolarGridHelper；弹窗独立 scene + 灯光 |
| Camera | `:1823-1830`、`:1975-2002`、`:3922` | `PerspectiveCamera(60, w/max(h,1), 0.01, 200)`，pos `(4,3,8)`；`resetView()` 用 `Box3` 包围盒 → fov 自适应距离 ×1.5，`:1994 camera.up.set(0,1,0)` 掰正自由翻滚，`:2000-2001` 同步 controls.target |
| Controls | `:1832-1846`、`:1851-1861`、`:2017-2024`、`:3937-3944` | **实际是 TrackballControls**（`:1832` 注释「2026-10-07 换掉 OrbitControls」），OrbitControls 仅注释残留 2 处。参数 rotateSpeed 1.0/zoomSpeed 1.6/panSpeed 0.8/minDistance 0.05/maxDistance 80。自转自实现 `spinAroundViewUp`（9°/s 主、12°/s 弹窗），`toggleAutoRotate()` 仅翻状态位 |
| Loader | `:4134-4169`(OBJ 手写)、`:4192-4202`(PLY)、`:4203-4209`(STL)、`:3487-3497/3589-3604/3948-3952`(GLB)、`:4172-4213`(分派)、`:4110-4128`(读文件) | **无 OBJLoader**，`parseObjText()` 手写解析 `v`/`f`（含三角扇 `:4154-4156`）；`:4216-4218` 缺法线则 `computeVertexNormals()`；`:4211-4213` 非法扩展名报错 |
| 模型加载路径 / API | `:2099-2117`(serverBase)、`:2119-2153`(connect)、`:3369-3403`(samples)、`:3405-3436`(teeth)、`:3483/3598/3951`(GLB) | `GET /api/samples`、`GET /api/teeth/<s>`、`serverBase + item.glb_url`；后端 `APP:1014` 生成 `/output/<sample>/<fname>`，`APP:834` 生成 `"/output/"+rel`。其他：`:3327 /segment`、`:3727 /segment-enhanced`、`:4338-4339 /preprocess-view\|/cut-preview`、`:2799/2827/2842/2914` 任务 API、`:2883 /api/qc/`、`:2971 /api/mcp/status`、`:2308 /api/identity`、`:4027/4053` 下载、`:2570-2578 fetchWithTimeout`(默认 120s) |
| 材质 | `:3549-3566`、`:3614-3619`、`:3961-3964`、`:4221-4227`、`:3835-3840`、`:4381-4384`、`:4409-4411`、`:4436-4439`、`:2004-2015` | `TOOTH_COLORS` 16 色；`MeshStandardMaterial(roughness .45, metalness .05, DoubleSide)`；顶点色、半透明网格 `opacity .16/depthWrite:false`、体素点云 `PointsMaterial #3ddc84`、切割材质 `#e8b45c`；`toggleWireframe()` 直接改 `material.wireframe` |
| 牙位编号 | `:3887,3881,3875,3822`；后端 `runtime/service.py:417-420`、`schemas.py:16` | **FDI 两位数 11–48**；后端 `_verify` 排除智齿 18/28/38/48；前端无 FDI 校验/映射表，仅 `item.name.replace('.stl','')` 显示；颜色按列表下标或 `(fdi_id-1)%16`。产物 `tooth_<fdi>.glb/.stl` |
| 牙齿选择 | `:3459,3468-3546,3471,3478-3480,3901-3994,3440-3464,3657-3667,3872-3883,4019-4020` | **无 3D 拾取**（全文件 `Raycaster` 0 命中）：DOM 列表 `onclick=openToothModal(index)` + `.active` 高亮 + 独立弹窗渲染。⚠ `loadServerTooth()`(`:3468`) 定义但**全文无调用点**，唯一启用下载按钮的代码在其中 → 见 `phase0_frontend_interaction_inventory.md` D-1 |
| 事件监听 | `:1360,1364`(按钮 hover)、`:2042-2053`(keydown R/W/A/P/S)、`:2058-2066`(resize)、`:2086-2094`(mousemove 光晕)、`:4008-4010`(弹窗背景)、`:4013-4015`(ESC)、`:3178,3188`、`:3241-3243`、`:4283-4288`、`:4306-4312`、`:4469-4498`(拖拽)、HTML inline onclick | 大量函数显式挂 `window`（`:1975/2004/2017/2026/2035`、`:2180-2185`、`:4071-4072`） |
| 资源释放 dispose | `:1943-1970 clearModel()`、调用点 `:3499,3575,3785,4234,4378,4433`；弹窗 `:3916,4002` | `clearModel()` dispose `currentMesh.geometry/material` → `scene.remove` → 清 `window.__auxView` → 复位统计。⚠ **3 个缺口**：① `loadAllTeeth` 把 `currentMesh` 设为 `THREE.Group`(`:3591,3648`)，`clearModel` **不 traverse 子 Mesh** → 子 Mesh 泄漏；② `closeToothModal` 只 `modalRenderer.dispose()`，未 dispose `modalScene` 内 mesh；③ 主 renderer/controls/animate 无 dispose。全文无 `traverse(...dispose)` |
| 视口尺寸 / resize | `:2058-2066`（主）、`:3924/3944`（弹窗）、`:869-873` CSS `@media` | 主：`container.clientWidth/Height` → `camera.aspect` → `updateProjectionMatrix()` → `renderer.setSize` → `controls.handleResize()`（`:2065` 注释 TrackballControls 不自己监听）。⚠ 弹窗只在打开时 setSize 一次，**无 window resize 监听** |
| 模型刷新 | `:2146,2806,3351,3076,3133,3136,1693,2482,2730` | `loadSamples()` 的 9 个触发点；`:2909-2957 loadTaskHistory()`；`:2967 loadMcpStatus()`；`:2854-2874 openQcForSample()`；`:2793-2824 startTaskPolling` / `:2786 stopTaskPolling` |
| 产物路径 | `APP:1014,834`；`service.py:112-116,398,409`；`planner.py:105-119,395-401`；`store.py:85`；`APP:274-279`；`upload.py:80`；`io/audit.py:16` | 单牙 GLB/STL、manifest.json、`output/<base>_v431_<stamp>`、计划快照 `output/agent/plans/<plan_id>.json`、运行库 `output/agent/agent_context.db`、上传目录、审计日志 `output/_agent/audit.jsonl` |
| 切换病例清理 | `:3405-3436 loadSampleTeeth()`、`:3575 clearModel()`、`:1975 resetView()` | 覆盖 `currentSampleName` → fetch → 覆写 `serverTeethData` → 重渲染 → `loadAllTeeth()` → `clearModel()`。⚠ 失败分支 `:3418-3422` **不清理旧模型**；**未清理** `currentServerToothIndex`、弹窗、`taskPollers`(`:2207`)；增强模式 `:3886-3889` 把 `glb_url` 覆写为 `null` → `:3951` 拼非法 URL |
| CDN 依赖 | 见第 1 行 | 仅 unpkg r160；离线不可用 |

**主调用链**：
```
connectServer():2119 → loadSamples():3369 → /api/samples:3379
  → (点击病例:3391) loadSampleTeeth():3405 → /api/teeth:3415
     → renderServerTeethList():3439 → loadAllTeeth():3569
        → clearModel():1943 → GLTFLoader:3589 → MeshStandardMaterial:3614
           → scene.add(group):3647 → resetView():1975
  → (点击牙齿:3459) openToothModal():3901 → modalScene/Camera/Renderer/Controls
     → GLTFLoader:3948 → animateModal():3986
任务完成:2806 / 分割完成:3351 / 聊天:3076,3133 → loadSamples()
本地文件:4283,:4480 → loadLocalMesh():4172 → clearModel():4234
```

## 二、既有授权改动记录（如实登记，本批次不得再改）

| 位置 | 内容 |
|---|---|
| `:1347` | `<!-- V5 新版本入口（用户授权 2026-11-06：仅新增此按钮，其余逻辑零改动） -->` |
| `:1348-1356` | `<a id="v5-switch-btn" href="/v5/pages/workbench.html" …>✦ 使用新版本</a>`（`:1355` 为文字） |
| `:1357-1369` | 独立 IIFE，`mouseenter`/`mouseleave` 仅操作自身 style |
| `:1370` | 结束注释 |

**判定**：纯静态 `<a>` + 独立 IIFE，位于 `<body>` 开头、`#sidebar`(`:1373`) 之前，与 `:1795+` Three.js module **无任何变量/函数耦合**。`a0/A0_http_api_design.md:4`、`a1u3_contracts/A1U3_task_service_contract.md:83` 声明的「零改动约束」被这一次**显式用户授权**打破，属已登记例外，非违规。本次审计未对该文件做任何修改。

## 三、独立共享模块提取方案（每项提取前必须先有行为测试）

> **前提风险**：当前仓库**无前端测试框架、无 pytest、无浏览器 e2e 入 CI**（`a0/A0_integration_test_plan.md:16-29` 的 A 套件为计划态）。提取前需先建立：① HTML 静态契约断言（importmap 版本/函数与变量清单/API 字符串清单）；② Three.js mock 的 headless 单测（stub WebGLRenderer/Scene/Loader）；③ 关键视口截图 golden 对比；④ CDN 离线回退测试；⑤ 病例切换前后 `renderer.info.memory` 资源计数回归。

| 模块 | 当前位置 | 拟抽取职责 | 提取前必须具备的行为测试 |
|---|---|---|---|
| Scene Manager | `:1803-1805,1866-1897,3921,3929-3934` | scene/背景/灯光工厂、主视口与弹窗共用、`add/remove/clear` | 主/弹窗灯光数量·类型·颜色·强度·位置逐项快照；`scene.background` 色值；`clearModel()` 前后 `scene.children` 精确差集；地面板已移除；Group 子节点清理完整性 |
| Camera Controller | `:1823-1830,1975-2002,3922,3976-3978` | 相机创建、`resetView()` Box3→fov→distance×1.5、`camera.up` 掰正 | 多次 `resetView()` 幂等；翻滚后 `up` 回 `(0,1,0)`；不同包围盒 distance 数值表；`controls.target.copy(center)` 一致性 |
| Renderer | `:1808-1820,2026-2033,3923-3926,3916,4002` | 主/弹窗 renderer 工厂、pixelRatio、toneMapping、截图、统一 dispose | `preserveDrawingBuffer` 对截图影响；`min(dpr,2)` 边界；主 renderer 无 dispose 是否有意；弹窗重复 open 不泄漏 DOM canvas；两 renderer 并存时 WebGL context 数 |
| Model Loader | `:3487-3497,3589-3604,3948-3952,4196,4207,4134-4169,4172-4213,4110-4128` | 统一 `load(urlOrFile)→Object3D`、4 格式分派、法线补全、错误/超时 | OBJ `v`/`f`（三角扇、负索引 UNKNOWN）参考几何一致；PLY 顶点色保留；STL/PLY `parse` vs `load`；缺法线补全；非法扩展名文案；`glb_url:null` 失败行为；加载失败时 watermark 复位与旧模型保留 |
| Material Manager | `:3549-3566,3614-3619,3961-3964,4221-4227,3835-3840,4381-4384,4409-4411,4436-4439,2004-2015` | 颜色表、16 色取模、材质工厂、dispose 归属 | 16 色逐值快照；`(fdi_id-1)%16` vs `index%16` 两套取模差异；`toggleWireframe` 对单/数组材质；`vertexColors` 与 `color` 互斥；半透明渲染顺序；Group 子 Mesh 材质 dispose 覆盖 |
| Selection Manager | `:3459,3468-3546,3471,3478-3480,3901-3994,3440-3464,3657-3667,3872-3883,4019-4020,2103` | 选中索引、DOM `.active`、图例、弹窗开关、选择态与下载联动 | 点击 index → 索引/高亮/弹窗标题一致；切换病例是否重置选中态；`loadServerTooth` 死代码确认可删；背景点击/ESC 关闭；增强模式降级 |
| Viewer Lifecycle | `:1943-1970,2071-2080,3986-3993,4002,2107-2153,3369-3436,2207` | 初始化/销毁/切换病例/主循环与弹窗循环、dispose 全链路 | 病例切换前后 `scene.children` 与 `renderer.info.memory` 零增长（当前泄漏）；弹窗开关 N 次 WebGL context 数；主循环可停止性；`currentServerToothIndex`/`taskPollers`/弹窗清理契约；`window.__auxView` 点云清理 |
| Resize Handler | `:2058-2066,3924,3944,869-873` | 统一 resize 订阅、aspect、setSize、handleResize、弹窗 resize | `w<=0\|\|h<=0` 早退；容器尺寸来源；折叠侧栏(`:2035-2037`)后是否触发；弹窗打开中 resize 的当前缺失行为；`handleResize()` 必需性 |

**建议提取顺序**：Material Manager → Camera Controller → Resize Handler → Renderer → Scene Manager → Model Loader → Viewer Lifecycle → Selection Manager（先无状态、后生命周期、最后交互）。
**硬约束**：每一步必须保持 `:1795` module 内全局符号名不变（`scene`/`renderer`/`camera`/`controls`/`currentMesh`/`clearModel`/`resetView` 等被 inline `onclick` 与 `window.*` 强依赖）。

## 四、未知项

1. 主 renderer/controls 无 dispose、主 animate 无 `cancelAnimationFrame` 是否因单页常驻有意为之 → UNKNOWN
2. `loadServerTooth` 是否为可删死代码（无运行时验证）→ UNKNOWN
3. `glb_url:null` 时 `loader.load(serverBase + null)` 是否有降级防护 → UNKNOWN
4. 手写 OBJ 解析器对负索引 / `vn` / `vt` / 非三角面的处理 → UNKNOWN
5. 弹窗打开期间窗口 resize 不自适应的实际影响范围 → UNKNOWN
6. 上述所有 dispose 缺口为静态代码结论，未做 GPU 资源计数实测 → UNKNOWN
