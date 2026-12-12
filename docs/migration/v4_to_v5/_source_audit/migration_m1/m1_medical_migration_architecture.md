# M1-B 医学影像迁移架构设计（WP-B）

- **文档编号**：`m1_medical_migration_architecture`
- **关联决策**：`V5-M0-DECISION-001` D02（三维视口纳入迁移）、D05（DB/FS 分工）
- **关联文档**：`m1_case_artifact_data_contract.md`（数据契约）
- **基线**：`main@83c28979`
- **本文件性质**：**架构设计，不含实现**

---

## 0. 总体判断：V4 的九项能力，九种迁移难度

| # | 环节 | V4 实现成熟度 | V5 现状 | 迁移性质 | 难度 |
|---|---|---|---|---|---|
| 1 | 模型上传与校验 | 成熟（`save_uploaded_file` 真解析） | V5 有上传但**不校验** | **修复** | 低 |
| 2 | 模型加载（前端） | 成熟（GLTFLoader） | **零** | **移植** | 中 |
| 3 | 三维视口 | 成熟（TrackballControls + 场景管理） | **CSS 占位** | **移植 + 重建** | **高** |
| 4 | 牙齿分割 | 成熟（`predict_single` 已验收） | 工具已接、**前端不可见** | **接线** | 低 |
| 5 | 分割结果管理 | 成熟（manifest + FDI 命名） | **零展示** | **接线** | 中 |
| 6 | 牙齿实例管理 | 部分（单牙弹窗 + 列表） | **零** | **移植** | 中 |
| 7 | QC | 成熟（四态 + 面板） | 工具已接、**无展示** | **接线** | 低 |
| 8 | 导出 | 部分（zip + 桌面下载） | **零** | **重做**（桌面下载不可用） | 中 |
| 9 | 文件与产物管理 | 成熟（`files` 表 + `/output/`） | **零 UI** | **接线** | 中 |

**结论：九项里没有一项需要重写医学算法。** 全部是"移植前端 / 接线后端 / 修复校验"。

这是本设计最重要的一句话——它意味着**迁移风险主要在前端工程，不在医学正确性**。

---

## 1. 端到端链路（目标态）

```
① 上传              ② 校验              ③ 建病例
用户选文件    →   PathPolicy + 网格解析  →  cases 表 + files 表
     │                    │                     │
     ▼                    ▼                     ▼
 POST /api/v5/files    validation=validated   case_id 生成
     │
     ▼
④ 意图 → 计划        ⑤ 确认（票据）      ⑥ 执行
classify → build_plan → ConfirmGate → V5Executor → run_segmentation
     │                                        │
     │                                        ▼
     │                              ⑦ 产物落盘 + manifest
     │                                        │
     │                                        ▼
     │                              ⑧ artifacts 索引入库
     ▼                                        │
⑨ 展示                                        ▼
GET /api/v5/cases/<id>  ←──────────────  manifest + artifacts
     │
     ├──▶ 三维视口（three.js 本地）加载 tooth_*.stl
     ├──▶ 牙位列表（FDI 11-47）
     ├──▶ QC 面板（run_full_qc）
     └──▶ 导出（zip）
```

### 1.1 与 V4 链路的差异

| 环节 | V4 路径 | V5 路径 | 差异 |
|---|---|---|---|
| 上传 | `/api/files`（有校验） | `/api/v5/files`（**补齐校验**） | V5 补 S1/S2/S3 三段式 |
| 触发 | `/agent/v3/chat` 或前端按钮 | `/api/v5/chat` 或**快速分割入口** | 双模式（D02 之外，见 WP-D） |
| 确认 | `/api/tasks/<id>/confirm`（无票据） | 四入口统一票据 | 见 WP-A |
| 展示 | `/viewer` 单页 | `/v5` 工作台多区 | **新增** |
| 产物读取 | `/api/teeth/<sample>` | **复用** + 新增 `/api/v5/cases/<id>/artifacts` | 增量 |

**关键：V4 的 25 条路由一条不删。** V5 走自己的 blueprint，V4 路径作为兼容层保留到 M6。

---

## 2. 环节 1：模型上传与校验

### 2.1 V4 实现

| 项 | 位置 |
|---|---|
| 端点 | `app.py:381` `POST /api/files` |
| 校验函数 | `src/agent/context/upload.py` `save_uploaded_file()` |
| 校验内容 | 后缀白名单 + 真实网格解析（trimesh）+ 面片数 + 尺度 |
| 落盘 | 临时目录 → 校验通过才迁移 |

### 2.2 V5 目标

