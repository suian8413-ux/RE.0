# 依赖兼容性报告

**项目编号**：RE0-V5-MIGRATION-MASTER-001 / Phase M0
**文档编号**：M0-D05
**编制日期**：2026-11-08
**核查环境**：隔离 worktree `D:/RE.0_imaging_migration` @ `83c2897`
**性质**：只读核查。**未安装任何依赖、未启动服务、未下载任何文件**

---

## 0. 结论摘要

| 类别 | 兼容性 | 处置 |
|---|---|---|
| Python 后端依赖 | ✅ V4 与 V5 **共用同一套**，无版本冲突 | 仅需隔离测试环境 |
| 推理链 / 权重 | ✅ 真实存在且 V5 已在调用 | 保持 `predictor.py` 冻结 |
| 前端 three.js | ⚠️ **V4 走 CDN，V5 零依赖** | M1 建立本地化交付（P1 风险 R-09） |
| 浏览器通信超时 | ❌ **硬冲突**：15s 默认 vs 25.2s 实测分割 | M1 分层超时（P1 风险 R-08） |
| 产物格式 / 数据契约 | ✅ OBJ/STL/PLY/GLB、manifest、FDI 一致 | 保留语义，不新建格式 |
| 统一业务对象 | ❌ **缺 3 个实体**（见 M0-D02 §5） | M2 设计前置 |
| 环境隔离 | ⚠️ 三套 venv 刻意分离，隔离测试需显式指定 | 见 §5 |

**没有发现需要引入新大型依赖的硬性需求。** 计划书 §6.4「不得引入未经评估的大型依赖」可满足：三维能力复用 V4 已验证的 three.js 0.160.0 + `TrackballControls`，只做本地化交付。

---

## 1. Python 依赖（本轮实测 `requirements.txt` 全文）

```
numpy>=1.24          torch>=2.0        torchvision>=0.15
trimesh>=3.20        scipy>=1.10       scikit-image>=0.20
flask>=3.0           pydantic>=2.0     mcp>=1.0
tqdm>=4.65           pillow>=9.0
```

| # | 事实 | 影响 | 处置 |
|---|---|---|---|
| 1.1 | **全部使用 `>=`，无版本锁定、无 lock 文件、无 hash** | 干净环境重装可能得到不同版本；M5 独立环境不可完全复现 | 风险 D20-01（P2）。M5 隔离环境须记录**实际安装版本**快照，而非依赖声明 |
| 1.2 | `torch` 注释明确「需按 CUDA 版本安装，见 pytorch.org」 | GPU 分割依赖本机 CUDA；CPU 环境无法真实跑分割 | M2 验收前须确认 GPU/权重可用；不可用时如实标 `NOT_EVALUATED`，不得 Mock |
| 1.3 | `trimesh>=3.20`；项目内注释记载 **trimesh 5.1 移除 `is_self_intersecting`**，口径见 `docs/project_kb/05_limitations.md` | 指标计算存在版本敏感 API | 测试环境锁定到主工作区实际版本；QC 指标口径按该文档 |
| 1.4 | `pydantic>=2.0` | `ToolSpec.arguments_model: type[BaseModel]` 依赖 v2 语义 | 不得降到 v1 |
| 1.5 | `mcp>=1.0` 未装时专业版「降级为无检索桥」 | 与医学影像主链无直接关系 | 范围外，如实降级即可 |
| 1.6 | `run.py:_REQUIRED_MODULES` 启动自检：`flask / torch / pydantic / trimesh / mcp` | 用错解释器时自动切到项目 `.venv` | 隔离 worktree 无独立 `.venv`，会回落 `D:\RE.0\.venv` —— **见 §5 陷阱** |

**V4 与 V5 共用同一份 `requirements.txt`**（本轮确认 `83c2897` 只有一份），因此不存在 V4→V5 的 Python 依赖迁移冲突。

---

## 2. 前端 three.js（计划书 §6.4 重点）

