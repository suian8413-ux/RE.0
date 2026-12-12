# M1.2 D13 · 文件冲突矩阵

**文档编号：** V5-M1.2-D13
**所属工作包：** WP-D
**输入：** M1 实施计划的 24 个 Step（`S-P0-1` ~ `S-P3-4`）+ 本轮新增发现

---

## 0. 冲突的定义

| 类型 | 定义 | 处置 |
|---|---|---|
| **硬冲突** | 两个 Step 修改**同一文件的同一区域**（同一函数/同一段 HTML） | **必须串行**，不能并行 |
| **软冲突** | 修改同一文件的**不同区域** | 可并行，但第二个需 rebase；**需人工核对语义** |
| **无冲突** | 不同文件 | 可并行 |

**关键认知**：`git merge` 能自动合并 ≠ 语义正确。**软冲突也必须人工核对。**

---

## 1. Step × 文件 完整矩阵

### 1.1 P0 批次（9 → 8 个，S-P0-6 已取消）

| Step | 目标 | 新增文件 | 修改文件 |
|---|---|---|---|
| `S-P0-1` | `PathPolicy` | `src/agent/security/path_policy.py` | — |
| `S-P0-2` | 三处路径校验接入 | — | `project_tools.py`（`_validate_input_path:231`、`:420`、`check_mesh`）<br>`app.py`（`:572`、`:996`、`:1253`、`:1280`） |
| `S-P0-3` | 上传三段式 | — | `v5_agent_api.py:220-272`<br>`context/upload.py`<br>`context/store.py`（`FileStore.add`） |
| `S-P0-4` | Grant 签发/验签 | `src/agent/security/grant.py` | — |
| `S-P0-5` | `ConfirmGate` | `src/agent/security/confirm_gate.py` | `tools/executor.py` |
| ~~`S-P0-6`~~ | ~~H08 端点~~ | — | **已取消（`M1.1-N01`）** |
| `S-P0-7` | 入口接入 + 移除文本授权 | — | `v5_agent_api.py:94-217`<br>`app.py:519-528`、`:426-500`、`:636`<br>`chat/agent.py:100-104`<br>**`src/ui/v5/js/api_client.js`（新）**<br>**`src/ui/v5/pages/workbench.html`（新）** |
| `S-P0-8` | `side_effects` + 门禁规则 | — | `project_tools.py`（14 个 `ToolSpec`）<br>`tools/executor.py` |
| `S-P0-9` | 绑定地址 | — | `run.py:200`、`app.py:1339` |

### 1.2 P1 批次（7 个）

| Step | 目标 | 新增文件 | 修改文件 |
|---|---|---|---|
| `S-P1-0` | three.js vendor | `src/ui/v5/vendor/three.module.js`<br>`TrackballControls.js`<br>`STLLoader.js`<br>`LICENSE` | — |
| `S-P1-1` | `V5Viewport` 骨架 | `src/ui/v5/js/viewport/{scene,loader,material,selection,controls,lifecycle}.js` | `workbench.html`（importmap + `<div id="viewport">`） |
| `S-P1-2` | H11 `render-manifest` | `src/server/v5_render_api.py` | — |
| `S-P1-3` | `ModelLoader` | — | `viewport/loader.js` |
| `S-P1-4` | `SelectionMgr` | — | `viewport/selection.js` |
| `S-P1-5` | `ViewControl` | — | `viewport/controls.js` |
| `S-P1-6` | `Lifecycle` | — | `viewport/lifecycle.js` |

### 1.3 P2 批次（4 个）

| Step | 目标 | 新增文件 | 修改文件 |
|---|---|---|---|
| `S-P2-1` | `cases` 表 | — | `context/store.py`（`_SCHEMA`） |
| `S-P2-2` | `artifacts` 表 | `scripts/backfill_artifacts.py` | `context/store.py` |
| `S-P2-3` | `tasks.case_id` | — | `context/store.py`（`ALTER TABLE`） |
| `S-P2-4` | lazy migration | `scripts/lazy_migrate_cases.py` | — |

### 1.4 P3 批次（4 个）

| Step | 目标 | 新增文件 | 修改文件 |
|---|---|---|---|
| `S-P3-1` | 分割异步化 | `src/server/v5_task_api.py`（H19/H20） | `v5/agent_core.py:93` |
| `S-P3-2` | 牙位图谱数据化 | `src/ui/v5/js/teeth_grid.js` | `workbench.html:456-469` |
| `S-P3-3` | QC 面板 | `src/ui/v5/js/qc_panel.js` | `workbench.html`（QC 区） |
| `S-P3-4` | 导出三通道 | `src/server/v5_export_api.py` | — |

---

## 2. 冲突检测

