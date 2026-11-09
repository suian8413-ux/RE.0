# V4.3.1 功能迁移矩阵（G2 门禁交付草案）

**批次**：`V5-BATCH-20261106-002`　**依据**：G0 审查决策 §七
**基线**：V4.3.1（`main@9eda6dc` 及其后合并的 `83c2897`）　**取证**：`phase0_v2/phase0_legacy_feature_inventory.md`、`phase0_frontend_interaction_inventory.md`、`phase0_api_inventory.md` 的真实行号
**字段集（20 项，逐项必填）**：feature_id / 功能名称 / 旧前端入口 / 旧前端事件处理 / API 路由 / 后端业务函数 / 算法或工具依赖 / 输入数据 / 输出数据 / 产物路径 / 数据库副作用 / 权限和确认要求 / 进度与取消行为 / 错误处理 / QC 行为 / 新 UI 对应位置 / Adapter 方案 / 新旧行为一致性测试 / 迁移状态 / 验收证据
**状态词**：手册 §1.3；**分类**：原样迁移 / 适配迁移 / 需要重构 / 暂缓迁移 / 经用户批准后才能废弃
**纪律**：不得因旧 UI 不美观、结构不理想或新架构暂不支持而删除已有功能；占位页面与静态按钮不认定为已迁移。

---

## 分类汇总

| 分类 | 数量 | feature_id |
|---|---:|---|
| 原样迁移（A_KEEP） | 3 | `LEG-EXPORT-001`、`LEG-LOG-001`、`LEG-SET-001` |
| 适配迁移（B_ADAPT） | 12 | `LEG-FILE-001`、`LEG-CASE-001/002`、`LEG-MODEL-001/002`、`LEG-VIEW-001`、`LEG-SEG-001/002/003`、`LEG-FDI-001`、`LEG-SELECT-001`、`LEG-RESULT-001`、`LEG-TASK-001`、`LEG-ERR-001` |
| 需要重构（C_REFACTOR） | 2 | `LEG-VIEW-002`（CDN/轮询）、`LEG-TASK-002`（SSE） |
| 暂缓迁移（D_DEFER） | 1 | `LEG-PREP-001` |
| 经用户批准后才能废弃（E） | 2 | `LEG-LEGACY-001`（`/simple` 死链）、`LEG-LEGACY-002`（`/agent/chat` 第二聊天管线） |
| V5 新增（非迁移，登记兼容） | 1 | `LEG-FILE-002`（`/api/v5/files`） |

> `LEG-VIEW-002`、`LEG-TASK-002` 为从 `phase0_legacy_feature_inventory.md` #15⑥⑦ 独立出来的重构项；`LEG-LEGACY-*` 为 #15①⑤ 的废弃候选。

---

## 逐项矩阵

### LEG-FILE-001｜文件上传（V4 单文件）
1. **feature_id**：`LEG-FILE-001`　2. **功能名称**：专业版聊天框附件/文件卡上传
3. **旧前端入口**：`teeth_viewer_web.html:1417-1419`(📎)、`:1462`(dropZone)、`:1507`、`:1527`
4. **旧前端事件处理**：`uploadChatFile():2633` → `FormData` → `lastFileIds` / 文件卡 `renderFileCard():2588-2620`
5. **API 路由**：`POST /api/files`(`app.py:386-413`)；`GET /api/files/<file_id>`(`app.py:416-423`)
6. **后端业务函数**：`context/upload.py:66 save_uploaded_file()` → `:99 validate_mesh()` → `store.py:123 FileStore.add()`
7. **算法或工具依赖**：`trimesh.load`（几何校验，`upload.py:30-58`）；`sha256_of`(`store.py:212-218`)
8. **输入数据**：multipart `file`(.obj/.stl/.ply) + `conversation_id`/`session_id`
9. **输出数据**：`{code,conversation_id,file:{file_id,original_filename,file_type,file_size,sha256,validation_status,available_actions},available_actions,unavailable_actions}`
10. **产物路径**：`data/processed/agent_uploads/v431/<token>/<name>`
11. **数据库副作用**：**写** `output/agent/agent_context.db` 的 `files` 表（`validation_status=validated`）；会话 `conversations` 表
12. **权限和确认要求**：无认证；扩展名白名单 + `secure_filename`；READ 类，无需用户确认
13. **进度与取消行为**：无进度条；`chatBusy` 禁发送；无取消
14. **错误处理**：`code:1` + `msg`；失败仅气泡提示，前端无重试
15. **QC 行为**：`validate_mesh()` 做几何校验（非 QCReport）
16. **新 UI 对应位置**：`workbench.html:301-330 addFiles()/uploadPending()`；`04_case_files.html` **缺失**
17. **Adapter 方案**：保留 `POST /api/files` 零改动；新增 `FileAdapter` 统一「单文件 card ↔ V5 `file_ids[]`」转换；V5 批量上走 `LEG-FILE-002`
18. **新旧行为一致性测试**：同文件分别经两入口上传 → 比对 `sha256/file_type/file_size/validation_status`；8 类异常（空/格式/过大/文件名/重复/路径/读取失败/中断）
19. **迁移状态**：**IMPLEMENTED**（旧入口）/ V5 侧 **NOT_STARTED**
20. **验收证据**：`test_v42_upload.py`（未在主仓运行，隔离不足）；`api_contract_implementation_matrix.md` C14/C15

