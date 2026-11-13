# M1 设计决策记录

**项目编号**：RE0-V5-MIGRATION-MASTER-001 / Phase M1
**文档编号**：M1-D01
**编制日期**：2026-11-08
**基线**：`feature/v5-imaging-migration` @ `f61c422` / `7ae4649` → 本阶段从 `83c2897` 源码基线适配
**决策依据**：`migration_execution_plan.md` §4、M0-D03 §5、用户 2026-11-08 M1 执行要求
**性质**：**设计决策，非实现声明**。后续代码与验收报告须逐条回指本文件。

---

## 0. 本阶段授权边界（用户 2026-11-08 追加要求，优先级最高）

| # | 约束 | 落实方式 |
|---|---|---|
| B-1 | 8 项 P0 保持 `BLOCKED_BY_AUTHORIZATION`；不得改 Executor、Tool Registry、确认授权机制、**下载接口** | M1 不修改任何 `src/server/*.py`、`src/agent/tools/*.py`、`src/agent/v5/executor_v5.py`；不新增下载路由 |
| B-2 | P0 未关闭期间不得把 V5 服务暴露到局域网/公网；必须启动则只用 `127.0.0.1` + 独立测试环境 | 验收服务为**独立测试脚本**，显式 `host="127.0.0.1"`，独立端口；不启动 `run.py`，不改 `app.py` 监听地址 |
| B-3 | 不得访问生产数据库、真实病例、正式产物目录 | 不读 `output/`、不读 `data/raw/`、不读带病例 ID 的网格、不连 SQLite；测试资产为公开示例模型 + 隔离目录内生成的测试网格 |
| B-4 | 按序推进：设计决策 → 牙位图谱 → Three.js 本地化 → M-B01 → 交互 → 真实浏览器验收 | 本文件为第 1 步；每步留代码/测试/失败记录于 `m1_evidence/` |
| B-5 | 以真实模型加载与交互为验收标准；静态页面、依赖安装成功、Mock 数据不算完成 | 浏览器内真实 WebGL 渲染 + `renderer.info.render.triangles > 0` + 像素非空白 + 交互前后相机矩阵变化 |
| B-6 | 自主实施 / 审查 / 修复，普通问题不反复请示 | 本阶段不再就普通技术问题提问 |
| B-7 | 每项功能保留代码证据、测试证据、失败记录 | `m1_evidence/` 保存命令、日志、截图、失败条目 |
| B-8 | M1 完成提交完整报告，明确真实完成项 / 未完成项 / 剩余风险 | `imaging_workspace_migration.md` |

> **M0 完成 ≠ M1 完成 ≠ V4 医学影像能力迁移完成。** 本阶段只交付「三维工作区」能力，分割/产物/QC/下载仍属 M2。

---

## 1. 六项冲突裁定（M0-D03 §5 遗留）

| # | 冲突 | **M1 裁定** | 理由 / 落实 |
|---|---|---|---|
| **D-1** | 双状态通道（V4 SSE vs V5 2000ms 轮询） | **M1 不引入任何新的任务状态通道**。视口状态由 `viewport_core.js` 本地管理（对象/相机/加载态），不读写任务状态、不新增 SSE、不新增轮询。统一通道问题留 **M4**，届时按单一通道裁定 | M1 是纯前端三维能力，不涉及任务状态；此时引入第二套通道会制造新的双事实源 |
| **D-2** | 双计划事实源（内存 `context.current_plan` vs DB `tasks.plan`） | **M1 不读写计划数据**。仍以 `tasks.plan` 为唯一事实源（沿用 M0 建议），M4 接入任务联动时遵守；M1 视口对象清单的**唯一来源是后端 manifest**，不落库 | 避免视口自建第三套事实源 |
| **D-3** | 双病例概念 | **沿用 `output/<dir>` 即病例**（已由计划书 §2.3 排除患者档案而确定）。M1 不引入 patient 实体、不读病例目录 | 已裁定，无需再议 |
| **D-4** | 双上传通道 / V5 上传无网格校验 | **M1 不新增上传通道、不修改 `/api/v5/files`、不碰 `not_validated`**。该缺口归 M2（P1-09） | 属后端改动且邻接 P0 区域，M1 不动后端 |
| **D-5** | 双分割入口 | **M1 不新增分割入口、不调用 `predict_single`、不修改 `src/inference/predictor.py`** | §12.3 保护；M1 只加载既有文件 |
| **D-6** | 双前端（V4 4503 行单文件 vs V5 502 行工作台） | **功能归属表见 §2**：V4 查看器保持冻结只读参考；V5 `viewer.html` 建成真实三维工作区页；`workbench.html` 视口区复用同一 `viewport_core.js` 模块。**不整文件覆盖、不复制 V4 单文件** | 计划书 §6.4 明令禁止覆盖 |

