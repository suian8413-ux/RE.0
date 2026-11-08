# DEPENDENCY_LICENSE_AUDIT.md — 依赖许可证审计（Phase 1）

> 审计基准：本阶段**新增第三方依赖 = 0**（tool 播报与测试全部用标准库/既有依赖）。以下为调研候选的许可结论与既有依赖复核。

## 1. 调研候选许可结论

| 候选 | 许可证 | 对 RE.0 的可引入性 |
|---|---|---|
| MerZlin/dsh-pet-indesktop（现有载体） | **MIT** | ✅ 已在役（分发时保留版权声明即可） |
| PC2005-cloud/dsh-pet（上游） | MIT | ✅ |
| MerZlin 桌宠内置角色素材（shenshen 106 段） | **CC BY-NC-SA（仅限个人非商业）** | ⚠️ **禁止进入 RE.0 分发物**（P0 桌宠调查已裁定；本阶段桌宠联动属"用户本地使用其自有桌宠"，RE.0 不复制任何素材） |
| Shimeji-ee | MIT（引擎） | 可引入但功能不匹配，未采用 |
| eSheep | MIT（引擎） | 同上 |
| **VPet（LorisYounger）** | **GPL-3.0** | ❌ **不可引入**（与 RE.0 非 GPL 发行不相容——进程内插件/嵌入均构成衍生分发） |
| Open-LLM-VTuber | MIT | ✅ 可参考/未来可引入（P5 备选基座） |
| Live2D Cubism SDK | 专有：免费起步（Publication License），营收超阈值后 ¥100k–¥3.6M 一次性 + 按件费；模型文件另有各自许可 | ⚠️ P5 备选时再评估；来源 live2d.com/en/sdk/license（2026-11-08 检索） |
| 本阶段代码新增依赖 | **0**（tool 播报/mjs 测试用标准库与既有 node） | ✅ |

## 2. 既有依赖复核（Character/Companion 链路）

- src/character：**纯标准库**（C2/C4 守卫固化）；
- src/agent/v5/confirmation.py：纯标准库（secrets/threading）；
- 结论：Character→桌宠链路许可证面 = RE.0 自有 MIT 代码 + 用户自有桌宠（MIT）→ **合规闭环**。

## 3. 红线重申

1. 任何桌宠素材（WebM/图片/音效）不得复制进 RE.0 仓库或分发物；
2. RE.0 自产角色（P5）必须按官方 MIT ASSET-PIPELINE 自制，版权自持；
3. 引入任何 GPL/AGPL 组件前必须升级本审计并取得用户许可决策。
