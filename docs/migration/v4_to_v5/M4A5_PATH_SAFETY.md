# M4-A5 输入路径安全（审计项 R-M3B-09）

> 范围：只修 R-M3B-09，不改 V4 算法、不改 V4.3.1 冻结文件
> （`src/inference/predictor.py`、`src/ui/teeth_viewer_web.html`）。
> 验收：`m4a_isolated/tests/test_a5_path_safety.py`（75 PASS / 0 FAIL / 2 SKIP）

---

## 1. 问题是什么

M3-B 审计发现（原文 R-M3B-09）：

> `project_tools._validate_input_path()` 只做 `Path(input_path).resolve()` +
> 扩展名白名单，**不校验路径是否在项目根内**。这意味着
> `run_segmentation` / `check_mesh` / `detect_jaw` 可以读取磁盘上任意
> `.obj/.stl/.ply` 文件。

复核时发现实际情况比登记的更差一档：

| 工具 | 修复前的实际行为 |
| --- | --- |
| `run_segmentation` | 经过 `_validate_input_path`（resolve + 扩展名），**无根约束** |
| `detect_jaw` | 同上 |
| `check_mesh` | **完全没有校验**，`args.input_path` 原样交给 `run_input_qc` |

`check_mesh` 的 `run_input_qc` 自己会调 `Path(input_path)` 并 `trimesh.load()`，
所以传 `C:\Windows\...\任意文件` 进去会被真的解析——只是最后多半报
「解析失败」。这不是「读不到」，是「读了但不承认」。

## 2. 为什么校验必须放在读取边界

在 Agent 参数层拦是最省事的做法，但它只覆盖一条调用路径：

```
V5 Agent → ToolRegistry → project_tools._validate_input_path   ← 只拦这里
HTTP /segment → SegmentationBackend.run                        ← 绕过
cli.py → SegmentationBackend.run                               ← 绕过
chat/preflight → JawClassifier.predict_file                    ← 绕过
```

所以本次把约束下沉到**三个真正打开文件的地方**，参数层只保留「早点给模型
反馈」的作用：

| 真实读取边界 | 覆盖的工具 | 改动 |
| --- | --- | --- |
| `src/agent/qc.py::run_input_qc` | `check_mesh`（以及 M2 的 `run_all_qc`） | 入口处 `resolve_input()`，通过后从**已校验的句柄**解析 |
| `src/agent/tools/jaw_classifier.py::load_mesh_for_classifier` | `detect_jaw`、`jaw=auto` 的自动判颌 | 同上 |
| `src/agent/backends/segmentation.py::SegmentationBackend.run` | `run_segmentation`、HTTP `/segment`、CLI | 入口处 `resolve_input()`，再交给 V4 predictor |

`P11` 用例专门绕过工具层直接调这三个函数，证明约束不在参数解析层。

## 3. 十条要求的落点

| # | 要求 | 实现 | 用例 |
| --- | --- | --- | --- |
| 1 | 允许根白名单 | `InputPolicy.roots`；Agent 侧 = 项目根 + `RE0_INPUT_ROOTS` | P1-1…P1-8 |
| 2 | 规范化 | `os.path.realpath` + `os.path.normcase` 比较；折叠 `.`、重复分隔符、大小写 | P2-1…P2-5 |
| 3 | 防 `..` | Agent 策略直接拒绝含上跳段的输入；CLI 策略允许但由包含性判定兜底 | P3-1…P3-5 |
| 4 | 防 symlink 逃逸 | realpath 展开后判包含性；越界且链路上有链接/目录联接时报 `input_symlink_escape` | P4-1…P4-6 |
| 5 | 真实文件类型校验 | 读文件头判 STL(ascii/binary)/PLY/OBJ；二进制 STL 还要求「84+50n = 文件长度」自洽 | P5-1…P5-14 |
| 6 | TOCTOU | 只打开一次：`open` → `fstat` → 比对 `(st_dev, st_ino)` → 从同一句柄读；之后 `VerifiedInput.open()` 重新比对身份，不符即 `input_changed_during_check` | P6-1…P6-4 |
| 7 | 三工具统一策略 | 三个工具共用 `ProjectToolbox.input_policy()`，错误码完全一致 | P7-1…P7-5 |
| 8 | 不影响正常输入 | 中文/空格路径、相对路径、大文件（只读头部）、CLI 根外路径 | P8-1…P8-5 |
| 9 | 结构化错误 | `PathGuardError(code, message, detail)`，`to_dict()` 可 JSON 序列化，是 `ValueError` 子类 | P9-1…P9-8 |
| 10 | 补用例 | 本文件即交付物，`P10` 自查错误码全覆盖 | P10-1…P10-2 |

