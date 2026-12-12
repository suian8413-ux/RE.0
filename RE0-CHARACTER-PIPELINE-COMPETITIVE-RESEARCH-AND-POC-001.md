# RE0-CHARACTER-PIPELINE-COMPETITIVE-RESEARCH-AND-POC-001

**RE.0 角色智能构造、自动绑定与实时动画技术选型及自主验证报告**

- 执行日期：2026-11-13
- 执行方式：本地全程序化（无 GUI 交互），PSD2Live 走**无窗口 MCP 宿主**（`psd2live mcp`）
- 研究根目录：`D:\RE0_CHARACTER_RESEARCH\`
- 素材来源：`D:\未来医疗科技少女立绘 (1).png`（1024×1536）、`D:\医疗AI助手表情设定集.png`
- 冻结 11 层：`D:\RE.0\RE0_Layer_Experiment\layers\`（只读，全程未改动）

---

## 0. 裁定

**本任务裁定：PASS_WITH_WARNINGS**

理由：6 个候选组合中，4 个取得了**真实运行证据**（A 组 RuiC-2D 单图、D 组 11 层+PSD2Live+p2lrt 网页运行时、E 组 11 层+Cubism 资产导出、F 组无链路结论），2 个为**明确未实测**（B 组需 Photoshop、C 组需 Cubism Editor），全部按证据分级标记，未把未实测项写成 PASS。

**方案级裁定（分组合）**

| 组合 | 裁定 | 依据强度 |
|---|---|---|
| A. RuiC-2D 单图自动构造 | **FAIL** | 实机：默认去背景删掉 95.1% 主体；关去背景后画布带白底不透明；长发无独立层 |
| B. Live2D Material Separation + PSD2Live | **未评分（未实测）** | 仅文档核实；本机无 Photoshop，插件须登录下载 |
| C. Live2D Material Separation + Cubism | **未评分（未实测）** | 同上 + Cubism Editor 未安装 |
| D. 11 层现有素材 + PSD2Live（p2lrt/web） | **PARTIAL_PASS** | 实机全链路跑通，但**上游素材只覆盖头部**，身体/白大褂缺失，嘴部参数几乎无效 |
| E. 11 层现有素材 + Cubism | **PARTIAL_PASS（资产层）/ 未实测（编辑器层）** | moc3/cmo3 已真实导出；Cubism Editor 未安装，编辑器内打开未验证 |
| F. PSD2Live → Inochi2D 运行时 | **FAIL（链路不存在）** | p2lrt 与 Inochi2D `.inp` 无任何转换器；Creator 有 PSD 导入但需 GUI + D 编译器 |

**D 组 PARTIAL_PASS 的硬性扣分项（不隐藏）**
1. 11 层素材**不含身体**：躯干/白大褂/手臂完全缺失，渲染出 21 万 px 级透明洞（在白色查看器上会被误看成"白色块"，实测像素为棋盘格透明）。
2. `Brow_Left` / `Brow_Right` 为 0 像素空层：无网格（meshes 10/11），一旦被列入 `include_layer_ids` 直接令渲染失败 `Unknown included layer IDs`。
3. `ParamMouthOpenY=1` 仅改变 **24 px**，`ParamMouthForm=1` 改变 **0 px** —— 闭口单层嘴无法张嘴，与官方规范 `PSD_LAYER_SPEC.md`「闭口原图不能凭几何变形恢复不存在的口腔」完全一致。
4. `ParamBodyAngleZ=15` 使整个人物移出相机：`opaque=0`。

---

## 1. 环境清单（实测采集）

| 项 | 值 | 采集方式 |
|---|---|---|
| OS | Windows 11 家庭版 10.0.26200 x64 | 系统查询 |
| CPU | i7-14650HX（16 核） | WMI |
| RAM | 31.7 GB | WMI |
| GPU | NVIDIA RTX 5060 Laptop（AdapterRAM 报 4 GB）+ Intel UHD | WMI |
| 磁盘 | C: 56.5 GB 可用 / D: 455.1 GB 可用 | 文件系统 |
| Python | 3.13.18 | `python -V` |
| Node / npm | v22.23.2 / 10.9.8 | `node -v` |
| Git | 2.53.0 | `git --version` |
| 系统 Java | 11.0.32.1 | `java -version` |
| PSD2Live 打包 JRE | **21.0.11**，`MODULES=java.base java.datatransfer java.xml java.prefs java.desktop java.logging java.net.http jdk.crypto.ec jdk.unsupported` | `runtime/release` |
| 打包 JRE 的 `bin/java.exe` | **不存在**（jpackage 内嵌启动，无 java 命令行） | `Test-Path` 实测 |
| Photoshop | **未安装** | 注册表/程序目录 |
| Live2D Cubism Editor | **未安装** | 同上 |
| Inochi2D Creator | 已解压（未运行，见 §6.3） | 文件系统 |
| D 编译器（LDC2） | **未安装** | `Get-Command ldc2` |
| ffmpeg | **缺失** | `Get-Command ffmpeg` |

**GUI 通道状态（影响 B/C/E 实测）**：本轮 `computer_use_tool plane="cu"` 持续返回 `interaction_timeout Virtual desktop (PiP) is unavailable`，`cu.switch_desktop("main")` 同样失败。因此**所有桌面 GUI 应用无法被操作**。这直接决定：PSD2Live 改用无窗口 MCP；Inochi Creator / Cubism Editor 本轮无法实机。这是环境限制，不是产品缺陷。

---

## 2. 仓库与版本清单

| 项目 | 仓库 | 版本 / commit | 日期 | 本机状态 |
|---|---|---|---|---|
| PSD2Live | `github.com/tsunehimatoi/psd2live` | v3.6.7 = `bfadd8343774d5b6208146060c4fa175d84a0f4f` | 2026-10-24 | 源码 + 便携包已部署 |
| PSD2Live | 同上 | v3.7.1 = `cb4b2465d1a188eaa546f8a669d793e28e0c74e0` | 2026-11-11 | 仅源码，**未部署未实测** |
| Inochi2D SDK | `github.com/Inochi2D/inochi2d` | `0f6330f7c3c3de0645ecc7c54ba86a2fd65f134f` | 2026-11-10 | clone 审计 |
| Inochi Creator | `github.com/Inochi2D/inochi-creator` | `dba60811cff224f8cc9ce367b1d9291bfa5f7640`（latest release v0.8.6） | 2025-03-12 | 解压未运行 |
| Inochi Session | `github.com/Inochi2D/inochi-session` | `249f047720885d51f2ef48b6a520b075cf82e0bb` | 2025-11-08 | clone 审计 |
| RuiC-2D | `github.com/HRuiCcc/RuiC-2D` | `5f78bfb852154be71b4352fda6a3c2b759930597`，package `0.1.0` | 2026-11-09 | 独立副本运行中 |

**PSD2Live 部署事实**
- 便携包 `PSD2Live-3.6.7-win-x64-portable.zip`（97.1 MB）解压于 `02_psd2live\app\PSD2Live-3.6.7\`（266.2 MB）。
- 无窗口宿主实测启动成功，输出：
  ```
  endpoint http://127.0.0.1:23871/mcp
  token  <已脱敏>
  profile core
  store  C:\Users\<user>\psd2live-mcp
  capabilities view_sample_motion=yes
  ```
  `view_sample_motion=yes` 说明构建内**带 Cubism Core**，服务端具备真实求值能力。

---

## 3. License 对照表

| 组件 | 许可 | 对 RE.0 的实际含义 | 证据 |
|---|---|---|---|
| PSD2Live 应用、`umamo` 引擎、Cubism/PSD 导出目标 | **GPL-3.0** | 作为**内部生产工具**使用不构成分发，无传染；若把编辑器本身随产品分发则需开源 | `LICENSE` 首行 `GNU GENERAL PUBLIC LICENSE`；`README.md` §许可 |
| PSD2Live 中立 IR `format-model`、导出框架 `format-compile`、**其余导出目标**、**Rust 运行时 `runtime/`** | **MIT** | 可单独复用、可闭源、可商业随包分发 | `runtime/LICENSE` = `MIT License, Copyright (c) 2026 PSD2Live contributors`；README §许可第 2 行 |
| PSD2Live 网页播放器（`p2l.js` + `p2l_runtime.wasm`） | **MIT**（属"其余导出目标"） | **可随 RE.0 前端一起发布** | 源码位于 `targets/web/src/main/resources/.../p2l.js` |
| Live2D Cubism SDK（随包 `licenses/CubismSdkForJava-5-r.5`、`CubismSdkForNative-5-r.5`） | Live2D 专有条款 | 导出 moc3 属 Cubism SDK 允许范围，但受 Live2D 授权条款约束（营收门槛/发布条件）；本轮**未逐条审阅全文** | `licenses/` 目录 |
| Inochi2D SDK / Inochi Creator / Session | **BSD-2-Clause** | 最宽松，可闭源商业集成 | 三仓库 `LICENSE` 首行一致 |
| RuiC-2D | 未见 LICENSE 文件 | **许可不明 → 商业化不可用** | 仓库根目录无 LICENSE |

> 结论：**只有 PSD2Live 的 MIT 子集（runtime + 导出产物 + web 播放器）与 Inochi2D 的 BSD 部分适合长期商业集成**；PSD2Live 主体为 GPL，仅可作内部工具；RuiC-2D 许可不明，不宜投入。

---

## 4. 各方案审计与实测

### 4.1 A 组：RuiC-2D 单图自动构造（FAIL，实机）

**源码依据**（`server.mjs` / `tools/pipeline.py` / `public/vendor/mesh-avatar.js`）
- 只有 `/api/create`（单图 + 3 个锚点）、`/api/import`（**只接受工程包 zip**）、`/api/projects/:id/{save,build,export,record,audio}`。
- **全仓没有"多张透明 PNG 批量导入并自动组装"的入口** → B 组（11 层导入 RuiC-2D）在原生能力上不成立。
- 层序由 `mesh-avatar.js:2807` 的固定 names 数组决定，共 13 层。

**实机结果**

| 实验 | 结果 | 数据 |
|---|---|---|
| A1 默认（勾选"为照片去除背景"） | 报「没有识别到清晰面部」，必须人工点左眼/右眼/嘴 3 点；生成后 `source.png` 仅 **77,031 / 1,572,864 px（4.9%）不透明** | grabCut 把白底插画主体当背景删除，画布只剩头、手、两只鞋 |
| A2 关闭去背景 | `source.png` 完整 1,572,864 px，人物完整 | 但 `base.png` = **1,500,786 px 含白底不透明**，不能做透明叠加 |
| A1/A2 语义层 | 5 层像素完全相同：头发 3,582 / 身体皮肤 8,384 / 面部 2,617 / 服装 21,794 / 其他前景 35,701 | **长发不作为任何独立层**（落在"其他前景"）；头发层只有一条 330×90 刘海条 |
| 眼睛层 | `eye0`/`eye1_crease` 均 1×1、0 px | 无可用眼层 |
| 编辑器预览面板 | 对 RE.0 工程**全黑**；滑杆 0°/8°/30° 逐像素 diff 全 0；官方示例同样 0 | 预览面板在本机不响应动作 |
| 真实渲染通道 `player.html` | idle 帧差 45,234 px；`BroadcastChannel` 锁姿态后 angleZ 0 vs 30 → diff 41,299 px，头部区域占 77.6% | **参数确实驱动渲染**（但属程序化正弦 idle，非工程动作） |
| 嘴型 | 0 个嘴型差分 | 无法做口型 |

**判定**：单图自动构造对本张白底插画**不可用**；它不是"效果一般"，而是去背景步骤直接销毁主体。

### 4.2 B / C 组：Live2D 官方 Material Separation 插件

**文档核实**（`docs.live2d.com/en/cubism-editor-manual/material-separation-ps-plugin-manual/`，更新 2025-10-28）
- 入口：Photoshop 菜单 `Plugin → Live2D Cubism Material Separation → Material Separation`。
- 两个功能：**Cut Out**（对选区识别对象并抠出）与 **Transparency Fill**（对选区做透明补全）。
- 选区要求：须在 ≤400 万像素矩形内，可粗糙。
- 共同选项：新建组 / 图层蒙版 / 填充抠出区域 / 合并颜色填充 / 扩展抠出区域 / 有 GPU 则用 GPU。
- **不承诺**：文档未承诺"自动多层批量拆分长发"，仍需人工逐区选。

**未实测原因**：插件必须从 Live2D 登录后下载安装、且**只能在 Photoshop 内运行**；本机无 Photoshop（付费、体积大），且 GUI 通道不可用。因此 B/C 本轮**只完成文档级核实**，不得记为 PASS。

### 4.3 D 组：11 层现有素材 + PSD2Live（本轮核心实测，PARTIAL_PASS）

#### 4.3.1 导入（`project_import_layout`）

不使用 PSD，走官方 **Layout 清单**（`docs/zh/spec/LAYOUT_MANIFEST.md`：JSON + PNG，或根目录含清单的 zip）。
构造 `06_assets\re0_layers\{layout.json, re0_layout.zip}`（canvas 1024×1536，11 层 rect 全画布，id=原层名）。
导入结果：`project_id = 57a53415-0d80-4eac-b8c7-06f1e5b6205e`，`applied = true`。

**自动分类结果（工具真实识别，非人工标签）**

| 图层 | role | side | tags | 备注 |
|---|---|---|---|---|
| Hair_Back | back_hair | none | back,hair | |
| Hair_Top | back_hair | none | back,hair | 被归为后发而非顶发 |
| Hair_Side_Left | back_hair | right | back,hair,right | 画面左=角色右，映射正确 |
| Hair_Side_Right | back_hair | left | back,hair,left | 同上 |
| Face_Base | face | none | face | |
| Eye_Left | eyewhite | right | eye,right,white | 单层"眼白"，不含瞳孔/睫毛分离 |
| Eye_Right | eyewhite | left | eye,left,white | 同上 |
| Brow_Left / Brow_Right | eyebrow | right / left | brow | **bbox 为整张画布 (0,0,1024,1536)**，因空层无 alpha |
| Mouth | mouth_close | none | closed,mouth | |
| Hair_Bangs | front_hair | none | front,hair | |

#### 4.3.2 自动绑定（`rig_generate`，一次调用成功）

生成物（MCP 返回的 `changed` 列表，实测）：

- **变形器 16 个**：`DeformBodyXY`、`DeformBodyLean`、`DeformBodyZBreath`、`DeformHeadRotation`、`DeformHeadContainer`、`DeformFaceNinePose`、`DeformFaceContour`、`DeformEyes`、`DeformEyeShapeR`、`DeformEyeShapeL`、`DeformMouthShapeBoth`、`DeformHairFrontFollow`、`DeformHairFrontPhysics`、`DeformHairBackFollow`、`DeformHairBackPhysics`、`DeformPair_HairSide`。
- **参数 20 个**：`ParamAngleX/Y/Z`、`ParamEyeLOpen`、`ParamEyeROpen`、`ParamEyeBallX/Y`、`ParamEyeBallForm`、`ParamBrowLY`、`ParamBrowRY`、`ParamMouthForm`、`ParamMouthOpenY`、`ParamBodyAngleX/Y/Z`、`ParamBodyLean`、`ParamProportion`、`ParamBreath`、`ParamHairFront`、`ParamHairBack`。
- **物理组 2 个**（前后发各一）。
- **网格 10 个**（11 层中 2 个空眉层无网格）。

这满足"自动网格 / 自动变形器 / 左右眼独立 / 眉毛参数 / 嘴参数 / 前后发链 / 物理组"的结构性要求 —— 且**没有人工介入**。

#### 4.3.3 参数驱动实测（服务器端确定性渲染，`view_render_model`，transparent）

头部视口 1024×979，与 `default` 逐像素比对（阈值 max|Δ|>8）：

| 参数 | diff px | 占比 | alpha 变化 px | bbox | 结论 |
|---|---|---|---|---|---|
| `ParamAngleZ=30` | 413,247 | 41.22% | 248,303 | 全幅 | **头部倾斜真实生效** |
| `ParamAngleZ=-30` | 419,263 | 41.82% | 259,148 | 全幅 | 生效 |
| `ParamAngleX=20` | 122,077 | 12.18% | 31,429 | 全幅 | 生效 |
| `ParamBreath=1` | 123,704 | 12.34% | 33,343 | 全幅 | 呼吸生效 |
| `ParamHairBack=1` | 95,419 | 9.52% | 41,762 | 全幅 | **后发摆动生效** |
| `ParamHairFront=1` | 43,138 | 4.30% | 1,869 | 262–764 × 201–538 | **前发摆动生效** |
| `EyeLOpen=0, EyeROpen=0` | 7,981 | 0.80% | 92 | 327–585 × 349–488 | 双眼闭合生效 |
| `EyeLOpen=0`（仅左） | 4,252 | — | 45 | 471–585 × 349–443 | **单眼独立生效** |
| `EyeROpen=0`（仅右） | 3,729 | — | 47 | 327–413 × 396–488 | **单眼独立生效** |
| `ParamMouthOpenY=1` | **24** | 0.00% | 0 | 462–490 × 520–525 | **几乎无效** |
| `ParamMouthForm=1` | **0** | 0% | 0 | — | **完全无效** |
| `ParamBrowLY=1` | **0** | 0% | 0 | — | 空层，预期无效 |
| `ParamBodyAngleZ=15` | 392,014 | 39.1% | 391,334 | 全幅 | **opaque=0，人物全部移出相机** |

#### 4.3.4 与原素材的重组误差

`full_default`（683×1024）还原到 1024×1536 后与 11 层原样合成比对：
- 覆盖并集 199,407 px；**RGB MAE 9.25**；alpha MAE 5.015；alpha 差 >8 占 8.78%。
- 差异主要来自双线性重采样与网格边缘，**没有新增绘制内容、没有改色**。

#### 4.3.5 工程持久化

- 保存 `07_test_projects\re0_p2l_v1.psd2live`，**53,694,289 B**（含 11 层源像素 + 完整历史）。
- `project_open` 重开后 `revision` 完全一致（`revision-3cda088a…`），layers 11 / meshes 10 / deformers 16 / params 20。
- 重开后再渲染，PNG **SHA256 与保存前逐字节相同**：`1794230aac14759f90eb3f29ba3ec705a387902cfce74722bcff54b85834b6eb`（两张图哈希一致）。
→ **工程保存与重载 = PASS（有哈希证据）**

#### 4.3.6 导出产物（真实文件）

`07_test_projects\export_model\`

| 文件 | 字节 | 说明 |
|---|---|---|
| `re0_layout.moc3` | 163,008 | Cubism 运行时二进制 |
| `re0_layout.model3.json` | 1,115 | 标准清单：Moc/Textures/Physics/4 Expressions/Idle-Blink-Nod-Shake/Groups(EyeBlink, LipSync) |
| `re0_layout.physics3.json` | 6,067 | 头发摆锤物理 |
| `re0_layout.cmo3` | 21,944,508 | 可回 Cubism Editor 的工程 |
| `re0_layout.can3` | 17,527 | 画布定义 |
| `re0_layout.cdi3.json` | 3,589 | 参数显示信息 |
| `re0_layout.idle.motion3.json` | 15,999 | 待机动作 |
| `re0_layout.blink.motion3.json` | 1,155 | 眨眼 |
| `re0_layout.nod.motion3.json` | 1,751 | 点头 |
| `re0_layout.shake.motion3.json` | 1,573 | 摇头 |
| `re0_layout.{smile,sad,angry,surprised}.exp3.json` | 668–671 | 4 个表情 |
| `re0_layout.4096/texture_{00,01}.png` | 5,045,153 / 2,560,157 | 纹理集 |
| `re0_layout.p2lrt` | 7,769,620 | 自带运行时包，`losses: []` |

**注意口径**：`workspace_overview` 的 `motions.total = 0` 指的是**时间轴动作片段（clips）**；待机/眨眼/点头/摇头是**生成动作（baked preset）**，因此导出里有 motion3、overview 里没有 clip。这一点必须分清，否则会误判"没生成动作"。

#### 4.3.7 动画实测（内部渲染器导出帧序列）

`project_export_target target=png-sequence`（512×341，15 fps，含物理）：

- **180 帧**
- 相邻帧差：最小 **3,858 px**、最大 **8,657 px**
- **静止帧数 = 0**
→ idle 是真实连续运动（呼吸 + 摆动 + 眨眼循环），不是单帧摆拍。
附带 `re0_layout.gif` 3,801,467 B（256 色、1 位透明，`losses` 已声明降级）。

#### 4.3.8 网页运行时实测（`web` 导出目标）

导出 4 个文件：`index.html` 2,604 B、`p2l.js` 36,066 B、`p2l_runtime.wasm` 629,677 B、`re0_layout.p2lrt` 7,769,620 B，`losses: []`。

本地 `http://127.0.0.1:8801/index_probe.html` 实机加载：
- **渲染成功**：深灰蓝长发完整垂落、白大褂/身份牌/发饰保留、脸型五官与原始立绘一致（见 `08_screenshots\P2LWEB_01_default.png`）。
- **透明背景成立**：GL 上下文 `{alpha:true, premultipliedAlpha:true}`，`gl.clearColor(0,0,0,0)`；页面棋盘格在模型周围可见；白块中心像素采样 `[217,217,217]` = 棋盘格灰 → 白块是**透明洞**，不是白底。
- 面板暴露 `Clip` / `Expression` / `Mouth` 控件。
- 姿态截图 11 张（`P2LWEB_01…11`）+ 静止配对验证（相隔 2.5 s 两张完全一致）。