### LEG-FILE-002｜V5 批量文件上传（新增，兼容登记）
1. **feature_id**：`LEG-FILE-002`　2. **功能名称**：新工作台聊天框拖拽/选择批量上传
3. **旧前端入口**：无（V5 新增，`teeth_viewer_web.html:1348` 仅为跳转按钮）
4. **旧前端事件处理**：无
5. **API 路由**：`POST /api/v5/files`(`v5_agent_api.py:220-272`)，**两份契约均未列**
6. **后端业务函数**：`v5_upload_files()` → `:243-253` 落盘 → `:254-264 _get_task_service().files.add()` → `store.py:123`
7. **算法或工具依赖**：扩展名白名单(`:230`)、`sha256`、会话 ID 字符白名单清洗(`:245-250`)；**无 trimesh 几何校验**
8. **输入数据**：multipart `files`（复数，兼容单 `file`）+ `session_id`
9. **输出数据**：`{ok,files:[{file_id,original_filename,file_type,file_size,sha256}],errors}`；全拒 400 `UNSUPPORTED_FORMAT`
10. **产物路径**：`data/processed/v5_uploads/<清洗sid>/<uuid8>_<safe>`
11. **数据库副作用**：**写** `files` 表（`validation_status="not_validated"`）
12. **权限和确认要求**：`POST /api/v5/chat` 的 `file_ids` 跨会话归属校验(`v5_agent_api.py:108-127`) → 403 `PERMISSION_DENIED`
13. **进度与取消行为**：前端 `uploadPending()` 串行上传，无百分比进度；无取消
14. **错误处理**：`errors[]` 部分失败返回；前端 `api_client.js:51-56` 120s 超时
15. **QC 行为**：无（标 `not_validated`，几何校验在后续工具链）
16. **新 UI 对应位置**：`workbench.html` 拖拽高亮层 + 📎 + 附件 chip 预览/移除
17. **Adapter 方案**：纳入修订契约 §3（见 `api_contract_implementation_matrix.md` §四）；与 `LEG-FILE-001` 共用 `files` 表但语义不同，Adapter 须显式标注 `validation_status` 差异
18. **新旧行为一致性测试**：批量 N 文件 → 逐一比对 `file_id` 可查、`original_filename` 不丢失、跨会话引用 403；8 类异常
19. **迁移状态**：**IMPLEMENTED**（未标 ACCEPTED：缺进度展示、刷新后重查、8 类异常测试）
20. **验收证据**：前序会话真实服务端到端附件分割对话（`a1u3_impl/A1U3_phase1_delivery_report.md`）；本批次无浏览器复跑 → UNKNOWN

### LEG-CASE-001｜病例列表
1. **feature_id**：`LEG-CASE-001`　2. **功能名称**：历史病例列表与牙齿数统计
3. **旧前端入口**：`teeth_viewer_web.html:1562-1571`(折叠区)、`:3379` 动态条目
4. **旧前端事件处理**：`loadSamples():3369` → `renderSamplesList():3391` → 点击 `loadSampleTeeth():3405`
5. **API 路由**：`GET /api/samples`(`app.py:972-993`)
6. **后端业务函数**：`list_samples()` 遍历 `OUTPUT_DIR` 子目录、数 `.stl`(`:980-991`)
7. **算法或工具依赖**：文件系统扫描（无 DB 索引）
8. **输入数据**：无
9. **输出数据**：`{code,samples:[{name,tooth_count}]}`
10. **产物路径**：读 `output/<sample>/`
11. **数据库副作用**：无（只读文件系统）
12. **权限和确认要求**：无
13. **进度与取消行为**：无
14. **错误处理**：连接失败静默 Toast；`code:1` 红字
15. **QC 行为**：无
16. **新 UI 对应位置**：`04_case_files.html` **完全缺失**；`workbench.html` 病例区为占位
17. **Adapter 方案**：优先复用 `/api/samples` 零改动；新增 `CaseAdapter` 把 `samples[]` 映射为 V5 `CaseState`；**不得**在新 UI 拼本地路径
18. **新旧行为一致性测试**：同一 `output/` 下两入口返回 `name/tooth_count` 逐一相等
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`phase0_api_inventory.md` API-018；`phase0_legacy_feature_inventory.md` #2

### LEG-CASE-002｜病例切换与牙齿列表
1. **feature_id**：`LEG-CASE-002`　2. **功能名称**：切换病例、加载该病例牙齿列表、刷新 3D
3. **旧前端入口**：`teeth_viewer_web.html:3391`(条目)、`:3415`
4. **旧前端事件处理**：`loadSampleTeeth():3405` → `renderServerTeethList():3439` → `loadAllTeeth():3569`
5. **API 路由**：`GET /api/teeth/<sample_name>`(`app.py:996-1017`)；`GET /output/<path>`(`app.py:1233`)
6. **后端业务函数**：`get_sample_teeth()` 枚举 `OUTPUT_DIR/<sample>/*.glb`，`:1014` 生成 `glb_url="/output/..."`
7. **算法或工具依赖**：GLTFLoader(`TVW:3487,3589,3948`)、16 色材质(`:3614-3619`)
8. **输入数据**：path `sample_name`
9. **输出数据**：`{code,teeth:[{name,glb_url}]}`
10. **产物路径**：`output/<sample>/tooth_<fdi>.glb/.stl` + `manifest.json`
11. **数据库副作用**：无
12. **权限和确认要求**：无；`_output_url()`(`app.py:249-251`) 防 `..` 越界
13. **进度与取消行为**：`clearModel()`(`:1943`) + `resetView()`(`:1975`)；无取消
14. **错误处理**：`:3418-3422` 失败分支**不清理旧模型**（已知缺陷）
15. **QC 行为**：无
16. **新 UI 对应位置**：`viewer.html`(11 行占位)、`workbench.html:183-195` 3D 占位容器
17. **Adapter 方案**：`CaseSwitchAdapter` 负责 6 项清理（旧模型释放/当前任务提示/Plan 关联/文件列表/3D 视口/产物列表）；**A 病例产物不得显示在 B 病例**
18. **新旧行为一致性测试**：A→B→A 切换 3 轮，断言 `scene.children`、`currentServerToothIndex`、产物列表、任务卡关联全部正确
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`phase0_3d_viewer_audit.md`「切换病例清理」行；`phase0_frontend_interaction_inventory.md` D-1

### LEG-MODEL-001｜本地模型加载
1. **feature_id**：`LEG-MODEL-001`　2. **功能名称**：本地 OBJ/PLY/STL 文件直接 3D 预览
3. **旧前端入口**：`teeth_viewer_web.html:1457,1495,1527`
4. **旧前端事件处理**：`loadLocalMesh():4172` → `readFileAsText/ArrayBuffer():4110-4128` → `parseObjText():4134-4169` / PLYLoader `:4192` / STLLoader `:4203`
5. **API 路由**：无（纯前端）
6. **后端业务函数**：无
7. **算法或工具依赖**：手写 OBJ 解析（三角扇 `:4154-4156`）、`computeVertexNormals()`(`:4216-4218`)、Three.js r160 via unpkg(`:1789-1790`)
8. **输入数据**：本地 `File` 对象
9. **输出数据**：内存 `BufferGeometry` + 顶点/面片统计
10. **产物路径**：无
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：四步遮罩；无取消
14. **错误处理**：非法扩展名报错(`:4211-4213`)；解析失败 Toast
15. **QC 行为**：无
16. **新 UI 对应位置**：`viewer.html` 占位
17. **Adapter 方案**：提取 `ModelLoader` 共享模块（`phase0_3d_viewer_audit.md` §3），保留手写 OBJ 行为；**本地化 CDN** 属 `LEG-VIEW-002`
18. **新旧行为一致性测试**：同一 OBJ/PLY/STL 分别在旧页与新模块加载 → 顶点数/面片数/包围盒一致
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`phase0_3d_viewer_audit.md` Loader 行；`phase0_frontend_interaction_inventory.md` 链路 5

