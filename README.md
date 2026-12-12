# RE.0 牙齿 3D 分割与口腔修复规划系统

3D U-Net 对**牙颌表面三角网格**（OBJ / STL / PLY，不是 CBCT 体数据）做 15 类
（背景 + 每颌 14 颗 FDI 牙）体素分割：先把网格归一化并体素化为 128³ 的
**双通道**输入（占据 + 凹度），推理后把逐类概率三线性传播回原始网格顶点，
**按牙切分原始网格**导出每颗牙的 STL / GLB——几何来自原始顶点坐标，
沟壑与表面细节保留。上下颌各一份权重。

在分割之上，业务链路已打通到**缺牙识别 → 修复几何规划 → 全链路编排**。

---

## 一、当前架构（2026-12 架构瘦身后）

```
src/
  config.py          集中运行配置（RE0_* 环境变量可覆盖；端口/解释器/算法阈值）
  preprocess/        网格加载、归一化对齐、牙冠域切割、体素化、凹度通道
  train/             3D U-Net、数据集、训练器（Focal + Tversky）
  inference/         推理管道、后处理、顶点标签传播、按牙切分导出
    mesh_quality.py    单牙网格质量：拓扑诊断 / 孤立碎片 / 退化面 / 颈缘平滑
  missing/           缺牙识别（七态证据决策）
    arch.py            牙弓槽位模板 + 匈牙利匹配
    engine.py          证据融合决策表 R0–R8（+R5T 游离端覆盖门控）
    pipeline.py        分析流水线（E1/E2/E3/E5/E6 + 跨度量化）
    span.py            近远中可用跨度 + 邻牙倾斜角量化
    mesh_evidence.py   牙槽嵴骨形态证据
  restoration/       修复管理 + 几何规划
    geometry.py        虚拟牙冠定位/朝向/尺寸、邻牙碰撞、咬合间隙、术式匹配
    service.py         缺牙报告 → 修复规划的服务层（无 Flask 依赖）
    plan.py / store.py 医生记录与方案记录单（人工权威，不被自动覆盖）
  services/
    dental_chain.py    全链路编排（分割→导出→缺牙→修复→碰撞，分段计时）
  server/            Flask：app.py（应用工厂，≤400 行）+ blueprints/
    blueprints/        pages / segmentation / agent_chat / tasks / character / downloads
    runtime.py         ChatAgent / AssistantPipeline / FileStore 懒加载单例
    missing_api.py     /api/missing/*
    restoration_api.py /api/restoration/samples/*
    restoration_plan_api.py  /api/restoration/geometric-plan（新增）
    dental_chain_api.py      /api/dental/full-chain（新增）
  ui/                浏览器端 3D 查看器（V4 legacy + V5 工作台）
  agent/             Chat Agent、规则/VLM 路由、工具注册表、BM25 检索、QC
  character/         数字人 / 形象运行时
scripts/             标定、诊断、SFT 工具、独立 VLM 服务（:8010）
tests/               pytest 套件（365 → 400+，见 `ai_iteration_dental/reports/`）
ai_iteration_dental/ 迭代归档：基线快照 / 门禁 / 夹具 / 报告 / 回滚日志
```

**设计纪律**

- 路由只做 HTTP 适配，业务在 service/算法层；`src/server/app.py` 只负责
  单例装配与蓝图注册（1616 → 273 行）。
- 路由通过 `blueprints/_bindings.app_attr()` 在**调用时**解析 `get_model` /
  `predict_single`，保留历史 monkeypatch 契约与可测试性。
- 运行配置集中在 `src/config.py`，`RE0_*` 可覆盖；算法阈值不再散落。

## 二、业务能力与状态