**运行时暴露的控制接口（`p2l.js` 实测 API）**
`P2LPlayer.create(canvas, wasm, model)`；实例成员 `clips`、`parameters`、`expressions`、`parameterRanges()`、`parameterValues()`、`play(id)`、`expression(id)`、`setParameter(id, value)`、`lipSync(level)`、`lookAt(x, y)`、`hitTest(x, y)`、`wind(x, y)`、`resetSimulation()`、`poseGroups()`、`setAdvanced(features)`、`start/stop/update/draw`、`dispose()`。

#### 4.3.9 D 组实测暴露的缺陷（全部记录，不隐藏）

| 编号 | 缺陷 | 证据 | 影响 |
|---|---|---|---|
| D-1 | 空眉层导致渲染失败 | `include_layer_ids` 含 `Brow_Left/Brow_Right` → `Unknown included layer IDs` | 必须显式排除空层才能出图 |
| D-2 | 空层 bounds = 整张画布 | `workspace_inspect scope=layers` 返回 `bounds [0,0,1024,1536]` | 若未来给空层补图，网格会铺满画布 |
| D-3 | 嘴部几乎不可驱动 | `MouthOpenY` 24 px、`MouthForm` 0 px | 不能做口型/说话动画 |
| D-4 | 身体缺失 | 11 层 opaque 合计 192,176 px 且全部位于头部；渲染出现 21 万 px 透明洞 | 呼吸/身体倾斜在视觉上只剩"头部移动" |
| D-5 | `ParamBodyAngleZ=15` 移出相机 | `opaque=0` | 身体参数范围与相机不匹配，需限制在 ±8 内并用 |
| D-6 | `play(null)` 不复位参数 | 停止 clip 后头部停在 idle 中途姿态 | RE.0 适配层必须显式归零参数 |
| D-7 | MCP 契约不一致 | `workspace_inspect scope=settings` → `result.settings.drawOrderStep: unknown field` | 3.6.7 的 client schema 与服务端返回值不同步；读设置需避开该 scope |
| D-8 | 眼层为单层 | 自动分类 `eyewhite` 单层，无瞳孔/睫毛分离 | 眨眼可用，但"眼白+瞳孔分别绘制"的表情扩展受限（官方规范亦要求分层绘制） |

