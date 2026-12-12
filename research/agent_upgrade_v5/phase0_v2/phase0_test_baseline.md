# 操作 0-8｜测试基线

**批次**：`V5-BATCH-20261106-001`　**性质**：先证明隔离，再运行；未运行任何隔离无法证明的测试

## 一、运行前检查（§3.8 要求）

| 检查项 | 结果 |
|---|---|
| 测试配置 | ❌ **无** `pytest.ini` / `conftest.py` / `setup.cfg` / `pyproject.toml` / `tox.ini`（全仓 find 排除 .venv 后无结果）；无 `.pytest_cache` |
| 测试框架 | ❌ **pytest 未安装**：`.venv/Lib/site-packages` 无 `_pytest/` 或 `pytest-*.dist-info`，`.venv/Scripts/` 无 `pytest.exe`，`requirements.txt` 无 pytest |
| 测试根目录 | 事实为 `D:\RE.0\tests\`（36 个 `test_*.py`），但**无配置声明**；各文件自行 `sys.path.insert(0, ROOT)` 与 `ROOT/src` |
| 运行方式 | 全部为**脚本式**：`if __name__ == "__main__"` + `main()`，文件 docstring 明示 `D:/RE.0/.venv/Scripts/python.exe tests/xxx.py`。15 个文件 `def test_` 数为 0，pytest 无法收集 |
| 测试数据库路径 | 由 `root` 派生（`store.py:85` → `<root>/output/agent/agent_context.db`）；隔离测试用 `tempfile.TemporaryDirectory()` |
| 是否写生产路径 | 逐个判断见 §3；**已确证 3 个文件隔离充分**，其余存在 ROOT 写入风险 |
| 外部服务依赖 | `evals/v431_stage_e2e/*` 需 `RE0_BASE`（默认 `http://127.0.0.1:8021`）；`test_v42_upload.py` 用 Flask `test_client()`（无需起服务） |
| GPU / 模型权重 | `requirements.txt:5-7` 含 `torch>=2.0`（注明需 CUDA）；`test_jaw_classifier.py` / `test_auto_jaw_backend.py` / `test_vlm_backend.py` 是否真实需 GPU **未逐一验证 → UNKNOWN**；`test_vlm_router.py:1` 明示 `FakeVLMClient` 不加载真实模型 |
| 网络/CDN | 浏览器侧 `teeth_viewer_web.html:1789-1790` unpkg r160；测试代码不加载 CDN |
| 浏览器 | `evals/v4_stage9/e2e_frontend.py` 等一次性脚本，未入 CI |
| 生成产物 | 隔离测试写 `<tmp>`；ROOT 依赖测试写 `output/agent/plans/`、`tasks.jsonl`、`agent_context.db` |

## 二、用例规模（本批次静态统计）

| 口径 | 数量 | 说明 |
|---|---:|---|
| 测试文件 | 36 | `tests/test_*.py` |
| `def test_` 函数 | **186** | `grep -cE '^\s*def test_'` |
| `check()` 断言 | **299** | `grep -cE '\bcheck\('` |
| 历史文档「330 用例」 | 330 | `r0/R0_test_reconciliation_report.md:20` 为各文件**运行时检查项输出行数**之和，与上述两种口径**互不相同，不可直接等同** |

重点文件：

| 文件 | `def test_` | `check()` | 入口 | 隔离证据 |
|---|---:|---:|---|---|
| `test_tool_executor_v5.py` | 27 | 0 | `main():399-419` 自动收集 | `TemporaryDirectory()`(`:236,371`)；`ToolRegistry()` 默认 `audit_logger=None` 不写 audit |
| `test_v5_agent_core.py` | 10 | 0 | `main():347-367` | **每个用例** `TemporaryDirectory` + 合成 root(`:36-48`)；`V5Agent(..., task_service=None)`(`:117`) → 完全不写 TaskService |
| `test_v431_recovery.py` | 0 | 14 | `main():91-172` | 全程 `TemporaryDirectory()`(`:92`)，`_FlakyStore` 模拟 readonly，`_NoCallRegistry` 保证不调工具 |
| `test_v42_upload.py` | 0 | 17 | `main():62-190` | **无 tmp**；`FileStore(ROOT)`(`:96`)、`from src.server.app import app`(`:17`) → 写生产 DB + 上传目录 |
| `test_task_store.py` | 0 | 11 | `main():45-98` | 前 2 组 tmp(`:46,76`)；**第 3 组 `AgentRouter(ROOT)`(`:84-88`) 写生产 `tasks.jsonl`+`plans/`** |
| `test_task_planner.py` | 0 | 12 | `main():29-87` | **ROOT 全量**(`:11,30,76`)；`R0_data_integrity_report.md:39` 实测曾污染 3 个 plan 文件 |

## 三、隔离证明与运行许可

**✅ 可安全运行（隔离证据充分，不触碰 `D:\RE.0\output\agent\...`）**
- `test_tool_executor_v5.py`（27）、`test_v5_agent_core.py`（10）、`test_v431_recovery.py`（14 checks）
- 纯内存/临时目录算法类：`test_agent_metrics.py`、`test_agent_rag.py`、`test_crown_input.py`、`test_curvature_channel.py`、`test_dataset_flip.py`、`test_fill_label_holes.py`、`test_jaw_classifier.py`、`test_jaw_interface.py`、`test_label_nearest.py`、`test_postprocess_distance.py`、`test_postprocess_keep_largest.py`、`test_propagation.py`、`test_split_export.py`、`test_voxelizer_remap.py`、`test_vlm_evaluator.py`、`test_vlm_router.py`、`test_project_retrieval.py`（含只读 ROOT 文档用例，安全）
- `test_v431_execution.py`：主体 tmp，但 `test_capability(ROOT)`(`:190`) ROOT 依赖 → 归类「部分 ROOT，建议仅 worktree 运行」

**⛔ 不可运行（隔离无法证明 / 会写生产路径）**

| 文件 | 写入生产路径 |
|---|---|
| `test_v42_upload.py` | `output/agent/agent_context.db`、`data/processed/agent_uploads/` |
| `test_task_store.py` | `output/agent/tasks.jsonl` + `plans/` |
| `test_task_planner.py` | `output/agent/plans/`（已有实测污染记录） |
| `test_intent_routing.py`、`test_router_safety.py`、`test_qc_module.py`、`test_agent_skills.py`、`test_assistant_identity.py`、`test_mcp_status.py` | ROOT 依赖（`AgentRouter(ROOT)` / `run_full_qc(..., ROOT)` / `get_capabilities(ROOT)`），主工作区运行会读写生产 `output/` |
| `evals/**` | 写 `docs/notes/*_results.json`、日志；HTTP e2e 需 8021 服务 |

**执行纪律**（依 `a0/A0_integration_test_plan.md:9-12`）：ROOT 依赖型测试一律在 worktree `D:\RE.0_v5_phase1_2` 运行，使用独立测试库/产物目录、端口 8021。

## 四、本批次实跑结果（带前后生产哈希校验）

命令：`D:\RE.0\.venv\Scripts\python.exe tests\<file>.py`

| 测试 | 结果 | 退出码 |
|---|---|---|
| `test_tool_executor_v5.py` | **27/27 passed** | 0 |
| `test_v5_agent_core.py` | **10/10 passed** | 0 |
| `test_v431_recovery.py` | **重启恢复回归全部通过：13 项** | 0 |

**生产数据前后哈希（隔离证明）**：

| 文件 | 运行前 | 运行后 | 判定 |
|---|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` | `38ea250927a5` | ✅ 未变 |
| `output/agent/agent_context.db` | `46805f36c421` | `46805f36c421` | ✅ 未变 |

**结论**：3 个已证明隔离的测试全部通过，且执行前后生产数据哈希完全一致 → 隔离证明成立，测试运行未触碰生产数据。

## 五、已知失败 / 外部环境问题（历史文档结论，本批次未复跑）

| ID | 内容 | 来源 |
|---|---|---|
| P2-TEST-01 | 6 个文件在 worktree 失败（`test_agent_skills`、`test_intent_routing`、`test_qc_module`、`test_router_safety`、`test_task_planner`、`test_task_store`），原因是依赖 `output/` 运行时资产；在主工作区全过 → **环境依赖型预存问题，非 V5 回归** | `r0/R0_test_reconciliation_report.md:22-32` |
| GAP-D1 | `tasks.jsonl` 恢复前 SHA-256 未登记，完整性只能 HIGH CONFIDENCE，不可追溯弥补 | `r0/R0_data_integrity_report.md:19-35` |
| TD-30 | 历史阶段 0 未运行测试、未打开 SQLite 属 2026-11-05 时点结论 | `phase0/phase0_review_report.md:418` |
| 计数偏差 | 历史 R0 逐文件用例数与本次 `def test_` / `check()` 口径不同，部分数值有偏差（如 `test_v431_recovery` 报 13 vs `check()` 14） | `r0/R0_test_reconciliation_report.md:20,41` |

## 六、测试体系缺口（阶段 0 登记，供 D 线整改）

1. **无 pytest / 无测试配置 / 无统一收集器**：无法做「全量回归一条命令」，每次需逐文件执行
2. **无 HTTP 层测试**：`test_v5_agent_core.py` 直接 import V5Agent，`tests/` 全量 Grep `create_app|register_v5_blueprint|/api/v5|test_client` 仅命中旧端点 → V5 蓝图 9 个 handler **零 HTTP 测试**
3. **无前端测试框架、无浏览器 e2e 入 CI**：3D Viewer 共享模块提取前必须补齐（见 `phase0_3d_viewer_audit.md` §3）
4. **无 API 契约测试**：本批次发现 5 个契约端点未实现、SSE/前端协议不兼容，均无测试拦截
5. **隔离不彻底**：6 个测试在主工作区运行会写生产路径，缺 `conftest` 级强制 root 隔离

## 七、未知项

1. `test_jaw_classifier.py` / `test_auto_jaw_backend.py` / `test_vlm_backend.py` 是否真实需要 GPU/权重 → UNKNOWN（未逐一验证）
2. 6 个 ROOT 依赖测试在 worktree 的具体失败输出（历史报告只给结论）→ UNKNOWN（未复跑）
3. 历史「330 用例」与本次 186 / 299 的完整换算关系（需逐文件运行输出对齐）→ UNKNOWN
4. 全部 36 个测试在本批次时点的通过/失败全貌 → UNKNOWN（仅跑了 3 个已证明隔离的文件，其余按纪律未运行）
