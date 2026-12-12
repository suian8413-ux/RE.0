# INTRAORAL_SEGMENTATION_INTEGRATION.md — RE.0 集成架构评估

> 日期:2026-11-28 · 依据:集成架构审计(file:line 证据)+ 失败模式深挖 + 候选调研。
> 目标:**可替换的模型适配层**——未来更换分割模型时不重写业务系统;口扫与 CBCT 分模态负责、经统一 FDI 牙位数据结构向上汇合。

---

## 1. 现状:单后端、无抽象,但下游解耦良好

- **入口契约**:`SegmentationBackend.run(SegmentationRequest)→SegmentationResult`(`src/agent/backends/segmentation.py:90-303`)是唯一生产入口(V4 server 的 /segment、/segment-enhanced 直调 predictor 属 legacy);后缀白名单 .obj/.stl/.ply、jaw=auto 判颌(置信阈 0.70)、mode 判定(auto→cut/no_cut)。
- **无现成 backend 抽象**:全仓仅一个具体后端,无接口基类/工厂/provider 注册表;可挂第二模型的既有接缝只有 `segmentation.py:216` 的 predict_single 调用点与 3 处构造点。
- **下游解耦良好(换引擎不动车身的关键)**:所有消费者(QC、登记、viewport、渲染、metrics、导出、缺牙引擎)只依赖**磁盘产物契约**——manifest.json + 成对 `tooth_<FDI>.stl/.glb`——不依赖模型内部。

## 2. 输出契约硬约束(任何新模型必须满足)

| 约束 | 证据 |
|---|---|
| `manifest.fdi_ids: list[int]`,14 类体系,**智齿 18/28/38/48 不得出现** | `schemas.py:33-45`;`qc.py:195-199` no_wisdom 检查;`test_model_priority.py:56-62` 守卫 |
| `teeth[]` 每项 fdi_id/stl_path/glb_path 且**成对真实存在** | backend `:242-255` 拒绝不成对;`manifest_adapter.py:82-84` 丢弃缺 STL 的 GLB |
| manifest 必含 jaw/mode/status/input.path+sha256/model.path+sha256/re0_git | `run_task_qc:261-285`、`sample_from_manifest`(artifacts.py:106)直接读 |
| `model.source` 当前强制 `"RE0_SELF_TRAINED"` | `segmentation.py:269`;`test_model_priority.py:78-80` |
| 缺牙不补齐、WARNING 不降级、URL 无绝对路径 | `manifest_adapter.py:6-10,100-104` 铁律 |
| 逐牙 STL 顶点须与输入网格同坐标系(渲染/指标叠加的前提) | render.py:430-457、metrics.py:306-345 |

## 3. 预处理与后处理的取舍(外部模型接入点)

- **可整体旁路**:predictor 的标注锚定(find_annotation/prepare_crown_input)、归一化(normalize_and_align 是体素路线内部事务,不出现在输出契约)、体素化、UNet 推理、体素后处理、概率传播。
- **建议保留复用(RE.0 现成资产)**:`weld_mesh_vertices`(STL 三角汤焊接)→`fill_label_holes`(治根部破碎)→`filter_vertex_components`(孤岛过滤)→`split_mesh_by_vertex_labels`+`export_tooth`(切分导出,吃**顶点标签**而非面片标签;min_faces=30 碎片过滤);`refine_seams_by_crease` 可按外部模型缝质量关闭。
- **backend 的 mode 判定语义保留**(下游 detected/mode 字段与 QC 文案依赖),但其「无标注→no_cut 降级」对新模型不再意味着质量坍塌(新模型不吃切割域)。

## 4. QC 与七态引擎的接口需求

- QC:读 manifest + tooth glob,**无质心需求**——满足 §2 即可。
- 缺牙引擎 E1:读逐牙 STL 包围盒质心(`missing/pipeline.py:53-72`)+ manifest 的 jaw/input.path/input.sha256;**E2 骨证据读原始网格**;报告 `model_registry` 硬编码「RE.0 14类 U-Net(自研)」(`pipeline.py:244-249`)——**换模型必须改为从 manifest.model 注入,否则溯源失真**。
- 外部模型喂饱两者需补齐:①合规 manifest;②成对逐牙 STL/GLB;③14 类外 FDI(智齿)过滤并写 warnings。

## 5. 多模型并存与路由

