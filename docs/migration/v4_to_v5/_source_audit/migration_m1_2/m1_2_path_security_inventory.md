# M1.2 D03 · 路径安全清单

**文档编号：** V5-M1.2-D03
**所属工作包：** WP-A
**基线：** `main@83c28979`
**证据等级：** 全部 `CODE_CONFIRMED`

---

## 0. 核心发现：同仓并存两套写法

项目里**已有正确的路径安全实现**，且不止一处。问题不是「不知道怎么防」，而是**没有统一入口，每个新功能各写一遍，写错的那些没人发现**。

| 类型 | 位置 | 特征 | 判定 |
|---|---|---|---|
| ✅ 正确 | `src/agent/retrieval/guard.py:59-113` | `normalize_relative` + `realpath` + `relative_to` + `must_exist` | **可直接复用** |
| ✅ 正确 | `src/agent/context/upload.py:66-96` | `basename` + `secure_filename` + uuid 目录 | 上传专用 |
| ✅ 正确 | `src/agent/tools/project_tools.py:211-220` | `_SAMPLE_ID_RE` + `is_relative_to` | 病例专用 |
| ✅ 正确 | `src/server/app.py:1233-1250` | `send_from_directory`（Flask 内置防穿越） | 静态产物 |
| ❌ 错误 | `src/agent/tools/project_tools.py:231-241` | 无任何根边界 | 工具层 |
| ❌ 错误 | `src/server/app.py:1253-1277` | 无校验 + `os.path.join` 拼接 | **P0** |
| ❌ 错误 | `src/server/app.py:1280-1308` | 无校验 + 目录遍历复制 | **P0** |
| ❌ 错误 | `src/agent/skills/base.py:119-122` | 绝对路径直接返回 | Skill 层 |
| ⚠️ 部分 | `src/server/v5_agent_api.py:243-252` | 字符集过滤但允许 `.` | 上跳一级 |

**这个对照表本身就是 M1.2 最重要的结论之一**：安全能力已经存在于仓库中，缺少的是「所有入口必须经过同一个函数」这条约束。

---

## 1. 正确实现详录（作为修复蓝本）

### 1.1 `guard.py` — 唯一完整实现

```python
# normalize_relative（:59-75）逐项拒绝
text = str(relative).strip().replace("\\", "/")
if not text:                      raise PathDenied("路径为空")
if text.startswith("/") or text.startswith("~"):   raise PathDenied("绝对路径或 ~")
if len(text) >= 2 and text[1] == ":":              raise PathDenied("盘符路径")
if text.startswith("//"):                          raise PathDenied("UNC 路径")
normalized = os.path.normpath(text).replace("\\", "/")
if normalized == ".." or normalized.startswith("../"): raise PathDenied("越出项目根")
if normalized.startswith("/"):                     raise PathDenied("越出项目根")

# resolve（:96-113）三重校验
text = normalize_relative(relative)
if not is_allowed(text):        raise PathDenied("不在授权范围")
candidate = (base / text).resolve()          # ← 解析符号链接
try: candidate.relative_to(base)             # ← 真边界
except ValueError:              raise PathDenied("符号链接或路径逃逸")
if must_exist and not candidate.is_file():   raise PathDenied("文件不存在")
```

**覆盖了 A.3 要求的全部十项**：绝对路径、相对路径、`..`、规范化、符号链接、根目录、后缀白名单、目录白名单、存在性。

**局限**：`ALLOWED_DIRS` 是硬编码的源码目录白名单（`src`、`docs`、`tests` 等），**不适用于医学影像产物目录**。因此不能直接照搬到 `output/`，需要参数化。

### 1.2 `save_uploaded_file` — 上传蓝本

```python
original = os.path.basename(uploaded.filename)        # :72  剥离路径
extension = Path(original).suffix.lower()             # :73
if extension not in _ALLOWED: raise UploadError(...)  # :74  后缀白名单
upload_dir = root / "data/processed/agent_uploads/v431" / token  # :80  uuid，不含用户输入
stored_name = f"{_safe_stem(original)}{extension}"    # :82  secure_filename
if size <= 0: shutil.rmtree(upload_dir, ...)          # :95  空文件清理
```

**关键点**：目录名用 `uuid`，**用户输入只影响文件名**，且文件名经过 `secure_filename`。这是「把用户输入从路径结构中移除」的正确做法。

### 1.3 `_sample_dir` — 标识符蓝本

