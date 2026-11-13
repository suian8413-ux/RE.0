# morphicons-upstream 来源记录（2026-11-11 瘦身移除）

- 上游仓库：https://github.com/guillermolg00/morphicons（浅克隆，commit 8c3e3c7cd717b2381f8f35cf6c245afd80d8d7df）
- 移除原因：以裸 gitlink（mode 160000）入库且无 .gitmodules——克隆者永远无法填充该目录（断链）；零代码引用（grep src/tests/evals/playground 均无命中）；构建产物已由 `src/ui/v5/js/vendor/morphicons/`（morphicons@2.0.2 官方 dist）承担，来源凭据由同目录 `npm-pack/morphicons-2.0.2.tgz` 保留。
- 恢复方式：`git clone --depth 1 https://github.com/guillermolg00/morphicons morphicons-upstream`（历史版本亦可在 GitHub 按 commit 8c3e3c7 取回；原副本完整保留于本仓库 2026-11-11 之前的提交历史中）。
- 关联报告：docs/governance/RE0-SLIM-REPORT-001.md
