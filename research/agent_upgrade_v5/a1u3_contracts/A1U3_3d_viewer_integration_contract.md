# A1U3 Three.js 三维视口复用契约（A1U3_3d_viewer_integration_contract.md）· v1.0

**日期**：2026-11-06 · **专项**：计划书第九章 · **方法**：teeth_viewer_web.html **只读**核查（4478 行逐段检索），零修改。

## 1. 现有三维实现核查（计划书 §9.2 十三项逐项）

| # | 调查项 | 现场结论 | 代码位置（行号） |
|---|---|---|---|
| 1 | Three.js 版本 | **r160**（0.160.0） | :1764 |
| 2 | 依赖来源 | **unpkg CDN + importmap**（`https://unpkg.com/three@0.160.0/build/three.module.js`），ES Modules | :1764-1771 |
| 3 | CDN/离线情况 | **无本地 vendor**——断网环境 Three.js 无法加载（离线风险，见 §6） | 同上 |
| 4 | 场景初始化 | `THREE.Scene`，背景 #1e4a34（深绿）；WebGLRenderer（antialias、shadowMap PCFSoft） | :1778-1791 |
| 5 | 相机控制 | **TrackballControls**（2026-10-07 由 OrbitControls 换掉：轨道式俯仰受限，注释 :1807-1808） | :1807 起 |
| 6 | 模型加载方式 | 双通道：本地 FileReader 读取 + 服务器产物加载（fetch/URL） | :1468-1504、:2094-2143 |
| 7 | STL/OBJ/PLY 能力 | 三格式均支持（上传白名单与前端 accept 一致：.obj/.stl/.ply） | :1392-1504、upload.py:20 |
| 8 | 单牙聚焦逻辑 | 存在（分割产物按牙位分模型，聚焦/隐藏/着色交互） | （牙位交互段） |
| 9 | 牙位图谱关联 | 分割结果按 FDI 牙位组织（下载单牙 STL/全部） | :3448-3452、3993-4019 |
| 10 | 模型切换 | 输入模型/分割结果/QC 产物多视图切换 | UI 面板段 |
| 11 | 病例与模型路径传递 | **产物经 `/output/<path>` 静态端点访问**（send_from_directory OUTPUT_DIR）；下载经 `/api/download-to-desktop` | app.py:1229-1232、viewer :4002 |
| 12 | 错误处理 | 连接检测（getServerUrl 探测 `/`，:2094-2118）、加载失败提示 | :2094+ |
| 13 | 与 Flask 路由关系 | 独立页面，由 `/viewer` 伺服（send_file）；页面内可配置目标服务器 URL（serverIP 输入框）——**天然支持独立部署** | app.py:746-752、viewer :2140-2142 |

**附加事实**：单文件 4478 行（HTML+CSS+JS 全内联）——正是计划书 §8.2 要避免的形态；文件受保护，本契约全程未修改。

## 2. 三种复用方案比较（计划书 §9.3）

### 方案 A：复用现有页面作为独立视口（iframe 嵌入 / 新窗口）
| 维度 | 评估 |
|---|---|
| 数据传入 | 页面自含服务器 URL 配置与上传 UI，与 U3 主工作台数据流**重复且冲突**（两套上传/会话状态） |
| 视口通信 | iframe postMessage 可行但需改受保护文件添加消息监听 → **违反零改动约束** |
| 任务结果刷新 | 无法接收 V5 任务事件（页面内无该监听） |
| 交互焦点/性能 | iframe 内 WebGL 上下文独立，焦点管理复杂 |
| **结论** | ❌ 不采纳：通信改造必须修改受保护文件，且双 UI 冲突 |

### 方案 B：抽取共享 Three.js 模块（复制提取，原文件不动）
| 维度 | 评估 |
|---|---|
| 做法 | 将与业务无关的核心渲染能力（场景初始化/TrackballControls/STL-OBJ-PLY 加载/牙位着色与聚焦/截图）提取为 `src/ui/v5/js/viewport/viewport_core.js` 新模块；**teeth_viewer_web.html 一行不改** |
| 重复实现 | 存在漂移风险（原文件与新模块双份逻辑）→ 缓解：核心 API 签名在本契约冻结（§5），两侧变更须走契约流程 |
| 一致性 | 视觉参数（背景/光照/相机初值）随模块携带，与旧页面观感一致 |
| 离线运行 | 模块化后可统一 vendor 化 Three.js（§6） |
| 维护 | 核心渲染逻辑变化低频（r160 稳定）；漂移风险可控 |
| **结论** | ✅ **推荐**：最大限度复用真实能力 + 受保护文件零改动 + 满足 U3 主工作台/三维工作区两处嵌入 |