### 2.1 原始冲突（不拆分、不调整）

| 文件 | 涉及 Step | 批次跨度 | 类型 | 严重度 |
|---|---|---|---|---|
| **`v5_agent_api.py`** | `S-P0-3`、`S-P0-7`、`S-P1-2` | **P0/P1** | **硬**（同一函数 `register_v5_blueprint` 内） | **高** |
| **`workbench.html`** | `S-P0-7`、`S-P1-1`、`S-P3-2`、`S-P3-3` | **P0/P1/P3** | **软**（不同区域）但跨 3 批次 | **高** |
| **`project_tools.py`** | `S-P0-2`、`S-P0-8` | P0 | **软**（不同函数） | 中 |
| **`app.py`** | `S-P0-2`、`S-P0-7`、`S-P0-9` | P0 | **软** | 中 |
| **`context/store.py`** | `S-P0-3`、`S-P2-1`、`S-P2-2`、`S-P2-3` | **P0/P2** | **软** | 中 |
| **`tools/executor.py`** | `S-P0-5`、`S-P0-8` | P0 | **硬**（同一函数 `execute`） | **高** |
| `chat/agent.py` | `S-P0-7` | — | 无 | — |
| `v5/agent_core.py` | `S-P3-1` | — | 无 | — |
| `run.py` | `S-P0-9` | — | 无 | — |
| `viewport/*.js` | `S-P1-3`~`S-P1-6` 各一个 | P1 | 无（不同文件） | — |

**7 个文件存在冲突，其中 2 个是硬冲突（`v5_agent_api.py`、`executor.py`），1 个跨 3 批次（`workbench.html`）。**

### 2.2 最重要的一条：`workbench.html` 跨三个批次

| Step | 改哪个区域 | 行号 |
|---|---|---|
| `S-P0-7` | `confirmStep()` 传指纹 | `:426-429` |
| `S-P1-1` | importmap + `<div id="viewport">` 内容 | `:183-196`、`:1786`（近似） |
| `S-P3-2` | `renderTeeth()` | `:456-469` |
| `S-P3-3` | QC 区渲染 | 待定 |

**四个 Step，三个批次，一个文件。**

**M1.2 计划书只讨论了 `v5_agent_api.py` 的拆分，完全没有提到这个。**

### 2.3 但耦合度经核验为零（推翻初稿的风险判断）

**初稿曾推测**：`renderTeeth()` 依赖视口内的 DOM 元素，`S-P1-1` 替换视口结构会导致 `S-P3-2` 静默失效。

**核验结果：不成立。**

```javascript
// workbench.html:456-469
function renderTeeth() {
  const up = [11,12,13,14,15,16,17,'',21,22,23,24,25,26,27,''];
  const row = $('teethRow');           // ← 唯一 DOM 依赖
  row.innerHTML = '';
  up.forEach(t => { ... });            // ← 硬编码 FDI，无外部数据
}
```

```html
<!-- :183-196 视口区域，元素 ID 全部以 vp- 开头 -->
<div class="wb-viewport" id="viewport">
  <div class="vp-toolbar">🖐 ⟳ 🔍 📏 💡 ⬇</div>
  <div class="vp-tools-r">👁 🦷 🎯 ▦ ⤢</div>
  <svg class="vp-cube">…</svg>
  <div class="vp-empty" id="vpEmpty">…</div>
  <div class="vp-status">视口：待接入</div>
</div>
```

**`renderTeeth()` 只依赖 `#teethRow`，与 `#viewport` 及其子元素无任何交集。**

**因此**：
- `S-P1-1` 与 `S-P3-2` 是**软冲突（不同区域、无逻辑耦合）**，不是硬冲突
- **「合并能通过、运行才炸」的风险不存在**
- 但仍是同一文件，仍需 rebase + 人工核对

**这个核验结果降低了 §3.3 方案 A 的必要性**——从「必须预抽取」降为「建议预抽取」。

**保留建议的理由变成**：502 行 HTML 里混着 4 个不相关的功能区块，并行开发时 rebase 成本高。抽取是**工程效率优化**，不是**正确性要求**。

**必须诚实标注这个变化**：初稿把风险说重了。

---

## 3. 拆分后的变化

### 3.1 `v5_agent_api.py` → 5 个文件

| 原 Step | 拆分后目标文件 | 导出装饰器数 |
|---|---|---|
| `S-P0-3` | `v5_files_api.py` | 1 |
| `S-P0-7` | `v5_chat_api.py` | 1 |
| `S-P1-2` | `v5_render_api.py`（新建） | 1 |

**结果：3 个 Step 分别改 3 个不同文件 → 硬冲突消除。**