### LEG-MODEL-002｜服务端 GLB 加载与着色
1. **feature_id**：`LEG-MODEL-002`　2. **功能名称**：按病例加载全部牙齿 GLB 并 16 色着色
3. **旧前端入口**：`teeth_viewer_web.html:1544`(👁 显示全部)、`:3405`
4. **旧前端事件处理**：`loadAllTeeth():3569` → `GLTFLoader.load(serverBase + glb_url)` → `MeshStandardMaterial`:3614
5. **API 路由**：`GET /output/<path>`(`app.py:1233`)
6. **后端业务函数**：`serve_output()` `send_from_directory(OUTPUT_DIR, filepath)`
7. **算法或工具依赖**：GLTFLoader、`TOOTH_COLORS` 16 色(`:3549-3566`)、FDI 标签
8. **输入数据**：`glb_url` 列表
9. **输出数据**：`THREE.Group` 子 Mesh + 统计面板
10. **产物路径**：`output/<sample>/*.glb`
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：`clearModel()`(`:3575`)；无取消
14. **错误处理**：加载失败 Toast；增强模式 `glb_url:null` 缺陷见 `LEG-SEG-002`
15. **QC 行为**：无
16. **新 UI 对应位置**：`viewer.html` 占位；`workbench.html:455-469` 硬编码牙位网格（**不计入已迁移**）
17. **Adapter 方案**：`SceneManager`/`MaterialManager` 共享模块；Adapter 把 `teeth[].glb_url` 转成 `ModelRef`，前端不拼路径
18. **新旧行为一致性测试**：同一病例 14 颗牙 → 数量/FDI/颜色下标/包围盒一致
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`phase0_3d_viewer_audit.md` Scene/Material/Loader 行

### LEG-VIEW-001｜三维视图交互
1. **feature_id**：`LEG-VIEW-001`　2. **功能名称**：重置/线框/自转/截图/键鼠旋转缩放平移
3. **旧前端入口**：`teeth_viewer_web.html:1666-1671`、`:2042-2053`(R/W/A/P/S)、`:1720-1727`
4. **旧前端事件处理**：`resetView():1975`、`toggleWireframe():2004`、`toggleAutoRotate():2017`、`exportScreenshot():2026`、TrackballControls `:1832-1846`
5. **API 路由**：无
6. **后端业务函数**：无
7. **算法或工具依赖**：**TrackballControls**（非 OrbitControls）、`Box3` 包围盒 fov 自适应(`:1975-2002`)、`toDataURL('image/png')`
8. **输入数据**：鼠标/键盘事件
9. **输出数据**：相机/材质状态、`teeth_screenshot.png`
10. **产物路径**：浏览器下载 `teeth_screenshot.png`
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：无
14. **错误处理**：无
15. **QC 行为**：无
16. **新 UI 对应位置**：`viewer.html` 占位
17. **Adapter 方案**：`CameraController`/`Renderer`/`ResizeHandler` 共享模块；**必须先有行为测试**（`phase0_3d_viewer_audit.md` §3）
18. **新旧行为一致性测试**：多次 `resetView()` 幂等、翻滚后 `camera.up` 回 `(0,1,0)`、线框切换、截图可打开、13 项必测
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`research/agent_upgrade_v431/browser_e2e_report.md`（一次性脚本）；`TD-28` 无自动化

### LEG-VIEW-002｜Three.js CDN 与轮询基础设施（重构）
1. **feature_id**：`LEG-VIEW-002`　2. **功能名称**：Three.js 依赖本地化 + 轮询退避
3. **旧前端入口**：`:1786-1793` importmap、`:2820` `setInterval(tick,900)`
4. **旧前端事件处理**：`startTaskPolling():2793` / `stopTaskPolling():2786`
5. **API 路由**：`https://unpkg.com/three@0.160.0/...`；`GET /api/tasks/<id>`
6. **后端业务函数**：无（前端基础设施）
7. **算法或工具依赖**：unpkg CDN（**唯一外部依赖，离线不可用**）
8. **输入数据**：网络/定时器
9. **输出数据**：模块加载 / 任务卡片
10. **产物路径**：无
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：900ms 无退避、断网恢复未验证（`TD-13`）
14. **错误处理**：轮询异常卡片内提示「进度查询中断」
15. **QC 行为**：无
16. **新 UI 对应位置**：`store.js:32-76` 轮询（2s 周期）、`api_client.js` 15s/30s 超时
17. **Adapter 方案**：`C_REFACTOR` —— 本地化 three + SRI + 锁文件；统一 poller 生命周期 + 指数退避；**不改业务接口**
18. **新旧行为一致性测试**：断网/恢复、页面隐藏/恢复、CDN 离线加载、N 次切换无定时器泄漏
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`TD-13`/`TD-14`/`B8`；`phase0_test_baseline.md` §6（无浏览器测试）