### 4.4 E 组：11 层 + Cubism（部分实测）

- **资产层 PASS**：`moc3` + `model3.json` + `physics3.json` + 4 表情 + 4 动作 + 纹理集，字段结构完全符合 Cubism 标准（见 §4.3.6）。`cmo3` 21.9 MB 已产出，理论上可直接在 Cubism Editor 打开继续手工精修。
- **编辑器层未实测**：Cubism Editor 未安装（需付费授权 + 账号），本轮无法验证"打开 cmo3 → 时间轴 → 导出"的实际流程，也无法验证 Editor 内变形质量。
- **Web SDK 未实测**：本机没有 `live2dcubismcore.min.js`（PSD2Live 仓库不含 Web Core），未做 SDK 侧加载。**替代证据**：p2lrt 网页播放器已用同一份模型数据在浏览器真实渲染成功（§4.3.8），说明"该模型能被浏览器 + WebGL 实时驱动"这一目标本身可达成，只是走的不是 Live2D SDK 路径。

### 4.5 F 组：PSD2Live → Inochi2D（链路不存在，FAIL）

源码事实：
- Inochi2D SDK 为 **D 语言**库（`dub.sdl` 要求 `ldc >= 1.40.0`），提供 **C FFI 头 `include/inochi2d.h`**（含 `IN_WASM` 分支）、`modules/inp` 模型格式子包、`modules/godot`、`web/`（TypeScript + wasm 前端）。
- Inochi Creator 有 **PSD 导入**（`source/creator/io/psd.d`、`psdmerge.d`）与 Krita 导入（`kra.d`）。
- **但**：PSD2Live 的导出目标是 moc3 / cmo3 / p2lrt / spine / dragonbones / gltf / unity / vtube-studio / web / gif… **没有 `.inp`，也没有任何 Inochi2D 目标**；Inochi2D 也没有读取 moc3/p2lrt 的入口。两者之间**不存在转换链路**。
- 因此 F 若要成立，只能走"Inochi Creator 手工从 PSD 重绑 + 手工调参"这一条路 —— 那不是自动化，且需要 GUI（本机不可用）、需要 D 编译器（未装）。
→ **F 组裁定 FAIL（链路不存在），不是"待验证"。**