| 项 | 设计 |
|---|---|
| 端点 | `POST /api/v5/files`（已有，`v5_agent_api.py:220`） |
| 校验 | **调用同一个 `save_uploaded_file`**，不新写 |
| 落盘路径 | `<root>/data/processed/v5_uploads/<case_id>/<8hex>_<name>` |
| 返回 | `{file_id, original_filename, file_type, file_size, sha256, validation_status, mesh}` |

### 2.3 契约

**请求**：`multipart/form-data`

| 字段 | 必填 | 说明 |
|---|---|---|
| `files` | 是（可多个） | 网格文件 |
| `session_id` | 是 | 会话标识（**不作为身份**） |
| `case_id` | 否 | 已有病例则归属，否则新建 |

**成功响应**（200）：

```json
{
  "ok": true,
  "files": [{
    "file_id": "file_a1b2c3d4e5f6a7b8",
    "original_filename": "scan.obj",
    "file_type": "obj",
    "file_size": 15728640,
    "sha256": "9f2c...",
    "validation_status": "validated",
    "mesh": {"vertices": 128340, "faces": 256680, "bbox_mm": [52.1, 48.3, 41.7]}
  }],
  "case_id": "case_20261107_a3f9c1e2",
  "errors": null
}
```

**失败响应**：

| 场景 | HTTP | `error_code` |
|---|---|---|
| 无文件 | 400 | `INVALID_PARAM` |
| 格式不支持 | 400 | `UNSUPPORTED_FORMAT` |
| 超过大小上限 | 413 | `FILE_TOO_LARGE` |
| 解析失败/0 面片 | 422 | `MESH_INVALID` |
| 全部失败 | 400 | `UNSUPPORTED_FORMAT`（含 `errors[]`） |

### 2.4 存储规则

```
<root>/data/processed/v5_uploads/
└── case_20261107_a3f9c1e2/
    └── a3f9c1e2_scan.obj       ← <8hex>_<sanitized>
```

- 同一 Case 多次上传：不同 `8hex` 前缀，不覆盖
- `sha256` 相同则**复用已有 file_id**（去重），不重复落盘

### 2.5 错误处理

| 情况 | 处理 |
|---|---|
| 部分文件失败 | 成功的入库，失败的在 `errors[]` 返回，HTTP 200 |
| 全部失败 | HTTP 400，`errors[]` 含每项原因 |
| 磁盘满 | HTTP 500 `STORAGE_ERROR`，不留下半截文件 |
| `sha256` 重复 | 复用 `file_id`，`validation_status` 沿用首次结果 |

### 2.6 验收标准

| # | 判据 | 验证方式 |
|---|---|---|
| A1 | 上传合法 `.obj` → `validation_status == "validated"` | 集成测试 |
| A2 | 上传 `.obj` 后缀的文本文件 → 422 `MESH_INVALID` | 集成测试 |
| A3 | 上传 500MB 文件 → 413，磁盘无残留 | 集成测试 |
| A4 | 同文件上传两次 → 同一 `file_id`，磁盘只有一份 | 集成测试 |
| A5 | 上传路径含 `../` 的文件名 → 被 sanitize，不越界 | 单元测试 |

---

## 3. 环节 2-3：三维视口（核心，最高难度）

### 3.1 现状核查（关键约束）

| 项 | 事实 | 证据 |
|---|---|---|
| 本地 three.js | **完全没有** | `find . -iname "three*.js"` → 空 |
| V4 引用方式 | importmap + unpkg CDN | `teeth_viewer_web.html:1786-1794` |
| 依赖清单 | `three.module.js`、`TrackballControls.js`、`GLTFLoader`(9 处)、`STLLoader`(4 处)、`OBJLoader`(1 处) | `grep` |
| V5 视口 | CSS 渐变 + SVG 立方体 + emoji | `workbench.html:183-196` |

### 3.2 方案选择：为什么用 STL 而不是 GLB

V4 同时产出 `tooth_<FDI>.stl` 和 `tooth_<FDI>.glb`（`schemas.py:15-18` `ToothOutput`）。

| | GLB | STL |
|---|---|---|
| 格式复杂度 | glTF 2.0 二进制容器 + JSON + 访问器 | 80 字节头 + uint32 数量 + 50 字节/三角形 |
| 所需加载器 | `GLTFLoader.js`（~90KB，还依赖 `BufferGeometryUtils`） | `STLLoader.js`（~12KB）或**自研 60 行** |
| 颜色 | 可内嵌材质 | 无颜色（**但本项目不需要**，见下） |
| 本项目够用吗 | 够用但重 | **完全够用** |

**关键洞察：本项目的"牙齿分色"不是文件里的颜色，而是按 mesh 分配。**

证据：`v4_feature_inventory.md §3` 记录 V4 用「每颗牙独立 mesh + `vertexColors`」；`/api/teeth/<sample>` 返回的是**每颗牙一个独立文件**（`{name: "tooth_31.stl", glb_url: "..."}`）。