### 方案 C：独立开发新视口适配层（只复用数据协议）
| 维度 | 评估 |
|---|---|
| 实现成本 | 场景/光照/控制/加载全部重写（约等于重做 4478 行中的核心渲染段） |
| 功能差异 | TrackballControls 手感、牙位着色细节易走样 |
| 加载一致性 | 同为 Three.js r160 可一致 |
| 旧功能影响 | 无 |
| **结论** | ⚠️ 备选：仅当方案 B 提取过程中发现核心逻辑与业务耦合过深（无法干净剥离）时降级采用，并如实报告耦合点 |

## 3. 最终推荐：方案 B（复制提取共享模块）

理由：①"最大限度复用现有三维能力，同时不修改受保护文件"（计划书 §9.4 原则）的唯一同时满足解；② U2 设计稿主工作台与三维工作区需要**嵌入式**视口（方案 A 无法提供）；③ 提取面（场景/控制/加载三块）与业务 UI 耦合度经核查可控（渲染段集中在 :1764-2100 与牙位交互段）。
**如实风险声明**：提取属"基于现有实现新建模块"，与方案 A 的"零拷贝复用"相比存在初始移植工作量；本契约冻结 API 签名与视觉参数以控制漂移。

## 4. 三维数据契约（冻结，前端不得拼路径）

| 数据项 | 来源/格式 | 说明 |
|---|---|---|
| 当前病例 ID | task/sample 元数据（task_id/sample_id） | 前端展示用 |
| 输入模型 | `GET /api/files/<file_id>` → JSON card（含 stored 信息） | 文件标识访问，**不拼 actual_storage_path 直接访问** |
| 分割产物 | `GET /output/<path:filepath>`（app.py:1229，OUTPUT_DIR 白板伺服） | 路径来自后端返回的产物元数据（tasks.plan_json.steps[].result / artifact 记录），前端不猜测路径 |
| 模型格式 | .stl / .obj / .ply（白名单，upload.py:20） | 三种 Loader 均备 |
| 单牙标识 | FDI 牙位（11–47；18/28/38/48=UNSUPPORTED） | 与 U2 v1.1 FDI 契约一致 |
| 模型加载状态 | LOADING / LOADED / ERROR | 视口组件内状态 |
| QC 状态 | verdict（qc.py 真实输出） | 叠加提示层 |
| 产物版本/来源 | plan_version + artifact 记录 | 溯源展示 |
| 加载失败 | 真实错误展示（404/网络/格式错误分别提示） | 不静默、不假模型占位 |

**安全纪律**：`/output/<path>` 端点已存在且暴露 OUTPUT_DIR 相对路径——U3 **仅消费后端返回的合法产物引用**；A1 如需收紧路径校验属增强项（单独申请，不改既有行为）。

## 5. viewport_core.js API 签名（冻结，防漂移）

```js
createViewport(container, {background='#1e4a34', camera={fov,pos}, lights}) → viewport
viewport.loadModel(url, {format:'stl'|'obj'|'ply', toothId?}) → Promise<ModelHandle>
viewport.focusTooth(toothId)            // 单牙聚焦
viewport.setToothColor(toothId, color)  // 牙位状态着色（六态语义）
viewport.reset() / viewport.screenshot() → Blob
viewport.dispose()
```
交互规范：TrackballControls（保持现有手感）；方位指示（S/R/A）随模块携带。

## 6. 离线依赖风险与处置

- 风险：unpkg CDN 断网时视口全挂（现状即如此，新模块同样依赖）。
- 处置（A1 实施项）：下载 three@0.160.0 模块文件至 `src/ui/v5/assets/vendor/three.module.js`，importmap 指向本地路径；**该资产为新增文件，不触碰受保护文件**；vendor 化后 CDN 仅作回退。
- 登记 risk_register（继承）。

## 7. 真实三维验收矩阵（I0 执行，计划书 §9.6 九项）

| # | 场景 | 数据要求 |
|---|---|---|
| V1 | 打开真实病例 | 真实 sample |
| V2 | 加载真实原始模型 | 真实上传文件 |
| V3 | 旋转/缩放/平移 | Trackball 真实交互 |
| V4 | 切换牙位 | FDI 图谱联动 |
| V5 | 加载真实分割产物 | 真实任务产物（REAL 标注） |
| V6 | 聚焦指定牙齿 | — |
| V7 | 任务中心 → 产物跳转 | 真实引用 |
| V8 | Agent 执行结果 → 三维视口 | 消息 metadata 产物引用 |
| V9 | 加载失败真实报错 | 构造 404/坏文件 |

全部场景标注 REAL/MOCK/UNVERIFIED；GPU 相关分割产物若 UNVERIFIED 如实标注（不冒充）。

**冻结确认**：经用户审查确认后冻结。