| 模块 | 能力 | 状态 |
|---|---|---|
| 牙齿分割 | 15 类体素分割、上下颌、牙冠域锚定切割 | IMPLEMENTED / INTEGRATED / TESTED |
| 单牙导出 | 原始网格切分、亚顶点切缝、内孔封口、纹理保留 | IMPLEMENTED / INTEGRATED / TESTED |
| 单牙网格质量 | 退化面清理、孤立碎片剔除、颈缘锯齿平滑 | IMPLEMENTED / INTEGRATED / TESTED / **VERIFIED（颈缘 −39%）** |
| 缺牙识别 | 七态决策、骨/覆盖/阻生/对称证据、游离端覆盖门控 | IMPLEMENTED / INTEGRATED / TESTED / **VERIFIED（F1 0.884，P=1.0）** |
| 跨度量化 | 近远中可用跨度、邻牙倾斜角 | IMPLEMENTED / INTEGRATED / TESTED / VERIFIED（合成+真实产物） |
| 修复规划 | 术式匹配、虚拟冠位/朝向/尺寸、邻牙碰撞、咬合间隙 | IMPLEMENTED / INTEGRATED / TESTED / **VERIFIED（碰撞率 0%）** |
| 全链路 | 分割→导出→缺牙→修复→碰撞，分段计时 | IMPLEMENTED / INTEGRATED / TESTED / VERIFIED（功能）/ 性能 **NOT_MET** |

**诚实边界**：缺牙真值来自人工逐顶点 FDI 标注的**派生**口径
（`GT_DERIVED_FROM_ANNOTATION`），不是独立临床金标准；修复规划是几何辅助
建议，**不构成临床诊断**，不做种植骨量/神经管/边缘线设计。

## 三、环境

```bash
pip install -r requirements.txt
# torch 需按 CUDA 版本安装，见 https://pytorch.org
```

**依赖是刻意分环境隔离的**：

| 环境 | 用途 |
|---|---|
| 项目 `.venv` | Flask 主服务、训练/推理、Agent 工具层 |
| `D:\RE.0_vlm_spike\.venv` | VLM 服务（transformers / accelerate / qwen-vl-utils / bitsandbytes），主服务不加载 transformers |
| `D:\RE.0_agent\.venv` | pyvista / vtk 渲染（`RE0_AGENT_PYTHON` 可覆盖） |

## 四、数据与权重放置（不随仓库分发）

| 内容 | 位置 |
|---|---|
| 原始网格 `*_lower.obj` / `*_upper.obj` | `data/raw/train/lower/` `data/raw/train/upper/` |
| 逐顶点标注 JSON | `data/annotations/lower/` `data/annotations/upper/` |
| 处理后 npy（**三个**） | `data/processed/train/` 下 `<id>_voxel.npy`、`<id>_label.npy`、`<id>_curv.npy` |
| 分割权重 | `models/finetuned/lower_unet_best.pth` / `upper_unet_best.pth` |
| 判颌权重 | `models/agent/jaw_classifier_latest.pth` |
| VLM 权重 | `D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct`（默认）/ `Qwen2-VL-2B-Instruct`（回退） |

## 五、使用

```bash
# 训练（下颌为例）
python src/train/trainer.py --jaw lower

# 一键启动可视化服务（浏览器自动打开）
python run.py
# 打开 http://localhost:8000/viewer
```

常用配置（均可用环境变量覆盖，见 `src/config.py`）：

| 变量 | 默认 | 作用 |
|---|---|---|
| `RE0_HOST` / `RE0_PORT` | `0.0.0.0` / `8000` | 主服务监听 |
| `RE0_VLM_URL` | 空 | 指定独立 VLM 服务；空 = 进程内加载 |
| `RE0_VLM_PORT` | `8010` | 独立 VLM 端口 |
| `RE0_CUT_MARGIN_PITCH` | `0.015` | 牙冠域切面余量 |
| `RE0_EXPORT_POLISH` | `1` | 单牙导出后处理开关 |
| `RE0_EXPORT_SMOOTH_MAX_DISP_MM` | `0.25` | 颈缘平滑单顶点位移上限 |
| `RE0_NO_GAP_RATIO` / `RE0_GAP_COVER_MM` | `0.55` / `12` | 缺牙间隙/扫描覆盖阈值 |
| `RE0_RESTORATION_CLEARANCE_MM` | `0.05` | 修复体穿模判定余量 |

