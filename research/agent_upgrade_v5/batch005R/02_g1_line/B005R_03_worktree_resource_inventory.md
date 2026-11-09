# B005R-03 worktree 资源完整性核查

**批次**：`V5-BATCH-20261107-005R`｜**任务**：B005R-03
**权限**：R0 只读｜**本文件未创建任何 worktree**
**目标**：确认「新建 worktree 后能否启动服务」，并逐类给出资源处理方式
**核心风险**：git worktree **只检出已跟踪文件**；主仓的未跟踪资源（模型、数据、产物）不会自动过去
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 实测跟踪统计

```bash
$ git ls-files | wc -l
348
$ for d in src scripts models data/llm_sft docs; do echo "$d: $(git ls-files $d | wc -l)"; done
src: 112
scripts: 29
models: 3
data/llm_sft: 5
docs: 80
```

| 目录 | tracked | 是否启动必需 | 结论 |
|---|---|---|---|
| `src/` | **112** | ✅ 是（全部代码 + 11 个 UI 文件） | worktree 完整 |
| `scripts/` | **29** | ⚠ 部分（`vlm_service.py` 供 VLM，G1 关闭 VLM 则不需要） | worktree 完整 |
| `models/` | **3** | ✅ 是（`get_model` 读 `models/finetuned/*.pth`） | **worktree 完整（含权重）** |
| `data/llm_sft/` | **5** | ❌ 否（RAG 语料，lazy） | 不影响启动 |
| `docs/` | 80 | ❌ 否 | 不影响 |
| `src/ui/` | **11** | ✅ 是（页面/CSS/JS） | worktree 完整 |

---

## 2. 逐类资源处理（按指令要求分类）

| 类型 | 实际内容 | Git 状态 | 处理方式 | 是否需授权 |
|---|---|---|---|---|
| **① Git 已跟踪代码** | `src/` 112 + `scripts/` 29 | tracked | **worktree 正常检出** | 无 |
| **② 必要配置** | 无独立配置文件；配置全部来自环境变量（12 个 `RE0_*`） | — | **不复制任何配置**；G1 只用 3 个环境变量（见 §4） | 无 |
| **③ 模型权重** | `models/finetuned/lower_unet_best.pth`（22 MB）<br>`models/finetuned/upper_unet_best.pth`（22 MB）<br>`models/agent/jaw_classifier_latest.pth`（1.2 MB） | **tracked，真实文件（非 LFS）** | **worktree 自动检出，无需复制** | 无 |
| **④ 病例数据** | `data/raw/` 1203 文件（含 `inference/*.stl`） | **gitignored**（`.gitignore:2`） | **不复制**（G1 第一阶段不需要；第二阶段按 `G1-A4` 单独授权） | **G1-A4** |
| **⑤ 生产数据库** | `output/agent/agent_context.db` | **gitignored**（`.gitignore:6`） | **绝对禁止复制** | — |
| **⑥ 历史任务记录** | `output/agent/tasks.jsonl`、`output/agent/plans/`（198 个） | **gitignored** | **绝对禁止复制** | — |
| **⑦ 临时日志** | `docs/notes/*.log`（9 个未跟踪） | untracked | **不复制**，在隔离目录重新生成 | 无 |
| **⑧ 运行期目录** | `output/`、`data/processed/*` | **gitignored** | **不预建**，交由代码按需创建（`app.py:1317`、`store.py:86`、`upload.py:81`） | 无 |
| **⑨ venv** | `.venv/`（0 tracked） | **gitignored**（`.gitignore:21`） | **不复制**；`run.py:37-40` 自动回落到 `D:\RE.0\.venv` | 无 |
| **⑩ 文档/研究** | `research/` 52 tracked + 大量未跟踪目录（batch003/004/005…） | 混合 | **不复制**（不影响启动） | 无 |

---

## 3. 「哪些未跟踪文件会影响服务启动」——逐项判定

主仓当前未跟踪项（排除 `research/`、`.workbuddy/`）：

| 项 | 数量 | 是否影响启动 | 理由 |
|---|---|---|---|
| `docs/notes/*.log` | 9（+1 已修改） | **否** | 纯运行日志，无代码读取它们 |
| `.workbuddy/memory/*.md` | 3 | **否** | 工作记忆，非运行依赖 |

**结论：没有任何未跟踪文件是启动必需的。** 这是一个关键正面结论——意味着 worktree 不需要"补齐"主仓的未跟踪内容。

**但反向必须检查**：worktree **缺少**的 gitignored 目录，是否会导致启动失败？

| 缺失目录 | 谁需要它 | 是否会崩溃 | 依据 |
|---|---|---|---|
| `output/` | `create_app()` | **否**，自动 `makedirs` | `app.py:1317` |
| `output/agent/` | `TaskService`/`ChatStore` | **否**，`db_path.parent.mkdir(parents=True)` | `store.py:86` |
| `output/agent/plans/` | `planner.py` | **否**，按需创建 | `planner.py:397` |
| `output/_agent/` | `AuditLogger` | **否**，按需创建 | `audit.py:33` |
| `data/processed/agent_uploads/` | `upload.py` / `app.py` | **否**，`makedirs(exist_ok=True)` | `upload.py:81`、`app.py:277` |
| `data/processed/agent_rag/` | `rag/index.py` | **否**，`output_path.parent.mkdir` | `rag/index.py:79` |
| `data/raw/` | 无（仅工具输入） | **否**（G1 不调工具） | — |