### LEG-SEG-001｜手动分割（直连推理旁路）
1. **feature_id**：`LEG-SEG-001`　2. **功能名称**：⚙ 进行牙齿分割
3. **旧前端入口**：`teeth_viewer_web.html:1482`、`:1440`(颌位)、`:1477`(assume_crown)、`:1464`(dropZone)
4. **旧前端事件处理**：`uploadAndSegment():3279` → `POST /segment`:3327 → `renderServerTeethList()`:3439 → `loadSamples()`:3369 → `loadAllTeeth()`:3569
5. **API 路由**：`POST /segment`(`app.py:763-869`)
6. **后端业务函数**：`get_model()`:134 → `predictor.py:95 load_model()` → `predictor.py:1679 predict_single()`（调用点 `app.py:807-815`）
7. **算法或工具依赖**：`prepare_crown_input:1717`、`build_model_input:1725`、推理/后处理/导出 `export_tooth:511`；GPU/CPU 权重
8. **输入数据**：multipart `file` + `jaw_type`(lower/upper) + `assume_crown`
9. **输出数据**：`{code,teeth:[{name,glb_url}],sample_name,cut,msg}`；错误带 `reason:"no_annotation"/"cut_failed"`
10. **产物路径**：`output/<sample>/` 下 STL+GLB+manifest；临时目录 `tempfile.mkdtemp` finally 清理(`:864-869`)
11. **数据库副作用**：**无**（不写 tasks/events/audit）→ `TD-26` 旁路
12. **权限和确认要求**：扩展名白名单(`:791`)；**绕过 ToolRegistry 权限/确认/审计**
13. **进度与取消行为**：四步遮罩 `loadingOverlay:1751-1771`；900s 超时线程不可强杀(`TD-10`)；无取消
14. **错误处理**：`code:1` + `reason`；`innerHTML` 直插 `msg` 未转义（潜在 XSS）
15. **QC 行为**：无；`cut:{applied,warning}` 为切割信息
16. **新 UI 对应位置**：`workbench.html` 快速分割入口卡（标注「阶段 3」，**静态卡不认定为已迁移**）
17. **Adapter 方案**：**保留 `/segment` 接口与产物格式零改动**（A0 §一红线），Adapter 仅收敛内部调用路径到 `SegmentationBackend.run()`；快速分割与 Agent 分割共用同一专业工具层（手册 §8.4）
18. **新旧行为一致性测试**：同一输入文件 → 产物 9 项检查（目录/文件/大小/格式/牙数/牙位/可加载/QC/展示）+ 参数/错误类型逐项比对
19. **迁移状态**：**NOT_STARTED**（新 UI 侧）
20. **验收证据**：`phase0_api_inventory.md` 链 1；`test_jaw_interface.py:114`；`evals/v431_stage_e2e/http_e2e.py`

### LEG-SEG-002｜增强分割
1. **feature_id**：`LEG-SEG-002`　2. **功能名称**：✨ 数据增强分割（返回顶点/标签内存渲染）
2. **旧前端入口**：`teeth_viewer_web.html:1555`
3. **旧前端事件处理**：`uploadAndSegmentEnhanced():3679` → `POST /segment-enhanced`:3727 → `renderEnhancedMesh():3881`
4. **API 路由**：`POST /segment-enhanced`(`app.py:872-965`)
5. **后端业务函数**：`predictor.py:1832 predict_single_enhanced()`（调用点 `app.py:917-924`）
6. **算法或工具依赖**：同 `LEG-SEG-001` + 顶点标签/牙位信息
7. **输入数据**：同 `LEG-SEG-001`
8. **输出数据**：`{code,verts,faces,vertex_labels,teeth_info,cut,msg}`
9. **产物路径**：`output/<sample>/`(`predictor.py:1942-1944`)
10. **数据库副作用**：无
11. **权限和确认要求**：同旁路
12. **进度与取消行为**：四步遮罩；**不调用** `loadSamples()`
13. **错误处理**：`code:1` + Toast
14. **QC 行为**：无
15. **缺陷**：`:3886-3889` 把 `glb_url` 覆写为 `null` → 单牙弹窗 `:3951` 加载非法 URL
16. **新 UI 对应位置**：无
17. **Adapter 方案**：保留接口；Adapter 把 `verts/faces/vertex_labels` 转 `EnhancedMesh` 数据；修复 `glb_url:null` 属**受保护文件缺陷，需单独授权**
18. **新旧行为一致性测试**：同一输入 → 顶点数/面片数/标签分布/牙位数一致；弹窗加载降级验证
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`phase0_frontend_interaction_inventory.md` D-8；`test_jaw_interface.py:149`

### LEG-SEG-003｜Agent/专业版分割（经工具层）
1. **feature_id**：`LEG-SEG-003`　2. **功能名称**：专业版对话 → Plan → 确认 → Task → 分割工具 → QC
3. **旧前端入口**：`teeth_viewer_web.html:1406`(专业版)、`:2442`(计划卡)、`:2539-2542`(确认)
4. **旧前端事件处理**：`sendChatText():3011` → `POST /agent/v3/chat`:3052 → 计划卡 → `confirmTask():2824` → 轮询 `startTaskPolling():2793`
5. **API 路由**：`POST /agent/v3/chat`(`app.py:426-503`)、`POST /api/tasks/<id>/confirm`(`:519`)、`GET /api/tasks/<id>`(`:510`)、`GET /api/qc/<sid>`(`:572`)
6. **后端业务函数**：`scripts/agent_pipeline.py:105 answer()` → `router.py:433-436` → `service.py:137 start()` → `service.py:186-252 _run_inner()` → `planner.py execute_plan()` → `tools/project_tools.py:180,418 run_segmentation` → `backends/segmentation.py:76,179` → `predictor.py:1679`
7. **算法或工具依赖**：UnifiedToolService、TaskExecutor(单 worker)、AuditLogger、`save_plan()`
8. **输入数据**：`{message,session_id,conversation_id,file_id,action,confirm}`
9. **输出数据**：`status/reply/task_id/plan/plan_version/file/available_actions`；任务 `payload()` 含 16 字段
10. **产物路径**：`output/<sample_v431_stamp>/`；`output/agent/plans/<plan_id>.json`；`output/_agent/audit.jsonl`
11. **数据库副作用**：**写** `tasks`、`task_events`；**不写** `tasks.jsonl`（`defer_plan=True` 恒真）
12. **权限和确认要求**：WRITE 工具需 `needs_confirmation`(`executor_v5.py:79-82`)；任务级 `confirm` 状态门禁 409
13. **进度与取消行为**：900ms 轮询；`cancel_requested` 步骤边界协作式取消
14. **错误处理**：`code/msg`、任务 `FAILED` + `task_failed`、`_recover_stale()` 重启标 INTERRUPTED 不重跑
15. **QC 行为**：`qc.py:234 run_full_qc()` 四子检测 → 四态 `PASS/WARNING/FAIL/NOT_EVALUATED`
16. **新 UI 对应位置**：`workbench.html:389 renderPlan()`（真实 Plan）、`:441-453` 2s 轮询
17. **Adapter 方案**：V5 用 `/api/v5/chat` + `V5Agent`；Adapter 统一「V4 `start()` 创建即执行」与「V5 `create_task()` 仅 CREATED」双入口语义；**不得产生第二任务事实源**
18. **新旧行为一致性测试**：同一自然语言目标分别经 V4/V5 → 比对 plan steps、task 状态序列、产物 9 项、QC 结论、事件词表
19. **迁移状态**：**IMPLEMENTED**（V5 侧部分，未标 ACCEPTED）
20. **验收证据**：`test_v5_agent_core.py` 10/10、`test_tool_executor_v5.py` 27/27、`test_v431_recovery.py` 13 项；`phase0_api_inventory.md` 链 3/4/5