也就是说：14 颗牙 = 14 个独立 mesh，颜色由前端按 FDI 分配。**STL 完全能满足，不需要 GLB。**

**决定：V5 第一版只加载 STL，不引入 GLTFLoader。**

### 3.3 three.js 本地化方案

**必须 vendor 的文件（3 个）**：

| 文件 | 大小估算 | 来源 |
|---|---|---|
| `three.module.js` | ~1.2 MB | `unpkg.com/three@0.160.0/build/` |
| `TrackballControls.js` | ~20 KB | `unpkg.com/three@0.160.0/examples/jsm/controls/` |
| `STLLoader.js` | ~12 KB | `unpkg.com/three@0.160.0/examples/jsm/loaders/` |

**目标路径**：

```
src/ui/v5/vendor/three/
├── three.module.js
├── TrackballControls.js
├── STLLoader.js
└── LICENSE                    ← 必须保留（MIT）
```

**importmap 改为**：

```html
<script type="importmap">
{
  "imports": {
    "three": "/v5/vendor/three/three.module.js",
    "three/addons/": "/v5/vendor/three/"
  }
}
</script>
```

**版本锁定**：与 V4 完全一致（`0.160.0`）。理由：V4 的渲染效果已验收，换版本会引入不可控差异。

**这一步需要授权**：下载 3 个文件属于"引入外部静态资源"。虽不是 pip/npm 依赖，但仍是外部输入，需在 M2 申请时明确列出：
- 来源 URL
- 期望 sha256
- 落盘路径
- License 处理

**校验要求**：vendor 后必须记录 sha256，并在测试中断言（防止被替换）。

### 3.4 视口架构

```
┌─────────────────── V5Viewport（新模块）───────────────────┐
│                                                          │
│  ┌─────────────┐   ┌──────────────┐   ┌───────────────┐ │
│  │ SceneManager│   │ ModelLoader  │   │ SelectionMgr  │ │
│  │ ·scene      │   │ ·loadTooth() │   │ ·pick()       │ │
│  │ ·camera     │   │ ·dispose()   │   │ ·highlight()  │ │
│  │ ·renderer   │   │ ·onProgress  │   │ ·focus()      │ │
│  │ ·controls   │   └──────────────┘   └───────────────┘ │
│  └─────────────┘                                        │
│  ┌─────────────┐   ┌──────────────┐   ┌───────────────┐ │
│  │ MaterialMgr │   │ ViewControl  │   │ Lifecycle     │ │
│  │ ·colorOf()  │   │ ·reset()     │   │ ·mount()      │ │
│  │ ·wireframe()│   │ ·autoRotate()│   │ ·unmount()    │ │
│  │ ·opacity()  │   │ ·screenshot()│   │ ·disposeAll() │ │
│  └─────────────┘   └──────────────┘   └───────────────┘ │
└──────────────────────────────────────────────────────────┘
```

**六个子模块的职责边界**：

| 模块 | 只做 | 不做 |
|---|---|---|
| `SceneManager` | 持有 scene/camera/renderer/controls，驱动渲染循环 | 不加载模型、不改材质 |
| `ModelLoader` | 加载 STL → 生成 Mesh；管理加载失败 | 不决定颜色、不加入场景 |
| `MaterialMgr` | 按 FDI 给颜色、线框、透明度 | 不持有几何体 |
| `SelectionMgr` | Raycaster 拾取、高亮、单选/多选状态 | 不改数据 |
| `ViewControl` | 重置视角、自动旋转、截图 | 不碰业务 |
| `Lifecycle` | 挂载/卸载、全量 dispose、ResizeObserver | 不碰业务 |

### 3.5 资源释放（V4 的教训）

V4 的 `clearModel()` 只释放 geometry/material，**未 dispose 全部对象**（`v4_feature_inventory.md §3.14`）。

V5 必须做到**完整释放**：

```js
function disposeAll() {
  scene.traverse(obj => {
    if (obj.geometry) obj.geometry.dispose();
    if (obj.material) {
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      mats.forEach(m => {
        Object.values(m).forEach(v => {
          if (v && v.isTexture) v.dispose();
        });
        m.dispose();
      });
    }
  });
  scene.clear();
  renderer.dispose();
  renderer.forceContextLoss();   // ← V4 缺这一步
}
```

**验收要求**：连续加载/卸载 20 次后，`renderer.info.memory.geometries` 与 `textures` 回到基线值。

### 3.6 加载协议（与后端的契约）

**不需要新端点。** 复用现有两个：

1. `GET /api/teeth/<sample_name>` → `{code:0, teeth:[{name:"tooth_31.stl", glb_url:"/output/<s>/tooth_31.glb"}]}`
2. STL URL 由 `name` 推导：`/output/<sample>/<name>`