```python
sample_id = self._validate_sample_id(sample_id)   # :212  regex ^[A-Za-z0-9][A-Za-z0-9._-]*$ + 排除 "." ".."
candidate = (self.output_root / sample_id).resolve()
if not candidate.is_relative_to(self.output_root):  # :214
    raise ToolExecutionError("invalid_sample_id", "sample_id 越出 output 目录")
if not candidate.is_dir(): raise ToolExecutionError("sample_not_found", ...)
```

**注意 `:205` 的 `sample_id in (".", "..")` 显式排除** —— 因为 regex `^[A-Za-z0-9][A-Za-z0-9._-]*$` **允许** `.` 出现在非首位，而 `".."` 首位是 `.` 不匹配 regex……等等：

`^[A-Za-z0-9]` 要求首字符是字母或数字。`".."` 首字符是 `.` → **regex 本身就不匹配**。所以 `sample_id in (".", "..")` 是**冗余防御**。

**这是好的工程习惯**（双重保险），但也说明开发者曾经担心过这个点——而同样的担心没有出现在 `_validate_input_path`。

---

## 2. 错误实现详录

### P-1 · `_validate_input_path`（`project_tools.py:231-241`）

```python
def _validate_input_path(self, input_path: str) -> Path:
    path = Path(input_path).expanduser().resolve()
    if not path.is_file():                                    # 只查存在
        raise ToolExecutionError("input_not_found", ...)
    if path.suffix.lower() not in _ALLOWED_INPUT_SUFFIXES:    # 只查后缀
        raise ToolExecutionError("invalid_input_format", ...)
    return path                                               # ← 没有根边界
```

| 检查项 | 结果 |
|---|---|
| 绝对路径 | **接受**（任意位置） |
| 相对路径 | 接受（相对 `CWD`，非 `root_dir`） |
| `..` 穿越 | **接受**（`resolve()` 会把它规范化成绝对路径，然后放行） |
| 规范化 | 有（`resolve`） |
| 符号链接 | **跟随**（`resolve` 解析到真实目标，然后放行） |
| 根目录限制 | **缺失** |
| 后缀限制 | 有（`.obj/.stl/.ply`） |

**`expanduser()` 的存在说明它预期接收 `~/xxx` 这类用户输入** —— 也就是预期接收任意路径。这是一个「为了易用而放弃边界」的设计，在 CLI 场景合理，在无认证 HTTP 场景是漏洞。

**调用方**（通过 `DetectJawArgs.input_path` / `RunSegmentationArgs.input_path` 等）：
- `detect_jaw`、`run_segmentation`、`check_mesh`（部分）都接收 `input_path`

**后果**：任何能调用 `run_segmentation` 的人可以让它读服务器上**任意位置的任意 `.stl` 文件**，然后把分割结果写入 `output/`。这是**任意文件读取**（限 `.obj/.stl/.ply` 后缀）。

### P-2 · `download-to-desktop`（`app.py:1253-1277`）

```python
sample_name = request.form.get("sample_name", "")     # 无校验
tooth_name  = request.form.get("tooth_name", "")      # 无校验
src_path = os.path.join(OUTPUT_DIR, sample_name, tooth_name)   # 可穿越
# ... 检查 src 存在 ...
dest_dir = os.path.join(_get_desktop_path(), "牙齿分割结果")   # 目标目录
os.makedirs(dest_dir, exist_ok=True)
shutil.copy2(src_path, os.path.join(dest_dir, tooth_name))     # tooth_name 再次进入目标路径
```

**两个可控参数同时进入源路径和目标路径。**

| 检查项 | 结果 |
|---|---|
| 绝对路径 | **接受** |
| `..` 穿越 | **接受** |
| 根目录限制 | **缺失** |
| 目标位置限制 | **缺失**（`tooth_name` 进入 `dest_dir`） |
| 符号链接 | **跟随**（`copy2` 读链接目标） |

**这是 P0：结果不是「读到不该读的」，而是「把任意文件复制到可控位置」。**

### P-3 · `download-all-to-desktop`（`app.py:1280-1308`）

```python
sample_name = request.form.get("sample_name", "")
if not sample_name: return 400
sample_dir = os.path.join(OUTPUT_DIR, sample_name)   # 可穿越
if not os.path.isdir(sample_dir): return 404         # ← 只要是个目录就通过
dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)   # 目标也可穿越
os.makedirs(dest_dir, exist_ok=True)
for fname in os.listdir(sample_dir):
    if fname.endswith(".stl"):
        shutil.copy2(...)
```

**比 P-2 更严重的原因**：
1. 不需要知道具体文件名
2. `os.listdir` **枚举整个目录**
3. `sample_name` 同时进入目标路径 → **可在任意位置建目录并写入**