### LEG-FDI-001｜牙位显示
1. **feature_id**：`LEG-FDI-001`　2. **功能名称**：FDI 牙位编号、图例、16 色
3. **旧前端入口**：`teeth_viewer_web.html:1656-1660`(图例)、`:3439-3465`、`:3656-3667`
4. **旧前端事件处理**：`renderServerTeethList():3439`、`TOOTH_COLORS` 取模着色
5. **API 路由**：`GET /api/teeth/<s>`、`GET /api/qc/<sid>`
6. **后端业务函数**：`service.py:417-420 _verify()` 排除智齿 18/28/38/48；`schemas.py:16` FDI 校验
7. **算法或工具依赖**：模型 14 类标签 → FDI 两位数 11–48
8. **输入数据**：`teeth[].name`（`tooth_<fdi>.glb`）
9. **输出数据**：FDI 标签 + 颜色 + `teeth_info[{name,fdi_id,vertex_count}]`
10. **产物路径**：同病例目录
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：无
14. **错误处理**：旧页无「待处理/未识别」状态分区
15. **QC 行为**：`_verify()` 六项含 `no_wisdom`
16. **新 UI 对应位置**：`workbench.html:455-469` **硬编码示意网格（不算已迁移）**
17. **Adapter 方案**：`ToothFdiAdapter` 从真实 `teeth_info`/manifest 生成图谱；**不得改牙位规则**（指令 §九）
18. **新旧行为一致性测试**：14 颗牙 → FDI 集合、颜色映射、智齿排除一致
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`phase0_legacy_feature_inventory.md` #6；`test_label_nearest.py`、`test_voxelizer_remap.py`

### LEG-SELECT-001｜单牙选择与弹窗
1. **feature_id**：`LEG-SELECT-001`　2. **功能名称**：点击牙位列表高亮 + 独立 Three 弹窗
3. **旧前端入口**：`teeth_viewer_web.html:3459`、`:1775-1783`(toothModal)
4. **旧前端事件处理**：`openToothModal():3901`、`closeToothModal():3996`、`loadServerTooth():3468`（**孤儿函数，无调用点**）
5. **API 路由**：复用 `GET /output/<path>`（`:3951`）
6. **后端业务函数**：`serve_output()`
7. **算法或工具依赖**：独立 `modalScene/Renderer/Camera/Controls`(`:3921-3926`)、TrackballControls `:3937`；**无 Raycaster**
8. **输入数据**：列表 index
9. **输出数据**：弹窗内单牙渲染
10. **产物路径**：无新增
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：ESC/背景点击关闭(`:4008-4015`)
14. **错误处理**：加载失败 Toast；`glb_url:null` 缺陷
15. **QC 行为**：无
16. **新 UI 对应位置**：无
17. **Adapter 方案**：`SelectionManager` 共享模块；修复 D-1（下载按钮恒 disabled）属受保护文件，需单独授权
18. **新旧行为一致性测试**：点击 index → 选中态/高亮/弹窗标题一致；A→B 病例切换重置选中态
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`phase0_3d_viewer_audit.md` 牙齿选择行；`phase0_frontend_interaction_inventory.md` D-1

### LEG-RESULT-001｜Plan/Task 结果展示
1. **feature_id**：`LEG-RESULT-001`　2. **功能名称**：计划步骤、任务卡、进度、产物 kv 展示
3. **旧前端入口**：`teeth_viewer_web.html:1591-1611`、`:2442`、`:2684-2784`
4. **旧前端事件处理**：`renderPlanSteps():2442`、`renderTaskCard():2684`、`upsertTaskCard()`、`loadTaskHistory():2909`
5. **API 路由**：`GET /api/tasks`、`GET /api/tasks/<id>`、`GET /agent/v3/chat`
6. **后端业务函数**：`service.py:256-284 payload()`、`:292-340 summary_text()`
7. **算法或工具依赖**：无
8. **输入数据**：`task_id` / `plan` / `plan_version`
9. **输出数据**：16 字段 payload + steps 状态 + progress/result/verification
10. **产物路径**：无（展示）
11. **数据库副作用**：只读
12. **权限和确认要求**：无
13. **进度与取消行为**：900ms 轮询，终态停
14. **错误处理**：卡片内「进度查询中断」；`style2=` 无效属性、重复 `style`（D-7）
15. **QC 行为**：任务卡有「🧪 查看 QC 报告」按钮 → `/api/qc/<sid>`
16. **新 UI 对应位置**：`workbench.html:389 renderPlan()`（真实 Plan）、`:441-453` 2s 轮询；`tasks.html`(12 行占位)
17. **Adapter 方案**：`PlanAdapter` 统一 12 态输出映射（契约 layer3）与 `step.status` → UI 状态；**不得**把 `plan_version` 恒 1 伪装成版本历史
18. **新旧行为一致性测试**：同一 task_id 两入口 → status/steps/progress/result/verification 逐字段相等
19. **迁移状态**：**IMPLEMENTED**（V5 部分，未标 ACCEPTED）
20. **验收证据**：`test_v5_agent_core.py:198`；`u0/U0_frontend_audit.md:48` 曾误称「无 Plan 渲染」，已纠正