**但这不够** —— 缺少 FDI 数字、缺少 jaw、缺少 order。设计新增一个聚合端点：

```
GET /api/v5/cases/<case_id>/render-manifest
```

响应：

```json
{
  "ok": true,
  "case_id": "case_20261107_a3f9c1e2",
  "sample_id": "00OMSZGW_v431_20261107_101530",
  "jaw": "lower",
  "mode": "cut",
  "tooth_count": 14,
  "teeth": [
    {"fdi_id": 31, "stl_url": "/output/<s>/tooth_31.stl", "has_glb": true, "status": "succeeded"},
    ...
  ],
  "manifest_url": "/output/<s>/manifest.json",
  "warnings": ["NO_CUT_WARNING"],
  "detected": {"jaw": "lower", "jaw_confidence": 0.93}
}
```

**为什么新增而不是改造 `/api/teeth`**：
- `/api/teeth` 被 V4 前端消费，改格式会破坏 V4
- 新端点可以返回 FDI 数字、jaw、manifest 元数据，这些 V4 端点都没有

**FDI 来源**：`manifest.fdi_ids` + `manifest.teeth[].fdi_id`（`schemas.py:42-43`）。

### 3.7 错误处理矩阵

| 情况 | 前端表现 | 后端 |
|---|---|---|
| manifest 不存在 | 视口显示"该病例无分割结果" | 404 `MANIFEST_NOT_FOUND` |
| manifest 损坏 | "结果数据损坏，无法加载" | 422 `MANIFEST_INVALID` |
| 某个 STL 404 | 该牙显示为红色占位，"缺 1 颗牙"角标 | — |
| STL 解析失败 | 该牙跳过，其余正常 | — |
| WebGL 不可用 | 显示降级提示 + 牙位表格（纯 DOM） | — |
| 加载超过 30s | 显示进度 + 可取消 | — |
| 内存不足 | 提示"模型过大" | — |

**关键：任何一种失败，都不得显示"加载成功"或空视口无提示。**

### 3.8 验收标准（D02 明确要求）

> 静态 SVG、CSS 示意图、emoji、硬编码牙位图谱**不能作为真实三维功能验收依据**。

| # | 判据 | 判定方式 |
|---|---|---|
| B1 | 真实 `manifest.json` 驱动的 14 个 mesh 出现在场景中 | `scene.children` 中 mesh 数 == 14 |
| B2 | 鼠标拖拽能旋转、滚轮能缩放 | 相机矩阵变化 |
| B3 | 点击牙齿能选中并高亮 | `Raycaster` 命中，材质变化 |
| B4 | 单牙可聚焦（其余淡化） | 透明度变化 |
| B5 | 线框切换生效 | `material.wireframe` 翻转 |
| B6 | 截图产出非空 PNG | `toDataURL` 长度 > 1000 |
| B7 | 连续 20 次加载/卸载无内存泄漏 | `renderer.info.memory` 回基线 |
| B8 | **无网络时仍可用** | 断网后刷新，视口正常 |
| B9 | 硬编码牙位图谱已移除 | `grep "t-detected"` 不在 `renderTeeth` 中 |

**B8 是 M-B14 的核心验收项**：V4 断网即废，V5 必须离线可用。

**B9 是 M0-R-05 的关闭条件**：`renderTeeth()` 必须改为按 `manifest.fdi_ids` 渲染，无数据时显示空态。

---

## 4. 环节 4：牙齿分割

### 4.1 V4 → V5 的映射

| 层 | V4 | V5 | 状态 |
|---|---|---|---|
| 算法 | `predict_single` / `predict_single_enhanced` | **复用，不改** | 已验收 |
| 后端封装 | `SegmentationBackend.run()` | **复用，不改** | 已验收 |
| 工具 | `run_segmentation`（SAFE_ACTION，需确认） | **复用** | 已接 |
| 编排 | `execute_plan` | `V5Executor` + `execute_plan` 两条 | **双路径，需统一** |
| 触发 | `/agent/v3/chat` | `/api/v5/chat` | 已接 |

### 4.2 双编排路径问题（M1 发现的架构风险）

| 路径 | 入口 | 编排 | 确认 |
|---|---|---|---|
| P1 | `/api/v5/chat` | `V5Executor.execute()` | 计划层 `confirm_step` |
| P2 | `/api/tasks/<id>/confirm` | `execute_plan(confirm=True)` | 无 |

**两条路径写同一个 `tasks.plan_json`，但更新方式不同**：
- P1 走 `_persist_task_state`（`agent_core.py:206`）
- P2 走 `_on_event` 回调里的 `self.tasks.update(task_id, plan=plan.to_dict())`（`service.py:216`）

