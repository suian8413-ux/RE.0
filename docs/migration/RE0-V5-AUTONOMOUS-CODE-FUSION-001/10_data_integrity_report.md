# 10 数据完整性报告

## 生产数据零接触

- 主仓（D:\RE.0）生产 SQLite / tasks.jsonl / plans 198：**零读零写**
  （融合树 ROOT 由 `__file__` 派生；服务/测试全部落在融合树自有路径）。
- main / imaging 分支与两原始 worktree：零提交、零改动。

## 本机内样本复制（登记）

为使融合树具备与 imaging 树等价的测试基线，从 imaging 树复制
（原件零改动，均在本机用户目录内）：

| 内容 | 体积 | 用途 |
|---|---|---|
| output/00OMSZGW, 01343APK（病例目录） | 25MB | 单测数据基线（qc/router/task 等 5 套） |
| output/00OMSZGW_v431_* 等历史产物 | ~123MB | m5ab/m5c 夹具（含真实运行 manifest） |
| data/raw/train/{lower,upper}/00OMSZGW_*.obj | 42MB | 真实分割输入 |
| m2_isolated 合成样本 | 由 make_samples.py 重建 | M2 套件（非患者数据，脚本生成） |

无任何删除/覆盖/外发；真实病例仅在本机用户自己的两个 worktree 间复制。

## 融合树产生的数据

- 任务/事件/产物登记：`output/agent/agent_context.db`（本轮 8+ 次真实任务）
- 产物登记：`artifacts/artifact_registry.sqlite3`
- 分割输出：`output/<sample>_v431_*`（每次唯一目录，绝不覆盖）
- 备份：`output/agent/backups/`（迁移框架自动）
- 全部位于融合树 worktree 内，属可重建数据面（A3 文件先于库 + reconcile 可补偿）。

## 一致性核验

- G3-38/39/40：任务→产物边数正确（27/27）、按任务查产物端点一致、
  无「有边无行」断裂记录。
- G-P8-03 修复后，任务级路径产物同样建边（上颌任务 27 边回填+运行时接入）。
- 产物核验（manifest 与产物一致 ✓）在任务详情面板真实呈现。
- 上传文件登记 file_id → 计划注入 input_path 全链一致（truth_e2e 记录 sha）。

## 不应提交的数据核查

- output/、data/raw、模型 .pth：.gitignore 覆盖，未进入任何提交
  （git show --stat 复核）。
- 进入仓库的只有：代码、测试、文档、conflict_evidence（自家代码证据）、
  隔离区运行日志（沿袭 imaging 线惯例）。

结论：**数据完整性 PASS**。