### LEG-EXPORT-001｜模型导出（原样迁移）
1. **feature_id**：`LEG-EXPORT-001`　2. **功能名称**：下载单牙/全部 STL 到桌面、截图、切割预览下载
3. **旧前端入口**：`teeth_viewer_web.html:1547,1550,1670,4459`
4. **旧前端事件处理**：`downloadServerSTL():4018`、`downloadAllServerSTL():4048`、`exportScreenshot():2026`、切割下载链接 `:4459`
5. **API 路由**：`POST /api/download-to-desktop`(`app.py:1253`)、`POST /api/download-all-to-desktop`(`:1280`)、`GET /output/<path>`(`:1233`)
6. **后端业务函数**：`_get_desktop_path():1243-1250` + `shutil.copy2`:1276 / 批量 `:1295-1303`
7. **算法或工具依赖**：`shutil`、`os.makedirs`
8. **输入数据**：form `sample_name` + `tooth_name`（或仅 `sample_name`）
9. **输出数据**：`{code,msg}` / `{code,msg:"已保存 N 个文件…"}`
10. **产物路径**：`~/Desktop/牙齿分割结果/<sample>/<tooth>`；`output/cut_preview/<base>_cut_preview.obj`；`teeth_screenshot.png`
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：无进度、无取消
14. **错误处理**：400 缺参 / 404 文件不存在 / Toast
15. **QC 行为**：无
16. **新 UI 对应位置**：无（`05_artifacts_qc.html` 缺失）
17. **Adapter 方案**：**原样迁移，接口与产物格式不变**；新增 `ArtifactAdapter` 只做 UI 数据映射。D-1（按钮恒 disabled）、D-2（相对路径）为**旧缺陷，单独登记修复**（受保护文件，需授权），不与迁移混同
18. **新旧行为一致性测试**：文件真实生成/格式/路径/下载/内容可读取/失败反馈/不覆盖其他病例 7 项
19. **迁移状态**：**NOT_STARTED**（新 UI 侧）
20. **验收证据**：`phase0_frontend_interaction_inventory.md` 链路 4、D-1/D-2；`phase0_api_inventory.md` 链 6

### LEG-QC-001｜QC 检查
1. **feature_id**：`LEG-QC-001`　2. **功能名称**：病例 QC 四态报告
3. **旧前端入口**：`teeth_viewer_web.html:1573-1589`、`:2485`、`:2731`
4. **旧前端事件处理**：`loadQcReport():2876`、`openQcForSample():2854`
5. **API 路由**：`GET /api/qc/<sample_id>`(`app.py:572-580`)；**契约表格未列，随 C18 artifacts 端点声明但未实现**
6. **后端业务函数**：`qc.py:234 run_full_qc()` → `run_input_qc:66` / `run_result_qc:109` / `run_output_qc:175` / `run_task_qc:207`
7. **算法或工具依赖**：文件/manifest/任务状态检查
8. **输入数据**：path `sample_id`
9. **输出数据**：`{code,sample_id,overall,note,reports[]}`，四态 `PASS/WARNING/FAIL/NOT_EVALUATED`
10. **产物路径**：无（内存 `QCReport` dataclass）
11. **数据库副作用**：无（**不落库、不绑定 task/artifact** → `TD-07`）
12. **权限和确认要求**：无
13. **进度与取消行为**：⏳ 正在质检
14. **错误处理**：`code:1,msg` 500
15. **QC 行为**：本功能即 QC；需区分算法执行结果/QC 检查结果/人工复核结果/产物验收结果（手册 §10.2）
16. **新 UI 对应位置**：`05_artifacts_qc.html` **缺失**
17. **Adapter 方案**：`QcAdapter` 保留 `/api/qc/<sid>` 零改动；扩展 QC 持久化与 task/artifact 绑定属**目标行为**（G4），**不得改变 QC 业务语义**（指令 §九）
18. **新旧行为一致性测试**：同一病例 → overall/reports/checks 逐项相等；`missing_teeth` 语义陷阱(`TD-20`)单独用例
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`test_qc_module.py`（ROOT 依赖，主仓未运行）；`phase0_api_inventory.md` 链 5

### LEG-TASK-001｜任务管理
1. **feature_id**：`LEG-TASK-001`　2. **功能名称**：任务列表/详情/确认/取消/事件/重启恢复
3. **旧前端入口**：`teeth_viewer_web.html:1591-1611,2709-2714,2793`
4. **旧前端事件处理**：`loadTaskHistory():2909`、`confirmTask():2824`、`cancelTask():2839`、`startTaskPolling():2793`
5. **API 路由**：`/api/tasks`、`/api/tasks/<id>`、`/confirm`、`/cancel`、`/events`、`/agent/v3/chat`、`/api/v5/chat`
6. **后端业务函数**：`service.py` 18 方法（含 V5 包装 `:434-471`）、`store.py` TaskStore/ChatStore、`v5/agent_core.py:169-221`
7. **算法或工具依赖**：SQLite WAL、TaskExecutor(单 worker)、`_recover_stale()`、`client_msg_id` 部分唯一索引
8. **输入数据**：`task_id`、`status`、`limit`、chat 请求
9. **输出数据**：`payload()` 16 字段 / `{code,...}` / `{ok,...}` 两套 envelope
10. **产物路径**：`output/agent/agent_context.db`、`output/agent/plans/`、`output/_agent/audit.jsonl`
11. **数据库副作用**：**写** `tasks`/`task_events`/`chat_messages`（schema 与业务）；SQLite 优先 + JSONL 回退只读
12. **权限和确认要求**：`confirm` 状态门禁 409；`file_ids` 跨会话 403；无认证
13. **进度与取消行为**：协作式 `cancel_requested`；重启 `_recover_stale()` 标 INTERRUPTED 不重跑；暂停/恢复 **NOT_IMPLEMENTED**
14. **错误处理**：两套 envelope；状态词两套（`WAITING_CONFIRMATION` vs `WAITING_FOR_CONFIRMATION`）
15. **QC 行为**：`_verify()` 六项 + `run_task_qc()`
16. **新 UI 对应位置**：`tasks.html`(12 行占位)、`workbench.html:441-453` 2s 轮询
17. **Adapter 方案**：`TaskStateAdapter` 统一 12 态映射 + 两套错误结构；**TaskService 唯一任务事实源**；LangGraph Checkpoint 不得取代任务状态
18. **新旧行为一致性测试**：同一 task 状态序列、事件序列、确认/取消/终态、重启恢复、幂等 `client_msg_id` 逐项比对
19. **迁移状态**：**IMPLEMENTED**（V5 部分，未标 ACCEPTED）
20. **验收证据**：`test_v431_recovery.py` 13 项、`test_v5_agent_core.py`、`test_task_store.py`（隔离不足未跑）；`phase0_task_data_audit.md`