**且 `S-P0-3` 与 `S-P0-7` 同属 P0 批次，原本就可能串行；关键是 `S-P1-2` 不再被 P1 阻塞在当前文件上。**

### 3.2 `executor.py` 的硬冲突（`S-P0-5` + `S-P0-8`）

两者都改 `execute()`：

- `S-P0-5` 加 `ConfirmGate.authorize` 调用
- `S-P0-8` 改门禁判定规则（`requires_confirmation` → `requires_confirmation OR side_effects`）

**这两个改动在同一个函数体内，且逻辑上互相依赖**：`S-P0-5` 的 gate 需要一个「是否需要授权」的判定，而这个判定正是 `S-P0-8` 要改的。

**处置：合并为一个 Step，或强制严格串行（P0-8 先做，P0-5 后做）。**

**建议合并**：它们改的是同一件事的两半（「怎么判定」+「判定后怎么校验」）。拆开会让中间状态不完整（`S-P0-8` 改完判定规则，但没有 gate 执行它，等于规则空转）。

**记为 D13-01 待裁定。**

### 3.3 `workbench.html` 的处置

**无法靠「拆文件」解决**，因为 HTML 是单文件。

**三个可选方案**：

| 方案 | 做法 | 代价 |
|---|---|---|
| **A 预抽取** | 在 P0 阶段一次性把视口、牙位图谱、QC 区抽成独立 JS 模块，`workbench.html` 只留骨架 | **前置改动大**（一次性），但之后 4 个 Step 各自改独立文件 |
| B 强制串行 | P0-7 → P1-1 → P3-2 → P3-3 严格顺序 | **P1 与 P3 无法并行**，工期 +3~4 天 |
| C 接受软冲突 | 并行，靠 rebase + 人工核对 | 有「静默失效」风险 |

**选 A。**

**理由**：
- 方案 A 的「预抽取」本身就是 `S-P1-1` 要做的事（它要建 6 个 viewport js）
- 只需把「牙位图谱」和「QC 区」也一起抽出来，**多花约半天**
- 之后 P1/P3 完全并行

**方案 A 的具体形态**：

```
src/ui/v5/
├── pages/workbench.html        ← 只保留骨架 + <script type="module">
├── js/
│   ├── api_client.js           ← S-P0-7 改
│   ├── viewport/…（6 个）      ← S-P1-1 建，S-P1-3~6 各改一个
│   ├── teeth_grid.js           ← S-P1-1 抽取，S-P3-2 改
│   ├── qc_panel.js             ← S-P1-1 抽取，S-P3-3 改
│   └── plan_confirm.js         ← S-P1-1 抽取，S-P0-7 改
```

**这样 `workbench.html` 只在 `S-P1-1` 时改一次。**

**但这引入一个新的顺序依赖**：`S-P0-7` 要改 `plan_confirm.js`，而它由 `S-P1-1` 创建。

**解决**：`S-P1-1` 的「抽取」部分**提前到 P0 执行**，作为 `S-P0-0`（纯重构，无功能变化）。

**记为 `S-P0-0`（新增，见 D19）。**

---

## 4. 调整后的冲突矩阵

| 文件 | 涉及 Step | 冲突 | 处置 |
|---|---|---|---|
| `security/path_policy.py` | `S-P0-1` | 无 | — |
| `security/grant.py` | `S-P0-4` | 无 | — |
| `security/confirm_gate.py` | `S-P0-5` | 无 | — |
| `tools/executor.py` | `S-P0-5` + `S-P0-8` | **硬** | **合并为 `S-P0-5`** |
| `project_tools.py` | `S-P0-2` + `S-P0-8` | 软 | 串行（P0-2 先） |
| `app.py` | `S-P0-2` + `S-P0-7` + `S-P0-9` | 软 | 串行（同批次内顺序执行） |
| `chat/agent.py` | `S-P0-7` | 无 | — |
| `run.py` | `S-P0-9` | 无 | — |
| `v5_chat_api.py` | `S-P0-7` | 无 | — |
| `v5_files_api.py` | `S-P0-3` | 无 | — |
| `v5_render_api.py` | `S-P1-2` | 无 | — |
| `v5_task_api.py` | `S-P3-1` | 无 | — |
| `v5_export_api.py` | `S-P3-4` | 无 | — |
| `v5_state.py` / `v5_blueprint.py` | `S-P0-0`（拆分） | 无 | — |
| `context/upload.py` | `S-P0-3` | 无 | — |
| `context/store.py` | `S-P0-3` + `S-P2-1` + `S-P2-2` + `S-P2-3` | 软（跨 P0/P2） | **P2 的三步合并为一个 `S-P2-1`** |
| `v5/agent_core.py` | `S-P3-1` | 无 | — |
| `workbench.html` | `S-P0-0`（抽取） | 无（之后无人改） | — |
| `js/api_client.js` | `S-P0-7` | 无 | — |
| `js/plan_confirm.js` | `S-P0-7` | 无 | — |
| `js/teeth_grid.js` | `S-P3-2` | 无 | — |
| `js/qc_panel.js` | `S-P3-3` | 无 | — |
| `viewport/scene.js` | `S-P1-1` | 无 | — |
| `viewport/loader.js` | `S-P1-3` | 无 | — |
| `viewport/selection.js` | `S-P1-4` | 无 | — |
| `viewport/controls.js` | `S-P1-5` | 无 | — |
| `viewport/lifecycle.js` | `S-P1-6` | 无 | — |