### 关键 API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/segment` | 上传网格 → 分割 → 牙齿 GLB 列表 |
| POST | `/segment-enhanced` | 上传网格 → 顶点标签（可视化） |
| POST | `/api/missing/analyze` | 缺牙七态分析（含跨度/覆盖） |
| POST | `/api/restoration/geometric-plan` | 修复几何规划（冠位/碰撞/咬合） |
| POST | `/api/dental/full-chain` | 全链路（multipart 或 `sample_id` 复用） |

```bash
# 全链路（复用已有产物，不重复跑模型）
curl -X POST http://localhost:8000/api/dental/full-chain \
  -H "Content-Type: application/json" \
  -d '{"sample_id":"00OMSZGW","jaw":"lower"}'
```

### 训练 / 推理前置条件（重要）

模型只在**牙冠域切割后**的网格上训练。`prepare_crown_input()` 需要同名标注 JSON
锚定切面；找不到标注时：

- Agent 工具链的 `mode=cut` 会直接报错，`mode=auto` 会降为 `no_cut`；
- UI `/segment` 放行并给出 `NO_CUT_WARNING`（未切割域逐类 Dice 约 0.43~0.54，
  有标注时约 0.87）。

`ToothDataset` 默认 `use_curv=True`，**每个样本必须有 `_curv.npy`**。

## 六、VLM / Agent

默认 VLM 为 `Qwen3-VL-4B-Instruct` + NF4 4bit 量化（`RE0_VLM_QUANTIZE=auto`
按权重体积自动开关），2B 目录作为回退。`run.py` 启动时在独立 venv 拉起
`scripts/vlm_service.py`，主服务经 `HttpVLMClient` 调用 `/generate`、`/health`、`/model`。

| 变量 | 作用 |
|---|---|
| `RE0_VLM_MODEL` | 覆盖权重目录 |
| `RE0_VLM_QUANTIZE` | `auto` / `1` / `0` |
| `RE0_VLM_MAX_PIXELS` | 图片像素上限，默认不限制（原图） |
| `RE0_VLM_AUTOSTART=0` | 不自动拉起 VLM 服务，仅用规则版 |

工具调用使用 prompt 约束的 **JSON-in-content**，不依赖原生 Function Calling。
确定性指标（`agent/metrics.json`）是事实来源，与指标矛盾的 VLM 结论会被
`src/agent/vlm/validators.py` 丢弃。

## 七、测试与验收门禁

```bash
# 全量测试（项目根）
.venv\Scripts\python.exe -m pytest -q

# 自动验收门禁（架构/算法/最终三档）
.venv\Scripts\python.exe ai_iteration_dental\gates\eval_dental_gate.py --mode final --with-model
```

门禁覆盖：全量 pytest 回归、Flask 路由契约比对、算法黄金输出一致性、
八类典型/边界病例、三大算法指标（F1 / 碎片 / 颈缘 / 碰撞率）、代码复杂度与
硬编码扫描、分段性能。报告写入 `ai_iteration_dental/reports/gate_*.json`。

**最近一次门禁结论**（详见 `ai_iteration_dental/logs/ITERATION_LOG.md`）：

| 指标 | 实测 | 目标 | 状态 |
|---|---|---|---|
| 孤立碎片 | 0 | 0 | TARGET_MET |
| 缺牙 F1（严格 MISSING） | 0.884 | ≥0.98 | NOT_MET（P=1.0，剩余 FN 为保守正确项） |
| 修复体邻牙穿模率 | 0% | 0% | TARGET_MET |
| 几何链路耗时 | 见报告 | ≤2500ms | 见报告 |
| 含 3D U-Net 端到端 | ≈11.7s | ≤2500ms | NOT_MET（模型推理为瓶颈） |

## 八、迭代归档

`ai_iteration_dental/` 保存：`old_versions/`（基线只读快照 + 每轮备份）、
`gates/`（门禁与基线捕获）、`fixtures/`（真实标注真值 + 离线产物缓存）、
`reports/`（JSON 报告）、`logs/ITERATION_LOG.md`（逐轮记录）。
