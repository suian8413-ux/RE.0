# RE.0 GitHub 归档快照报告（2026-12-13）

- 日期：2026-12-13
- 性质：**阶段性归档**，不开始下一阶段开发、不进行架构重构
- 目标仓库：`https://github.com/suian8413-ux/RE.0.git`
- 归档分支：`main`

---

## 1. 归档时 Git 状态

| 项 | 值 |
|---|---|
| 本地 HEAD（归档基线） | `6cf5650b0205e91615d8cf5e79bff10a6f9fe2ed` |
| 远端 `origin/main` | `0b442deccf99f3c6fd7cb1b61f287c644b15cd83` |
| merge-base | `0b442deccf99f3c6fd7cb1b61f287c644b15cd83` |
| 领先 / 落后 | 166 / 0（本地为远端的严格后代，可快进） |
| 本地提交总数 | 189（根提交 `05d6027`） |
| 本地 Tag | `pre-kanban-fix-20261212` |
| 远端分支 | 仅 `main`（默认分支），远端无 Tag |
| 工作区 | 干净（无已修改/已暂存文件） |

远端历史未被覆盖：推送为快进（fast-forward），不重写、不删除任何既有提交。

## 2. 可恢复快照

归档前已在仓库外建立全量快照（不污染工作区）：

- `git bundle create --all` 全量 bundle（含全部 23 个分支、Tag、189+ 提交），`git bundle verify` 校验通过，体积约 141 MB。
- 4 个未跟踪文件逐一备份并记录 SHA-256。
- `STATE_MANIFEST.txt` 记录分支/HEAD/远端/状态/分支列表/工作树清单。
- 快照位置：`D:/RE.0_archive_snapshot_2026-12-13/`（仓库外）。

## 3. 敏感信息与隐私检查

| 检查项 | 结果 |
|---|---|
| 硬编码 API Key / Token / 私钥（全量 blob 扫描） | 0 命中 |
| `.env` / 凭据文件（文件名 + 内容） | 0 |
| 患者身份证号 / 手机号（PII 正则） | 0 |
| 患者影像二进制（`.dcm/.nii/.mha` 等）纳入版本管理 | 0 |
| `data/raw`、`data/annotations`、`data/processed` | 均被 `.gitignore` 排除，未入库 |
| 新增提交中的 DB/JSONL | 为隔离测试夹具与合成 SFT 数据，扫描无敏感串 |
| 单文件 > 100 MB | 0（最大约 22 MB：`models/finetuned/*.pth`） |

结论：待归档内容未发现密钥、Token、患者隐私或其他敏感文件。

## 4. 关键测试结果

### 4.1 pytest（`.venv` Python 3.11.3 / pytest 9.2.0）

- 收集 438 项：**通过 437，失败 1**。
- 失败项：`tests/test_char_full_chain.py::test_full_chain`
  - 根因：`KeyError: 'confirmation_token'` 后进入临时目录清理，触发 Windows 文件占用竞态
    （`PermissionError [WinError 32]` / `NotADirectoryError [WinError 267]`）。
  - 属已知环境相关失败，非本次归档引入；归档仅记录，未修改代码。

### 4.2 Node 守卫（12 个 `.mjs`）

- 通过 205 项，失败 5 项（9 个脚本全绿，3 个脚本存在失败）：
  - `test_dynamic_island.mjs`：20 PASS / 1 FAIL（DI-2 shell 最小接线断言）
  - `test_ui_finalization.mjs`：12 PASS / 3 FAIL（P1/P3/P5：页面数断言 19 vs 实际 21，导航收敛后口径漂移）
  - `test_v5_ia_navigation.mjs`：32 PASS / 1 FAIL（IA-13 页面 active id 稳定断言）
  - 其余 9 个脚本全通过（凭据流、动效、液态融合、BC 交互、角色稳定性、P3/P6/P7、ASR）。
- 上述失败为 UI 迭代后的守卫口径漂移，属遗留问题，归档仅记录，未修改。

## 5. 未归档内容清单

以下 4 个文件为未跟踪状态，**不纳入版本管理**（已在本地快照中备份）：

| 文件 | 不归档原因 |
|---|---|
| `C盘清理报告_第一批_2026-12-13.md` | 个人机器维护日志，含本机用户路径，非项目内容 |
| `C盘清理报告_第二三批_2026-12-13.md` | 同上 |
| `C盘空间审计报告_2026-12-13.md` | 同上 |
| `re0_push_plan.json` | 推送操作的临时脚本产物（提交 tip / 字节数清单），非项目源码 |

此外，由 `.gitignore` 排除且未入库：`data/raw/`、`data/annotations/`、`data/processed/`、
`experiments/`、`reports/`、`assets/`、`.workbuddy/`、模型临时文件等（详见根 `.gitignore`）。

## 6. 归档提交

本文件所在的提交即为本次归档的阶段性提交：仅新增本报告，不改动任何项目源码。
Tag：`archive-2026-12-13`（标注归档基线）。

---

_本报告为归档记录，不代表下一阶段开发开始。_
