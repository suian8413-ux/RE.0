# 九文件冲突现场证据（冻结提取）

提取时间：2026-11-08 晚（RE0-V5-AUTONOMOUS-CODE-FUSION-001 Phase 1）

## 来源与语义

RE0-V5-MIGRATION-INTEGRATION-001 完成初始 merge（main@755c84e → feature/v5-integration@cf0a046）后，
9 个文件的**未解决冲突现场**被 `git add` 冻结进了 merge index（工作树随后被前一会话写入融合实现，
但未重新 staged，因此 index 一直保存着带冲突标记的原始现场）。

本目录 9 个 `.conflicted.py` 文件即从该 merge index（`git show :<path>`）逐字节提取的原始冲突现场，
**含完整冲突标记（<<<<<<< / ======= / >>>>>>>）**，是不可再生的融合前证据。

设计文档 RE0-V5-CORE-CONTRACT-FUSION-001（feature/v5-imaging-migration @ 08f30b5，
P0_CURRENT_STATE_RECHECK「9 冲突文件标记完整——现场冻结未动」）所指现场即此。

## 冲突块计数（与 P1 分析一致）

| 文件 | 行数 | 冲突块 |
|---|---|---|
| src/agent/context/store.py | 1091 | 1（整文件级双改） |
| src/agent/v5/agent_core.py | 711 | 8 |
| src/agent/v5/executor_v5.py | 402 | 3 |
| src/server/app.py | 2864 | 1（整文件级=CRLF/LF 行尾假象） |
| src/server/v5_agent_api.py | 456 | 2 |
| src/ui/v5/index.html | 122 | 1 |
| src/ui/v5/js/api_client.js | 185 | 1 |
| src/ui/v5/pages/workbench.html | 1515 | 1（整文件级双改） |
| tests/test_v5_agent_core.py | 781 | 1 |

## 复现方式（证据可独立重建）

```
git show cf0a046:merge 无法直接重建；本现场来自 merge index。
等价重建：git merge main（在 cf0a046 上）产生的冲突文件与本目录逐字节一致
（冲突双方为 main@755c84e 与 cf0a046，merge-base 83c2897）。
```

注意：`.conflicted.py` 后缀仅为避免构建工具误识别；文件真实类型见文件名主体
（.py/.html/.js）。