**风险**：P1 执行中，P2 也确认同一任务 → 两处同时写 plan_json → 后写覆盖先写。

**设计裁定（M1-B-01）**：**同一任务同时只允许一个执行路径。** 在 `tasks` 表新增逻辑标记（不新增列，用 `worker_id` + 状态判断），或在 `ConfirmGate` 中把"任务状态为 RUNNING"作为拒绝条件（WP-A §2.5 第 6 项已覆盖）。

**结论**：不需要新机制，WP-A 的状态检查已解决。但**必须在实施时验证**。

### 4.2b 双路径的功能差异：V5 缺 `sample_id` 回填（M1-R-32）

**两条路径不只是"更新方式不同"，功能能力也不同。**

| 能力 | V4 `execute_plan` | V5 `V5Executor.execute()` |
|---|---|---|
| 分割后把真实 `sample_id` 回填给下游步骤 | **有**（`planner.py:358-364`，覆盖 6 个工具） | **无**（`grep sample_id executor_v5.py` → 零命中） |
| 按 `detect_jaw` 结果回填 `jaw` 到分割步骤 | 有（`planner.py:345-349`） | **无** |
| 把 `duration_ms` 写入 step | 无 | 记在 report 里但 `_sync_plan` 丢弃 |

**后果链**：

```
上传新文件 → SEGMENTATION 意图
  → sample = None（intent.py:54）
  → planner_v5.py:89 生成 qc 步骤 {"sample_id": sample or ""} = ""
  → V5Executor 不回填
  → run_quality_control(sample_id="")
  → run_full_qc("", root) → run_result_qc 的 sample_dir = root/output/
  → _manifest() → None → Check("manifest", FAIL, ...)  （qc.py:117-123）
  → overall = FAIL → _evaluate 返回 {"ok": False}
  → 步骤 failed → plan failed
```

**用户在 V5 里"分割这个文件"，分割会成功、产物会落盘，但任务显示失败。**

**处置（M2 实施）**：在 `V5Executor.execute()` 里补一段与 `planner.py:358-364` 等价的回填：

```python
# 伪代码，放在 step 成功后、进入下一步之前
if step.action == "run_segmentation" and verdict["ok"]:
    real_sample = (result.data or {}).get("sample_id") or \
                  Path((result.data or {}).get("output_dir", "")).name
    for later in plan.steps:
        if later.step_id in pending and later.action in (
                "get_sample_info", "run_quality_control", "get_metrics",
                "get_render_summary", "prepare_report", "export_report"):
            if not later.args.get("sample_id"):
                later.args["sample_id"] = real_sample
# 同理：detect_jaw 成功后把 jaw 回填给 run_segmentation 的 jaw="auto"
```

**同步要求**：`_sync_plan`（`agent_core.py:251`）应把 `duration_ms` 一并写入 step，供 WP-D §3.2 的任务区展示。

**这一条是本设计对 M0 结论的修正**：M0 把 `M-C01 基础分割` 标为 `INTEGRATED` 过于宽松——工具确实执行了，但**用户拿不到成功结果**。正确等级是 `IMPLEMENTED + 被 M1-R-32 阻塞`。

**这是"接口连通"与"数据连通"的区别**，也是 M1 一致性核验的最大收获。

### 4.3 参数契约

`RunSegmentationArgs`（`project_tools.py`）：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `input_path` | str | 必填 | **经 `PathPolicy.check_read`** |
| `jaw` | `lower`/`upper`/`auto` | `auto` | `auto` 时先 `detect_jaw` |
| `mode` | `auto`/`cut`/`no_cut` | `auto` | 牙冠域切割 |
| `output_dir` | str? | None | 需 `is_relative_to(output_root)` |
| `overwrite` | bool | False | 建议恒 False |

**V5 不改参数。** 但必须新增：`case_id`（可选），用于产物归属。

### 4.4 超时与进度

| 项 | 现状 | 设计 |
|---|---|---|
| 工具超时 | `RE0_SEG_TIMEOUT` 默认 **900s**（`project_tools.py:185`） | 保持 |
| 前端超时 | `DEFAULT_TIMEOUT=15000`（`api_client.js`） | **必须改** |
| 实测耗时 | 25.2s（结项报告 §3.1） | — |
| SSE deadline | 600s（`app.py:530-575`） | **与 900s 冲突** |

**设计（与 WP-A 呼应）**：

| 调用类型 | 超时 | 通道 |
|---|---|---|
| 上传 | 120s | 同步 |
| 只读查询 | 15s | 同步 |
| **分割触发** | **5s**（只返回 task_id，不等结果） | 同步 |
| **分割结果** | 轮询 2s / 或 SSE | **异步** |