**M1.1 只发现了 P-2，漏了 P-3。** 两者是同一模式的两次复制粘贴。

### P-4 · `_resolve_input`（`skills/base.py:119-122`）

```python
def _resolve_input(self, ctx: SkillContext, raw: str | Path) -> Path:
    """把输入路径解析为绝对路径（相对路径基于项目根）。"""
    p = Path(raw)
    return p if p.is_absolute() else (ctx.root_dir / p)
```

| 检查项 | 结果 |
|---|---|
| 绝对路径 | **直接返回（完全放行）** |
| 相对路径 | 拼接后**不 `resolve`、不检查 `..`** |
| `..` 穿越 | **接受**（`root_dir/../../etc/x` 原样返回） |
| 符号链接 | 不检查 |
| 根目录限制 | **缺失** |

**比 M1.1 描述的更严重**：M1.1 只提「绝对路径直接放行」。实际连相对路径的 `..` 也没有拦截，因为**根本没有 `resolve()`**。

**后果取决于下游**：`_resolve_input` 返回的 `Path` 会被传给 `ctx.registry.call(tool, {"input_path": str(p)})`，然后进入 P-1 的 `_validate_input_path` —— **P-1 也不检查边界，所以两处叠加 = 全程无边界**。

### P-5 · V5 上传目录（`v5_agent_api.py:243-252`）

```python
upload_dir = os.path.join(
    root, "data", "processed", "v5_uploads",
    "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in session_id) or "session")
```

**过滤允许 `.`**，因此：

| `session_id` | 过滤后 | `os.path.join` 结果 | 实际上跳 |
|---|---|---|---|
| `abc` | `abc` | `.../v5_uploads/abc` | 0 |
| `..` | `..` | `.../v5_uploads/..` | **1 级 → `data/processed/`** |
| `.` | `.` | `.../v5_uploads/.` | 0 |
| `a..b` | `a..b` | `.../v5_uploads/a..b` | 0（是普通目录名） |

**`/` 被替换为 `_`，所以最多上跳一级，无法逃出 `root`。**

**判定**：`P2`。不是任意写入，但破坏「上传文件必须在 session 隔离目录内」的约定，且会让不同 session 的文件混到 `data/processed/`。

**同文件对比**：`app.py:277` 用的是 `secure_filename(session_id)`，**正确**。同一个项目里，V4 用 `secure_filename`，V5 手写过滤且漏了 `.` —— 又一处「重复实现导致的不一致」。

---

## 3. 全仓路径构造点扫描

`grep -rn "os.path.join\|Path(" src/ scripts/` 的结果中，**接收外部字符串**的共 17 处。按风险排序：

| # | 位置 | 外部输入来源 | 边界 | 写/读 | 严重度 |
|---|---|---|---|---|---|
| 1 | `app.py:1267` | form `sample_name`+`tooth_name` | **无** | 复制 | **P0** |
| 2 | `app.py:1291/1296` | form `sample_name` | **无** | 复制+建目录 | **P0** |
| 3 | `project_tools.py:232` | 工具参数 `input_path` | **无** | 读 | **P1** |
| 4 | `skills/base.py:121` | Skill 参数 `input_path` | **无** | 读 | **P1** |
| 5 | `v5_agent_api.py:243` | form `session_id` | 部分（`.`） | 写 | P2 |
| 6 | `app.py:277` | form `session_id` | `secure_filename` | 写 | 低 |
| 7 | `context/upload.py:80` | 无（uuid） | — | 写 | 低 |
| 8 | `project_tools.py:213` | 工具参数 `sample_id` | regex+相对 | 读 | 低 |
| 9 | `v5_agent_api.py:111-120` | `file_ids[]` | 查 `FileStore` | 读 | 低 |
| 10 | `app.py:458` | `file_id` | 查 `FileStore` | 读 | 低 |
| 11 | `app.py:1039` | 上传文件名经 `basename` | — | 写临时 | 低 |
| 12 | `app.py:1240` | URL `path:filepath` | `send_from_directory` | 读 | 低 |
| 13 | `mcp_server/server.py:96` | MCP `path` | `guard` | 读 | 低 |
| 14 | `mcp_server/server.py:173` | MCP `sample_id` | 手动检查 `/` 与 `.` | 读 | 低 |
| 15 | `unified.py` 参数适配 | 工具参数 | 透传给下游 | — | 见上游 |
| 16 | `app.py:996` `/api/teeth/<sample_name>` | URL | **待核验**（未读全文） | 读 | 待定 |
| 17 | `app.py:572` `/api/qc/<sample_id>` | URL | **待核验** | 读 | 待定 |

