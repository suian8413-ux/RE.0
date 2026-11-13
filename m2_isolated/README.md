# M2 独立测试环境（隔离证明）

**性质**：**仅测试环境，不是生产执行入口。**
本目录内任何脚本都不得被 `app.py` / `v5_agent_api.py` / Tool Registry import，不得注册为工具，不得暴露业务 HTTP 路由。

## 1. 隔离边界

| 项 | 隔离值 | 生产对应物（**禁止触碰**） |
|---|---|---|
| worktree | `D:/RE.0_imaging_migration` @ `feature/v5-imaging-migration` | `D:/RE.0` @ `main` |
| 测试根 | `m2_isolated/` | — |
| 输入样本 | `m2_isolated/inputs/` | `data/raw/**`、`output/**` |
| 输出目录 | `m2_isolated/output/<sample_id>/` | `D:/RE.0/output/**` |
| SQLite | `m2_isolated/db/m2_test.sqlite3` | `output/agent/agent_context.db` |
| 服务 | `127.0.0.1:8100`（`serve_m2.py`，仅测试） | `0.0.0.0:8000`（`run.py`，**M2 不启动**） |
| 浏览器 | 独立 Chrome profile（临时目录） | 用户浏览器 |

**`RE0_OUTPUT_DIR` 不作为隔离手段**：全仓只有 `src/agent/io/audit.py:47` 读取它，分割输出由 `src/utils/paths.py` 硬编码 `ROOT_DIR/output` 或由 `SegmentationRequest.output_dir` 显式指定。M2 一律显式传 `output_dir`。

## 2. 样本来源（`sample_registry.json`）

- **公开非患者模型**：`public_head.glb`（threejs.org 官方示例 LeePerrySmith），仅用于格式覆盖，**不是牙齿几何**。
- **隔离生成网格**：`test_mesh.stl` / `test_mesh.obj` / `test_tooth.glb` / `synthetic_arch.stl`，由 trimesh 生成，真实顶点/面/法线。
- **负例**：`empty_mesh.stl`（0 面）、`not_a_mesh.stl`（非网格内容）。
- **预置产物**：5 组 `m2_*` 目录，含正常 / 缺 GLB / 含智齿 / 无 manifest / 任务失败五种场景，全部由合成几何构成。

**不含任何真实患者/病例数据，不来自正式产物目录，文件名无病例 ID。**

## 3. 验证状态（诚实声明）

| 项 | 状态 |
|---|---|
| 文件解析 / 预处理契约 / 产物登记 / QC 规则 / manifest 生成 / 前端加载契约 | 本环境可验证 |
| 真实牙颌几何语义、FDI 映射医学正确性、分割质量（Dice） | **`NOT_VERIFIED`** —— 无真实牙颌样本；合成网格的 FDI 标签无医学意义，**不得作为牙齿分割验收通过** |
| `cut` 模式（需同名标注 JSON） | **`NOT_VERIFIED`** —— 隔离环境无 `data/annotations/` |
| 生产工具接入 / 下载能力 | **`BLOCKED_BY_AUTHORIZATION`**（P0 8 项未关闭） |

## 4. P0 边界

本目录的 `segmentation_smoke.py` 直接调用 `src.agent.backends.segmentation.SegmentationBackend`（纯库函数），目的是**研究隔离环境下的安全调用方式**：

- 不经过 `ToolExecutor`、不设 `confirm=True`、不调用 `ToolRegistry`、不启动 Flask；
- 不修改 `src/inference/predictor.py`、`src/agent/tools/**`、`src/server/**`、Executor、Registry；
- 无 `__main__` 服务、无 CLI 注册、无路由，脚本位于测试目录而非 `src/`；
- 输出显式写入 `m2_isolated/output/`，`overwrite=False`。

**这不构成「绕过现有授权」**：被绕过的前提是存在一条需要授权的生产执行路径；本脚本不接入任何生产路径，也不产生可供正式用户调用的执行入口。

## 5. 复现

```bash
cd D:/RE.0_imaging_migration
D:/RE.0/.venv/Scripts/python.exe m2_isolated/make_samples.py
D:/RE.0/.venv/Scripts/python.exe m2_isolated/tests/run_all.py
node m2_isolated/tests/e2e_m2.mjs
```
