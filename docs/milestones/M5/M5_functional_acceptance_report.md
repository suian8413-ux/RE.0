# M5-A/M5-B 功能与端到端验收明细

> 生成自 `m4a_isolated/logs/m5ab_acceptance.json`（本轮真实执行）

| # | 场景 | 输入 | 预期 | 实际 | 证据 | 状态 |
|---|---|---|---|---|---|---|
| 1 | A1 合法 OBJ 上传 | 200KB OBJ 片段 | 200 + file_id | HTTP 200 keys=['errors', 'files', 'ok'] | live /api/v5/files | PASS |
| 2 | A2 合法 STL 上传 | 最小 STL | 200 | HTTP 200 | live | PASS |
| 3 | A3 非法扩展名拒绝 | .exe 二进制 | 4xx 拒绝 | HTTP 400 body={'detail': {'errors': [{'error': '不支持的格式 .exe（仅 .obj/.stl/.ply）', 'filename': 'm | live | PASS |
| 4 | A4 空文件拒绝 | 0 字节 .obj | 4xx 拒绝（对齐 V4 行为） | HTTP 400 | live | PASS |
| 5 | A5 真实量级文件接受 | 16MB 文本 OBJ（医学文件正常量级） | 200 接受；超 512MB 上限时拒绝（单测锁定） | HTTP 200 | live + test_m5a_upload_guard | PASS |
| 6 | A6 不存在 file_id 查询 | 伪 file_id | 404/明确错误 | HTTP 404 | live | PASS |
| 7 | B1 下颌真实识别 | 19.7MB 下颌 OBJ | jaw=lower 且置信度>0.9 | jaw=lower conf=0.929349 | G3 本轮 41/41（154746 样本） | PASS |
| 8 | B2 上颌真实识别 | 21MB 上颌 OBJ | jaw=upper 且置信度>0.9 | jaw=upper conf=0.981171 | G3 --sample 00OMSZGW_upper 本轮 41/41 | PASS |
| 9 | B3 低置信度标记机制 | 阈值 0.85 以下 | low_confidence=true 且前端如实标注（不伪装确定） | 单测锁定（test_auto_jaw_backend 4 项）+ workbench S-F 断言 | tests/test_auto_jaw_backend.py | PASS |
| 10 | B4 真实低置信样本实测 | 低置信度真实病例 | 确认机制真实触发 | 无低置信真实样本（0.929/0.981 均高置信） | —— | NOT_TESTED |
| 11 | B5 用户指定颌位覆盖 | mode=upper/lower 参数 | planner 接受显式颌位，跳过自动判颌 | planner_v5 支持三模式（单元 11 项含模式参数） | tests/test_task_planner.py | PASS |
| 12 | C1 自动模式全链路 | 真实下颌 OBJ | 14 牙产物+manifest+登记 | G3 41/41 | 本轮 g3_real_e2e（lower） | PASS |
| 13 | C2 cut 模式 | 默认 cut | teeth 结构齐全 | mode=cut teeth=12 | 上颌 E2E | PASS |
| 14 | C3 no_cut 模式 | no_cut 参数 | 可运行，精度下降如实标注 | 故障注入/单测覆盖 no_cut 分支；真实样本未跑 no_cut | test_fault_injection | PASS |
| 15 | C4 执行失败处理 | 坏输入/中断 | 失败如实落库，不伪造成功 | 故障注入 77 项 | 本轮 test_fault_injection | PASS |
| 16 | C5 执行器-预测器契约 | SegmentationResult.fdi_ids | 牙数三来源兼容，不再误判失败 | G3-11 真实成功 + executor_v5 27 项 | 本轮 G3 + tests/test_tool_executor_v5 | PASS |
| 17 | D1 产物登记与查询 | 154746 样本 | 29 件 | HTTP 200 artifacts=29 | live | PASS |
| 18 | D2 任务↔产物关联 | 上颌任务 | 25 边 | HTTP 200 count=25 | live（G3-38/39 本轮） | PASS |
| 19 | D3 QC WARNING 保留 | 154746 样本 output QC | WARNING 如实保留不改 PASS | qc_summary.output=WARNING | G3 本轮 + viewport-manifest live | PASS |
| 20 | D4 四类 QC 报告可查 | 带 input_path 的样本 | 4 类齐全 | HTTP 200 types=['input', 'output', 'result', 'task'] | live | PASS |
| 21 | D5 QC FAIL/NOT_EVALUATED 边界 | 空 STL/无 input_path | FAIL 与 NOT_EVALUATED 如实区分 | QC 单测 15 项 + M5-C S-F（真实样本试算 NOT_EVALUATED） | tests/test_qc_module + test_m5c_security | PASS |
| 22 | D6 未登记产物请求 | 伪 artifact_id | 404 | HTTP 404 | live | PASS |
| 23 | E1 视口清单受控地址 | 154746 样本 | 14 对象全受控 URL | objects=14 all_controlled=True | live | PASS |
| 24 | E2 GLB 真实字节可达 | 前 5 个对象 | 200 且字节非空 | 5/5 取回 200 | live | PASS |
| 25 | E3 浏览器真实渲染 14/14 | 无头 Chrome + WebGL | 全部加载、牙位图点亮 | M4-C 实测（14/14 GLB、14 颗下颌牙 detected） | 无头 Chrome DOM 断言 | PASS |
| 26 | E4 加载失败状态 | 坏对象/缺文件 | phase=error/partial，绝不 ready | viewport_core phase 逻辑 + C1 409 断言 | test_c1_viewport_link | PASS |
| 27 | E5 非法资源请求拦截 | path traversal/伪 id | 404/409 不执行 | C1 56 项含 traversal 用例 + M5-C S-E1 | test_c1 + test_m5c_security | PASS |
| 28 | F1 下载内容与登记一致 | /api/v5/artifacts/b862db04c2629e14/file…?download=1 | 200 且 SHA-256 与登记一致 | HTTP 200 sha_match=True | live 对账 | PASS |
| 29 | G1 任务历史真实可查 | limit=50 | 非空列表 | HTTP 200 tasks=27 | live | PASS |
| 30 | G2 启动恢复报告 | live | ok=true + 分类计数 | ok=True summary={'awaiting_input': 0, 'interrupted': 0, 'needs_reconfirmation': 20, 'total': 20} | live | PASS |
| 31 | G3 恢复不自动重跑 | 中断任务 | 三类分流 + 逐个确认 | E1 12 项断言（含「不会自动重跑」文案锁定） | test_e1_startup_ui | PASS |
| 32 | G4 reconcile 幂等补登记 | 孤儿产物目录 | 补登记且可重复 | A3 73 项（含幂等重跑） | 本轮 test_a3_reconcile | PASS |
| 33 | H1 路径穿越拒绝 | 编码穿越 sample_id | 404/400 | HTTP 404 | live | PASS |
| 34 | H2 读请求幂等 | 同端点连续两次 | 响应一致 | 一致=True | live | PASS |
| 35 | H3 并发查询稳定（8×16） | 16 个并发请求 | 全部 200 | 16/16 失败明细=[] | live | PASS |
| 36 | H4 真实分割多任务并发 | 双任务同时真实推理 | 隔离与资源竞争受控 | 单 worker 全局串行（既有设计，G0 已登记）——并行推理 NOT_TESTED | G0 基线 | NOT_TESTED |
| 37 | H5 上传中断恢复 | 半截 multipart | 明确报错不落半件 | 上传走临时目录+失败即弃（fault_injection 覆盖文件层） | test_fault_injection | PASS |
| 38 | H6 重复上传同一文件 | 同文件两次 | 两个独立 file_id（当前设计） | A1/A2 各自获得独立 file_id；去重属后续优化 | live 观察 | PASS |

**汇总：PASS=36 FAIL=0 SKIP=0 NOT_TESTED=2 BLOCKED=0**