---

## 5. 统一测试标准结果（§7.2 动作清单）

| 动作 | A（RuiC-2D 单图） | D（11 层 + PSD2Live） | 证据 |
|---|---|---|---|
| 自然呼吸 | 程序化正弦 idle（帧差 45,234 px），非工程动作 | **真实**（`ParamBreath` 12.34% 变形 + 180 帧序列） | P01/P02、`P2L_head_breath1.png` |
| 左右轻微头部倾斜 | 参数生效（0 vs 30 → 41,299 px），但预览面板 0 响应 | **真实**（41.22% / 41.82%） | P03/P04、`P2L_head_angleZ30.png` |
| 眨眼 | 无眼睛层（1×1、0 px） | **真实**（双眼 7,981 px；单眼 4,252 / 3,729 px） | `P2L_head_eyesclosed.png` |
| 半闭眼 | 不可 | **可**（`EyeOpen` 为 0–1 连续参数，实测 0 与 1 两极；中间值由同一参数线性给出，未逐值截帧） | 参数表 |
| 左右眼独立控制 | 不可 | **真实**（左右分别驱动，bbox 分离） | `P2L_head_eyeL_only_closed.png` |
| 嘴巴闭合 | 无嘴型差分 | 闭合态即原图 | — |
| A / I / O 口型 | 不可（0 嘴型） | **不可**（24 px / 0 px） | `P2L_head_mouthopen.png` |
| 长发轻微摆动 | 不可（长发不成层） | **真实**（后发 9.52%、前发 4.30%） | `P2L_head_hairback1.png` |
| 身体轻微倾斜 | 不可（无身体层） | **部分**：`BodyAngleZ=8` 可出图，`=15` 移出相机；且身体像素不存在，视觉上只是头部移动 | `P2LWEB_09_bodyZ8.png` |
| 多动作同时运行 | 不可验证（预览 0 响应） | **可**（idle 180 帧同时含呼吸/摆动/眨眼；导出 motion 可叠加，最多 16 层优先级，见 README） | `export_anim` 180 帧 |