**裁定原则**：M1 是「前端三维能力迁移」，凡涉及后端、任务、产物、授权、下载的决策一律**后置**，不在本阶段打开新的架构面。

---

## 2. 三维能力归属表（D-6 展开）

| V4 能力 | V4 源码 | V5 承载模块 | M1 处置 |
|---|---|---|---|
| Scene / Camera / Renderer / 灯光 | `teeth_viewer_web.html:1798-1835` | `src/ui/v5/js/viewport_core.js` | 迁移重建（模块化） |
| `TrackballControls` | 同上 `:1837` | 同上 | 迁移，固定 0.160.0 |
| GLB 加载 `GLTFLoader` | 同上 `:3487` / `:3589` / `:3948` | 同上 | **迁移（M-B01 总闸）** |
| STL 加载 `STLLoader` | 同上 `:4207` | 同上 | 迁移 |
| OBJ 加载（本地预览 `parseObjText`） | 同上 | 同上（改用 `OBJLoader`） | 适配 |
| 牙齿实例分色 `vertexColors` | 同上 | 同上（per-object material） | 迁移 |
| 单牙聚焦（独立 renderer 弹窗） | `openToothModal` `:3901` | 同上 `focusObject()`（单 renderer 内聚焦） | **适配**：不建第二个 WebGLRenderer，避免资源泄漏 |
| 旋转 / 缩放 / 平移 | `TrackballControls` | 同上 | 迁移 |
| 视角重置 `Box3` | `resetView` | 同上 `resetView()` | 迁移 |
| 自动旋转 9°/s | `toggleAutoRotate` | 同上 `setAutoRotate()` | 迁移（TrackballControls 无 autoRotate，自行驱动） |
| 线框 | `toggleWireframe` | 同上 `setWireframe()` | 迁移 |
| 截图 | `exportScreenshot` | 同上 `screenshot()` | 迁移 |
| 资源释放 | `clearModel()`（不完整） | 同上 `dispose()`（**补强**：geometry/material/texture/controls/renderer 全释放） | 迁移 + 修复 |
| 加载失败反馈 | V4 无 | 同上 `onState` + 错误区 | **新增**（计划书 §6.2 第 12 项要求） |
| 对象选择 / 显隐 / 选中反馈 | V4 仅侧栏列表点选；无 3D 拾取、无显隐 | 同上 `selectObject` / `setObjectVisible` + 对象列表 UI | **列表选择属迁移；显隐属新建**（V4 不存在，须标注） |
| 3D 射线拾取 / LOD | V4 不存在 | 不实现 | **排除**（新建项，M1 不立项） |
| FDI 编号 / 单牙产物语义 | V4 `tooth_<FDI>.glb` | manifest `fdi` 可选字段，UI 可显示 | **M1 不伪造**：无真实产物时不显示 FDI；M2 接入真实单牙产物后启用 |

**明确不做的**：改 V4 查看器、改后端路由、接 `output/` 正式产物、接任务/Agent、3D 拾取、LOD、真实病例数据。

---

## 3. 依赖交付方案（Three.js 本地化）

