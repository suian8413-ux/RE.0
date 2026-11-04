# 已知问题地图（Known Issues）

> 基准 commit：`f45e21b` ｜ 来源：V2.0 阶段一审计 D1~D15 + V3.0 阶段一 F1~F5

## 已修复（有测试/评测证据）

- D1/D2 知识库漂移（RAG 索引 mtime 自动失效 + 文档修正）
- D4 prepare_report 路由映射、D5 _chat_vlm_failed 不复位
- D7 修复连带（curv 缺失警告上移 trainer）、D8 文档反斜杠污染、D10~D15
- F1 sample 旁路意图过滤、F2 权限解释性拒绝、F3 视觉边界声明（2026-11-05）

## 已知未修（引用时必须注明）

- **D3（高）**：server/app.py 对缺标注强制 `on_missing_anchor="pass"`，与训练口径不一致；用户选择保留——UI /segment 与 Agent 管道对"缺标注"行为不同
- **D6（中）**：src/train/predict.py 旧 CLI 死代码（与 2 通道权重不兼容）
- **D7（中）**：data/processed 训练数据 _curv 缺失（600 voxel vs 601 label 配对疑点）——**重训前必须先确认**
- **D9（中）**：历史 SFT seed_v1.jsonl 50 条全部 human_reviewed=false

## V3.0 待建设（非缺陷）

- 任务生命周期系统（task_id/状态机/历史查询）——阶段五
- QC A/C/D 类模块化 + PASS/WARNING/FAIL/NOT_EVALUATED 统一——阶段四
- 项目知识地图维护机制（本目录，需随代码演进更新）

## 使用规则

回答"已知问题"类问题时引用本篇并注明"截至基准 commit"；不确认的问题不推测（V2.0 阶段一教训：600 vs 601 配对来源未确认就标记未确认）。