**未覆盖项（如实声明）**：半闭眼中间值逐帧、口型 A/I/O（因嘴层无效而不可能）、真实录屏（本机无 ffmpeg，未做屏幕录制；已用 180 帧 PNG 序列 + 11 张姿态截帧替代）。

---

## 6. 100 分制评分表

分值：原画还原度 25 / 分层与遮挡 20 / 自动绑定 15 / 动画自然度 15 / 长发物理 10 / 工程稳定性 5 / RE.0 集成 10。

| 项目 | A 单图 | D 11层+PSD2Live | E 11层+Cubism | 评分依据 |
|---|---|---|---|---|
| 原画还原度 25 | **3** | **15** | **15** | A：去背景删 95.1% 主体，或白底不透明，两者都不是可用的原画；D/E：像素未被改写（RGB MAE 9.25 仅重采样），但**身体缺失 21 万 px**、双眉缺失，扣 10 |
| 分层与遮挡 20 | **3** | **8** | **8** | A：5 语义层全为碎块、长发不独立、眼睛 0 px；D/E：能正确处理 11 层重叠与遮挡顺序，但**不补全被遮挡区域**、空层破坏渲染、素材只有头部 |
| 自动绑定 15 | **6** | **14** | **14** | A：有 13 层与 3 参数，但编辑器预览 0 响应、无眼层；D/E：一次调用生成 16 变形器 / 20 参数 / 2 物理组 / 10 网格，结构完整且参数真实驱动 |
| 动画自然度 15 | **4** | **9** | **9** | A：仅程序化正弦；D/E：180 帧连续、0 静止帧、含呼吸摆动眨眼，但**嘴不能动**、身体不动 |
| 长发物理 10 | **1** | **7** | **7** | A：长发无独立层 → 物理无从谈起；D/E：前后发独立物理链 + `physics3.json`，实测摆动 9.52% / 4.30%，但按 4 段整层摆动，无发丝级分段链（3.7.x 才有） |
| 工程稳定性 5 | **3** | **4** | **4** | A：工程可存可开；D/E：保存/重载逐字节一致，但存在 MCP 契约 bug（D-7）与空层渲染错误（D-1） |
| RE.0 集成 10 | **4** | **8** | **3** | A：`player.html` + BroadcastChannel，但白底不透明；D/E：MIT 的 wasm 播放器 + `setParameter/play/expression/lipSync`，透明可用，仅缺"姿态复位"与 4B 适配层；E（Cubism 路线）需商业 SDK 授权，集成成本更高 |
| **合计** | **24** | **65** | **60（未含编辑器/授权实测）** | |