**结论：所有 gitignored 目录都是「按需创建」，缺失不会导致启动失败。**

---

## 4. G1 启动所需的全部环境变量（仅 3 个）

| 变量 | 值 | 作用 | 必需性 |
|---|---|---|---|
| `RE0_VLM_AUTOSTART` | `0` | **阻止 `run.py` 拉起外部 VLM 子进程** | **必需**（否则会 `Popen` 一个硬编码路径的程序，`run.py:82-84,131-133`） |
| `RE0_ENTRY_URL` | 不设 | 方案 3 不走 `run.py`，此变量无效 | — |
| （可选）`RE0_VLM_MODEL` | 不设 | 同 `AUTOSTART=0` 后无效 | — |

**注意**：若采用 `B005R_02` 的**方案 3**（`python -c` 启动），则**连 `run.py` 都不执行**，`RE0_VLM_AUTOSTART` 也不需要——因为 VLM 启动逻辑在 `run.py:190` 的 `main()` 里。

**这是方案 3 的额外优势**：彻底绕开外部 VLM 子进程。

---

## 5. worktree 创建后的验证清单（G1 第一阶段执行）

| # | 检查 | 命令 | 预期 |
|---|---|---|---|
| 1 | HEAD 完整哈希 | `git -C <ISO> rev-parse HEAD` | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| 2 | 分支名 | `git -C <ISO> rev-parse --abbrev-ref HEAD` | `feature/v5-g1` |
| 3 | `src/` 文件数 | `find <ISO>/src -name "*.py" \| wc -l` | ≈ 100（112 tracked 含非 .py） |
| 4 | 模型权重存在 | `ls -l <ISO>/models/finetuned/*.pth` | 2 个 22 MB |
| 5 | `output/` **不存在** | `ls <ISO>/output` | 报错（不存在）→ 正确 |
| 6 | `data/raw/` **不存在** | `ls <ISO>/data/raw` | 报错 → 正确 |
| 7 | `.venv` **不存在** | `ls <ISO>/.venv` | 报错 → 预期（回落到主仓） |
| 8 | worktree 目录非符号链接 | `python -c "import os;print(os.path.islink(r'<ISO>'))"` | `False` |
| 9 | 主仓 `git status` 未变 | `git -C D:/RE.0 status --short` | 与创建前一致 |

**第 5、6 项是"阴性断言"**：它们**必须不存在**。若存在，说明 worktree 被污染（或路径指向了主仓）。

---

## 6. 不允许做的事

| # | 禁止 | 原因 |
|---|---|---|
| 1 | 把整个主仓目录 `cp -r` 到隔离目录 | 会带入 `output/`、`data/`、`.venv`、未跟踪日志 → 隔离失效 |
| 2 | 复制 `output/agent/*.db`、`tasks.jsonl`、`plans/` | 带入真实任务历史，污染断言 |
| 3 | 用 `git clone --shared` 代替 `git worktree` | 会创建**独立仓库**，`git worktree list` 看不到，且对象库关系不同 |
| 4 | 在 worktree 内 `git checkout main` | 会让隔离环境指向主分支，且改动主仓 HEAD 影响 |
| 5 | 软链 `output/` 到主仓 | 直接写生产 |
| 6 | 手工预建 `output/agent/agent_context.db` | 必须由 `TaskService` 创建，否则无法验证「创建责任」 |
| 7 | 从主仓复制 `models/` | **不需要**（git 已含）；复制会引入"来源不明"的疑点 |

---

## 7. 一个必须澄清的误解

Batch005 `B005_04 §2.1` 写：

> 数据准备：从生产 `output/` **只读复制 2~3 个病例目录**到 `D:\RE.0_v5_g1\output\`

这在 G1 **第二阶段**是必要的（展示真实产物），但**必须注意**：

- 复制的是 `output/<case>/`（产物目录），**不是** `output/agent/`
- 复制后 `output/agent/agent_context.db` 仍由隔离服务自己创建（空库）
- 病例目录里的 `manifest.json` 会让「病例列表」非空，但**任务列表仍为空**

**若不做这一步**，G1 第二阶段会看到「病例列表空白」——这不是缺陷，是隔离的正确表现。**报告中必须区分「隔离导致的空」与「功能缺陷导致的空」。**

---

## 8. 结论

| 项 | 结论 |
|---|---|
| worktree 是否包含启动所需全部代码 | **是**（`src/` 112 + `scripts/` 29） |
| 是否包含模型权重 | **是**（3 个 `.pth`，真实文件，非 LFS） |
| 是否包含 UI 资源 | **是**（`src/ui/` 11 个） |
| 缺失目录是否导致启动失败 | **否**（全部按需创建） |
| 是否有未跟踪文件是启动必需 | **否** |
| 是否需要复制任何主仓数据才能启动 | **否** |
| 是否需要复制模型 | **否** |
| 是否需新建 venv | **否**（回落到主仓 venv） |
| 额外风险 | 外部 VLM 子进程（方案 3 可规避） |

**结论：G1 隔离环境在资源层面是自足的。不需要任何复制行为即可启动。**

---

## 9. 状态

| 项 | 状态 |
|---|---|
| 是否已创建 worktree | **否**（未授权） |
| 实测数据来源 | 主仓 `git ls-files` / `ls -lh` / `.gitignore` |
| 是否构成 worktree 已可用的证明 | **否**（需 G1-A1 后按 §5 验证） |
| 当前 | `READY_FOR_USER_REVIEW` |