| 项 | 决策 |
|---|---|
| 版本 | **固定 `0.160.0`**，与 V4 一致（见 V4 `importmap` `:1789-1790`） |
| 交付方式 | ES module 本地文件，放入 `src/ui/v5/vendor/three/`；由 V5 现有 `/v5/<path:filename>` 静态规则提供，**不新增后端路由** |
| importmap | `"three": "/v5/vendor/three/three.module.js"`，`"three/addons/": "/v5/vendor/three/addons/"` |
| 文件闭包 | `three.module.js` + `addons/controls/TrackballControls.js` + `addons/loaders/{GLTFLoader,STLLoader,OBJLoader}.js` + `addons/utils/BufferGeometryUtils.js`（GLTFLoader 唯一相对依赖，已实测 grep 确认） |
| 构建链 | **不引入** npm / webpack / vite；浏览器原生 importmap |
| 完整性 | `PROVENANCE.md` 记录来源 URL、版本、文件大小、SHA-256、许可（MIT） |
| 离线 | 全部本地，零外网运行时依赖 |

---

## 4. 数据契约：`re0.viewport.manifest/v1`

**核心原则（沿用 `viewer.html` 原注释「前端不拼路径」）**：视口模块只接受**完整 URL**，不自行拼接任何目录、不猜测文件名、不访问 `/output/`。

```json
{
  "schema": "re0.viewport.manifest/v1",
  "source": "m1-isolated-test-assets",
  "objects": [
    { "id": "...", "name": "...", "url": "/test-assets/...", "format": "glb|stl|obj", "color": "#hex", "fdi": null }
  ]
}
```

| 字段 | 语义 |
|---|---|
| `id` | 对象唯一标识（显隐/选择/聚焦的操作键） |
| `url` | **后端给定的完整 URL**，前端原样 fetch |
| `format` | 决定使用 GLTFLoader / STLLoader / OBJLoader |
| `fdi` | 可选；M1 恒为 `null`，M2 接真实单牙产物时才填，**不得伪造** |
| 加载状态 | 每对象独立 `pending / loaded / error`；任一失败不影响其他对象，且**整体不得报成功** |

M2 只需把 `url` 换成后端签发的产物 URL，前端零改动 —— 这是 M1 为业务闭环预留的唯一接口。

---

## 5. 测试样本与隔离环境（B-2 / B-3）

| 项 | 规格 |
|---|---|
| 服务 | 独立脚本 `m1_evidence/serve_test.py`，Flask，`app.run(host="127.0.0.1", port=8099, debug=False)`；**不启动 `run.py`，不改 `app.py`** |
| 服务范围 | 仅 `/v5/<path>` → `src/ui/v5/`，`/test-assets/<path>` → `m1_evidence/assets/`；其余 404 |
| 数据 | 不连 SQLite、不读 `output/`、不读 `tasks.jsonl`、不读 `plans/`、不读 `data/raw/` |
| GLB 样本 | three.js 官方公开示例 `Flamingo.glb`(77 KB) / `Horse.glb`(182 KB) / `Parrot.glb`(97 KB)，**非患者、非产物** |
| STL / OBJ 样本 | `make_test_assets.py` 用 trimesh 在隔离目录内生成的**真实三角网格**（STL 1280 面 / OBJ 1536 面），有真实顶点与法线 |
| manifest | `assets/manifest.json`，5 个对象（3 GLB + 1 STL + 1 OBJ） |
| 浏览器 | 本机 Chrome headless + CDP（Node 22 内置 WebSocket），独立 profile 临时目录 |
| 端口检查 | 启动前确认 8099 空闲；启动后仅监听 `127.0.0.1` |

**关于「真实模型」的定义与诚实边界**：
- 本阶段验收的是**三维工作区的加载与交互能力**：真实网格文件 → 真实 GLTF/STL/OBJ 解析 → 真实 WebGL 渲染 → 真实鼠标交互。**不是**静态页面、不是依赖安装成功、不是伪造成功状态。
- **限制（必须写进 M1 报告）**：因 B-3 禁止访问真实病例与正式产物，M1 **未使用真实牙颌/单牙模型**，因此「FDI 编号语义、单牙产物形态」的验证留到 M2。这一项列为 M1 未完成项，不得标为通过。

---

## 6. 验收标准（B-5，逐条可判定）