**核心：分割必须异步化。** 当前 `V5Executor.execute()` 在请求线程内同步跑完（`agent_core.py:93`），25s 必然撞 15s 超时。

**这是 M1-B 的关键架构决策（M1-B-02）：`/api/v5/chat` 不等待工具执行完成，只返回 `task_id` + `status=RUNNING`。**

异步化的最小改动：
1. `V5Agent.handle()` 内的 `executor.execute()` 改为 `executor.submit(...)`（`TaskExecutor` 已存在，`service.py:41` `max_workers=1`）
2. 响应立即返回
3. 前端轮询 `GET /api/v5/tasks/<id>` 或订阅 SSE

**注意**：`TaskExecutor(max_workers=1)` 意味着**同时只能跑一个分割**。这是当前设计，M2 保持不变（单机医学工作站，串行执行是合理的）。

### 4.5 验收标准

| # | 判据 |
|---|---|
| C1 | 上传真实网格 → 触发分割 → 产物落盘 → `manifest.json` 可解析 |
| C2 | 牙数与 `manifest.fdi_ids` 长度一致 |
| C3 | 前端不因 15s 超时中断 |
| C4 | 分割失败时任务状态为 `FAILED`，不出现假 `COMPLETED` |
| C5 | 同一输入重复分割生成**新目录**，不覆盖旧产物 |

---

## 5. 环节 5-6：结果管理与牙齿实例

### 5.1 数据来源

```
manifest.json
├── sample_id, jaw, mode, status
├── input:  {path, sha256}
├── model:  {path, sha256}
├── re0_git
├── fdi_ids: [31,32,...]
├── teeth: [{fdi_id, stl_path, glb_path}, ...]
├── warnings: []
└── detected: {jaw, jaw_confidence, ...}
```

### 5.2 牙齿实例契约

| 字段 | 来源 | 用途 |
|---|---|---|
| `fdi_id` | `teeth[].fdi_id` | 唯一标识、牙位显示 |
| `quadrant` | 由 FDI 推导（`fdi // 10`） | 象限分组 |
| `tooth_name` | 由 FDI 推导（中文牙名） | 显示 |
| `stl_url` | `/output/<sample>/tooth_<fdi>.stl` | 3D 加载 |
| `status` | `succeeded` / `missing` | 列表状态 |
| `metrics` | `agent/metrics.json` 按 FDI 取 | 单牙指标 |
| `qc_flags` | `run_result_qc` 输出 | 问题标记 |

**FDI → 牙名映射**：已有 `explain_fdi` 工具（`project_tools.py:161`），**复用，不重写**。

### 5.3 牙位图谱的正确实现（关闭 M0-R-05）

**现状（错误）**：
```js
// workbench.html:456-469
up.forEach(t => {
  else d.className = 'tooth t-detected';   // ← 无条件全绿
});
```

**目标（正确）**：

```js
function renderTeeth(fdiIds) {
  if (!fdiIds || fdiIds.length === 0) {
    renderEmptyState("尚无分割结果");      // ← 空态，不是全绿
    return;
  }
  const present = new Set(fdiIds);
  ALL_FDI.forEach(fdi => {
    const el = makeToothEl(fdi);
    if (WISDOM.includes(fdi))       el.className = 'tooth t-unsupported';
    else if (present.has(fdi))      el.className = 'tooth t-detected';
    else                            el.className = 'tooth t-absent';   // ← 新增态
    el.onclick = () => selectTooth(fdi);
  });
}
```

**新增 `t-absent` 样式**（灰白，区别于 `t-unsupported` 的虚线）。

**验收**：无病例时页面不出现任何 `t-detected`。

### 5.4 验收标准

| # | 判据 |
|---|---|
| D1 | 牙位图谱由 `manifest.fdi_ids` 驱动，非硬编码 |
| D2 | 无数据时显示空态，零 `t-detected` |
| D3 | 点击牙位 → 3D 视口聚焦该牙 |
| D4 | 单牙指标来自 `metrics.json`，非前端计算 |

---

## 6. 环节 7：QC

### 6.1 现状

| 项 | 状态 |
|---|---|
| 工具 `run_quality_control` | 已注册、已被 planner 调用（`planner_v5.py:89,94`） |
| 端点 `/api/qc/<sample_id>` | 存在（`app.py:567`） |
| 返回结构 | `{sample_id, overall, note, reports:[...]}`（`qc.py:243-246`） |
| 四态 | `PASS / WARNING / FAIL / NOT_EVALUATED` |
| V5 展示 | **零**（`thumb-card` 写"QC 概览"但 div 空） |

### 6.2 设计

**不新增端点，复用 `/api/qc/<sample_id>`。**