| 项 | V4.3.1 | V5 (`83c2897`) |
|---|---|---|
| 版本 | **0.160.0** | 无 |
| 交付方式 | **unpkg CDN** | 无 |
| 相机控制 | `TrackballControls`（2026-10-07 由 OrbitControls 替换） | 无 |
| 本地化 | **未完成**（结项报告 §8 列为未完成项） | 不适用 |
| 运行时引用 | 真实调用 `THREE.*` | **零**（本轮实测仅 2 处「开发状态」文字标注） |

本轮实测：

```bash
$ grep -rin "three\.js\|THREE\." src/ui/v5/
src/ui/v5/pages/viewer.html:10        # 「开发状态 · Three.js 视口方案 B（viewport_core.js）阶段 3 接入」
src/ui/v5/pages/workbench.html:191    # 「开发状态 · Three.js 视口阶段 3 接入」
```

**两处命中都是说明文字，没有 `<script>`，没有 `THREE.*` 调用。**

### 2.1 风险与处置

| 风险 | 说明 |
|---|---|
| CDN 离线不可用 | V4 从 unpkg 加载，脱离外网时视口必然白屏；医学影像工作站不应依赖外网 |
| 版本漂移 | CDN 若用 `latest` 会静默升级；0.160.0 与 `TrackballControls` 需配套交付 |
| 引入体积 | 计划书 §6.4 禁止未经评估的大型依赖；three.js 核心 + TrackballControls 约 1.24 MB（M1.2 授权申请 `_source_audit/migration_m1_1/m2_authorization_request.md` 估算 4 个文件） |

**处置方案（M1 实施，本阶段仅记录）**：

1. 固定版本 **three.js 0.160.0**（与 V4 一致，避免行为差异）。
2. 本地化交付到 V5 静态目录，由 `/v5/<path:filename>` 现有规则提供，**不新增后端路由**。
3. 建立 `PROVENANCE.md` 记录来源、版本、校验值、许可（MIT），不引入构建链（不引入 npm/webpack）。
4. 资源释放：V4 `clearModel()` 只释放 geometry/material，**未 dispose 全部对象**；M1 需在组件卸载/重新加载时补齐，避免大模型内存累积。
5. 大模型性能：V4 无 LOD / 分块加载，无 >50 万面基准数据 → **M1 验收中该项标 `NOT_VERIFIED`，不承诺性能**。

> 计划书 §6.4「不得直接把整个 V4 单文件前端覆盖 V5」：V4 前端 4503 行单文件、V5 `workbench.html` 502 行，两者结构不同。迁移采用**抽取三维能力为独立模块**的方式，不覆盖 `workbench.html` 整体，也不修改受保护的 `src/ui/teeth_viewer_web.html`。

---

## 3. 浏览器通信契约冲突（硬冲突）

| 参数 | V5 现值 | 真实业务需求 | 判定 |
|---|---|---|---|
| `DEFAULT_TIMEOUT` | **15000 ms**（`api_client.js:4`） | V4 分割实测 **25.2s** | ❌ **必超时** |
| `chat()` 超时 | 30000 ms（`api_client.js:44`） | `run_segmentation` 工具上限 **900s** | ❌ 长任务必挂 |
| `uploadFiles()` | 120000 ms（`:51`） | 上传不等推理 | ✅ 尚可 |
| 任务轮询 | 2000 ms（`workbench.html:452`） | — | 与 SSE 并存会形成双通道 |
| SSE | V4 有端点 `app.py:539`，**前端零消费**；V5 蓝图**无 SSE 端点** | 900s 任务 | ❌ 且 SSE deadline 600s < 900s |
| `grep -ric EventSource src/ui/v5/` | **0** | — | 本轮实测 |

**处置（M1 门禁 D-1，须先裁定）**：确定**单一状态通道**，并做超时分层（上传 / 对话 / 任务查询 / 长轮询各设独立超时）。不得在两套通道并存的情况下开始 M4 闭环验收。

---

## 4. 数据格式与产物契约