**第 16、17 项标注为待定**，因为本轮未读取这两个函数的完整实现。**必须在 D04 中列为待验证，不能默认安全。**

---

## 4. 上传验证现状（对照 M1.2 §4.2 A.4）

| 检查项 | 现状 | 证据 |
|---|---|---|
| 字节大小上限 | **有**，200 MB | `app.py:50` `MAX_CONTENT_LENGTH` |
| 面片数上限 | **无** | 无任何 `len(faces) > N` 检查 |
| 包围盒/尺度检查 | **无**（上传时） | 只在 `check_mesh` 工具里做，非强制 |
| 空文件 | V4 有（`upload.py:95`）；V5 **无** | `v5_agent_api.py:254` 只 `getsize` 存库 |
| 损坏文件 | **无**（落盘即登记） | — |
| 后缀白名单 | 有（`.obj/.stl/.ply`） | 多处 |
| `not_validated` 状态 | **存在且是默认值** | `v5_agent_api.py:261` 硬编码 |

**关键**：`v5_agent_api.py:261-262` 把 `validation_status` 硬编码为 `"not_validated"`，`validation_detail` 写「上传登记成功；网格校验待分割/检查工具执行」。

**这意味着 V5 的上传**在登记时**从未验证过网格**。200 MB 的恶意 STL（数千万零面积三角面）可以：
1. 通过后缀检查
2. 通过大小检查（< 200 MB）
3. 落盘
4. 在后续 `run_segmentation` 或 `check_mesh` 时**耗尽内存/CPU**

**这是 M1.2 §4.2 A.4「上传超大网格导致的资源耗尽」的实证。**

---

## 5. 修复方向（设计层，不在本阶段实施）

**唯一可行方向：单一入口，不做局部补丁。**

```
外部字符串 → PathPolicy.resolve(kind, value) → Path
              ├─ kind="sample_id"  → regex + is_relative_to(output_root)
              ├─ kind="input_file" → guard 风格 + 后缀白名单 + 根边界
              ├─ kind="upload_name"→ basename + secure_filename
              └─ kind="dest"       → 必须在白名单目录内
```

**四项硬约束**：

1. **`PathPolicy` 的根必须由 `root_dir` 推导，不允许字面量**。`guard.py` 的 `ALLOWED_DIRS` 是模块级常量，这是它不能直接复用的原因。
2. **必须用 `Path.resolve()` 后的 `relative_to()`，不能用字符串 `startswith`**。`startswith` 对 `output` 与 `output_evil` 无法区分。
3. **目标路径与源路径必须分别校验**。P-2/P-3 的漏洞本质是「同一个输入同时进入源和目的」。
4. **`not_validated` 必须从代码消失**。M1 已定此约束，本轮确认该字符串确实存在于 `v5_agent_api.py:261`。

**覆盖点清单（实施时逐项打勾）**：

- [ ] `project_tools.py:232` `_validate_input_path`
- [ ] `skills/base.py:121` `_resolve_input`
- [ ] `app.py:1261/1262` `download-to-desktop`
- [ ] `app.py:1287` `download-all-to-desktop`
- [ ] `v5_agent_api.py:243` 上传目录
- [ ] `app.py:996` `/api/teeth/<sample_name>`（待核验）
- [ ] `app.py:572` `/api/qc/<sample_id>`（待核验）
- [ ] `mcp_server/server.py:173`（改用统一策略）

---

## 6. 未验证项

| # | 项 | 状态 |
|---|---|---|
| 1 | `app.py:996` `/api/teeth/<sample_name>` 是否有边界 | `NOT_VERIFIED` |
| 2 | `app.py:572` `/api/qc/<sample_id>` 是否有边界 | `NOT_VERIFIED` |
| 3 | `scripts/vlm_service.py` 的 Handler 是否接收文件路径 | `NOT_VERIFIED` |
| 4 | Flask 的 `<path:filepath>` 在 Windows 上对 `..\..\` 的处理 | `STATICALLY_INFERRED`（`send_from_directory` 用 `safe_join`，应安全，但未实测） |
| 5 | 符号链接在 Windows 上的实际生效情况（需管理员权限创建） | `NOT_VERIFIED` |

**第 1、2 项必须在 D04 中保持为「待验证漏洞」而不是「无漏洞」** —— M1.1 的教训正是把「没查」当成了「没问题」。

---

## 7. 一句话结论

**仓库里已经有四个正确的路径安全实现和五个错误的实现，它们分布在不同的文件里，由一个共同的缺失串联起来：没有一个所有入口都必须经过的函数。**