### 错误码

| code | 含义 |
| --- | --- |
| `input_path_empty` | 空路径 |
| `input_path_invalid` | 含空字节 / 无法规范化 |
| `input_path_escape` | 含 `..`（Agent 策略）或 `..` 逃出根 |
| `input_outside_root` | 规范化后不在任何允许根内 |
| `input_symlink_escape` | 链路上有符号链接/目录联接指向根外 |
| `input_not_found` | 文件不存在 |
| `input_not_regular_file` | 目录 / 设备 / FIFO |
| `input_unreadable` | 打开或读取失败 |
| `invalid_input_format` | 扩展名不在 `.obj/.stl/.ply` |
| `input_type_mismatch` | 扩展名对、内容不是对应格式 |
| `input_empty` | 空文件 |
| `input_changed_during_check` | 校验与读取之间文件被替换 |

## 4. CLI 与 Agent 的授权边界

两者**不是同一信任来源**，所以不给同一个策略：

- **Agent**（`ProjectToolbox.input_policy()` → `InputPolicy.for_project`）：
  只能读项目根与 `RE0_INPUT_ROOTS`，且拒绝 `..`。它**不读**
  `RE0_ALLOW_OUTSIDE_INPUT`，模型无法通过环境变量给自己扩权。
- **CLI**（`src/agent/cli.py`）：命令行路径是操作者自己敲的，显式传
  `InputPolicy.unrestricted_policy(label="cli")`。放行的是路径范围，
  **不放行类型校验**——`fake.stl` 依然被拒（P8-5）。
- **运维**：`RE0_INPUT_ROOTS` 追加白名单根；`RE0_ALLOW_OUTSIDE_INPUT=1`
  只影响显式调用 `policy_from_env()` 的读取方（如直接调 `run_input_qc`），
  不影响 Agent。

## 5. 已知限制（不隐瞒）

1. **文件级符号链接用例在本机无法验证**（Windows 未开开发者模式，
   `os.symlink` 报 `WinError 1314`）。已用**目录联接（junction）**覆盖同一
   代码分支——junction 不需要特权，同样能逃出根，测试实测被
   `input_symlink_escape` 拦下（P4-3/P4-4/P4-6）。
   文件级 symlink 两条用例标记 `SKIP` 并在日志中列出，**未计入 PASS**，
   需在可创建 symlink 的环境（Linux / 开发者模式 / 管理员）复验。

2. **分割后端仍按路径把文件交给 V4 predictor**。`SegmentationBackend.run`
   在校验后立即调用 `predict_single(...)`，而 `predict_single` 接收的是
   **路径**——它是 V4 冻结文件，不能改成收句柄。因此这里存在一个极窄的
   窗口：校验完成到 predictor 打开文件之间，文件可能被替换。
   - `run_input_qc` 与 `load_mesh_for_classifier` 已改为**从已校验句柄读**，
     该窗口为零；
   - 分割路径的窗口无法在不改冻结文件的前提下消除，属于**已知残余风险**，
     已在 `SegmentationBackend.run` 处注释说明。
   - 触发该窗口需要攻击者能在服务器上以同等权限替换文件——此时它已经
     不需要走这条路。风险等级：低。处置建议：M5 若允许改 predictor，
     改为接收文件对象即可彻底闭合。