| 契约 | V4 | V5 | 兼容性 |
|---|---|---|---|
| 输入格式 | `.obj` / `.stl` / `.ply`（`_ALLOWED_INPUT_SUFFIXES`） | `.obj` / `.stl` / `.ply`（`v5_agent_api.py:230`） | ✅ 一致 |
| 输出格式 | `tooth_<FDI>.stl` + `.glb` 成对 | 同左（V5 复用同一分割链） | ✅ 一致 |
| FDI 语义 | 每颌 14 类，**18/28/38/48 不支持** | 同左 | ✅ 保留；**不得扩大支持范围** |
| `manifest.json` | `jaw/mode/detected/teeth/warnings/status/re0_git` | 同左 | ✅ 一致 |
| 产物目录 | `output/<sample>/`、`unique_output_dir` 不覆盖 | 同左 | ✅ 一致 |
| 病例概念 | **`output/<dir>` 即病例，无患者实体** | 同左 | ✅ 计划书 §2.3 已排除患者档案，**不做扩张** |
| 静态访问 | `/output/<path:filepath>`（`send_from_directory`，已安全） | V5 前端未接 | ✅ 直接复用；前端不自行拼路径（`viewer.html:10` 已约定） |
| 网格校验 | `save_uploaded_file` 真实解析 | `not_validated`（`:261`） | ❌ **V5 能力回退**，M2 必须补齐 |

**没有数据格式转换需求。** 迁移不需要新建中间格式或另一套产物目录（符合计划书 §3.4 原则 3）。

---

## 5. 环境隔离要求（计划书 §10.1 / §13.1）

README 明确记载三套 Python 环境**刻意隔离**：

| 环境 | 用途 | 关键依赖 |
|---|---|---|
| 项目 `.venv`（`D:\RE.0\.venv`） | Flask 主服务、训练/推理、Agent 工具层 | torch / trimesh / flask / pydantic / mcp |
| `D:\RE.0_vlm_spike\.venv` | VLM 服务（`run.py` 独立拉起，127.0.0.1:8010） | transformers / accelerate / qwen-vl-utils / bitsandbytes |
| `D:\RE.0_agent\.venv`（可用 `RE0_AGENT_PYTHON` 覆盖） | pyvista / vtk 渲染 | pyvista / vtk |

**隔离陷阱（必须记录）**：

| # | 陷阱 | 证据 / 处置 |
|---|---|---|
| 5.1 | `run.py:_project_venv_python()` 在 worktree 无独立 `.venv` 时会**回落到主工作区** `D:\RE.0\.venv` | `run.py` 本轮可见；迁移 worktree 测试须显式指定解释器，不得依赖自动回落，否则「隔离」名不副实 |
| 5.2 | **`RE0_OUTPUT_DIR` 陷阱** | `_source_audit/migration_m1_2/m1_2_isolated_environment_plan.md` D20 列为「缺 2 项材料」之一；须验证环境变量是否覆盖所有产物路径，防止测试写进 `output/` 正式产物 |
| 5.3 | `run.py` 是否支持 `RE0_PORT` | M1.2 §4.2 标 `NOT_VERIFIED`；隔离服务须用独立端口（历史用 8021） |
| 5.4 | `requirements.txt` 能否在干净环境装成功 | 标 `NOT_VERIFIED`（M0 禁止装依赖）；M5 前必须实测 |
| 5.5 | 端口占用 | 历史核查 8000 / 8021 / 8031 / 8032 曾全部空闲；每次启动前重新确认 |
| 5.6 | 生产数据 | **禁止**读写生产 SQLite / `tasks.jsonl` / `plans/` / 正式 `output/`；测试用独立库、独立输出目录、独立样本副本 |

**本轮 M0 未创建 venv、未启动服务、未连接数据库、未下载任何文件**，符合 §5.1 M0「不允许直接大规模修改业务代码」与 §12.2 生产数据保护。

---

## 6. 关键代码保护清单（本轮实测 git blob 哈希）

以下命令在 `D:/RE.0_imaging_migration` 执行，用于 M1–M5 每次提交前比对：

