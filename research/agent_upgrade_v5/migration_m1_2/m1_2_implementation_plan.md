# D19 · M2 实施计划（逐 Step）

**文档编号**：D19
**所属工作包**：WP-G（M2 实施计划重编）
**对应计划书条款**：§10（M2 实施计划）、§12.2 第 11 条（「每个 Step 均有明确验收命令」）
**核验时间**：基线 `HEAD 83c2897`
**本文件状态**：完整（§0 总则 + §1 P0 的 9 个 Step + §2 P0 门禁 + §3 P1 的 7 个 Step + §4 P2 的 1 个 Step + §5 P3 的 4 个 Step + 附录 A/B/C）。**共 21 个 Step，每个 15 项字段。**

---

## §0 总则

### 0.1 Step 总数与 D13 的分歧裁决

D13 内部有两个不一致的数字：

| 出处 | 数字 | 内容 |
|---|---|---|
| D13 §1.1 标题 | 「P0 批次（9 → 8 个）」 | 只列了 S-P0-1~5、7、8、9 共 8 个 |
| D13 §5 | 「P0 从 9 步变 **10 步**」「总数 = 10+7+1+4 = **22**」 | 图里有 S-P0-0，但表里没有 S-P0-10 |

**D11 §6 明确要求「新增全局 errorhandler 必须独立成 Step（`S-P0-10`）」**，但 D13 的两处都没纳入。

**本文档的裁决**：

| 批次 | Step 数 | 清单 |
|---|---|---|
| P0 | **9** | `S-P0-0`、`S-P0-1`、`S-P0-2`、`S-P0-3`、`S-P0-4`、`S-P0-5`、`S-P0-7`、`S-P0-9`、`S-P0-10` |
| P1 | 7 | `S-P1-0` ~ `S-P1-6` |
| P2 | 1 | `S-P2-1`（合并原 `S-P2-1~4`） |
| P3 | 4 | `S-P3-1` ~ `S-P3-4` |
| **合计** | **21** | — |

**为什么是 9 而不是 8 或 10**：
- 含 `S-P0-0`（纯重构，D13 §5 有，D13 §1.1 漏）
- 含 `S-P0-10`（D11 §6 要求，D13 两处都漏）
- 不含 `S-P0-6`（已按 `M1.1-N01` 取消）
- `S-P0-8` 已并入 `S-P0-5`（D13 §3.2）

**这条分歧已记入 D21 的一致性矩阵。**

### 0.2 十五项字段定义

每个 Step 按下表十五项登记。**任何一项为空，该 Step 不允许进入授权流程。**

| # | 字段 | 要求 |
|---|---|---|
| 1 | Step ID | 唯一编号 |
| 2 | 工作目标 | **一句话**，可判定「做完/没做完」 |
| 3 | 前置条件 | 依赖的 Step 与代码状态 |
| 4 | 精确修改文件 | 完整路径 + 行号范围 |
| 5 | 预计修改函数或模块 | 函数名/类名 |
| 6 | 明确禁止修改的文件 | 本 Step 不允许碰的文件（防越界） |
| 7 | 输入与输出 | 输入：读什么；输出：产出什么 |
| 8 | 实施步骤 | 编号列表，每步一个动作 |
| 9 | 正向测试 | 必须通过的用例编号 |
| 10 | 负向测试 | **必须失败**的用例编号 |
| 11 | 验收命令 | **可直接复制执行的 bash** |
| 12 | 预期结果 | 命令的实际输出形态 |
| 13 | 生产文件哈希检查 | 见 §0.3 |
| 14 | 回滚方式 | 具体命令 |
| 15 | 用户授权要求 | 需要用户确认的具体内容 |

### 0.3 生产文件哈希检查的标准形式

**不使用绝对 sha256**（会因换行符/编码差异在不同环境变化），统一使用 **git blob 哈希**：

```bash
# 记录（Step 开始前）
git ls-tree -r HEAD --format='%(objectname) %(path)' -- src/ scripts/ tests/ \
  > /tmp/step_before.txt

# 比对（Step 完成后、提交前）
git ls-tree -r HEAD --format='%(objectname) %(path)' -- src/ scripts/ tests/ \
  > /tmp/step_after.txt
diff /tmp/step_before.txt /tmp/step_after.txt
```

**判定标准**：
- 输出为空 → 没有任何文件被修改 → **本 Step 未生效，验收失败**
- 输出仅含「本 Step 声明的修改文件」→ **通过**
- 输出含任何「未声明的文件」→ **越界，验收失败，必须回滚**

### 0.4 三个通用禁令（每个 Step 都适用）

```bash
# 禁令 G-1：不得修改 V4 的下载接口（除 S-P0-2 明确授权）
grep -n "download-to-desktop\|download-all-to-desktop" src/server/app.py | wc -l   # 必须 == 2

# 禁令 G-2：不得修改 Character System
git status --porcelain src/agent/character/ | wc -l   # 必须 == 0

# 禁令 G-3：不得修改 plans/*.json 与 tasks.jsonl
git status --porcelain output/ | wc -l   # 必须 == 0（output/ 应在 .gitignore 内）
```

### 0.5 每个 Step 的收尾动作（统一）

```bash
# 1. 哈希检查（§0.3）
# 2. 通用禁令（§0.4）
# 3. 本 Step 的正向 + 负向测试
# 4. 提交（单一 commit，message 含 Step ID）
git add -A && git commit -m "S-P0-x: <一句话目标>"
# 5. 记录提交哈希，供下一 Step 的「前置条件」引用
git rev-parse --short HEAD
```

**禁止**：一个 commit 包含两个 Step；`git commit --amend`；`--no-verify`。

---

## §1 P0 批次（9 个 Step，串行）