但需要一层适配：V5 用 `case_id`，QC 用 `sample_id`。映射通过 `artifacts` 表或 `cases` 的 `sample_id` 字段。

**建议：`cases` 表增加 `sample_id` 字段**（`manifest.sample_id` 的副本）。理由：Case → sample 是一对一（M1C-D03 选①时），存一份避免每次查 artifacts。

### 6.3 QC 展示契约

```json
{
  "code": 0,
  "sample_id": "00OMSZGW_v431_20261107_101530",
  "overall": "WARNING",
  "note": "程序质检 PASS ≠ 医学正确；视觉判断需独立流程或人工复核",
  "reports": [
    {"category": "result", "overall": "WARNING", "checks": [...], "warnings": [...]},
    {"category": "output", "overall": "PASS", "checks": [...]},
    {"category": "task",   "overall": "PASS", "checks": [...]}
  ]
}
```

**前端渲染规则**：
- `overall` 徽标颜色：PASS 绿 / WARNING 黄 / FAIL 红 / NOT_EVALUATED 灰
- **`note` 必须展示**（"程序质检 PASS ≠ 医学正确"）——这是医学软件的责任声明，不能隐藏
- 每类 `checks[]` 可折叠，失败项默认展开

### 6.4 验收标准

| # | 判据 |
|---|---|
| E1 | QC 面板显示真实 `run_full_qc` 结果 |
| E2 | 四态颜色正确 |
| E3 | `note` 文案展示，不可隐藏 |
| E4 | FAIL 时对应牙位在图谱上标红 |

---

## 7. 环节 8：导出

### 7.1 现状：V4 的导出方式不可用

| V4 方式 | 问题 |
|---|---|
| `POST /api/download-to-desktop` | **写到服务器本机桌面**（`app.py:1248`）——多机场景语义错误，且无认证下可滥用 |
| `export_report`（zip） | 写到 `output/_reports/`，用户拿不到 |

**结论：V4 的导出不是"用户体验"级的导出，是"服务器运维"级的导出。**

### 7.2 设计：三种导出，全部走浏览器下载

| 类型 | 内容 | 实现 |
|---|---|---|
| **单牙导出** | 选中牙的 STL | `GET /api/v5/cases/<id>/teeth/<fdi>/download` → `Content-Disposition: attachment` |
| **整例导出** | zip（manifest + 全部 STL + metrics） | `GET /api/v5/cases/<id>/export?fmt=zip` |
| **报告导出** | zip（manifest + metrics + renders） | 复用 `export_report` 工具生成，再下载 |

**关键：`Content-Disposition: attachment` 让浏览器处理保存，不依赖服务器桌面路径。**

### 7.3 路径与命名

```
<root>/exports/case_<id>/
├── 00OMSZGW_seg_20261107_1020.zip
└── tooth_31.stl                    ← 单牙导出（临时，下载后可删）
```

**临时文件清理**：单牙导出每次生成临时文件，超过 24h 或超过 50 个时清理。

### 7.4 验收标准

| # | 判据 |
|---|---|
| F1 | 浏览器能下载到文件，不写服务器桌面 |
| F2 | zip 内容完整（STL 数 == manifest.fdi_ids 长度） |
| F3 | 下载文件名含病例名与时间戳 |
| F4 | 并发下载不互相覆盖 |

---

## 8. 环节 9：文件与产物管理

### 8.1 设计

| 能力 | 端点 | 说明 |
|---|---|---|
| 病例列表 | `GET /api/v5/cases` | 分页、状态过滤 |
| 病例详情 | `GET /api/v5/cases/<id>` | 含 tasks、artifacts 摘要 |
| 产物列表 | `GET /api/v5/cases/<id>/artifacts` | 按 kind 分组 |
| 产物下载 | `GET /api/v5/artifacts/<id>/download` | 流式 |
| 产物核验 | `POST /api/v5/cases/<id>/verify` | 重算 sha256，更新 status |

### 8.2 与 V4 的兼容

V4 的 `/api/samples`、`/api/teeth/<s>`、`/output/<path>` **全部保留**。V5 新端点是增量，不改旧的。

**双读期**：M2~M4 期间，病例列表可能同时来自 `/api/samples`（V4，扫目录）和 `/api/v5/cases`（V5，查 DB）。**两个来源必须能对齐**，否则用户会看到两套不一致的列表。

**对齐规则**：`cases.sample_id` 与 `output/<sample_id>` 一一对应。凡 `output/` 下的目录，若 DB 无对应 case，则 `GET /api/v5/cases` 应**自动补建**（lazy migration）或明确排除并提示。

**建议：lazy migration**——首次访问时，扫 `output/` 补建缺失的 case。理由：避免用户看到"V4 有 20 个病例、V5 只有 3 个"。