> B / C / F 不予评分：B、C 未实测（不得凭文档给分）；F 链路不存在。

---

## 7. 人工工作量统计（本轮实测记录）

| 环节 | 人工操作次数 | 说明 |
|---|---|---|
| 环境审计 / 建目录 / clone / 下载 | 0（程序化） | 全部脚本 |
| Layout 清单构造（11 层 → zip） | 0（脚本 `make_layout.py`） | 若人工在 PS 里做等效分层：**估 2–4 h** |
| 导入 PSD2Live | 0 | 一次 MCP 调用 |
| 自动绑定 | 0 | 一次 `rig_generate` |
| 参数/动画/导出/网页验证 | 0 | 全部 MCP + 浏览器自动化 |
| **A 组 RuiC-2D 唯一人工步骤** | **3 次鼠标点击**（左眼/右眼/嘴锚点） | 工具强制要求，无法脚本化 |
| 本轮新增人工修正 | 0（未改任何素材） | 缺陷一律记录未修 |
| **下一步若要达标所需人工** | 见 §9 | 补身体分层是主要工作量 |

**结论：D 组在"工具链"层面的人工成本 ≈ 0（全自动）；真正的成本全部转到"素材分层"上，尤其身体/白大褂缺失必须人工或半自动补齐。**

---

## 8. RE.0 Agent 控制接口映射（只研究，不改 Character 代码）

目标接口（任务书第八部分）→ D 组实测能力：