### S-P0-0｜API 拆分 + 前端抽取（纯重构）

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-0` |
| 2 | **工作目标** | 把 `v5_agent_api.py`（343 行）拆为 7 个模块 + 保留 10 行兼容层，把 `workbench.html` 的 `renderTeeth()` 抽为独立 JS 文件；**不改变任何运行时行为** |
| 3 | **前置条件** | `HEAD == 83c2897`；`git status --porcelain src/` 为空；D11/D12/D13 已交付 |
| 4 | **精确修改文件** | **新增**：`src/server/v5_state.py`、`v5_chat_api.py`、`v5_files_api.py`、`v5_history_api.py`、`v5_system_api.py`、`v5_render_api.py`、`v5_blueprint.py`、`src/ui/v5/js/teeth_grid.js`<br>**改写**：`src/server/v5_agent_api.py`（343 行 → 10 行）<br>**修改**：`src/ui/v5/pages/workbench.html`（`:456-469` 移出，加 `<script>` 引用） |
| 5 | **预计修改函数或模块** | `register_v5_blueprint`（唯一对外符号，签名不变）；7 个模块各自内部的 `register_*_routes(bp)`；`renderTeeth()` → `teeth_grid.js` 的 `window.renderTeeth` |
| 6 | **明确禁止修改的文件** | `src/server/app.py`（**一行都不能改**，靠兼容层保持 `:114` 的 import 不变）；`src/agent/**`（全部）；`src/ui/v5/js/api_client.js`；`src/ui/teeth_viewer_web.html` |
| 7 | **输入与输出** | 输入：`v5_agent_api.py` 现状 + `workbench.html:456-469`<br>输出：8 个新文件 + 2 个改写文件；**25 条路由与 10 个装饰器数量不变** |
| 8 | **实施步骤** | ① 记录基线：`git ls-tree -r HEAD -- src/server/v5_agent_api.py src/ui/v5/pages/workbench.html`<br>② 按 D11 §4 逐模块搬移，**每搬一个跑一次导入检查**<br>③ `v5_agent_api.py` 改为 10 行兼容层（只 re-export `register_v5_blueprint`）<br>④ `workbench.html:456-469` 移到 `teeth_grid.js`，原位置加 `<script src="js/teeth_grid.js"></script>`<br>⑤ 跑 §11 验收命令全部 7 条 |
| 9 | **正向测试** | `EM-01`（V5 chat 端点 200）；`T-1.1`（中文样本名下载，验证产物路由未受影响）；`tests/` 全量 |
| 10 | **负向测试** | `grep -c "grant" src/server/v5_*_api.py` 必须 **== 0**（API 层不出现授权概念） |
| 11 | **验收命令** | 见 §1.1 |
| 12 | **预期结果** | 见 §1.1 逐条 |
| 13 | **生产文件哈希检查** | §0.3 标准形式；**diff 必须只含上述 10 个文件** |
| 14 | **回滚方式** | `git reset --hard <S-P0-0 前的 commit>` + `git clean -fd src/server/v5_*.py src/ui/v5/js/teeth_grid.js` |
| 15 | **用户授权要求** | **需用户批准**（A-4：纯重构是否先做）。若批准，本 Step 不含任何安全修复，**不得声称修复了任何漏洞** |

#### §1.1 S-P0-0 验收命令（7 条）

```bash
# V1 路由总数不变（24 条 V4 + 10 个 V5 装饰器）
grep -c '@app.route' src/server/app.py                                    # 预期 24
grep -c '@v5_bp.route' src/server/v5_*.py                                 # 预期 10

# V2 蓝图注册入口唯一
grep -rn "def register_v5_blueprint" src/server/ | wc -l                  # 预期 1
grep -rn "register_v5_blueprint" src/server/app.py | wc -l                # 预期 1（:114）

# V3 兼容层行数
wc -l < src/server/v5_agent_api.py                                        # 预期 <= 12

# V4 API 层无授权概念
grep -rn "grant" src/server/v5_*_api.py | wc -l                           # 预期 0

# V5 蓝图名唯一（5 个不同名）
grep -rho 'Blueprint("[a-z_]*"' src/server/v5_*.py | sort -u | wc -l      # 预期 5

# V6 前端函数仍可用
grep -c "renderTeeth" src/ui/v5/pages/workbench.html                      # 预期 >= 1（调用点保留）
grep -c "function renderTeeth\|window.renderTeeth" src/ui/v5/js/teeth_grid.js  # 预期 >= 1

# V7 应用可启动（不请求任何工具）
python -c "from src.server.app import app; print(len(list(app.url_map.iter_rules())))"  # 预期 34（24+10）
```

**V7 是唯一能发现「蓝图重名崩溃」的检查**。预期 34 = 24（V4）+ 10（V5 装饰器）。

---

### S-P0-1｜`PathPolicy`（路径安全策略）

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-1` |
| 2 | **工作目标** | 新增一个统一的路径校验模块，取代全仓 4 正确 + 4 错误 + 1 部分并存的 9 种写法 |
| 3 | **前置条件** | `S-P0-0` 已提交；D03 §5 的 8 项覆盖点已确认 |
| 4 | **精确修改文件** | **新增** `src/agent/security/path_policy.py`（约 90 行） |
| 5 | **预计修改函数或模块** | `PathPolicy` 类：`normalize_relative()`、`resolve_under()`、`safe_join()`、`validate_output_dir()` |
| 6 | **明确禁止修改的文件** | `src/agent/retrieval/guard.py`（**保留，不动**）；`src/agent/context/upload.py`（`S-P0-3` 再动）；`src/agent/tools/project_tools.py`（`S-P0-2` 再动）；`src/server/app.py`（`S-P0-2` 再动） |
| 7 | **输入与输出** | 输入：D03 §1 的三处正确实现（`guard.py:59-113`、`upload.py:66-96`、`project_tools.py:211-220`）<br>输出：一个可复用的 `PathPolicy`，**本 Step 不接入任何调用点** |
| 8 | **实施步骤** | ① 照抄 `guard.py:59-75` 的 `normalize_relative` 逻辑（拒绝空/绝对/`~/`盘符/UNC/`..`）<br>② 实现 `resolve_under(root, *parts)`：`root.resolve()` + `joinpath` + `resolve()` + `relative_to`<br>③ 实现 `safe_join`（D06 §2.1 的 16 行版本，**不做字符白名单**）<br>④ 实现 `validate_output_dir(dir, output_root)`：`is_relative_to` + **额外拒绝 `dir == output_root`**（`D15-03`）<br>⑤ 写 `__all__` 与模块 docstring |
| 9 | **正向测试** | `T-1.1`（中文名通过）；`T-8.3`（合法符号链接通过）；`T-4.x`/`T-5.x`/`T-7.x` 全部拒绝 |
| 10 | **负向测试** | 断言**不误伤中文**：`safe_join(root, "牙齿模型_v431_20260214")` 必须返回**有效 Path**（不是 None） |
| 11 | **验收命令** | 见 §1.2 |
| 12 | **预期结果** | 见 §1.2 |
| 13 | **生产文件哈希检查** | §0.3；**diff 只应含 1 个新增文件**（其余零改动） |
| 14 | **回滚方式** | `git reset --hard <S-P0-1 前>` + `rm -f src/agent/security/path_policy.py` |
| 15 | **用户授权要求** | 无需额外裁定（B 组外，纯新增） |

#### §1.2 S-P0-1 验收命令（5 条）

```bash
# V1 模块可导入且符号齐全
python -c "from src.agent.security.path_policy import PathPolicy as P; print([m for m in ('normalize_relative','resolve_under','safe_join','validate_output_dir') if hasattr(P,m)])"
# 预期 ['normalize_relative', 'resolve_under', 'safe_join', 'validate_output_dir']

# V2 无字符白名单（关键：不得出现 ASCII 白名单正则）
grep -c "A-Za-z0-9" src/agent/security/path_policy.py                     # 预期 0

# V3 必须调用 resolve() 且做 relative_to
grep -c "\.resolve()" src/agent/security/path_policy.py                   # 预期 >= 2
grep -c "relative_to" src/agent/security/path_policy.py                   # 预期 >= 1

# V4 中文不误伤（真实执行）
python -c "
from pathlib import Path; import tempfile, sys
sys.path.insert(0,'.')
from src.agent.security.path_policy import PathPolicy as P
with tempfile.TemporaryDirectory() as d:
    print(P.safe_join(Path(d), '牙齿模型_v431_20260214') is not None)
"
# 预期 True

# V5 未接入任何调用点（本 Step 是纯新增）
git diff --stat HEAD -- src/server/ src/agent/tools/ src/agent/context/ | tail -1
# 预期无输出（空）
```

**V4 是本文档最重要的断言之一**：它把 D06 §1.1「ASCII 白名单会误伤中文」的核验变成了可执行检查。

---

### S-P0-2｜三处路径校验接入（含 V4 下载接口最小修复）

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-2` |
| 2 | **工作目标** | 把 `PathPolicy` 接入 3 个高风险调用点：V4 下载（单文件 + 批量）、`_validate_input_path`、`/api/teeth` 与 `/api/qc` |
| 3 | **前置条件** | `S-P0-1` 已提交；**A-9 已裁定**（批量版是否修） |
| 4 | **精确修改文件** | `src/server/app.py`：`:1253-1277`（单文件下载）、`:1280-1308`（批量下载）、`:996-1017`（`/api/teeth`）、`:572-580`（`/api/qc`）、**新增 `from pathlib import Path`**<br>`src/agent/tools/project_tools.py`：`:231-241`（`_validate_input_path`）、`:420-425`（`_run_segmentation` 的 output_dir 校验） |
| 5 | **预计修改函数或模块** | `download_to_desktop()`、`download_all_to_desktop()`、`api_teeth()`、`api_qc()`、`_validate_input_path()`、`_run_segmentation()` |
| 6 | **明确禁止修改的文件** | `src/ui/teeth_viewer_web.html`（前端**无需改**，D06 §3.4 已核验）；`src/agent/retrieval/guard.py`；`src/agent/context/upload.py`；**`src/server/v5_*`（全部）** |
| 7 | **输入与输出** | 输入：`S-P0-1` 的 `PathPolicy`<br>输出：4 处路径构造点全部经 `safe_join`/`resolve_under`；单文件下载新增 403 分支；批量下载修复 `count==0` 缺陷（D06 §4.3） |
| 8 | **实施步骤** | ① `app.py` 顶部加 `from pathlib import Path`（**已核验当前零处 `Path(`**）<br>② 单文件下载改为 `_safe_join(Path(_get_desktop_path()), sample_name, tooth)`<br>③ 批量下载：`iterdir()` 替代 `listdir`，循环内逐个再 `_safe_join`，**修 `count==0` 返回 `code:1`**<br>④ `/api/teeth`、`/api/qc` 接入 `resolve_under(OUTPUT_DIR, ...)`<br>⑤ `_validate_input_path` 改用 `resolve_under(项目根, ...)` + `.obj/.stl/.ply` 后缀检查<br>⑥ `_run_segmentation` 增加 `output_dir != output_root` 断言（`D15-03`）<br>⑦ 跑 §1.3 的 8 条 + D07 的 36 条用例 |
| 9 | **正向测试** | D07 的 `T-1.1`、`T-1.2`、`T-1.3`、`T-8.3`、`T-2.2`（`count==0`） |
| 10 | **负向测试** | D07 的 `T-4.1~5`、`T-5.1~4`、`T-6.1~6`、`T-7.1~5`、`T-9.1~4`（**共 24 条必须被拒绝**） |
| 11 | **验收命令** | 见 §1.3 |
| 12 | **预期结果** | 见 §1.3 |
| 13 | **生产文件哈希检查** | §0.3；**diff 只应含 `app.py` + `project_tools.py`** |
| 14 | **回滚方式** | `git reset --hard <S-P0-2 前>` |
| 15 | **用户授权要求** | **需 A-9 裁定后授权**（批量版范围） |

#### §1.3 S-P0-2 验收命令（8 条）

```bash
# V1 app.py 已引入 Path
grep -c "^from pathlib import Path" src/server/app.py                     # 预期 1

# V2 下载接口已用 safe_join
grep -c "_safe_join\|PathPolicy" src/server/app.py                        # 预期 >= 2

# V3 无 startswith / 字符串 contains 的伪校验
grep -n "startswith.*sample_name\|if \"\.\.\" in" src/server/app.py | wc -l  # 预期 0

# V4 批量下载修复 count==0
grep -A 20 "download-all-to-desktop" src/server/app.py | grep -c "count.*==.*0\|count == 0"  # 预期 >= 1

# V5 output_dir 不得等于 output_root
grep -c "output_root" src/agent/tools/project_tools.py                    # 预期 >= 3（新增 1 处）

# V6 单文件下载正常路径可用（T-1.1 中文名）
#    需在隔离环境执行：curl 一个真实中文 sample
#    此处只做静态断言：_safe_join 被调用
grep -c "_safe_join" src/server/app.py                                    # 预期 >= 2

# V7 前端未改动
git status --porcelain src/ui/teeth_viewer_web.html | wc -l               # 预期 0

# V8 D07 全部 36 条用例（隔离环境）
python -m pytest tests/test_download_security.py -q 2>/dev/null || echo "MANUAL: 执行 D07 的 36 条"
```

**V3 是防退化的关键**：它阻止任何人用 `startswith` 或 `".." in` 这类伪校验蒙混过关。

---

### S-P0-3｜上传三段式

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-3` |
| 2 | **工作目标** | 统一 V4/V5 的上传落盘逻辑到 `save_uploaded_file`，移除 V5 的 `session_id` 路径注入 |
| 3 | **前置条件** | `S-P0-1`、`S-P0-0` 已提交 |
| 4 | **精确修改文件** | `src/server/v5_files_api.py:upload`（原 `v5_agent_api.py:220-272`）、`src/agent/context/upload.py:66-96`、`src/agent/context/store.py`（`FileStore.add`，约 `:123-170`） |
| 5 | **预计修改函数或模块** | `upload()` 路由、`save_uploaded_file()`、`FileStore.add()` |
| 6 | **明确禁止修改的文件** | `src/server/app.py`（V4 上传路径 `:254-280` 不动）；`src/agent/tools/project_tools.py` |
| 7 | **输入与输出** | 输入：`v5_files_api.py:243-246` 的 `session_id` 过滤（**允许 `.`** —— D03 P-5）<br>输出：`session_id` 经 `PathPolicy.normalize_relative` 校验；`validation_status` 从 `"not_validated"`（唯一取值）改为真实校验结果 |
| 8 | **实施步骤** | ① 定位 `v5_files_api.py` 里 `session_id` 的路径拼接<br>② 改为 `save_uploaded_file(uploaded, session_id, root, file_store)`<br>③ `save_uploaded_file` 内加 `PathPolicy.normalize_relative(session_id)`<br>④ `validation_status` 从常量改为按 `check_mesh` 结果赋值（`valid`/`invalid`/`not_validated`）<br>⑤ 跑 §1.4 |
| 9 | **正向测试** | 正常上传 `.obj` → 落盘到 `uploads/<uuid>/`；`validation_status == "valid"` |
| 10 | **负向测试** | `session_id="."`、`".."`、`"a/b"`、`""` 全部 400；上传 `.exe` 拒绝；超过 200MB 拒绝 |
| 11 | **验收命令** | 见 §1.4 |
| 12 | **预期结果** | 见 §1.4 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 3 个声明文件 |
| 14 | **回滚方式** | `git reset --hard <S-P0-3 前>` |
| 15 | **用户授权要求** | 无需额外裁定 |

#### §1.4 S-P0-3 验收命令（4 条）

```bash
# V1 V5 上传走统一入口
grep -c "save_uploaded_file" src/server/v5_files_api.py                   # 预期 >= 1

# V2 无裸拼 session_id
grep -n "session_id" src/server/v5_files_api.py | grep -c "os.path.join\|Path(" # 预期 0

# V3 validation_status 不再是常量
grep -c 'validation_status="not_validated"' src/server/v5_files_api.py    # 预期 0
grep -c "validation_status" src/server/v5_files_api.py                    # 预期 >= 2（多取值）

# V4 normalize_relative 已接入
grep -c "normalize_relative" src/agent/context/upload.py                  # 预期 >= 1
```

---

### S-P0-4｜Grant 签发与验签

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-4` |
| 2 | **工作目标** | 新增 HMAC 自包含票据模块：签发、验签、单次消费；**本 Step 不接入任何调用点** |
| 3 | **前置条件** | `S-P0-1` 已提交；D08 §3 的九步流程已确认 |
| 4 | **精确修改文件** | **新增** `src/agent/security/grant.py`（约 130 行） |
| 5 | **预计修改函数或模块** | `issue_grant()`、`verify_grant()`、`consume_grant()`、`GrantError`、`_secret()` |
| 6 | **明确禁止修改的文件** | `src/agent/tools/executor.py`（`S-P0-5` 再动）；`src/agent/runtime/service.py`；`src/agent/v5/agent_core.py`；`src/agent/context/store.py`（**本 Step 不建表**，复用 `task_events`） |
| 7 | **输入与输出** | 输入：D08 §2 的 payload 结构（`v/jti/task_id/step_id/plan_version/tool_id/sub/iat/exp`）<br>输出：`base64url(payload).base64url(HMAC-SHA256)` 票据；消费账本写 `task_events`（`event_type='grant_consumed'`, `detail=<jti>`） |
| 8 | **实施步骤** | ① `_secret()` 用 `secrets.token_bytes(32)`，**模块级单例，进程内内存**<br>② `issue_grant()` 组装 payload + 签名<br>③ `verify_grant()` 校验签名 + `exp` + 五元组绑定<br>④ `consume_grant()` 用**单语句** `INSERT INTO task_events ... SELECT ... WHERE NOT EXISTS`（**不用 `BEGIN IMMEDIATE`**，D08 Q5）<br>⑤ 指纹函数：`sha256(task_id+step_id+plan_version+tool_id+args_canonical)[:16]`<br>⑥ 跑 §1.5 |
| 9 | **正向测试** | `GM-01`~`GM-03`（正向基线 3 条）；`GM-16`（重启后票据失效） |
| 10 | **负向测试** | `GM-04`~`GM-08`（缺失/伪造 5 条）；`GM-09`~`GM-14`（生命周期 6 条）；`GM-15`（并发重复消费） |
| 11 | **验收命令** | 见 §1.5 |
| 12 | **预期结果** | 见 §1.5 |
| 13 | **生产文件哈希检查** | §0.3；diff **只含 1 个新增文件** |
| 14 | **回滚方式** | `git reset --hard <S-P0-4 前>` + `rm -f src/agent/security/grant.py` |
| 15 | **用户授权要求** | 无需额外裁定 |

#### §1.5 S-P0-4 验收命令（5 条）

```bash
# V1 SECRET 不落盘
grep -c "token_bytes(32)" src/agent/security/grant.py                     # 预期 1
grep -n "open(\|json.dump\|sqlite" src/agent/security/grant.py | wc -l   # 预期 0

# V2 不用 BEGIN IMMEDIATE
grep -c "BEGIN IMMEDIATE" src/agent/security/grant.py                     # 预期 0

# V3 单次消费用 INSERT...SELECT...WHERE NOT EXISTS
grep -c "WHERE NOT EXISTS" src/agent/security/grant.py                    # 预期 >= 1

# V4 断言 issue_grant 全仓仅 2 处调用（本 Step 应为 0，S-P0-7 后为 2）
grep -rn "issue_grant" src/ --include=*.py | grep -v "def issue_grant" | wc -l
# 本 Step 预期 0；S-P0-7 完成后预期 2

# V5 指纹不是凭据（代码里注释明确说明）
grep -c "不是凭据\|一致性校验" src/agent/security/grant.py                # 预期 >= 1
```

**V1/V2 是本文档最关键的两条防退化断言**：V1 保证票据不可持久化（重启即失效），V2 保证不引入 `BEGIN IMMEDIATE` 的事务嵌套崩溃。

---

### S-P0-5｜`ConfirmGate` + `side_effects`（原 `S-P0-8` 已并入）

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-5` |
| 2 | **工作目标** | 把确认门禁下沉到 `ToolExecutor.execute` 唯一汇合点，并用 `ToolSpec.side_effects` 声明式决定是否需授权；**同时移除 5 处不可信的 `confirm=True`** |
| 3 | **前置条件** | `S-P0-4` 已提交 |
| 4 | **精确修改文件** | **新增** `src/agent/security/confirm_gate.py`（约 80 行）<br>**修改** `src/agent/tools/executor.py`（`:46` `execute`、`:79-90` status 门禁、`:98-101` confirm 门禁）<br>**修改** `src/agent/tools/project_tools.py`（14 个 `ToolSpec` 加 `side_effects`）<br>**修改** `src/agent/tools/protocol.py`（`ToolSpec` 加 `side_effects` 字段） |
| 5 | **预计修改函数或模块** | `ToolExecutor.execute()`、`ConfirmGate.require()`、14 个 `add(ToolSpec(...))` 调用 |
| 6 | **明确禁止修改的文件** | `src/agent/runtime/service.py`（`S-P0-7` 再动）；`src/agent/v5/executor_v5.py`（`S-P0-7` 再动）；`src/agent/chat/agent.py`（`S-P0-7` 再动）；`src/agent/router/dispatcher.py`（`S-P0-7` 再动） |
| 7 | **输入与输出** | 输入：D04 A-6（`side_effects` 全仓零声明）、A-7（4 个工具标 `tags=["write"]` 但只有 2 个 `requires_confirmation=True`）<br>输出：14 个工具全部声明 `side_effects`；门禁判定改由 `side_effects` 驱动 |
| 8 | **实施步骤** | ① `protocol.py` 的 `ToolSpec` 加 `side_effects: frozenset[str] = frozenset()`<br>② 14 个工具按真实行为声明（`write:output`/`write:artifact`/`exec:subprocess`/`read`）<br>③ `confirm_gate.py` 实现 `require(spec, grant, args)`：有副作用则必须验 grant<br>④ `executor.py:98-101` 改为 `ConfirmGate.require(...)`<br>⑤ **`executor.py:79-90` 的 status 门禁保留**（D04 C-4：它有，但输入是常量）<br>⑥ 跑 §1.6 |
| 9 | **正向测试** | `EM-01`（V5 正常确认流程）；`GM-01`~`03`；read 类工具**无需 grant** |
| 10 | **负向测试** | `EM-15`（`confirm=True` 不再生效）；`GM-04`~`08`；`tags=["write"]` 但 `side_effects` 为空的工具必须**被门禁拒绝** |
| 11 | **验收命令** | 见 §1.6 |
| 12 | **预期结果** | 见 §1.6 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 4 个声明文件 |
| 14 | **回滚方式** | `git reset --hard <S-P0-5 前>` + `rm -f src/agent/security/confirm_gate.py` |
| 15 | **用户授权要求** | **需 A-3 裁定**（与 `S-P0-8` 合并） |

#### §1.6 S-P0-5 验收命令（6 条）

```bash
# V1 side_effects 已声明（14 个工具）
grep -c "side_effects" src/agent/tools/project_tools.py                   # 预期 >= 14

# V2 无工具"标 write 但无 side_effects"
python -c "
import sys; sys.path.insert(0,'.')
from src.agent.tools.project_tools import ProjectToolbox
tb = ProjectToolbox(root_dir='.')
bad = [s.name for s in tb.registry.list_specs()
       if 'write' in (s.tags or []) and not s.side_effects]
print('BAD:', bad); assert not bad, bad
"
# 预期 BAD: []

# V3 门禁在唯一汇合点
grep -c "ConfirmGate" src/agent/tools/executor.py                         # 预期 >= 1

# V4 门禁不在其他位置重复实现（防第二套）
grep -rn "ConfirmGate" src/ --include=*.py | grep -v executor.py | grep -v confirm_gate.py | wc -l
# 预期 0

# V5 status 门禁仍存在（不得误删）
grep -c "AVAILABLE\|status" src/agent/tools/executor.py | head -1         # 预期 >= 1

# V6 confirmation_token 未被新增读取（本 Step 不处理，S-P0-7 处理）
grep -rn "confirmation_token" src/ --include=*.py | grep -v "protocol.py" | wc -l
# 预期 1（仅 unified.py 的透传）
```

**V2 是 A-7 缺陷（`tags=["write"]` 自相矛盾）的修复验证**：它直接断言「不存在标 write 却无 side_effects 的工具」。

**V4 是防「第二套门禁」的关键**：D03 批评的正是「同一件事两套写法」。

---

### S-P0-7｜入口接入 + 移除文本授权

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-7` |
| 2 | **工作目标** | 把 Grant 接入 2 个唯一签发点，移除 5 处不可信 `confirm=True`，MCP 移除 3 个执行工具 |
| 3 | **前置条件** | `S-P0-4`、`S-P0-5`、`S-P0-0` 已提交 |
| 4 | **精确修改文件** | `src/agent/runtime/service.py`（`:137-156` `start()`、`:158-169` `confirm()`）<br>`src/agent/v5/agent_core.py`（`:146-151` `confirm_and_continue`）<br>`src/agent/v5/executor_v5.py`（`:106-109` 硬编码 `confirm=True`）<br>`src/agent/chat/agent.py`（`:99-104` `_YES` 文本授权、`:450` `registry.call`）<br>`src/agent/router/dispatcher.py`（`:91-102` `confirm_callback`）<br>`src/agent/mcp_server/server.py`（`:243-251`、`:254-280`、`:309-316`）<br>`src/ui/v5/js/api_client.js`（`:44-48`）<br>`src/ui/v5/pages/workbench.html`（`:426-429`）<br>`src/server/v5_chat_api.py`（原 `v5_agent_api.py:94-217`）<br>`src/server/app.py`（`:519-528`、`:426-500`、`:636`） |
| 5 | **预计修改函数或模块** | `TaskService.start/confirm`、`V5Agent.confirm_and_continue`、`V5Executor.execute`、`ChatAgent.respond`、`Dispatcher.run_skill`、`MCPServer._call_tool`、`apiClient.chat`、`confirmStep` |
| 6 | **明确禁止修改的文件** | `src/agent/security/*`（已完成）；`src/agent/tools/executor.py`（已完成）；`src/agent/planner.py`；**`src/ui/teeth_viewer_web.html`（V4 前端不动）** |
| 7 | **输入与输出** | 输入：D09 的 9 条路径矩阵、D10 的 66 条用例<br>输出：**`grep -rn "issue_grant" src/` 恰好 2 处**；`_YES` 文本授权删除；MCP 只剩只读工具；V5 前端回传指纹 |
| 8 | **实施步骤** | ① `service.confirm()` 签发 Grant，同请求内传给 `_run`<br>② `V5Agent.confirm_and_continue()` 签发 Grant<br>③ `executor_v5.py:109` 的 `confirm=True` 改为传入的 `grant`<br>④ 删 `chat/agent.py:99-104` 的 `_YES` 分支（改为返回「此操作需要确认」）<br>⑤ `dispatcher.py:91-102` 的 `confirm_callback` 改为要求 grant<br>⑥ MCP 移除 `run_segmentation`/`render_sample`/`prepare_report`（保留只读 8 个）<br>⑦ V5 前端：`api_client.js` 加 `fingerprint` 参数，`workbench.html` 的 `confirmStep` 回传（D12 §8 的 4 处改动）<br>⑧ `app.py:519-528` 的 `/api/tasks/<id>/confirm` 保持（它是正确入口）<br>⑨ `app.py:426-500` 的 `/agent/v3/chat` 的 `confirm=true` 改为 `find_waiting(conversation_id)`<br>⑩ 跑 §1.7 |
| 9 | **正向测试** | `EM-01`~`EM-09`（9 条入口全覆盖）；`GM-01`~`03` |
| 10 | **负向测试** | `EM-03`（5 词盲打全部 403）；`EM-15`（`confirm=True` 不生效）；`RM-01`~`06`（版本与重规划） |
| 11 | **验收命令** | 见 §1.7 |
| 12 | **预期结果** | 见 §1.7 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含上述声明文件 |
| 14 | **回滚方式** | `git reset --hard <S-P0-7 前>` |
| 15 | **用户授权要求** | **需用户批准**（本 Step 改动面最大，涉及 V4 与 V5 双端） |

#### §1.7 S-P0-7 验收命令（7 条）

```bash
# V1 签发点恰好 2 处（D09 §3 的核心断言）
grep -rn "issue_grant" src/ --include=*.py | grep -v "def issue_grant" | wc -l   # 预期 2

# V2 _YES 文本授权已删除
grep -c "_YES" src/agent/chat/agent.py                                    # 预期 0

# V3 硬编码 confirm=True 已清除
grep -rn "confirm=True" src/agent/ --include=*.py | grep -v "executor.py" | grep -v "test" | wc -l
# 预期 0（executor.py 可能有内部默认，需人工确认）

# V4 MCP 只剩只读工具
python -c "
import sys; sys.path.insert(0,'.')
from src.agent.mcp_server.server import build_server
s = build_server(); print(len(s._tools))
"
# 预期 8（原 11，移除 3 个执行工具）

# V5 前端回传指纹
grep -c "fingerprint" src/ui/v5/js/api_client.js                          # 预期 >= 1
grep -c "fingerprint" src/ui/v5/pages/workbench.html                      # 预期 >= 1

# V4 前端未改动
git status --porcelain src/ui/teeth_viewer_web.html | wc -l               # 预期 0

# V7 全部 66 条确认用例（隔离环境）
python -m pytest tests/test_confirm_acceptance.py -q 2>/dev/null || echo "MANUAL: D10 的 66 条"
```

**V1 是全套 M2 计划里最重要的一条断言**：`== 2` 精确锁死「Grant 只有两个产地」。

**V2 与 V3 是「移除不可信授权」的双重证据**：一个证明文本授权没了，一个证明硬编码没了。

---

### S-P0-9｜绑定地址

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-9` |
| 2 | **工作目标** | 把 `0.0.0.0` 改为 `127.0.0.1`，消除「本机未授权用户」之外的网络可达风险 |
| 3 | **前置条件** | 无（独立 Step，可与 `S-P0-7` 并行） |
| 4 | **精确修改文件** | `run.py:200`、`src/server/app.py:1339` |
| 5 | **预计修改函数或模块** | `app.run(host=...)` 两处 |
| 6 | **明确禁止修改的文件** | 其余全部 |
| 7 | **输入与输出** | 输入：D04 的组合风险四步链（网络可达是第一步）<br>输出：`host="127.0.0.1"`；可用 `RE0_BIND_HOST` 环境变量覆盖（便于隔离测试） |
| 8 | **实施步骤** | ① `run.py:200` 改 `host=os.environ.get("RE0_BIND_HOST", "127.0.0.1")`<br>② `app.py:1339` 同样<br>③ 跑 §1.8 |
| 9 | **正向测试** | 本机 `curl http://127.0.0.1:8000/api/identity` 返回 200 |
| 10 | **负向测试** | 本机 `curl http://<局域网IP>:8000/api/identity` **连接被拒绝** |
| 11 | **验收命令** | 见 §1.8 |
| 12 | **预期结果** | 见 §1.8 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 2 文件 |
| 14 | **回滚方式** | `git reset --hard <S-P0-9 前>` |
| 15 | **用户授权要求** | 无需裁定（但**会改变现有使用方式**，需在 Step 说明里告知用户） |

#### §1.8 S-P0-9 验收命令（3 条）

```bash
# V1 无硬编码 0.0.0.0
grep -rn 'host="0.0.0.0"' run.py src/server/app.py | wc -l                # 预期 0

# V2 默认绑定 127.0.0.1
grep -c "127.0.0.1" run.py src/server/app.py                              # 预期 >= 2

# V3 可被环境变量覆盖（隔离测试需要）
grep -c "RE0_BIND_HOST" run.py src/server/app.py                          # 预期 >= 2
```

---

### S-P0-10｜全局 errorhandler

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P0-10` |
| 2 | **工作目标** | 新增全局异常处理器，确保任何未捕获异常返回统一 JSON 而非 HTML 500 页 |
| 3 | **前置条件** | `S-P0-0` 已提交（需在拆分后加，避免与拆分冲突） |
| 4 | **精确修改文件** | `src/server/app.py`（**新增** `@app.errorhandler(...)`，约 +20 行）；`src/server/v5_blueprint.py`（新增错误码常量） |
| 5 | **预计修改函数或模块** | 新增 `handle_http_exception()`、`handle_unexpected()` |
| 6 | **明确禁止修改的文件** | `src/server/app.py` 的**任何现有路由**（只加 errorhandler，不改路由体） |
| 7 | **输入与输出** | 输入：D11 §6 的结论（`app.py` 当前**零处 `errorhandler`**）<br>输出：`{code:1, msg:..., detail:...}` 统一结构；500 不泄露 traceback |
| 8 | **实施步骤** | ① `app.py` 加 `@app.errorhandler(404)` / `(405)` / `(500)` / `(Exception)`<br>② 500 分支只返回 `{code:1, msg:"服务内部错误", detail:""}`，**traceback 只 print 到 stderr**<br>③ `v5_blueprint.py` 定义错误码常量<br>④ 跑 §1.9 |
| 9 | **正向测试** | 正常请求不受影响（`EM-01` 仍 200） |
| 10 | **负向测试** | 访问不存在路由 → **JSON 404 不是 HTML**；构造一个抛异常的路由 → **`detail` 为空**（不泄露 traceback） |
| 11 | **验收命令** | 见 §1.9 |
| 12 | **预期结果** | 见 §1.9 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 2 文件 |
| 14 | **回滚方式** | `git reset --hard <S-P0-10 前>` |
| 15 | **用户授权要求** | 无需裁定（**但 D13 未纳入本 Step，需用户确认 Step 总数 21**） |

#### §1.9 S-P0-10 验收命令（3 条）

```bash
# V1 errorhandler 已注册
grep -c "errorhandler" src/server/app.py                                  # 预期 >= 3

# V2 只加处理器，未改路由（路由数不变）
grep -c '@app.route' src/server/app.py                                    # 预期 24（与 S-P0-0 后一致）

# V3 500 不泄露 traceback
grep -A 5 "errorhandler(500)\|errorhandler(Exception)" src/server/app.py | grep -c "traceback" 
# 预期 0（detail 字段不得含 traceback）
```

---

## §2 P0 批次完成后的门禁

**P0 全部 9 个 Step 完成后，必须通过以下整体验收才能进入 P1**：

```bash
# G1 安全门禁：14 个入口全部受控
grep -rn "issue_grant" src/ --include=*.py | grep -v "def issue_grant" | wc -l   # == 2
grep -c "_YES" src/agent/chat/agent.py                                            # == 0

# G2 路径门禁：无裸路径拼接
grep -rn "os.path.join(.*sample_name\|os.path.join(.*tooth" src/server/app.py | wc -l  # == 0

# G3 网络门禁
grep -rn 'host="0.0.0.0"' run.py src/server/app.py | wc -l                        # == 0

# G4 测试门禁
python -m pytest tests/ -q                                               # 全绿
# D07 的 36 条 + D10 的 66 条 + D14 对 TM 组补充 4 条 = 106 条断言全部通过
```

**G4 的说明**：106 条 = D07（36）+ D10（66）+ D14 §10 对 TM 组的 4 条补充（D10 的 TM-01~10 被 D14 的 14 条替代，净 +4）。**若只跑 `pytest tests/` 而未包含这 106 条，G4 视为未通过。**

---

## §3 P1 批次（7 个 Step）

**前置条件**：P0 门禁（§2）全部通过 + **`M1.1-N05` 授权**（three.js vendor 下载归「M2 环境准备」）。

**P1 的 Step 之间可部分并行**，但 `S-P1-0 → S-P1-1 → S-P1-2/3/4/5/6` 是硬顺序（骨架必须先有）。

---

### S-P1-0｜three.js vendor 本地化

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P1-0` |
| 2 | **工作目标** | 把 three.js 三个文件下载到本地 vendor 目录，消除 CDN 依赖 |
| 3 | **前置条件** | P0 门禁通过；**`M1.1-N05` 已授权**（vendor 下载归属） |
| 4 | **精确修改文件** | **新增**：`src/ui/v5/vendor/three.module.js`、`TrackballControls.js`、`STLLoader.js`、`LICENSE` |
| 5 | **预计修改函数或模块** | 无（纯静态文件） |
| 6 | **明确禁止修改的文件** | `src/ui/v5/pages/workbench.html`（`S-P1-1` 再改 importmap）；`src/ui/teeth_viewer_web.html` |
| 7 | **输入与输出** | 输入：three.js 官方 CDN（版本需固定，见实施步骤①）<br>输出：4 个本地文件；**每个文件记录来源 URL 与 sha256** |
| 8 | **实施步骤** | ① 确定版本号（**必须与 `teeth_viewer_web.html` 现有引用的版本一致**，避免 API 差异）<br>② 下载 `three.module.js`、`TrackballControls.js`、`STLLoader.js`<br>③ 下载 `LICENSE`<br>④ 在 `vendor/README.md` 记录：版本、URL、下载日期、sha256<br>⑤ 跑 §3.1 |
| 9 | **正向测试** | `python -c "import pathlib; [print(p.stat().st_size) for p in pathlib.Path('src/ui/v5/vendor').iterdir()]"` 四个文件非空 |
| 10 | **负向测试** | 断言**不含 CDN 引用**：`grep -c "unpkg\|jsdelivr\|cdn" src/ui/v5/vendor/*.js` 为 0 |
| 11 | **验收命令** | 见 §3.1 |
| 12 | **预期结果** | 见 §3.1 |
| 13 | **生产文件哈希检查** | §0.3；diff **只含 4 个新增文件** |
| 14 | **回滚方式** | `rm -rf src/ui/v5/vendor/` |
| 15 | **用户授权要求** | **需 `M1.1-N05` 授权**（联网下载） |

#### §3.1 S-P1-0 验收命令（3 条）

```bash
# V1 四个文件齐全且非空
ls -1 src/ui/v5/vendor/ | wc -l                                           # 预期 >= 4
find src/ui/v5/vendor -size -1k | wc -l                                   # 预期 0（无空文件）

# V2 可追溯性（D06 §9 的教训：vendor 必须可追溯）
grep -c "sha256\|version\|https://" src/ui/v5/vendor/README.md            # 预期 >= 3

# V3 无 CDN 残留引用
grep -rn "unpkg.com\|cdn.jsdelivr.net" src/ui/v5/vendor/ | wc -l          # 预期 0
```

---

### S-P1-1｜`V5Viewport` 骨架

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P1-1` |
| 2 | **工作目标** | 建立 6 个 JS 模块的空骨架 + `workbench.html` 的 importmap，使三维视口可初始化（不加载模型） |
| 3 | **前置条件** | `S-P1-0` 已提交 |
| 4 | **精确修改文件** | **新增**：`src/ui/v5/js/viewport/scene.js`、`loader.js`、`material.js`、`selection.js`、`controls.js`、`lifecycle.js`<br>**修改**：`src/ui/v5/pages/workbench.html`（`:183-196` 加 `<div id="viewport">`、加 importmap） |
| 5 | **预计修改函数或模块** | `createScene()`、`initViewport()`；`workbench.html` 的 HTML 结构与 `<script type="importmap">` |
| 6 | **明确禁止修改的文件** | `src/ui/v5/js/teeth_grid.js`（`S-P0-0` 产物）；`src/ui/v5/js/api_client.js`（`S-P0-7` 产物） |
| 7 | **输入与输出** | 输入：`workbench.html:183-196` 现有视口区（全部 `vp-` 前缀元素，D13 §2.3 已核验与 `renderTeeth` 零耦合）<br>输出：6 个模块（`scene.js` 有真实实现，其余 5 个为空导出）+ importmap |
| 8 | **实施步骤** | ① `scene.js` 实现 `createScene()`：`Scene` + `PerspectiveCamera` + `WebGLRenderer` + 光照<br>② 其余 5 个模块只导出空函数（**不实现**，留给 S-P1-3~6）<br>③ `workbench.html` 加 `<div id="viewport">`（若已有则复用）<br>④ 加 importmap 指向 `vendor/`<br>⑤ 跑 §3.2 |
| 9 | **正向测试** | 打开工作台无 JS 报错；`#viewport` 内出现 `<canvas>` |
| 10 | **负向测试** | `renderTeeth()` 仍能正常工作（**验证 D13 §2.3 的零耦合结论**） |
| 11 | **验收命令** | 见 §3.2 |
| 12 | **预期结果** | 见 §3.2 |
| 13 | **生产文件哈希检查** | §0.3；diff 含 6 新增 + 1 修改 |
| 14 | **回滚方式** | `git reset --hard <S-P1-1 前>` + `rm -rf src/ui/v5/js/viewport/` |
| 15 | **用户授权要求** | 无需裁定 |

#### §3.2 S-P1-1 验收命令（4 条）

```bash
# V1 6 个模块齐全
ls -1 src/ui/v5/js/viewport/*.js | wc -l                                  # 预期 6

# V2 importmap 已配置
grep -c 'type="importmap"' src/ui/v5/pages/workbench.html                 # 预期 1

# V3 renderTeeth 未受影响（D13 §2.3 的关键验证）
grep -c "renderTeeth" src/ui/v5/pages/workbench.html                      # 预期 >= 1
grep -c "renderTeeth" src/ui/v5/js/teeth_grid.js                          # 预期 >= 1

# V4 未破坏既有视口元素
grep -c "vp-" src/ui/v5/pages/workbench.html                              # 预期 >= 5
```

---

### S-P1-2｜H11 `render-manifest` 端点

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P1-2` |
| 2 | **工作目标** | 新增 V5 的清单渲染端点（N01 H11），供前端按需加载牙位清单 |
| 3 | **前置条件** | `S-P0-0`（`v5_render_api.py` 已存在） |
| 4 | **精确修改文件** | `src/server/v5_render_api.py`（**新增** 1 条路由） |
| 5 | **预计修改函数或模块** | `render_manifest()` |
| 6 | **明确禁止修改的文件** | `src/server/app.py`；`src/server/v5_blueprint.py`（注册在 `v5_render_api.py` 内部） |
| 7 | **输入与输出** | 输入：`manifest.json` 的 `fdi_ids`/`teeth`<br>输出：`{code:0, sample_id, fdi_ids:[...], teeth:[{fdi_id, arch, side, position_name}]}` |
| 8 | **实施步骤** | ① 实现路由，路径中 `sample_id` 经 `PathPolicy.sample_id` 校验<br>② 复用 `ProjectToolbox._get_sample_info` 的读取逻辑（**不重复实现**）<br>③ 跑 §3.3 |
| 9 | **正向测试** | 对真实存在的 sample 返回完整清单 |
| 10 | **负向测试** | `sample_id="../../"` → 400；不存在的 sample → 404 |
| 11 | **验收命令** | 见 §3.3 |
| 12 | **预期结果** | 见 §3.3 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 1 文件 |
| 14 | **回滚方式** | `git reset --hard <S-P1-2 前>` |
| 15 | **用户授权要求** | 无需裁定（D12 §3 已确认 N01 H11） |

#### §3.3 S-P1-2 验收命令（3 条）

```bash
# V1 路由已注册
grep -c "render-manifest\|render_manifest" src/server/v5_render_api.py    # 预期 >= 1

# V2 经路径校验（不得裸拼）
grep -A 10 "render_manifest" src/server/v5_render_api.py | grep -c "PathPolicy\|_sample_dir"  # 预期 >= 1

# V3 复用既有读取逻辑（不重复实现 manifest 解析）
grep -c "json.load\|_read_json\|_get_sample_info" src/server/v5_render_api.py  # 预期 >= 1
```

---

### S-P1-3｜`ModelLoader`

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P1-3` |
| 2 | **工作目标** | 实现 `loader.js`：从 URL 加载 STL 并加入 scene |
| 3 | **前置条件** | `S-P1-1` 已提交 |
| 4 | **精确修改文件** | `src/ui/v5/js/viewport/loader.js` |
| 5 | **预计修改函数或模块** | `loadSTL(url, options)`、`disposeAll()` |
| 6 | **明确禁止修改的文件** | `scene.js`、`material.js`（`S-P1-4` 再动）；`workbench.html` |
| 7 | **输入与输出** | 输入：`STLLoader`（vendor）<br>输出：`loadSTL()` 返回 `Promise<Mesh>` |
| 8 | **实施步骤** | ① 用 `STLLoader` 加载 URL<br>② 建 `Mesh` + `BufferGeometry.computeVertexNormals()`<br>③ 记录到 `disposeAll` 的回收列表<br>④ 跑 §3.4 |
| 9 | **正向测试** | 加载一个真实 `tooth_*.stl` 后 `scene.children.length` 增加 |
| 10 | **负向测试** | 加载 404 URL → Promise reject，**不抛未捕获异常** |
| 11 | **验收命令** | 见 §3.4 |
| 12 | **预期结果** | 见 §3.4 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 1 文件 |
| 14 | **回滚方式** | `git reset --hard <S-P1-3 前>` |
| 15 | **用户授权要求** | 无需裁定 |

#### §3.4 S-P1-3 验收命令（2 条）

```bash
# V1 有内存回收
grep -c "dispose()" src/ui/v5/js/viewport/loader.js                       # 预期 >= 2（geometry + material）

# V2 错误不吞不抛
grep -c "catch\|reject" src/ui/v5/js/viewport/loader.js                   # 预期 >= 1
```

---

### S-P1-4｜`SelectionMgr`

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P1-4` |
| 2 | **工作目标** | 实现 `selection.js`：Raycaster 拾取单牙 + 高亮 + 取消高亮 |
| 3 | **前置条件** | `S-P1-3` 已提交 |
| 4 | **精确修改文件** | `src/ui/v5/js/viewport/selection.js` |
| 5 | **预计修改函数或模块** | `pickAt(event)`、`select(fdiId)`、`clearSelection()` |
| 6 | **明确禁止修改的文件** | `loader.js`、`controls.js` |
| 7 | **输入与输出** | 输入：`Raycaster` + 鼠标事件<br>输出：`select()` 触发自定义事件 `tooth-selected`（`detail: {fdiId}`） |
| 8 | **实施步骤** | ① 实现 `pickAt`（`Raycaster.setFromCamera` + `intersectObjects`）<br>② 实现高亮（`emissive` 或独立 outline）<br>③ `select()` 派发 `tooth-selected` 事件<br>④ 跑 §3.5 |
| 9 | **正向测试** | 点击牙齿 → `#teethRow` 对应格高亮（**需 `S-P0-0` 的 `teeth_grid.js`**） |
| 10 | **负向测试** | 点击空白 → 不派发事件 |
| 11 | **验收命令** | 见 §3.5 |
| 12 | **预期结果** | 见 §3.5 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 1 文件 |
| 14 | **回滚方式** | `git reset --hard <S-P1-4 前>` |
| 15 | **用户授权要求** | 无需裁定 |

#### §3.5 S-P1-4 验收命令（2 条）

```bash
# V1 有 Raycaster
grep -c "Raycaster" src/ui/v5/js/viewport/selection.js                    # 预期 >= 1

# V2 有事件派发（与 teeth_grid 联动）
grep -c "CustomEvent\|dispatchEvent" src/ui/v5/js/viewport/selection.js   # 预期 >= 1
```

---

### S-P1-5｜`ViewControl`

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P1-5` |
| 2 | **工作目标** | 实现 `controls.js`：`TrackballControls` 封装 + 视角预设 |
| 3 | **前置条件** | `S-P1-1` 已提交 |
| 4 | **精确修改文件** | `src/ui/v5/js/viewport/controls.js` |
| 5 | **预计修改函数或模块** | `initControls(camera, dom)`、`setView(name)`（`front`/`top`/`left`/`reset`） |
| 6 | **明确禁止修改的文件** | `scene.js`、`selection.js` |
| 7 | **输入与输出** | 输入：`TrackballControls`（vendor）<br>输出：`setView()` 按预设调整相机位置 |
| 8 | **实施步骤** | ① 初始化 `TrackballControls`<br>② 实现 4 个视角预设<br>③ `animate` 循环里 `controls.update()`<br>④ 跑 §3.6 |
| 9 | **正向测试** | 鼠标拖拽可旋转；点「正视」相机移动到正前方 |
| 10 | **负向测试** | `controls.dispose()` 后无内存泄漏（`renderer.info.memory.geometries` 不增） |
| 11 | **验收命令** | 见 §3.6 |
| 12 | **预期结果** | 见 §3.6 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 1 文件 |
| 14 | **回滚方式** | `git reset --hard <S-P1-5 前>` |
| 15 | **用户授权要求** | 无需裁定 |

#### §3.6 S-P1-5 验收命令（2 条）

```bash
# V1 使用 vendor 的 TrackballControls（不是 CDN）
grep -c "TrackballControls" src/ui/v5/js/viewport/controls.js            # 预期 >= 1
grep -c "unpkg\|jsdelivr" src/ui/v5/js/viewport/controls.js               # 预期 0

# V2 有视角预设
grep -c "front\|top\|left\|reset" src/ui/v5/js/viewport/controls.js      # 预期 >= 4
```

---

### S-P1-6｜`Lifecycle`

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P1-6` |
| 2 | **工作目标** | 实现 `lifecycle.js`：`resize` 自适应 + 页面卸载时释放 GPU 资源 |
| 3 | **前置条件** | `S-P1-1`、`S-P1-3`、`S-P1-5` 已提交 |
| 4 | **精确修改文件** | `src/ui/v5/js/viewport/lifecycle.js` |
| 5 | **预计修改函数或模块** | `bindResize(renderer, camera, container)`、`disposeScene(scene, renderer)` |
| 6 | **明确禁止修改的文件** | 其余 5 个 viewport 模块 |
| 7 | **输入与输出** | 输入：`dom` 容器尺寸<br>输出：`resize` 时更新 `camera.aspect` + `renderer.setSize`；卸载时 `dispose()` 全部 |
| 8 | **实施步骤** | ① `ResizeObserver` 监听容器<br>② 更新相机与渲染器<br>③ `disposeScene()` 遍历 `scene` 释放 geometry/material/texture<br>④ 跑 §3.7 |
| 9 | **正向测试** | 改变窗口大小 → canvas 尺寸跟随，模型不变形 |
| 10 | **负向测试** | 反复加载/卸载 10 次 → `renderer.info.memory.geometries` **不持续增长**（无泄漏） |
| 11 | **验收命令** | 见 §3.7 |
| 12 | **预期结果** | 见 §3.7 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 1 文件 |
| 14 | **回滚方式** | `git reset --hard <S-P1-6 前>` |
| 15 | **用户授权要求** | 无需裁定 |

#### §3.7 S-P1-6 验收命令（3 条）

```bash
# V1 有 resize 处理
grep -c "ResizeObserver\|addEventListener('resize'" src/ui/v5/js/viewport/lifecycle.js  # 预期 >= 1

# V2 有资源释放
grep -c "dispose" src/ui/v5/js/viewport/lifecycle.js                      # 预期 >= 3

# V3 无全局泄漏（不得挂 window 而未清理）
grep -c "window\.\w* =" src/ui/v5/js/viewport/lifecycle.js | head -1      # 预期 0 或已配对清理
```

---

## §4 P2 批次（1 个 Step）

### S-P2-1｜`cases` / `artifacts` 表 + `tasks.case_id`（原 `S-P2-1~4` 合并）

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P2-1` |
| 2 | **工作目标** | 新增 `cases` 与 `artifacts` 两张表，给 `tasks` 加 `case_id` 列，并提供回填脚本骨架（**本 Step 不执行回填**） |
| 3 | **前置条件** | P0 门禁通过；`S-P0-0`（表结构在 `store.py`） |
| 4 | **精确修改文件** | `src/agent/context/store.py`（`_SCHEMA` 常量，约 `:30-77`）<br>**新增** `scripts/backfill_artifacts.py`（**只写骨架，`--dry-run` 为默认**）<br>**新增** `scripts/lazy_migrate_cases.py`（同上） |
| 5 | **预计修改函数或模块** | `_SCHEMA` 常量；`TaskStore.create()`（加 `case_id` 参数，默认空）；两个脚本的 `main()` |
| 6 | **明确禁止修改的文件** | **任何现有表的列**（只 `CREATE TABLE IF NOT EXISTS` + `ALTER TABLE ADD COLUMN`）；`tasks.jsonl`；`plans/*.json` |
| 7 | **输入与输出** | 输入：D16 §1.1 的 `tasks` 表现状<br>输出：3 个 schema 变更 + 2 个脚本骨架 |
| 8 | **实施步骤** | ① `_SCHEMA` 加 `cases` 表（`case_id`/`created_at`/`patient_ref`）<br>② 加 `artifacts` 表（`artifact_id`/`case_id`/`kind`/`path`/`sha256`）<br>③ `ALTER TABLE tasks ADD COLUMN case_id TEXT NOT NULL DEFAULT ''`<br>④ `TaskStore.create()` 加 `case_id=""` 关键字参数（**向后兼容**）<br>⑤ 写两个脚本骨架，`--dry-run` 默认，`--execute` 需显式传<br>⑥ 跑 §4.1 |
| 9 | **正向测试** | 新建任务后 `case_id` 为空串（不报错）；`cases`/`artifacts` 表存在 |
| 10 | **负向测试** | 跑脚本**不带 `--execute`** → **不得写入任何数据**（断言表行数不变） |
| 11 | **验收命令** | 见 §4.1 |
| 12 | **预期结果** | 见 §4.1 |
| 13 | **生产文件哈希检查** | §0.3；diff 含 1 修改 + 2 新增 |
| 14 | **回滚方式** | `git reset --hard <S-P2-1 前>`；**数据库变更不可回滚**（`ALTER TABLE` 无法撤销），但新增列/表不影响旧代码 |
| 15 | **用户授权要求** | **需用户批准**（涉及 schema 变更 + 可能的连库操作） |

#### §4.1 S-P2-1 验收命令（4 条）

```bash
# V1 三处 schema 变更都在
grep -c "CREATE TABLE IF NOT EXISTS cases\|CREATE TABLE IF NOT EXISTS artifacts" src/agent/context/store.py  # 预期 2
grep -c "ALTER TABLE tasks ADD COLUMN" src/agent/context/store.py         # 预期 1

# V2 create() 向后兼容（旧调用不传 case_id 仍可用）
grep -A 8 "def create" src/agent/context/store.py | grep -c "case_id"     # 预期 >= 1

# V3 脚本默认 dry-run（安全第一）
grep -c "dry_run\|--dry-run" scripts/backfill_artifacts.py                # 预期 >= 1
grep -c "sys.argv.*--execute\|args.execute" scripts/backfill_artifacts.py # 预期 >= 1

# V4 脚本不含裸写库（必须经 TaskStore）
grep -c "sqlite3.connect" scripts/backfill_artifacts.py                   # 预期 0
```

**V4 的价值**：阻止脚本绕过 `TaskStore` 直接写库（那会绕过 `_retry_write` 的并发保护）。

---

## §5 P3 批次（4 个 Step）

**前置条件**：P0 + P1 + P2 全部验收通过。

### S-P3-1｜分割异步化

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P3-1` |
| 2 | **工作目标** | V5 的分割执行从 HTTP 请求内同步改为后台异步，并补齐取消入口 |
| 3 | **前置条件** | P0/P1/P2 验收；**A-6 已裁定**（是否提供续跑，影响设计） |
| 4 | **精确修改文件** | **新增** `src/server/v5_task_api.py`（H19/H20）<br>**修改** `src/agent/v5/agent_core.py`（`:93` 附近）<br>**修改** `src/agent/v5/executor_v5.py`（接 `should_cancel`） |
| 5 | **预计修改函数或模块** | `V5Agent.execute_plan()`、`V5Executor.execute()` 的 `should_cancel` 参数、新增 `/v5/tasks/<id>/cancel` |
| 6 | **明确禁止修改的文件** | `src/agent/runtime/executor.py`（复用，不改）；`src/agent/planner.py` |
| 7 | **输入与输出** | 输入：D14 §2.3（V5 执行在 HTTP 线程内）、§4.3（V5 无取消入口）<br>输出：`executor.submit` 异步执行；`/v5/chat` 立即返回 `task_id` |
| 8 | **实施步骤** | ① `agent_core` 改为 `task_service.executor.submit(...)`<br>② `/v5/chat` 返回 `{task_id, status:"RUNNING"}`（不再等待执行完）<br>③ `V5Executor.execute()` 的 `should_cancel` 接 `TaskExecutor.should_cancel(task_id)`<br>④ 新增 `/v5/tasks/<id>/cancel`（调 `task_service.cancel`）<br>⑤ 前端轮询 `/v5/tasks/<id>` 获取进度<br>⑥ 跑 §5.1 |
| 9 | **正向测试** | 分割时长 > 5 秒时，`/v5/chat` **在 1 秒内返回**；轮询能看到步骤推进 |
| 10 | **负向测试** | 分割中点取消 → **步骤结束后**状态变 `CANCELLED`（不是立即） |
| 11 | **验收命令** | 见 §5.1 |
| 12 | **预期结果** | 见 §5.1 |
| 13 | **生产文件哈希检查** | §0.3；diff 含 2 修改 + 1 新增 |
| 14 | **回滚方式** | `git reset --hard <S-P3-1 前>` |
| 15 | **用户授权要求** | **需 A-6 裁定后授权** |

#### §5.1 S-P3-1 验收命令（3 条）

```bash
# V1 已异步（不再直接在请求内 execute）
grep -c "executor.submit" src/agent/v5/agent_core.py                     # 预期 >= 1

# V2 取消入口存在
grep -c "cancel" src/server/v5_task_api.py                                # 预期 >= 1

# V3 should_cancel 被真实传值（D14 §2.3 的缺陷已修）
grep -c "should_cancel" src/agent/v5/agent_core.py                        # 预期 >= 1
```

---

### S-P3-2｜牙位图谱数据化

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P3-2` |
| 2 | **工作目标** | 把 `teeth_grid.js` 里硬编码的 FDI 数组改为从 `/v5/render-manifest` 动态获取 |
| 3 | **前置条件** | `S-P1-2`（H11 端点）、`S-P0-0`（`teeth_grid.js` 已存在） |
| 4 | **精确修改文件** | `src/ui/v5/js/teeth_grid.js` |
| 5 | **预计修改函数或模块** | `renderTeeth(fdiIds)` 改为接受参数；新增 `loadTeethGrid(sampleId)` |
| 6 | **明确禁止修改的文件** | `workbench.html`（调用点已在 `S-P0-0` 就位）；`viewport/*.js` |
| 7 | **输入与输出** | 输入：`/v5/render-manifest` 的 `fdi_ids`<br>输出：牙位表按真实病例渲染，**不再恒显 32 格** |
| 8 | **实施步骤** | ① `renderTeeth()` 加 `fdiIds` 参数（保持向后兼容：不传则用默认）<br>② 新增 `loadTeethGrid(sampleId)` 调端点<br>③ 空病例时显示「无牙位数据」而非 32 个空格<br>④ 跑 §5.2 |
| 9 | **正向测试** | 加载 16 颗牙的病例 → 表格 16 格；加载 28 颗 → 28 格 |
| 10 | **负向测试** | 端点 404 时 → 显示错误提示，**不显示 32 个空格** |
| 11 | **验收命令** | 见 §5.2 |
| 12 | **预期结果** | 见 §5.2 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 1 文件 |
| 14 | **回滚方式** | `git reset --hard <S-P3-2 前>` |
| 15 | **用户授权要求** | 无需裁定 |

#### §5.2 S-P3-2 验收命令（3 条）

```bash
# V1 不再硬编码 32 个 FDI
grep -c "18, 17, 16\|11, 12, 13" src/ui/v5/js/teeth_grid.js              # 预期 0（或仅作为默认值且带注释）

# V2 有参数化
grep -c "fdiIds" src/ui/v5/js/teeth_grid.js                               # 预期 >= 2

# V3 有端点调用
grep -c "render-manifest" src/ui/v5/js/teeth_grid.js                      # 预期 >= 1
```

---

### S-P3-3｜QC 面板

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P3-3` |
| 2 | **工作目标** | 工作台新增 QC 结果面板，展示 `run_quality_control` 的四态结论 |
| 3 | **前置条件** | `S-P0-7`（任务结果含 QC）、`S-P3-2`（牙位表可定位） |
| 4 | **精确修改文件** | **新增** `src/ui/v5/js/qc_panel.js`<br>**修改** `src/ui/v5/pages/workbench.html`（加 QC 区容器） |
| 5 | **预计修改函数或模块** | `renderQC(report)`、`bindQCRefresh()` |
| 6 | **明确禁止修改的文件** | `teeth_grid.js`、`viewport/*.js` |
| 7 | **输入与输出** | 输入：任务 `result` 里的 QC 报告（`overall`/`reports[]`）<br>输出：按 PASS/WARNING/FAIL/NOT_EVALUATED 四态着色的面板 |
| 8 | **实施步骤** | ① `qc_panel.js` 实现 `renderQC()`<br>② 四态配色（PASS 绿 / WARNING 黄 / FAIL 红 / NOT_EVALUATED 灰）<br>③ 点击某 check 展开 `detail`<br>④ `workbench.html` 加容器<br>⑤ 跑 §5.3 |
| 9 | **正向测试** | QC PASS 的病例 → 全绿；FAIL 的病例 → 红项可展开看到原因 |
| 10 | **负向测试** | `report` 为空 → 显示「未执行质检」，**不报错** |
| 11 | **验收命令** | 见 §5.3 |
| 12 | **预期结果** | 见 §5.3 |
| 13 | **生产文件哈希检查** | §0.3；diff 含 1 新增 + 1 修改 |
| 14 | **回滚方式** | `git reset --hard <S-P3-3 前>` + `rm -f src/ui/v5/js/qc_panel.js` |
| 15 | **用户授权要求** | 无需裁定 |

#### §5.3 S-P3-3 验收命令（2 条）

```bash
# V1 四态齐全
grep -c "PASS\|WARNING\|FAIL\|NOT_EVALUATED" src/ui/v5/js/qc_panel.js    # 预期 >= 4

# V2 workbench 已引入
grep -c "qc_panel.js" src/ui/v5/pages/workbench.html                      # 预期 1
```

---

### S-P3-4｜导出三通道

| # | 字段 | 内容 |
|---|---|---|
| 1 | **Step ID** | `S-P3-4` |
| 2 | **工作目标** | 新增 V5 的导出端点（单牙 / 全病例 / 报告 zip 三通道） |
| 3 | **前置条件** | `S-P1-2`、`S-P3-3`；`S-P0-2`（路径校验已在 V4 侧就位） |
| 4 | **精确修改文件** | **新增** `src/server/v5_export_api.py` |
| 5 | **预计修改函数或模块** | `export_tooth()`、`export_case()`、`export_report()` |
| 6 | **明确禁止修改的文件** | `src/server/app.py`（V4 的下载接口已在 `S-P0-2` 修完，**不再动**） |
| 7 | **输入与输出** | 输入：`sample_id` + `fdi_id`（可选）<br>输出：`send_file` 流式响应，**路径经 `PathPolicy.safe_join`** |
| 8 | **实施步骤** | ① 三个路由，全部经 `PathPolicy.safe_join(OUTPUT_DIR, sample_id, ...)`<br>② 复用 `ProjectToolbox._export_report` 的打包逻辑<br>③ 跑 §5.4 + D07 的 36 条（**V5 侧对应版本**） |
| 9 | **正向测试** | 下载一个真实 `tooth_11.stl` 成功 |
| 10 | **负向测试** | `sample_id="../../"` → 403；`fdi_id="../../x"` → 403 |
| 11 | **验收命令** | 见 §5.4 |
| 12 | **预期结果** | 见 §5.4 |
| 13 | **生产文件哈希检查** | §0.3；diff 只含 1 新增文件 |
| 14 | **回滚方式** | `git reset --hard <S-P3-4 前>` + `rm -f src/server/v5_export_api.py` |
| 15 | **用户授权要求** | 无需裁定 |

#### §5.4 S-P3-4 验收命令（3 条）

```bash
# V1 三条路由
grep -c "@v5_bp.route" src/server/v5_export_api.py                        # 预期 3

# V2 全部经 safe_join
grep -c "safe_join" src/server/v5_export_api.py                           # 预期 >= 3

# V3 无裸路径拼接
grep -c "os.path.join" src/server/v5_export_api.py                        # 预期 0
```

---

## 附录 A：21 个 Step 的依赖图与授权顺序

```
批次 P0（串行，9 步）
  S-P0-0  ← 需 A-4 裁定
    ├─> S-P0-1 PathPolicy
    │     ├─> S-P0-2 路径接入  ← 需 A-9 裁定
    │     └─> S-P0-3 上传三段式（同时依赖 S-P0-0）
    ├─> S-P0-4 Grant
    │     └─> S-P0-5 Gate+side_effects  ← 需 A-3 裁定
    │           └─> S-P0-7 入口接入（同时依赖 S-P0-0）
    ├─> S-P0-9 绑定地址（独立，可并行）
    └─> S-P0-10 errorhandler（独立，可并行）
        ↓
  【P0 门禁 §2：G1~G4 全部通过】

批次 P1（7 步）
  S-P1-0 vendor（需 M1.1-N05）
    └─> S-P1-1 骨架
          ├─> S-P1-2 H11
          ├─> S-P1-3 loader ─> S-P1-4 selection
          ├─> S-P1-5 controls
          └─> S-P1-6 lifecycle

批次 P2（1 步）
  S-P2-1 三表合并

批次 P3（4 步）
  S-P3-1 异步化       ← 需 A-6 裁定
  S-P3-2 牙位图谱（依赖 S-P1-1、S-P1-2、S-P0-0）
  S-P3-3 QC 面板（依赖 S-P0-7、S-P3-2）
  S-P3-4 导出三通道（依赖 S-P1-2、S-P3-3、S-P0-2）
```

**关键路径**：`S-P0-0 → S-P0-1 → S-P0-4 → S-P0-5 → S-P0-7`（5 步串行，不可压缩）。

---

## 附录 B：Step × 验收用例映射

| Step | D07 用例 | D10 用例 | 合计 |
|---|---|---|---|
| `S-P0-0` | T-1.1 | EM-01 | 2 |
| `S-P0-1` | T-1.1、T-8.3 | — | 2 |
| `S-P0-2` | T-1~T-10 全部 | — | **36** |
| `S-P0-3` | — | EM-09 | 1 |
| `S-P0-4` | — | GM-01~16（16） | 16 |
| `S-P0-5` | — | GM-04~08、EM-15 | 6 |
| `S-P0-7` | — | EM-01~09、EM-15、RM-01~06 | 16 |
| `S-P0-9` | — | — | 3（自建） |
| `S-P0-10` | — | — | 3（自建） |
| `S-P1-0`~`S-P1-6` | — | — | 各 2~4（自建） |
| `S-P2-1` | — | — | 4（自建） |
| `S-P3-1` | — | TM-05 | 3 |
| `S-P3-2`~`S-P3-4` | — | — | 各 2~3（自建） |

**D07 的 36 条 + D10 的 66 条 + D14 对 TM 组的 4 条补充 = 106 条**，全部有归属，无遗漏。

**注意**：`S-P3-1` 只映射了 `TM-05`（取消延迟生效）。D10 的 TM 组共 14 条，其余 13 条在 `S-P0-5`/`S-P0-7` 阶段即可验证（任务生命周期不依赖异步化）。**这是刻意的**：把生命周期验证提前，避免 P3 阶段才发现问题。

---

## 附录 C：本文件与 D13 的 Step 数分歧记录

| 出处 | 数字 | 缺什么 |
|---|---|---|
| D13 §1.1 表 | P0 = 8 | 缺 `S-P0-0`、`S-P0-10` |
| D13 §5 图 | P0 = 10，总 22 | 图有 `S-P0-0`，但无 `S-P0-10`；且 10 的算法不清 |
| **本文件** | **P0 = 9，总 21** | 含 `S-P0-0`（D13 §5）+ `S-P0-10`（D11 §6），不含 `S-P0-6`（已取消），`S-P0-8` 并入 `S-P0-5` |

**分歧的根源**：D13 的 §1.1 表基于 M1.1 的原始 9 个 Step 绘制（所以没有新增的 `S-P0-0`/`S-P0-10`），而 §5 的依赖图是调整后的（所以有 `S-P0-0`）。**两者不是同一时点的快照。**

**本文件的裁决依据**：
1. `S-P0-0` 必须保留（D13 §3.3、D11 §4.7 都有明确设计）
2. `S-P0-10` 必须保留（D11 §6 明确要求「独立成 Step」）
3. `S-P0-6` 已按 `M1.1-N01` 取消
4. `S-P0-8` 已按 D13 §3.2 并入 `S-P0-5`

**这条分歧已记入 D21 的一致性矩阵第 3 行。**

---

**文档结束。全部代码引用基于基线 `HEAD 83c2897`，未修改任何生产源码，未连接任何数据库，未启动任何服务。**

