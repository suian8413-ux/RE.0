# DEPENDENCY_LICENSE_AUDIT.md — 前端依赖许可审计

**本阶段前端新增第三方依赖 = 0**（全部标准 DOM/CSS/ES Module + 既有 node）。

调研候选许可登记（P5 备选时复核）：
| 候选 | 许可 | 结论 |
|---|---|---|
| Live2D Cubism SDK | 专有（免费起步/营收阈值付费） | P5 评估，须查模型各自许可 |
| lottie-web | MIT | 可用（素材缺口未采用） |
| Rive runtime | MIT（编辑器收费） | 同上 |
| vis-timeline | Apache-2.0 | 可用（重量不匹配未采用） |
| 现有 V5 前端 | RE.0 自有（MIT） | ✅ |
| three.js（workbench 既有 CDN 引用） | MIT | ✅ 既有 |