### LEG-TASK-002｜任务事件流 SSE（重构 / 阻断项）
1. **feature_id**：`LEG-TASK-002`　2. **功能名称**：任务事件时间线实时推送
3. **旧前端入口**：无（旧页 0 命中 `EventSource`，用 900ms 轮询）
4. **旧前端事件处理**：无
5. **API 路由**：`GET /api/tasks/<id>/events`(`app.py:539-569`) —— **真实 SSE**
6. **后端业务函数**：`api_task_events()` → `service.tasks.events(task_id)`
7. **算法或工具依赖**：`stream_with_context`、0.8s 轮询、600s 超时
8. **输入数据**：path `task_id`（`?limit=` 被忽略）
9. **输出数据**：`event: <type>\ndata: <json>\n\n` 帧 + `event: done`
10. **产物路径**：无
11. **数据库副作用**：只读
12. **权限和确认要求**：无
13. **进度与取消行为**：终态或 600s 自动结束；前端无 `close()`（当前用 `request()`）
14. **错误处理**：404 `{code:1,msg:"任务不存在"}`；前端 `resp.json()` 解析失败静默 `null`
15. **QC 行为**：无
16. **新 UI 对应位置**：`api_client.js:67 taskEvents()`（**协议不兼容**）
17. **Adapter 方案**：**C_REFACTOR + BLOCKING** —— 见 `sse_protocol_remediation_design.md` 方案 B；前端改 `EventSource`，后端零改动
18. **新旧行为一致性测试**：T1~T11（帧格式/顺序/终态/断线重连/页面离开/并发/旧前端回归）
19. **迁移状态**：**FAILED**（协议冲突，保持阻断）
20. **验收证据**：`sse_protocol_remediation_design.md`；`gate_g0_g8_definition.md` G7 条件 ③

### LEG-LOG-001｜日志与 MCP 状态（原样迁移）
1. **feature_id**：`LEG-LOG-001`　2. **功能名称**：MCP 状态、工具清单、最近调用
3. **旧前端入口**：`teeth_viewer_web.html:1613-1627`、`:2967`
4. **旧前端事件处理**：`loadMcpStatus():2967`
5. **API 路由**：`GET /api/mcp/status`(`app.py:583-633`)
6. **后端业务函数**：`api_mcp_status()` 读 `output/_agent/audit.jsonl`；`asyncio.run` 拉起 MCP 枚举工具
7. **算法或工具依赖**：MCP stdio 按需拉起（无常驻连接）
8. **输入数据**：无
9. **输出数据**：`{code,service,transport,connection_state,in_flask_process,mcp_registered_tools,local_tools_recent_calls,note}`
10. **产物路径**：`output/_agent/audit.jsonl`
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：⏳ 加载中
14. **错误处理**：红字
15. **QC 行为**：无
16. **新 UI 对应位置**：`06_tool_capability.html` **缺失**；`settings.html` 仅健康六层
17. **Adapter 方案**：**原样迁移**；补 `capabilities` 的 `checked_at`/15 工具口径属目标行为
18. **新旧行为一致性测试**：同一时刻两入口工具清单/最近调用一致
19. **迁移状态**：**NOT_STARTED**
20. **验收证据**：`test_mcp_status.py`、`test_mcp_server.py`；`phase0_legacy_feature_inventory.md` #12

### LEG-SET-001｜设置与连接（原样迁移）
1. **feature_id**：`LEG-SET-001`　2. **功能名称**：服务器地址连接、模式切换、会话保持
3. **旧前端入口**：`teeth_viewer_web.html:1676-1698`、`:1390-1397`、`:1403-1407`
4. **旧前端事件处理**：`connectServer():2118`、`getServerUrl():2106`；`sessionStorage` 模式、`localStorage v5_current_case`
5. **API 路由**：`GET /`(`app.py:744-747` 健康检查)、`GET /api/identity`(`:333`)、`GET /api/v5/health`(`v5_agent_api.py:311`)
6. **后端业务函数**：`index()`、`api_identity()`、`v5_health()`
7. **算法或工具依赖**：5s 超时探活
8. **输入数据**：`serverIP` 输入
9. **输出数据**：`serverBase` 内存态、身份/能力概况、健康六层
10. **产物路径**：无
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：`btnConnect.disabled`
14. **错误处理**：红点/Toast `:2150-2157`
15. **QC 行为**：无
16. **新 UI 对应位置**：`settings.html`(28 行，仅健康六层)
17. **Adapter 方案**：**原样迁移**；注意两个下载 API 用相对路径与 `serverBase` 冲突（D-2，需授权修复）
18. **新旧行为一致性测试**：连接/断开/错误地址/刷新后模式与会话保持
19. **迁移状态**：**IMPLEMENTED**（部分，未标 ACCEPTED）
20. **验收证据**：`phase0_frontend_interaction_inventory.md` 事件表连接行

### LEG-PREP-001｜预处理查看 / 切割预览（暂缓迁移）
1. **feature_id**：`LEG-PREP-001`　2. **功能名称**：体素预处理可视化、牙龈切割预览
3. **旧前端入口**：`teeth_viewer_web.html:1506-1523`、`:1509`、`:1517`
4. **旧前端事件处理**：`runPreprocAction():4314` → `renderPreprocView()/renderCutView()`
5. **API 路由**：`POST /preprocess-view`(`app.py:1045-1132`)、`POST /cut-preview`(`:1148-1226`)
6. **后端业务函数**：`predictor.py:136 preprocess_mesh()`、`app.py:1188 run_inference`、`_write_obj():1140-1145`
7. **算法或工具依赖**：体素化、切割锚点 `_anchor_cut_keep`:150-177
8. **输入数据**：multipart `file`+`jaw_type`+`cut`
9. **输出数据**：`{code,verts,faces,voxel_lin,pitch,min_bound,fg_ratio,n_voxels,...}` / `{code,verts,faces,kept_frac,z_cut,anchor,download_url}`
10. **产物路径**：`output/cut_preview/<base>_cut_preview.obj`
11. **数据库副作用**：无
12. **权限和确认要求**：白名单(`:1036`)
13. **进度与取消行为**：四步遮罩；临时目录 finally 清理
14. **错误处理**：Toast
15. **QC 行为**：无
16. **新 UI 对应位置**：无
17. **Adapter 方案**：**暂缓迁移**；保留旧入口，`A1U3_frontend_migration_matrix.md:15` 标 `TEMPORARY_LEGACY`「保留旧入口，新 UI 暂不迁移…待评估」
18. **新旧行为一致性测试**：暂缓；若后续迁移需补 12 步 + 产物 9 项
19. **迁移状态**：**DEFERRED**（有真实实现，非未实现、非废弃）
20. **验收证据**：`phase0_legacy_feature_inventory.md` #15④；`u0/U0_frontend_audit.md:43`