| 目标接口 | D 组（p2lrt web）真实 API | 状态 |
|---|---|---|
| `setExpression(name, transition)` | `player.expression(id)`（4 个 exp3，可多个同时生效，README 声明"多个表情可同时生效"） | **具备**（过渡曲线由导出动作/表情内置，无显式 transition 参数） |
| `playMotion(name, priority)` | `player.play(clipId)`；运行时最多 16 层动作按优先级叠加（README） | **具备**（优先级由导出动作定义，不在 API 入参） |
| `setParameter(name, value)` | `player.setParameter(id, v)` + `parameterRanges()` 读范围 | **具备（精确命中）** |
| `setPhysicsEnabled(enabled)` | `resetSimulation()`、`wind(x,y)`、`setAdvanced(features)`（高级物理开关） | **部分具备**（无单一 enable 开关，走 advanced 位） |
| `setSpeaking(enabled)` | `player.lipSync(level)`（0–1 连续口型） | **具备**（但**嘴层画不出来**，见 D-3） |
| `setEmotion(name)` | `expression(id)` | **具备** |
| `stopMotion()` | `player.play(null)` | **具备但需注意**：停播不复位参数（D-6），适配层必须随后显式归零 |

**可构建统一适配层的结论**：D 组的接口面足以承载 4B 决策模型的调用，缺口只有两处——① 嘴（素材/k 层问题，不是接口问题）；② 停播后的姿态复位需适配层补。映射成本低，**不需要改 Character 生产代码**即可在 RE.0 侧包一层 `CharacterAdapter`。

---

## 9. 推荐架构与实施计划

### 9.1 结论

- **最推荐：D（11 层现有素材 + PSD2Live 自动绑定 + p2lrt WebAssembly 运行时）**
  理由：全程序化、零人工点击、MIT 运行时、透明背景、真实变形与物理、保存重载逐字节一致、可直接嵌 RE.0 前端。
- **次选：E（11 层 + Cubism）**
  理由：资产结构标准、可进 Cubism Editor 精修；但需商业授权 + 编辑器人工，更适合"精修后发布"而不是"自动化流水线"。
- **暂不推荐：B / C（Live2D 官方 Material Separation 插件）**
  理由：必须 Photoshop、需登录下载、需人工逐区选；文档也未承诺自动批量拆长发。本轮无法实测，不予推荐也不否定，待有授权的机器再验。
- **不推荐：A（RuiC-2D 单图自动构造）** —— 去背景直接销毁主体，属功能性失败。
- **不推荐：F（PSD2Live → Inochi2D）** —— 无转换链路。

### 9.2 下一轮必须做的事（按优先级）

1. **补身体分层（最高优先级，决定一切）**：白大褂 / 躯干 / 手臂 / 腿至少 4 层，且必须带遮挡补全（肩部被头发压住处）。当前 11 层只有头部，任何运行时都只能产出"浮在洞里的头"。
2. **嘴层重构**：按官方规范 `PSD_LAYER_SPEC.md` 把嘴拆成 上下唇 / 唇线 / 口腔 三层；或升级到 **3.7.x**（v3.7.0 明确新增"分阶段张开的嘴，含元音、上下唇、牙齿、舌头"），用 3.7.1 做独立对照实验后再决定基线。
3. **双眉二选一**：要么在原始立绘上确认眉毛是否真被刘海 100% 遮挡（若是，走"see-through 刘海开窗"而非伪造眉层）；要么从原始像素中重新提取，**不允许算法拟合**。
4. **空层清理**：`Brow_Left/Right` 若保持空层，必须在导入前删除或标记为 hidden，否则 `include_layer_ids` 会报错（D-1）。
5. **身体参数范围收敛**：`ParamBodyAngleZ` 限制在 ±8，或修正 body warp 中心，避免移出相机（D-4）。
6. **RE.0 适配层**：封装 `setExpression / playMotion / setParameter / lipSync / stopMotion + resetPose`，输入来自 4B 决策；不动 Character 生产代码。
7. 若走 Cubism 商业路线：先谈 Live2D 授权（Cubism SDK 条款、营收门槛），再决定是否把 `cmo3` 作为长期资产格式。

### 9.3 若继续制作动画，第一步应该做什么

**先补身体与嘴这两块素材**，再回到 PSD2Live 重跑 `rig_generate`，用同一套脚本（已可复跑）复核：`ParamMouthOpenY` 的 diff 应从 24 px 升到千级、`ParamBodyAngleZ=8` 应看到躯干偏移而不再是"只剩头"。在此之前，任何骨骼动画、表情批量、灵活动画都不应开始。

---

## 10. 证据索引（全部本地可查）