```bash
git ls-tree -r HEAD --format='%(objectname) %(path)' -- \
  src/inference/predictor.py src/ui/teeth_viewer_web.html \
  src/agent/tools/project_tools.py src/agent/v5/executor_v5.py \
  src/agent/tools/registry.py
```

| 文件 | blob 哈希（`83c2897`） | 保护依据 |
|---|---|---|
| `src/inference/predictor.py` | `1ec23674aef10cbb8ff6f1b329c77f6e75a44950` | 计划书 §7.3 / §12.3 |
| `src/ui/teeth_viewer_web.html` | `c3df9d79e4aea896a63296d038a8bc9c7f64b755` | 计划书 §12.3（V4 旧三维前端） |
| `src/agent/tools/project_tools.py` | `ed34f49802e970021f09322d573cbbe197154e3e` | 工具层（P0 修复涉及时需单独授权） |
| `src/agent/v5/executor_v5.py` | `61753e8d440bf26c32201faf101a6a62969dac3c` | 计划书 §12.3 Executor 安全机制 |
| `src/agent/tools/registry.py` | `3924cc64006d6bcdd416ec6329ad913a07321ed9` | 计划书 §12.3 Tool Registry 权限机制 |

> 使用 **git blob 哈希**而非绝对 `sha256`，避免换行符/编码差异造成误报（沿用 `_source_audit/migration_m1_2/m1_2_implementation_plan.md §0.3` 的标准形式）。

---

## 7. 冲突处理方案汇总（计划书 §5.4「依赖冲突有处理方案」）

| # | 冲突 / 风险 | 级别 | 处理方案 | 归属阶段 | 状态 |
|---|---|---|---|---|---|
| K-01 | three.js CDN 离线 | P1 | 固定 0.160.0 + 本地化 4 文件 + PROVENANCE.md | M1 | 待实施 |
| K-02 | 15s 默认超时 vs 25.2s 分割 / 900s 上限 | P1 | 超时分层 + D-1 单一状态通道裁定 | M1 | 待裁定 |
| K-03 | `requirements.txt` 无锁定 | P2 | 隔离环境记录**实际安装版本**快照 | M5 | 待实施 |
| K-04 | trimesh 5.1 API 变更 | P2 | 锁定主工作区实际版本；QC 口径按 `05_limitations.md` | M2/M5 | 待核实 |
| K-05 | `run.py` venv 回落主工作区 | P1 | 隔离测试显式指定解释器 | M2/M5 | 待实施 |
| K-06 | `RE0_OUTPUT_DIR` 是否全覆盖 | P1 | 启动前逐路径验证并产出隔离证明 | M2 | 待验证 |
| K-07 | V5 上传丢失网格校验 | **P0** | 复用 `save_uploaded_file` | M2 | **需单独授权**（见 M0-D06） |
| K-08 | 统一业务对象缺 3 实体 | P1 | 最小适配补 `artifacts` 元数据登记，不建第二套事实源 | M2 | 待设计 |
| K-09 | ToolSpec 缺 `tool_id` / `output_schema` | P2 | M3 门禁决定补字段（触及保护范围）或声明偏离 | M3 | 待裁定 |
| K-10 | 大模型内存 / 资源释放 | P2 | 补 `dispose`；>50 万面标 `NOT_VERIFIED` 不承诺 | M1/M5 | 待实施 |

**无一项需要引入新的大型第三方依赖。** K-01 是把 V4 已有依赖改为本地交付，K-07/K-08 是复用现有函数与表结构的最小适配。

---

**结论**：V4 与 V5 在 Python 依赖、推理权重、产物格式、FDI 语义、目录结构上**完全同源**，不存在版本不兼容；真正需要处置的是**前端依赖交付方式（CDN → 本地）**、**浏览器超时契约**、**隔离环境的解释器与输出路径控制**三类工程问题，以及 P0 级的上传校验回退。所有方案均为最小必要适配，符合计划书 §11.3 自主决策原则。