3. `input_not_found` / `input_unreadable` / `input_empty` 在 `check_mesh`
   里仍然以 QC 结论返回（而不是抛异常）。理由：这三种情况是真的「文件
   有问题」，QC 报告是更合适的载体；越界、类型不符这类**安全**拒绝才转成
   `ToolExecutionError`。

4. **TOCTOU 防护的边界要说准**（复审意见 L8/L9）。同句柄读消除的是
   「校验与读取之间被换成另一个文件」：换文件会让 `(st_dev, st_ino)` 变化，
   从而 `input_changed_during_check`。它**不防**「仍是同一个 inode、内容被
   原地改写」——身份没变，比对就发现不了。要闭合这一层需要内容哈希复核
   （读完整文件算一次 sha256 再与后续读取比对）或文件锁，代价是给每次
   输入校验增加一次全文件读。当前判断：触发前提是攻击者已经拥有对该文件的
   写权限，此时它无需绕过本模块，因此**暂不引入**；留待 M4-B 讨论
   「是否需要为高风险输入做哈希复核」。

   补充：**大 OBJ 的判定**（复审意见 H1）曾经踩过「只看前 64KB」的坑——
   一行 `v x y z` 约 30 字节，两千个顶点就吃满窗口，真实牙颌网格的面行
   必在窗外，于是合法输入被判成「内容不是网格」。现已改为三级判定：
   头部同时有 v/f → 是 OBJ；头部有 v 且文件更大 → 读**尾部** 256KB 找 f
   （常数代价，与文件大小无关）；只有 v/f 交错的非常规写法才退回有预算
   的顺序扫描。判定仍在那枚已校验的 fd 上完成，不重新按路径打开。
   回归用例 P12（10 条）。

## 6. 对既有行为的影响

| 位置 | 变化 | 理由 |
| --- | --- | --- |
| `run_input_qc` | 新增 `path_guard` 检查项；`format` 不再只看扩展名 | 空 `.stl` 之前报「格式 PASS、解析 FAIL」，是假阳性 |
| `tests/test_qc_module.py` | 空 STL 用例改为断言 `format FAIL` + `path_guard FAIL` | 把断言改严，不是放宽 |
| `tests/test_auto_jaw_backend.py` | 夹具 OBJ 补三角面；显式传 `_TEST_POLICY` | 只有顶点行没有面行的 OBJ 不算网格；临时目录天然在根外 |
| `tests/test_tool_executor_v5.py` | `test_confirmation_required` 改为「必须持票」 | 原断言「`confirm=True` 即放行」正是 M3-A P0-02 要修掉的旁路 |
| `project_tools._ALLOWED_INPUT_SUFFIXES` | 改为 `path_guard.ALLOWED_SUFFIXES` 的派生值 | 单一来源；旧名字保留以免 TD-17 断言失效 |

## 7. 回归

A5 完成后重跑（全部 EXIT=0）。**下表为 2026-11-08 的初始数字，已被 M4-A 总
验收取代**（复审修复后重新执行）：A1 116 / A2 81 / A3 73 / A4 155 /
A5 85(2 SKIP) / 故障注入 77；M2 8 / M3-A 7 / M3-B 76 / M3-C 104 / M3-D 50。
最新数字以 `M4A_PERSISTENCE_REPORT.md` §8 为准。

```
A1 78 / A2 74 / A3 73 / A4 136 / A5 75(2 SKIP)
M3-A 7 / M3-B 76 / M3-C 104 / M3-D 50 / M2 8
单元：v431 18 / v5_core 10 / v42 15 / tools 27 / auto_jaw 4 / agent_tools 2
```

数据依赖失败（在隔离 worktree 中缺少 gitignored 真实样本
`00OMSZGW` / `01343APK`）：`test_task_store`、`test_task_planner`、
`test_qc_module` 的「真实病例」段落。已验证基线 `8f9320c` 上同样失败，
非本次改动引入。