- 现状无按病例选模型机制(configs/ 空,无 RE0_SEG_MODEL 类变量)。
- **硬守卫必须同步改**:`tests/test_model_priority.py` 要求全树无外部模型引用(`EXTERNAL_PATTERNS`:toothseg/nnunet/totalsegmentator/monai 等)、model.source 固定自研、无 fallback——引入第二模型必须把它改写为「**来源白名单 + 默认自研 + 显式选择**」语义,否则 CI 永红(这是防静默漂移的设计,改写时保留其精神)。
- 路由建议(env `RE0_SEG_MODEL` + 显式 ToolSpec 参数,禁止隐式 fallback):按病例特征路由——**有标注+全弓→任选;无标注/部分弓/缺牙→外部模型**(当前模型在这三域系统性失守,见资产审计 §5)。
- GPU 治理接入:适配器内仿 `predictor.py:1760-1774` 的 acquire/release,`model_id` 新名字 + MemoryEstimator 注册新峰值常量。

## 6. 适配层设计(最小改动面 ≈6 文件)

```
① 新增 src/agent/backends/model_adapter.py
   SegmentationModelAdapter(Protocol): name + segment(input_path, jaw, output_dir, policy) -> AdapterOutput
   AdapterOutput: teeth[ToothOutput] + warnings + (可选)vertex_labels + cut_info
② segmentation.py:216 一处分支:resolve_adapter() 选适配器 vs 现 predict_single
③ schemas.py:Manifest.model 本就是自由 dict → 承载 {source, path, sha256, adapter} 无需改 schema
④ project_tools.py:_run_segmentation 透传(可选)
⑤ gpu/registry.py:MemoryEstimator 新增峰值常量(1 处)
⑥ tests/test_model_priority.py:守卫改写(来源白名单语义)
```

**适配器 A:ToothInstanceNet(JSON per-vertex/实例 FDI → RE.0)**
整弓读入(跳过锚定/切割/体素化)→ JSON→顶点标签数组(validate_fdi+14 类过滤,超类记 warnings)→ weld→fill_holes→filter_components(→可选 crease refine)→ `split_mesh_by_vertex_labels`+`export_tooth` 切分导出(FDI 直通,绕过 cls↔FDI 表)→ manifest(model.source="EXTERNAL_TOOTH_INSTANCENET",sha256 记外部权重)。

**适配器 B:商业 DLL(Dentbird → RE.0)**
子进程/ctypes(路径白名单沿用 InputPolicy,超时对齐 RE0_SEG_TIMEOUT)→ 输出(逐牙 mesh 或 per-vertex 标签)统一为顶点标签 → **坐标系校验(输出顶点 ⊆ 原网格)** → FDI 映射+智齿丢弃写 warnings → 成对导出+manifest+GPU 租约(model_id="dentbird_seg",CPU 路线则免)。

**适配器 C(预留):CHOHOTECH 云 API**——drc/STL 转换+限流重试+离线队列;数据出境合规开关默认关闭。

## 7. 红线(绝对不能动)

1. **缺牙引擎**:E1 只读引用语义、证据缺失记 0→UNDETERMINED 不伪造(`pipeline.py:4-9,199-214`);states.py 14-FDI 词表;model_registry 溯源如实。
2. **v5 票据授权**:requires_confirmation 工具必须走 GrantAuthority 一次性票据(`executor.py:148-174`);新适配器不得新增绕过确认的调用面。
3. **产物登记库**:manifest.json 是唯一事实源;SHA-256 强校验(`imaging_tools.py:633-636`);viewport manifest 铁律。
4. **模型溯源**:来源变更必须显式写 manifest.model.source,禁止伪装 RE0_SELF_TRAINED 或静默 fallback。

## 8. 多模态汇合(口扫 vs CBCT)

- 口扫分割(本报告)与 CBCT 分割(RE0-DENTAL-RESEARCH-001 路线)各自负责本模态;
- 汇合点=**统一 FDI 牙位数据结构**:两侧都以「FDI→逐牙 STL/GLB+manifest+七态证据 schema(ToothEvidence{kind,value,source,detail})」向上输出;缺牙引擎的 8 路证据机制天然支持多模态证据注入(kind 扩展即可)——**融合层零改动,只加证据供给侧**。

## 9. 迁移成本估算(换模型不重写业务)

| 项 | 工作量 |
|---|---|
| 适配层框架(接口+选择器+守卫改写) | 3-5 天 |
| ToothInstanceNet 适配器(含转换与踩坑) | 1-2 周 |
| 商业 DLL 适配器 | 1-2 周(依赖供应商样例) |
| QC 质量门重标定(新模型的 extra-loop/island 基线) | 3-5 天 |
| 回归(test fold + 10 例灰度) | 1 周 |
| **合计** | **4-6 周工程**(不含基准构建与商务) |