**目录**
- `D:\RE0_CHARACTER_RESEARCH\00_inventory … 10_reports`（研究根）
- `02_psd2live\psd2live-v3.6.7` / `v3.7.1`（源码）
- `02_psd2live\app\PSD2Live-3.6.7`（266.2 MB 部署）
- `04_inochi2d\{inochi2d-sdk, inochi-creator, inochi-session}` + `app\inochi-creator-0.8.6`
- `06_assets\re0_layers\{layout.json, re0_layout.zip}`（28.6 MB）
- `07_test_projects\`（117.3 MB：工程、导出、脚本、分析 JSON）
- `08_screenshots\`（12.1 MB：全部截图与热力图）

**关键产物**
- 工程：`07_test_projects\re0_p2l_v1.psd2live`（53,694,289 B）
- 模型：`07_test_projects\export_model\re0_layout.{moc3, cmo3, model3.json, physics3.json, can3, cdi3.json, idle/blink/nod/shake.motion3.json, smile/sad/angry/surprised.exp3.json, 4096/texture_00-01.png, p2lrt}`
- 网页运行时：`07_test_projects\export_web\{index.html, index_probe.html, p2l.js, p2l_runtime.wasm, re0_layout.p2lrt}`
- 动画：`07_test_projects\export_anim\re0_layout.gif`（3,801,467 B）+ 180 帧 PNG
- 数据：`08_screenshots\P2L_diff_stats.json`、`P2L_anim_frames_stats.json`、`P2LWEB_diff_stats.json`、`P2L_render_meta.json`、`07_test_projects\overview*.json`、`inspect_layers.json`

**截图**
- PSD2Live 参数实测：`08_screenshots\P2L_{full_default, head_default, head_angleZ30, head_angleZ-30, head_angleX20, head_breath1, head_eyesclosed, head_eyeL_only_closed, head_eyeR_only_closed, head_mouthopen, head_mouthform, head_hairback1, head_hairfront1, head_browL_up, head_bodyZ15}.png`
- 拼图：`P2L_MOTION_CONTACT.png`、`P2L_ANIM_CONTACT.png`、`P2LWEB_CONTACT.png`
- 网页运行时：`P2LWEB_01_default … P2LWEB_11_reset.png`、`P2LWEB_99_still_a/b.png`
- 对比：`07_test_projects\orig_11layer_composite.png`、`alpha_sheet.png`
- A 组（前序）：`D:\RuiC2D_ABTEST\evidence\A01–A17 / P01–P05 / C01–C05`

**可复跑脚本**
`07_test_projects\{make_probe.py, p2l_gen.py, p2l_probe.py, p2l_render.py, p2l_analyze.py, p2l_settings.py, p2l_reopen_export.py, p2l_web_export.py, p2l_anim_export.py, p2l_anim_analyze.py, p2l_web_analyze.py, audit_whitepatch.py, audit_alpha.py, make_probe.py}`
`06_assets\make_layout.py`

**MCP 复跑方式**
```
$env:PSD2LIVE_MCP_ENDPOINT="http://127.0.0.1:23871/mcp"
$env:PSD2LIVE_MCP_TOKEN="<headless 启动时打印的 token>"
python mcp_proxy.py call project_import_layout '{"path":"<zip>","state":"<inspect 返回的 state>"}'
```
（headless 宿主启动：`PSD2Live.exe mcp`，无窗口、`java.awt.headless=true`、一个进程一个工程）

---

## 11. 未完成与未验证项（诚实清单）

| 项 | 状态 | 原因 |
|---|---|---|
| Live2D Material Separation 插件实机 | **未实测** | 需 Photoshop + Live2D 登录下载；本机均无 |
| Cubism Editor 打开 cmo3 / 时间轴 / 导出 | **未实测** | 未安装，需付费授权 |
| Cubism Web SDK 加载 moc3 | **未实测** | 无 Web Core 文件；已用 p2lrt 网页播放器作替代性运行证据 |
| 3.7.1 与 3.6.7 差异实测 | **未实测** | 只做源码 + CHANGELOG 对比；3.7.0 的嘴/眼/眉/发改进正好命中本轮缺陷，建议下一轮优先验证 |
| Inochi Creator / Session 实机 | **未实测** | GUI 通道不可用 + 无 D 编译器（ldc ≥1.40） |
| 半闭眼中间值、A/I/O 口型 | **未覆盖** | 嘴层无效导致口型不可能；半闭眼只测 0/1 两极 |
| 屏幕录屏 | **未做** | 本机无 ffmpeg；以 180 帧序列 + 11 张姿态截帧替代 |
| 身体/白大褂分层 | **不存在** | 属上游素材缺口，本轮禁改原始素材，只记录 |
| PSD2Live GPL-3.0 全文条款逐条审阅 | **未完成** | 只确认"主体 GPL / runtime 与导出目标 MIT"的分区，未做法律级审阅 |
| Live2D Cubism SDK 授权条款全文 | **未完成** | 同上，需法务/官方确认 |

---

## 12. 自检（§11 要求的五个问题）

1. **是否有真实证据？** 有：工程文件 53.7 MB、moc3/cmo3/p2lrt 真实字节、PNG SHA256 一致、180 帧 PNG、11 张网页截帧、逐参数 diff 数值。
2. **是否有遗漏的风险？** 已列：GPL 主体 / Cubism 授权 / 素材缺身体 / 嘴不可动 / 空层渲染崩 / 姿态不复位。
3. **是否修改了禁止区域？** 否：`D:\RE.0` 主仓库、Character、Agent Runtime、灵动岛、原始立绘、冻结 11 层**全部未写入**；只在 `D:\RE0_CHARACTER_RESEARCH` 与 `07_test_projects` 内产出。**唯一例外是本报告本身写入 `D:\RE.0\`**（任务书明确要求主报告落在项目内）。
4. **是否存在未经核实的结论？** 已分级：PASS_WITH_WARNINGS 仅覆盖"研究过程"；"未实测"一律标注，不冒充。
5. **是否能够复现？** 能：脚本 + MCP 命令 + 输入 zip + token 流程全部记录，`project_import_layout → rig_generate → view_render_model → project_export_*` 可完整重放。
