# RE.0 项目总览

> 知识地图 V3.0 阶段二 ｜ 基准 commit：`f45e21b`（2026-11-05）｜ 原则：代码优先，与文档冲突时以代码和运行结果为准

## 一句话

RE.0 是齿科 3D 牙齿网格分割系统：输入上/下颌 OBJ/STL/PLY 表面网格，经 3D U-Net 输出每颗牙的 STL/GLB，配套程序化质检指标、多视图渲染与 Agent 层（工具/检索/4B 助手）。

## 不是什么

- 不是 DICOM/NIfTI 体数据管线（无 CBCT 体数据读取）；
- 不是全自动诊断系统（程序质检 PASS ≠ 医学正确）。

## 五层结构（真实目录）

```text
src/preprocess/   网格加载、牙冠域切割、归一化、体素化、凹度通道
src/train/        UNet3D、数据集、训练器（predict.py 为旧 CLI，已知死代码 D6）
src/inference/    predictor、postprocess、diagnose
src/server/       Flask API（app.py：/segment、/segment-enhanced）
src/agent/        Agent 层（工具/检索/Skills/Router/MCP/4B 助手）
src/ui/, src/utils/
```

## 权威文档索引

- `docs/project_kb/01~07`：架构/管线/输出契约/FDI/限制/FAQ/变更史
- `docs/agent/deployment.md`：助手部署与选型结论
- `docs/notes/`：全部评测逐题结果
- `research/agent_upgrade/`：V3.0 升级基线与阶段报告