### 8.3 验收标准

| # | 判据 |
|---|---|
| G1 | 病例列表数量 == `output/` 下有效产物目录数 |
| G2 | 产物列表的每个条目文件真实存在 |
| G3 | 核验后 `missing` 状态正确反映文件缺失 |

---

## 9. 错误处理总表

| 层 | 错误类型 | HTTP | `error_code` | 用户文案 |
|---|---|---|---|---|
| 上传 | 格式不支持 | 400 | `UNSUPPORTED_FORMAT` | 仅支持 .obj/.stl/.ply |
| 上传 | 过大 | 413 | `FILE_TOO_LARGE` | 文件超过 200MB |
| 上传 | 网格无效 | 422 | `MESH_INVALID` | 文件无法解析为三维网格 |
| 分割 | 输入不存在 | 404 | `FILE_NOT_FOUND` | 找不到输入文件 |
| 分割 | 路径越界 | 403 | `PATH_OUT_OF_BOUNDS` | 文件路径不在允许范围内 |
| 分割 | 需要确认 | 403 | `CONFIRMATION_REQUIRED` | 该操作需要确认 |
| 分割 | 执行失败 | 500 | `TOOL_EXECUTION_FAILED` | 分割失败：{原因} |
| 分割 | 超时 | 504 | `TOOL_TIMEOUT` | 执行超时，请稍后重试 |
| 展示 | manifest 缺失 | 404 | `MANIFEST_NOT_FOUND` | 该病例还没有分割结果 |
| 展示 | manifest 损坏 | 422 | `MANIFEST_INVALID` | 结果数据损坏 |
| 展示 | STL 缺失（单牙） | 部分成功 | — | 该牙文件缺失（其余正常显示） |
| QC | 无产物 | 404 | `ARTIFACT_NOT_FOUND` | 无法质检：尚无产物 |
| 导出 | 无产物 | 404 | `ARTIFACT_NOT_FOUND` | 没有可导出的内容 |

**统一原则：错误必须能被用户理解，且不得伪装成功。**

---

## 10. 迁移顺序（与依赖图一致）

```
Step B1  vendor three.js + importmap 切换        ← 零依赖，可先做
Step B2  V5Viewport 六模块骨架 + 空场景           ← 依赖 B1
Step B3  GET /api/v5/cases/<id>/render-manifest  ← 零依赖，可与 B1 并行
Step B4  ModelLoader 加载 STL + 分色             ← 依赖 B2 + B3
Step B5  SelectionMgr（Raycaster 拾取）           ← 依赖 B4
Step B6  ViewControl（重置/旋转/截图/线框）        ← 依赖 B4
Step B7  Lifecycle（dispose 全量）               ← 依赖 B4
Step B8  牙位图谱改为数据驱动（关闭 M0-R-05）      ← 依赖 B3
Step B9  分割异步化（M1-B-02）                    ← 依赖 WP-A 票据
Step B10 QC 面板                                 ← 依赖 B4（可选）
Step B11 导出三通道                               ← 依赖 B4
Step B12 病例/产物管理 API + UI                   ← 依赖 WP-C artifacts 表
```

**B1/B3/B8 可完全并行**；B4 是关键路径；B9 依赖安全改造。

---

## 11. 本设计的边界

1. **不含实现代码。** 所有片段为示意。
2. **未下载 three.js。** §3.3 是方案，M2 需单独授权。
3. **未修改任何前端文件。** `workbench.html` 保持原样。
4. **未修改任何后端文件。** 新端点设计在 M2 实施。
5. **§3.2 的"用 STL 不用 GLB"是本设计的核心简化**，若后续证明 STL 不够（如需要材质/动画），需重新评估。

---

## 12. 四个待裁定项

| 编号 | 事项 | 选项 | 影响 |
|---|---|---|---|
| **M1B-D01** | three.js 本地化方式 | ①vendor 3 个文件（建议）②vendor 全套 ③继续 CDN | 决定能否离线 |
| **M1B-D02** | 分割是否异步化 | ①异步（建议）②保持同步但延长超时 | 决定 15s 超时问题能否解决 |
| **M1B-D03** | 用 STL 还是 GLB | ①STL（建议，省一个加载器）②GLB（与 V4 一致） | 影响 vendor 文件数 |
| **M1B-D04** | 病例列表是否 lazy migration | ①是（建议）②否，只显示 DB 有的 | 影响用户是否看到"病例变少" |

**M1B-D03 需要你确认**：选 STL 意味着放弃 GLB 的材质能力。当前项目不需要材质（颜色由前端分配），但如果你预期未来要展示纹理贴图，现在选 GLB 更稳。

---

**WP-B 设计完成。等待与 WP-A/C/D 联合一致性核验。**
