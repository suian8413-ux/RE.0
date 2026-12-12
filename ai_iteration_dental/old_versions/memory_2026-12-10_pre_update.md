# 2026-12-10

## 项目结构简明审计（只读）
- 应用定位：RE.0 口腔 AI 工作台；主线为牙齿 3D 分割（牙颌表面网格 OBJ/STL/PLY → 128³ 双通道体素 → 3D U-Net 15 类 → 顶点标签传播 → 按牙导出 STL/GLB），外围扩展为 Flask + V5 浏览器应用，含 Agent（规则/VLM/MCP）、数字人、ASR、缺牙/修复、GPU 治理、QC。
- 结构入口：`run.py`（Flask :8000，依赖自检 + 自动切 .venv + 拉起独立 VLM 服务 :8010）；核心在 `src/{preprocess,train,inference,server,agent,ui/v5,character,asr,imaging,missing,restoration,gpu}`；`tests/` 71 个测试；`docs/`、`reports/` 沉淀大量审计/交付文档。
- 审计观察（仅阅读，未改动业务文件）：README 只描述早期分割系统，未覆盖 V5/Agent/数字人/缺牙修复等后续主线；根目录存在 tempCodeRunnerFile、.venv-1、多个 isolated 失败目录与散落 verify-*.json/日志，噪音较多；VLM/Agent 解释器路径硬编码在 D:\RE.0_vlm_spike 与 D:\RE.0_agent；`src/server/app.py` 1616 行，路由集中；git 最新提交 abf0e4d（2026-11-30），工作树 181 项未提交（110 未跟踪 + 71 修改）。
- 交付形式：对话内简明报告 + 分层结构图，未生成文件。
