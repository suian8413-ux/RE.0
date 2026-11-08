# m3c_isolated —— M3-C Agent 调用链隔离验证区

**用途**：验证「自然语言 → 意图 → 计划 → 服务端票据 → 统一执行 → 真实反馈」
全链路，不触碰生产库、不触碰真实病例、不触碰 `output/`（仓库根）。

样本全部为公开非患者模型（three.js 官方示例）与隔离合成几何，
`dental_semantics = NOT_VERIFIED`。

## 目录

| 路径 | 内容 |
|---|---|
| `prepare.py` | 生成输入样本、预置产物目录、把产物真实登记进独立 SQLite |
| `tests/run_all.py` | **验收入口**（104 项断言，十类场景 + 连续对话 + 基础能力） |
| `explore.py` | 行为探查脚本（**非验收**）：固化断言前打印真实返回，便于对照 |
| `inputs/` | 6 个输入：2 可用 + 3 负例 |
| `output/` | 预置产物 `m3c_ok`（完整）/ `m3c_broken`（缺 GLB），以及真实导出物 |
| `db/m3c_test.sqlite3` | 独立产物库（5 条真实 artifact 记录） |
| `logs/` | 测试与回归日志、`tests.json` |
| `failure_log.md` | 本轮 14 项实现缺陷 + 2 项测试误判的完整记录 |

## 运行

```bash
# 1) 准备环境（会重建 db，重新登记产物）
<venv-python> m3c_isolated/prepare.py

# 2) 验收
<venv-python> m3c_isolated/tests/run_all.py
```

退出码 0 表示全部通过；`logs/tests.json` 含逐条断言结果。

## 注意

- `explore.py` 只用于排查，**不是**验收依据；它的输出会随实现变化。
- 本目录的 `output/` 是隔离产物区，与仓库根 `output/` 无关。
- 所有票据由真实 `GrantAuthority` 签发，进程重启即失效。