| # | 标准 | 判定方式（浏览器内真实执行） |
|---|---|---|
| A-1 | 真实模型加载 | 5 个对象全部 `loaded`；`renderer.info.render.triangles > 0`；canvas 存在非背景像素 |
| A-2 | 旋转 | 鼠标拖拽前后 `camera.position` / `quaternion` 变化 |
| A-3 | 缩放 | 滚轮前后相机到目标距离变化 |
| A-4 | 平移 | 右键/中键拖拽前后 `controls.target` 变化 |
| A-5 | 重置视角 | 调用后相机位置与初始包围盒视图一致 |
| A-6 | 多对象独立显示 | scene 中 5 个独立对象组，可单独枚举 |
| A-7 | 对象选择 + 状态反馈 | 选中后高亮材质变化 + 回调事件 + UI 反馈 |
| A-8 | 显隐切换 | `object.group.visible` 真实变化且渲染三角形数随之下降 |
| A-9 | 线框 / 自动旋转 / 截图 | 材质 `wireframe` 翻转；相机位置随时间自转；`screenshot()` 返回非空 PNG dataURL |
| A-10 | 加载失败反馈 | 注入不存在 URL → 该对象 `error`、错误区显示原因、**整体不报成功** |
| A-11 | 刷新无虚假成功 | 刷新后重新真实加载，状态由加载结果决定，不从缓存伪造 |
| A-12 | 无静态占位冒充 | 视口 DOM 中不再有 SVG 立方体 / emoji 工具栏 / "待接入" 文案作为功能替代 |
| A-13 | 资源释放 | `dispose()` 后 renderer 上下文释放、重复加载不累积 geometry |

**任何一条无真实浏览器证据 → 该项标 `NOT_VERIFIED` 或 `FAILED`，不得标 PASS。**

---

## 7. 实施顺序与证据要求（B-4 / B-7）

| 序 | 步骤 | 代码证据 | 测试证据 | 失败记录 |
|---|---|---|---|---|
| 1 | 设计决策 | 本文件 | — | 外部模型源失败的 curl 记录（§8） |
| 2 | 牙位图谱假数据 | `workbench.html` diff | 单元断言 + 浏览器 DOM 断言 | 失败条目登记 |
| 3 | Three.js 本地化 | `vendor/three/**`、`PROVENANCE.md` | 文件 SHA-256 + importmap 解析 + 浏览器无 404 | — |
| 4 | M-B01 模型加载 | `viewport_core.js` `loadManifest` | A-1 / A-10 | — |
| 5 | 三维交互迁移 | `viewport_core.js` 交互 API + UI | A-2~A-9 / A-13 | — |
| 6 | 真实浏览器验收 | `m1_evidence/e2e.mjs` | 日志 + 截图 + 断言表 | 每条失败单列 |
| 7 | M1 报告 | `imaging_workspace_migration.md` | 汇总 | 未完成项与剩余风险 |

---

## 8. 已记录的失败（不隐藏）

| # | 尝试 | 结果 | 处置 |
|---|---|---|---|
| F-01 | `raw.githubusercontent.com` 下载 Khronos glTF 样例 | `CONNECT tunnel failed, 502`（网络策略） | 改用 threejs.org 官方示例 |
| F-02 | `cdn.jsdelivr.net` gh 镜像 | `schannel handshake failed` | 放弃该源 |
| F-03 | `KhronosGroup/glTF-Sample-Models` Avocado / Duck | 下载失败 | 同上 |
| F-04 | `threejs.org/.../DamagedHelmet/glTF-Binary/DamagedHelmet.glb` | 404 / 失败 | 改用 Flamingo / Horse / Parrot（成功） |
| F-05 | 在 `three@0.160.0` npm 包内查找公开 `.glb` | 无模型资产 | 采用外部官方示例 + 隔离生成网格 |

---

**结论**：M1 的设计面已收口 —— 不碰后端、不碰 P0、不碰生产数据，只在 V5 前端以模块化方式迁移 V4 的成熟三维能力，用公开真实模型在 127.0.0.1 隔离环境完成浏览器验收。FDI 与真实牙颌模型验证明确留给 M2。