**调整后：硬冲突 0 个，软冲突 2 个（`project_tools.py`、`app.py`，均在同批次内串行即可）。**

---

## 5. 批次依赖图（调整后）

```
P0（串行，共 10 步）
  S-P0-0 API 拆分 + 前端抽取（纯重构，无行为变化）
    ↓
  S-P0-1 PathPolicy ─────────┐
  S-P0-2 路径接入（依赖 1）   │ 可并行
  S-P0-4 Grant               │
  S-P0-5 Gate+side_effects（依赖 4）─┘
    ↓
  S-P0-3 上传三段式（依赖 1、S-P0-0）
  S-P0-7 入口接入（依赖 4、5、S-P0-0）
  S-P0-9 绑定地址（独立）
    ↓
P1（S-P1-0 授权闸门通过后，可全部并行）
  S-P1-0 vendor → S-P1-1 骨架 → S-P1-2/3/4/5/6
    ↓
P2（可与 P1 并行）
  S-P2-1 三表合并（依赖 S-P0-0）
    ↓
P3（依赖 P0 + P1 + P2 验收）
  S-P3-1 异步化
  S-P3-2 牙位图谱（依赖 S-P1-1 抽取）
  S-P3-3 QC 面板
  S-P3-4 导出
```

**关键变化**：
- P0 从 9 步变 **10 步**（新增 S-P0-0）
- `S-P2-1~4` 从 4 步合并为 **1 步**（因为它们都改 `store.py`）
- `S-P0-5` 与 `S-P0-8` 合并

**调整后 Step 总数：10 + 7 + 1 + 4 = 22**（原 24，取消 1 个 H08，合并 3 个，新增 2 个）

---

## 6. 一个必须承认的代价

**`S-P0-0`（API 拆分 + 前端抽取）是一个纯重构，不修复任何漏洞。**

| 项 | 数值 |
|---|---|
| 新增文件 | 6 个 Python + 3 个 JS |
| 搬移代码 | 约 250 行 Python + 约 150 行 JS |
| 净增行数 | 约 +200 |
| 修复的漏洞 | **0** |
| 风险 | 路由未注册 / 蓝图重名 / 前端模块循环依赖 |

**为什么仍然要做**：

如果不做，`S-P1-2`（H11）与 `S-P0-3`/`S-P0-7` 会挤在 `v5_agent_api.py`；`S-P3-2`/`S-P3-3` 与 `S-P1-1` 会挤在 `workbench.html`。**工期的损失（串行化）大于这次重构的成本。**

**但如果用户认为「先修 P0 漏洞、重构推迟」，则必须接受：P1 与 P3 无法并行，且 `v5_agent_api.py` 在 P1 期间被冻结。**

**记为 D13-02 待裁定。**

---

## 7. 未验证项（本轮已核验 2 项）

| # | 项 | 状态 |
|---|---|---|
| 1 | `workbench.html` 是否真的 502 行 | **已核验：502 行** |
| 2 | `renderTeeth()` 是否依赖视口内 DOM 元素 | **已核验：不依赖**，只操作 `#teethRow`，FDI 数组硬编码。**降低了 `S-P1-1`/`S-P3-2` 的耦合风险** |
| 3 | `qc_panel` 区域当前是否已存在 | **待验证**。决定 `S-P3-3` 是「改」还是「建」 |
| 4 | Python 端是否存在循环导入风险（`v5_state.py` 被 4 模块依赖） | **待验证**。`v5_state` 不 import 任何 `v5_*_api`，理论上无环，但需实际导入验证 |

**第 2 项的核验结果推翻了我自己的初稿判断**（初稿认为有静默失效风险）。记录在此以说明：**这份文档里最需要警惕的不是别人的错误，是自己没查就下的结论。**

---

## 8. 一句话结论

**M1.2 计划书只看到 `v5_agent_api.py` 一个冲突点，实际有 7 个；而最危险的那个不在 Python 里，在 502 行的 `workbench.html` 里，被四个 Step 跨三个批次修改。**
