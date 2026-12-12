# M2 失败记录（全部保留，未删除、未降低断言）

**原则**：用户 V5-M2-AUTO-001 §七「所有失败均有记录」；计划书 §10.1「不得通过删除失败测试、降低验收标准、修改预期结果制造 PASS」。

---

## F-M2-01 · 隔离样本生成首轮失败

| 字段 | 内容 |
|---|---|
| 命令 | `python m2_isolated/make_samples.py \| tee m2_isolated/logs/make_samples.log` |
| 结果 | `EXIT=1`，`ValueError: could not broadcast input array from shape (0,3) into shape (0,3,3)`；`tee: ... No such file or directory` |
| 根因 1 | trimesh 无法导出 0 面网格到 STL（`export_stl` 需要 `(n,3,3)` 三角面数组） |
| 根因 2 | `tee` 在 Python 脚本创建 `logs/` 目录之前就尝试打开日志文件 |
| 修复 | 空网格负例改为直接写合法二进制 STL 头（80B + 0 三角面）；Bash 先 `mkdir -p logs` |
| 复验 | `EXIT=0`，生成 4 公开/生成输入 + 3 合成输入（含 2 负例）+ 5 组预置产物 |
| 日志 | `logs/make_samples.log`（重跑后覆盖为成功版本；失败输出见本记录） |

## F-M2-02 · 隔离目录结构与 V4 QC 语义不一致（设计缺陷，自查发现）

| 字段 | 内容 |
|---|---|
| 发现 | `qc.run_result_qc(sample_id, root_dir)` 按 `<root_dir>/output/<sample_id>` 定位产物，而初版样本生成在 `m2_isolated/root/output/` |
| 影响 | 若沿用，QC 会指向错误目录并**静默给出 FAIL**，或需把隔离根设为 `m2_isolated/root`（则输入/DB 落在根外，破坏隔离证明） |
| 修复 | 统一隔离根为 `m2_isolated/`，产物改到 `m2_isolated/output/`；`make_samples.py` 清理早期自建的 `root/` 结构；同步修正 `README.md` 与 `m2b_implementation_plan.md` 的路径描述 |
| 复验 | `sample_registry.json` 的 `isolated_root` / `isolated_output_root` / `qc_root_dir` 三者一致；QC 四类函数能正确定位预置产物（T6 PASS） |

## F-M2-03 · 隔离测试首轮 5/8 通过、3 项失败

| # | 失败 | 根因 | 修复 |
|---|---|---|---|
| T1 | `独立 SQLite 已建立` | 测试顺序问题：DB 尚未由 `ArtifactStore` 创建 | T1 内先 `ArtifactStore(DB)` 初始化 |
| T5 | `WinError 267 目录名称无效: ...\probe.sqlite3` | 本机 `sitecustomize` 的 safe-delete shim 在 `tempfile.TemporaryDirectory()` 清理时把 `.sqlite3` 当目录 rmtree | 放弃临时目录，改用隔离目录内固定探针库 + SQL `clear()` |
| T8 | `QC 报告已持久化 expected=4 actual=3` | V4 `QCReport.target` 对 input QC 是**输入路径**而非 sample_id，导致归属字段错误 | `qc_adapter._record(report, sample_id)` 统一以 sample_id 归属，`target` 仅留在 payload |

复验：`RESULT pass=7 fail=1`（T5 仍被文件删除策略拦截，见 F-M2-04）。日志 `logs/tests_console.log`（后续轮次另存，见最终报告）。

## F-M2-04 · 隔离测试第二轮 7/8、1 项失败

| 字段 | 内容 |
|---|---|
| 失败 | `T5 ... [safe-delete] 操作失败: ... probe_consistency.sqlite3: Error during a trash operation` |
| 根因 | `Path.unlink()` 被环境 safe-delete shim 拦截（Windows 文件锁 / 回收站策略） |
| 修复 | 新增 `ArtifactStore.clear()`（只 DELETE 记录，不删文件）；T5/T8 均改用 `clear()`，探针库固定保留为测试证据 |
| 复验 | **`RESULT pass=8 fail=0`，`EXIT=0`**，`logs/tests.json` / `logs/tests.log` |
| 说明 | 断言未降低、失败用例未删除；仅改变测试的清理方式 |

## F-M2-05 · 真实分割调用链 smoke 明确失败（**预期且诚实，不是代码缺陷**）

| 字段 | 内容 |
|---|---|
| 命令 | `python m2_isolated/tests/segmentation_smoke.py` |
| 结果 | `EXIT=2`，`status=failed`，`elapsed=11.54s` |
| 原始输出 | 模型加载 `lower_unet_best.pth -> cuda`；`[切割] 无同名标注，按未切割旧口径继续`；`体素 shape=(128,128,128), 前景占比=0.0922`；`[推理] 预测类别: [0,2,3,7,9]`；`[后处理] 前景体素 837,847 -> 95`；`[完成] 共 0 颗牙齿`；`SegmentationBackendError: no_teeth` |
| 日志 | `logs/segmentation_smoke.{json,log}`、`logs/segmentation_smoke_console.log` |
| 根因 | 输入是**合成非牙颌网格**（6 个胶囊组成的弓形），不是牙颌几何；模型后处理后无有效单牙输出。**V4 backend 明确抛错而不是伪造产物** |
| 证据价值 | ① 证明 `SegmentationBackend → predictor.predict_single` 全链路在隔离环境可达、不修改保护文件；② 证明 `output_dir` 隔离生效；③ **失败时输出目录完全为空**（`ls` 确认 0 文件），不存在「产物存在但无记录」或伪造成功 |
| 处置 | **不修改断言、不换样本刷 PASS、不把雕像/普通头部模型冒充牙颌样本**。按用户 §四 登记 `dental_semantics=NOT_VERIFIED`；产物/manifest/QC 契约改由预置合成产物验证（T5/T7/T8 + 浏览器 16/16） |
| 结论 | 该项为**允许范围内的失败**，如实保留；真实牙颌几何语义、FDI 映射正确性、分割质量（Dice）全部 `NOT_VERIFIED` |

---

## 各轮汇总

| 轮次 | 命令 | 结果 |
|---|---|---|
| 1 | `make_samples.py` | FAIL（F-M2-01） |
| 2 | `make_samples.py` | PASS |
| 3 | `run_all.py` | `5/8`（F-M2-03） |
| 4 | `run_all.py` | `7/8`（F-M2-04） |
| 5 | `run_all.py` | **`8/8` PASS** |
| 6 | `build_viewport_manifest.py` | PASS（4 objects，QC FAIL 未降级） |
| 7 | `segmentation_smoke.py` | **`failed / no_teeth`**（F-M2-05，预期且诚实） |
| 8 | `e2e_m2.mjs` | **`16/16` PASS** |

**没有任何失败被删除、没有断言被降低、没有修改预期结果制造 PASS。**