### LEG-ERR-001｜错误提示（适配迁移）
1. **feature_id**：`LEG-ERR-001`　2. **功能名称**：Toast、加载态、错误气泡
3. **旧前端入口**：`teeth_viewer_web.html:1748`、`:1922`、`:1486-1488`、`:3143`
4. **旧前端事件处理**：`showToast():1922`、`appendChatMessage()` error 分支、`loadingOverlay` 四步
5. **API 路由**：各端点错误响应
6. **后端业务函数**：`app.py` 各路由 `{code:1,msg}`；`v5_agent_api.py:66-68 _err()`
7. **算法或工具依赖**：无
8. **输入数据**：错误响应
9. **输出数据**：旧 `code/msg/detail`；新 `error_code/error_message/detail`
10. **产物路径**：无
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：loading 显示/清理
14. **错误处理**：本功能即错误处理；**两套协议不统一**；`innerHTML` 未转义（潜在 XSS）
15. **QC 行为**：无
16. **新 UI 对应位置**：`api_client.js:24-40 normalizeError()`、`workbench.html:358-360`
17. **Adapter 方案**：`ErrorAdapter` 把旧 `{code,msg}` 归一化为新 envelope，前端统一消费；`retriable` 白名单一致
18. **新旧行为一致性测试**：10 类错误响应（正常/缺参/错参/无权限/不存在/依赖失败/超时/重复/幂等/结构）逐项比对文案与可重试标记
19. **迁移状态**：**IMPLEMENTED**（部分，未标 ACCEPTED）
20. **验收证据**：`phase0_legacy_feature_inventory.md` #13；B4（断网/500 loading 清理未验证）

### LEG-LEGACY-001｜`/simple` 死链（废弃候选）
1. **feature_id**：`LEG-LEGACY-001`　2. **功能名称**：顶部「旧版 ↗」链接
3. **旧前端入口**：`teeth_viewer_web.html:1704`
4. **旧前端事件处理**：`<a href="/simple">` 静态链接
5. **API 路由**：`/simple` —— **34 条规则全量枚举无此路由**
6. **后端业务函数**：无
7. **算法或工具依赖**：无
8. **输入数据**：无
9. **输出数据**：404
10. **产物路径**：无
11. **数据库副作用**：无
12. **权限和确认要求**：无
13. **进度与取消行为**：无
14. **错误处理**：浏览器默认 404
15. **QC 行为**：无
16. **新 UI 对应位置**：无
17. **Adapter 方案**：**经用户批准后才能废弃**；本批次仅登记，不删除
18. **新旧行为一致性测试**：不适用
19. **迁移状态**：**DEFERRED**（候选）
20. **验收证据**：`phase0_frontend_interaction_inventory.md` D-3；`phase0_api_inventory.md` 34 规则表

### LEG-LEGACY-002｜`/agent/chat` 第二聊天管线（废弃候选）
1. **feature_id**：`LEG-LEGACY-002`　2. **功能名称**：rule/vlm 模式聊天（独立于专业版）
3. **旧前端入口**：`teeth_viewer_web.html:1404-1405`、`:1420`
4. **旧前端事件处理**：`sendChatText():3011` → `POST /agent/chat`:3103
5. **API 路由**：`POST /agent/chat`(`app.py:254-326`)
6. **后端业务函数**：`ChatAgent.respond()`；唯一 LLM 结构化工具选择实现
7. **算法或工具依赖**：规则路由 / VLM；可独立触发真实分割
8. **输入数据**：`message`/`session_id`/`agent_mode`/`file`
9. **输出数据**：`reply/intent/tool_calls/citations/pending_action/sample_name/images/agent_warning`
10. **产物路径**：`data/processed/agent_uploads/<sid>/`、`output/`、`output/_agent/audit.jsonl`
11. **数据库副作用**：间接（工具链）
12. **权限和确认要求**：`pending_action` 二次确认
13. **进度与取消行为**：typing + `chatBusy`
14. **错误处理**：`agent_warning` 降级
15. **QC 行为**：无
16. **新 UI 对应位置**：`workbench.html` 统一对话（V5Agent）
17. **Adapter 方案**：**经用户批准后才能废弃，禁止删除**（`v5_migration_map.md:A23`、手册 §5 红线 8）；它是唯一 LLM 结构化工具选择实现与第二条可回归的真实分割链（`test_agent_chat.py`、`test_vlm_router.py`）
18. **新旧行为一致性测试**：保留期间需保证双入口不互相污染会话与产物
19. **迁移状态**：**DEFERRED**（候选，保留运行）
20. **验收证据**：`TD-16`；`phase0_api_inventory.md` API-001

---

## 迁移矩阵验收条件（G2）

| # | 条件 | 状态 |
|---|---|---|
| 1 | 20 项 feature 全部填齐 20 字段 | ✅ 本文件 |
| 2 | 五类分类逐项有依据，无「因不美观/结构差/新架构不支持」而删除 | ✅ 分类汇总 + 各节第 17 项 |
| 3 | 占位页面/静态按钮不认定为已迁移 | ✅ 已在 `LEG-CASE-001`、`LEG-FDI-001`、`LEG-RESULT-001`、`LEG-SEG-001` 显式标注 |
| 4 | 受保护文件缺陷单独登记、需授权 | ✅ `LEG-EXPORT-001`、`LEG-SELECT-001`、`LEG-SEG-002` |
| 5 | SSE 阻断项登记 | ✅ `LEG-TASK-002` 标 FAILED + BLOCKING |
| 6 | 统一 Adapter 契约冻结 | ⏳ **待用户冻结**（本文件为草案，Adapter 方案已逐项给出） |
| 7 | 用户确认矩阵冻结 | ⏳ **待用户** |

**G2 当前状态：`IN_PROGRESS`** —— 矩阵已交付，契约冻结待用户。
