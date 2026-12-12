# M1 三维医学影像工作区迁移报告

**项目编号**：RE0-V5-MIGRATION-MASTER-001 / Phase M1
**文档编号**：M1-FINAL
**编制日期**：2026-11-08
**执行分支**：`feature/v5-imaging-migration`（隔离 worktree `D:/RE.0_imaging_migration`）
**源码基线**：`83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**验收结论**：**M1 PASS（46/46 真实浏览器断言 + 12/12 单元断言，0 失败）**

> **状态声明**：本报告只宣布「三维医学影像工作区」迁移完成。
> **M1 完成 ≠ V4 医学影像能力迁移完成**：牙齿分割、单牙产物、QC、导出/下载、Artifact 登记、Agent 工具整合、前后端业务闭环分别属于 M2–M4，本阶段**一项都未迁移**。计划书 §16 的最终完成判定条件远未满足。

---

## 0. 用户 M1 追加要求的逐条落实

| # | 要求 | 落实证据 |
|---|---|---|
| 1 | 8 项 P0 保持 `BLOCKED_BY_AUTHORIZATION`，不改 Executor / Tool Registry / 确认授权机制 / 下载接口 | `git diff --name-only 7ae4649 -- src/server/ src/agent/ src/inference/ scripts/ run.py` → **空**；5 个保护文件 blob 哈希与 M0 记录逐字节一致。`migration_risk_register.md` §2 状态未改 |
| 2 | P0 未关闭期间不暴露服务到局域网/公网；必须启动则只用 `127.0.0.1` + 独立测试环境 | 测试服务 `m1_evidence/serve_test.py:104` `app.run(host="127.0.0.1", port=8099)`；**未启动 `run.py`、未改 `app.py` 监听地址**；E2E 全部 URL 为 `127.0.0.1`；审查确认无残留 LISTENING |
| 3 | 不访问生产数据库、真实病例、正式产物目录 | 测试服务只服务 `src/ui/v5/` 与 `m1_evidence/assets/`；资产无病例 ID 文件名；M1 代码中对 `output/`、`data/raw` 的引用**仅出现在说明性注释**；未连 SQLite / `tasks.jsonl` / `plans/` |
| 4 | 按序推进：设计决策 → 牙位图谱 → Three.js 本地化 → M-B01 → 交互 → 真实浏览器验收 | 见 §2 六步执行记录，每步有独立产出与证据 |
| 5 | 以真实模型加载与交互为验收标准，静态页面/依赖安装成功/Mock 不算 | 真实 WebGL 渲染 41006 三角形、canvas 20349 个非背景像素、5 对象屏幕投影包围盒；真实 CDP 鼠标事件改变 camera / target；显隐使三角形 41006→21524 |
| 6 | 自主实施/审查/修复，普通问题不反复请示 | 全部 7 次失败（F-06~F-13）自主修复并复验，本阶段未向用户提出任何技术审批请求 |
| 7 | 每项保留代码证据、测试证据、失败记录 | §2 六步表；`m1_evidence/failure_log.md` 13 条；`logs/` 8 轮日志；`screenshots/` 4 张；`e2e_all.json` 完整断言明细 |
| 8 | 完整报告，明确真实完成项 / 未完成项 / 剩余风险 | 本报告 §4 / §5 / §6 |

---

## 1. 基线与范围

| 项 | 值 |
|---|---|
| M0 结束提交 | `7ae4649` |
| M1 源码改动 | 仅 `src/ui/v5/**`（3 个文件修改 + 2 个新 JS 模块 + 6 个 three.js 本地文件 + PROVENANCE） |
| 后端改动 | **0** |
| 生产数据访问 | **0** |
| 新增大型依赖 | **0**（three.js 0.160.0 本地化，与 V4 同版本；无 npm / 构建链） |
| 阶段编号 | 沿用本计划书 M0–M5；旧文档 `M2` 编号冲突的处理见 `migration_execution_plan.md` §1 |

---

## 2. 按既定顺序的六步执行记录

### 步骤 1 · 设计决策

| 类别 | 证据 |
|---|---|
| 代码/文档 | `m1_design_decisions.md`（M1-D01）：六项冲突 D-1~D-6 裁定、三维能力归属表、依赖交付方案、`re0.viewport.manifest/v1` 数据契约、13 条验收标准、5 条外部资产获取失败 |
| 关键裁定 | M1 **不引入新任务状态通道**（D-1）、**不读写计划数据**（D-2）、**不新增上传/分割入口、不碰后端**（D-4/D-5）、V4 查看器冻结只读参考而 V5 以 `viewport_core.js` 模块化承载（D-6） |
| 诚实边界 | 因 B-3 禁止访问真实病例与正式产物，M1 **未使用真实牙颌模型**；FDI 与单牙产物形态验证明确留 M2 |

### 步骤 2 · 牙位图谱假数据处理

| 类别 | 证据 |
|---|---|
| 代码 | 新增 `src/ui/v5/js/teeth_map.js`（纯函数 `toothCells` / `countByState`）；`workbench.html` 的 `renderTeeth()` 改为数据驱动 + 新增 `.t-empty` 样式 + 面板标注改为「无病例数据时为空态」 |
| 修复前 | `renderTeeth()` 无条件把 **14 个**牙位标 `t-detected`（实测纠正旧审计「12 颗」的表述，见 §7） |
| 修复后 | 无真实数据时 `empty=14 / hidden=2 / detected=0`；仅当后端真实产物清单提供 FDI 时才可标 `detected`；暴露 `window.__v5_setTeethFromArtifacts` 供 M2 调用，M1 不调用 |
| 测试 | `m1_evidence/test_teeth_map.mjs` → **12/12 PASS**（`logs/step2_teeth_map_final.log`） |
| 失败记录 | F-06（首轮 4/12 失败，计数 API 契约）、F-13（注释数字） |

### 步骤 3 · Three.js 0.160.0 本地化

| 类别 | 证据 |
|---|---|
| 代码 | `src/ui/v5/vendor/three/`：`three.module.js`（1,272,972 B）+ `TrackballControls.js` + `GLTFLoader.js` / `STLLoader.js` / `OBJLoader.js` + `BufferGeometryUtils.js`，合计 1,460,013 B |
| 清单 | `PROVENANCE.md`：来源 URL、版本、大小、SHA-256、MIT 许可、依赖闭包核查 |
| 依赖闭包 | `grep` 相对 import 唯一命中 GLTFLoader → `../utils/BufferGeometryUtils.js`，已一并交付 |
| 交付方式 | importmap 指向 `/v5/vendor/three/`，复用现有 `/v5/<path>` 静态规则，**不新增后端路由、不引入构建链** |
| 测试 | E2E `N2` 本地模块 200（最终全量 30 次）、`N3` 零外网 CDN 请求 |

### 步骤 4 · M-B01 真实模型加载

| 类别 | 证据 |
|---|---|
| 代码 | `src/ui/v5/js/viewport_core.js`：`loadManifest` / `loadObjects` / `loadOne`（GLB/STL/OBJ 三 loader）、每对象独立状态、失败不报整体成功、`getObjectScreenBoxes` 可见性诊断、`dispose()` 完整释放 |
| 页面 | `src/ui/v5/pages/viewer.html` 由 11 行占位改为真实三维工作区（工具栏 / 对象列表 / 状态栏 / 错误区 / 截图） |
| 数据契约 | 前端**不拼路径**，URL 全部来自后端 manifest；`fdi` 恒 `null`，不伪造牙位 |
| 测试资产 | `m1_evidence/make_test_assets.py` + `assets/`：静态公开真实模型 Nefertiti / LeePerrySmith、隔离生成 `test_tooth.glb` / `test_mesh.stl` / `test_mesh.obj`；3 个骨骼动画公开 GLB 保留作兼容样本 |
| 测试 | `--phase=load` **18/18 PASS**：5 对象加载、41006 三角形、20349 非背景像素、5 对象投影面积 2589~10722、失败注入 `phase=partial`、刷新重新真实加载、零 JS 异常 |
| 失败记录 | F-07 / F-08 / F-09 / F-10 / F-11（含「断言通过但视觉不可见」的截图证据与修复） |

### 步骤 5 · 三维交互迁移 + 工作台集成

| 类别 | 证据 |
|---|---|
| 代码 | `viewport_core.js` 交互 API：`resetView` / `setWireframe` / `setAutoRotate`(9°/s，与 V4 一致) / `screenshot` / `selectObject` / `setObjectVisible` / `focusObject` / `dispose`；TrackballControls 旋转缩放平移 |
| 工作台 | `workbench.html` 视口占位（SVG 立方体 + emoji 图标 + "待接入"）替换为真实 WebGL 容器；11 个装饰图标改为 **8 个真实绑定按钮**；缩略图 3 处改为明确空态文字；`v5-mock-banner` 更新为如实说明；`index.html` 三维工作区入口改为可点击 |
| 回归保护 | 保留 V5 原有对话链路（W13/W14/W15 验证） |
| 测试 | `--phase=interaction` **17/17 PASS**；`--phase=workbench` 最终随 all 全通过 |
| 失败记录 | F-12（空态角标文案） |

### 步骤 6 · 真实浏览器验收

| 项 | 内容 |
|---|---|
| 方式 | Chrome 157 headless + CDP over WebSocket（Node 22 内置，未装 playwright/selenium）；真实 `Input.dispatchMouseEvent` 输入 |
| 环境 | `127.0.0.1:8099` 独立 Flask 测试服务 + 独立 Chrome profile；业务 API 以 501 + `ok:false` 明确降级，不伪造 |
| 最终结果 | `--phase=all` → **`RESULT pass=46 fail=0`，`EXIT=0`**；`consoleErrors=0`；`netFailures=1`（仅故意注入的 `DOES_NOT_EXIST.glb`）；`expectedApiStubs=4` |
| 日志 | `logs/e2e_all_console.log` / `e2e_all.log` / `e2e_all.json` |
| 截图 | `screenshots/m1_load_ready.png`、`m1_load_partial_failure.png`、`m1_interaction_wireframe.png`、`m1_interaction_final.png`、`m1_workbench_viewport.png` |
| 关键数值 | 相机旋转 delta 38.59；缩放 19.32→11.66；平移 target delta 6.69；显隐 41006→21524；截图 PNG 70,958 字符；dispose 后 canvas 移除 |

---

## 3. 对照计划书 §6.5 的 M1 验收逐条判定

| # | 验收项 | 判定 | 证据 |
|---|---|---|---|
| 1 | 可以加载真实模型 | ✅ PASS | L1–L4b、L6b；5 对象 / 41006 三角形 |
| 2 | 可以旋转、缩放、平移 | ✅ PASS | I1 / I2 / I3（真实 CDP 鼠标事件） |
| 3 | 可以重置视角 | ✅ PASS | I4 |
| 4 | 可以显示多个独立对象 | ✅ PASS | I5、L6b 五个独立投影包围盒 |
| 5 | 可以选择对象 | ✅ PASS | I6 / I6b / W11；列表选择（**V4 真实形态**） |
| 6 | 可以切换显示状态 | ✅ PASS | I7（新建能力，非 V4 迁移，见 §4 注） |
| 7 | 可以处理加载失败 | ✅ PASS | L10 / L11；整体 `partial` 不报 `ready` |
| 8 | 刷新后不出现虚假成功状态 | ✅ PASS | L12 / W1 / W2；空态与 `no-store` |
| 9 | 不存在只有静态 UI 没有真实模型数据 | ✅ PASS | L8 / W8 / W9；零 CDN 请求 |
| 10 | 模型颜色和材质 | ✅ PASS | I8 线框、I6 选中 emissive、每对象分色 |
| 11 | 选中对象状态反馈 | ✅ PASS | I6b、W11 |
| 12 | 场景与当前任务关联 | ❌ **未完成**（M4） | D-1/D-2 裁定 M1 不读写任务状态，见 §5 |
| 13 | 大模型加载性能 | ⚠️ **NOT_VERIFIED** | 无 >50 万面样本、无基准；不承诺 |

**M1 判定：PASS（11 项通过 / 1 项按设计后置 / 1 项未验证）。** 计划书 §6.5 的 12、13 两项未在本阶段声称完成。

> **能力性质标注**：「单牙显隐」「视口内 3D 射线拾取」「LOD」在 V4 **不存在**（M0-D01 §3.1）。本阶段实现的列表选择 + 显隐属**新建/适配**，不是 V4 迁移；3D 拾取与 LOD 明确排除，不计入迁移完成率。

---

## 4. 真实完成项（可复核）

| # | 完成项 | 代码证据 | 测试证据 |
|---|---|---|---|
| 1 | V4 路由/前端/推理链完全未改，V5 后端零改动 | `git diff` 审查 | §7 保护哈希 |
| 2 | three.js 0.160.0 完全本地化、离线可用 | `vendor/three/**` + `PROVENANCE.md` | N2 / N3 |
| 3 | GLB / STL / OBJ 三种格式真实解析 | `viewport_core.js` `loadOne()` | L3 / L4 / L4b |
| 4 | 多对象独立管理、分色、选择、显隐、聚焦 | 同上 `objects Map` / `selectObject` 等 | I5–I7 / I11 |
| 5 | 旋转 / 缩放 / 平移 / 重置 / 线框 / 自动旋转 / 截图 | 同上交互 API + `viewer.html` 工具栏 | I1–I4 / I8–I10 |
| 6 | 加载失败逐对象反馈，整体不伪造成功 | `phase = failed===0 ? 'ready' : (loaded>0?'partial':'error')` | L10 / L11 |
| 7 | 完整资源释放（geometry / material / texture / renderer / controls） | `dispose()` | I12 |
| 8 | 牙位图谱假数据彻底修复 | `teeth_map.js` + `renderTeeth()` | T1–T12 / W2 / W6 |
| 9 | 工作台视口占位 → 真实 WebGL + 8 个真实按钮 | `workbench.html` | W4–W12 |
| 10 | 产品入口可进入三维工作区 | `index.html` | 静态审查 |
| 11 | 原有 V5 对话链路无回归 | 保留原 module | W13 / W14 / W15 |
| 12 | 隔离环境仅 127.0.0.1、无生产数据 | `serve_test.py` | §7 审查 |
| 13 | 全部失败记录与修复闭环 | `failure_log.md` F-06~F-13 | 8 轮日志 |

---

## 5. 未完成项（明确列出，不冒充完成）

| # | 未完成项 | 原因 / 归属 |
|---|---|---|
| U-01 | **牙齿分割、单牙产物、QC、导出/下载、Artifact 登记** | 属 M2，本阶段未迁移任何一项；**V4 医学影像业务能力尚未进入 V5** |
| U-02 | **真实牙颌 / 单牙模型加载与 FDI 编号语义验证** | B-3 禁止访问真实病例与正式产物；M1 验收样本为公开非患者模型 + 隔离生成网格。M2 用隔离测试样本补验 |
| U-03 | 产品入口由后端注入 `RE0_VIEWPORT_MANIFEST` | 当前 `/v5/pages/viewer.html` 无数据源时显示**真实空视口 + 明确提示**，不伪造。需 M2/M4 接后端产物 URL |
| U-04 | `output/<path>` 真实产物 URL 接入 | 待 Artifact 服务（M2） |
| U-05 | 场景与 Task / Artifact 联动、刷新恢复任务与产物 | D-1/D-2 裁定后置到 M4 |
| U-06 | 3D 射线拾取、LOD / 分块加载 | V4 不存在，属新建；M1 不立项 |
| U-07 | >50 万面大模型性能基准 | 无样本、无基准，`NOT_VERIFIED` |
| U-08 | 8 项 P0 安全漏洞 | `BLOCKED_BY_AUTHORIZATION`，等待单独授权 |
| U-09 | 44 项待裁定决策、21 个实施 Step | 归 M1/M2/M3 门禁，本阶段零执行 |
| U-10 | 非 Chrome 浏览器、SSE 长任务、V5 业务 API 端到端闭环 | 测试服务以 501 stub 明确不提供业务 API；属 M4/M5 |
| U-11 | 对抗审查中的独立子 Agent | 平台本轮未启用独立审查子 Agent，**不声称存在**；采用独立清单 + 重读源码 + 重跑测试完成第二轮审查 |

---

## 6. 剩余风险登记

| # | 风险 | 级别 | 状态 / 处置 |
|---|---|---|---|
| R-01 | 8 项 P0 安全漏洞（任意文件读写、确认绕过等） | **P0** | `BLOCKED_BY_AUTHORIZATION`，M2 硬阻断，需单独授权 |
| R-02 | M1 未验证真实牙颌几何形态与 FDI 语义 | P1 | U-02，M2 补验；当前**不声称医学几何正确** |
| R-03 | 产品侧 manifest 注入点尚未实现，入口当前为空视口 | P1 | U-03，M2/M4 |
| R-04 | 三维视口大模型内存与资源释放仅在小样本验证 | P2 | U-07；`dispose()` 已实现并通过 I12 |
| R-05 | three.js 本地文件 1.39 MiB 固定 0.160.0，升级需回归 | P3 | `PROVENANCE.md` 已记录哈希 |
| R-06 | 前端 manifest 契约 `re0.viewport.manifest/v1` 尚未与后端实现对齐 | P1 | M2 设计前置 |
| R-07 | 服务零认证（V4/V5 既有），P0 未关闭期间严禁非 loopback 暴露 | P1 | 本阶段遵守 B-2；测试服务已关闭、无残留监听 |
| R-08 | 静态审计文档 `RUNTIME_CONFIRMED = 0` 的历史结论仍未被运行时验证 | P1 | M2/M5 补证 |
| R-09 | 测试样本中的隔离生成网格是合成几何 | P2 | 已如实标注；与「Mock 成功状态」性质不同，真实 loader 解析 + WebGL 渲染 |

**P0 未关闭，因此本阶段不得进入 M2 的下载/确认/Executor 相关实施。**

---

## 7. 对抗式审查结论（双角色）

**Implementation Reviewer**：完成 6 步实现、8 轮 E2E、12 项单测、13 条失败记录与自主修复。

**Adversarial Reviewer**（本轮以独立审查清单 + 重读源码 + 重跑测试执行，**未使用独立子 Agent，不声称存在**）：

| 审查项 | 结果 |
|---|---|
| 是否越界修改 Executor / Registry / 下载接口 / 后端 / 推理链 | **否**，`git diff --name-only 7ae4649 -- src/server/ src/agent/ src/inference/ scripts/ run.py` 为空 |
| 5 个保护文件 blob 哈希是否与 M0 记录一致 | **是**（`predictor.py 1ec2367…`、`teeth_viewer_web.html c3df9d7…` 等逐项一致） |
| 是否残留 `0.0.0.0` 监听 / 服务进程 | **否**，仅 `127.0.0.1:8099`；`netstat` 无残留 LISTENING |
| 测试资产是否含病例 ID / 生产产物路径引用 | **否**，仅注释性说明；资产文件名无病例 ID |
| 是否存在「断言通过但视觉不可见」 | **曾存在（F-09/F-11）**，已通过截图审查发现并修复，新增 L6b 屏幕投影断言防回归 |
| 是否存在静态占位冒充 / 假成功 | **否**，L8 / W8 / W1 / W2 / L10 逐项验证 |
| 是否破坏 V5 原有功能 | **否**，补 W13/W14/W15 回归断言并通过 |
| 文档与代码是否一致 | 发现 F-13 注释数字错误，已修；单测复验 12/12 |
| 主仓是否被动过 | **否**，`main` HEAD 仍 `83c2897`，`git diff -- src/` 为空 |
| 失败日志是否被删除 / 断言是否被降低 | **否**，8 轮日志全保留，F-06~F-13 逐条留痕 |

**审查结论**：未发现 P0/P1 级遗漏或虚假成功；发现并修复 1 处文档不一致（F-13），补充 3 条回归断言后重跑全量 46/46 通过。

---

## 8. 复现命令

```bash
cd D:/RE.0_imaging_migration

# 单元：牙位图谱
node docs/migration/v4_to_v5/m1_evidence/test_teeth_map.mjs

# 资产再生成（可选）
D:/RE.0/.venv/Scripts/python.exe docs/migration/v4_to_v5/m1_evidence/make_test_assets.py

# 真实浏览器全量验收（自动启动/关闭 127.0.0.1 测试服务与 Chrome）
node docs/migration/v4_to_v5/m1_evidence/e2e_m1.mjs --phase=all

# 保护边界复核
git diff --name-only 7ae4649 -- src/server/ src/agent/ src/inference/ scripts/ run.py
git ls-tree -r HEAD --format='%(objectname) %(path)' -- src/inference/predictor.py src/ui/teeth_viewer_web.html
```

---

## 9. 结论

M1 按用户给定顺序完成，**以真实模型加载、真实 WebGL 渲染、真实鼠标交互为验收依据，46/46 浏览器断言 + 12/12 单元断言全通过，0 失败**，全部失败记录保留并自主修复。P0 8 项维持 `BLOCKED_BY_AUTHORIZATION`，未越界修改任何保护文件，服务仅绑定 `127.0.0.1`，未访问生产数据。

**M1 完成只代表三维工作区可用；V4 医学影像业务能力（分割、产物、QC、导出）尚未迁移，项目整体远未达到计划书 §16 的完成判定。**

**下一阶段准入**：M2 需先取得 P0 越界变更的单独授权（或用户明确指定解耦路径），并完成独立测试库/输出目录/样本/端口的隔离证明。
