# M1.2 D06 · V4 下载端点修复设计

**文档编号：** V5-M1.2-D06
**所属工作包：** WP-B
**授权依据：** 用户已批准「M1.1-N02：修复 V4 下载接口漏洞——最小范围安全修复」
**本文件性质：** **设计，不是实施**。M1.2 禁止修改任何源码。
**目标接口：** `POST /api/download-to-desktop`、`POST /api/download-all-to-desktop`

---

## 0. 设计前提（全部已核验）

| # | 前提 | 值 | 证据 |
|---|---|---|---|
| 1 | 唯一调用方 | V4 前端 `teeth_viewer_web.html:4027`、`:4053` | `CODE_CONFIRMED` |
| 2 | 无后端内部调用 | 是 | `grep` 零命中 |
| 3 | 源根 | `<ROOT>/output`（`utils/paths.py:62`） | `CODE_CONFIRMED` |
| 4 | 目标根 | `~/Desktop/牙齿分割结果`（`app.py:1243-1250`） | `CODE_CONFIRMED` |
| 5 | `sample_name` 可用字符 | **含中文，不含分隔符** | `predictor.py:1711/224`，见 D05 §5.3 |
| 6 | `tooth_name` 形态 | `tooth_<FDI>.stl`，纯后端生成 | `predictor.py:525` |
| 7 | 无认证 | 全文件零认证 | `CODE_CONFIRMED` |
| 8 | 绑定 | `0.0.0.0`（`run.py:200`、`app.py:1339`），`debug=False` | `CODE_CONFIRMED` |

**第 5 项是设计的关键约束**：不能用 ASCII 白名单，否则中文文件名的用户会失去下载功能。

---

## 1. 方案选择

### 1.1 三个候选

| 方案 | 做法 | 优点 | 致命问题 |
|---|---|---|---|
| **A 字符白名单** | `^[A-Za-z0-9._-]+$` | 实现最简单 | **误伤中文文件名**（D05 §5.3 已证 `sample_name` 含中文） |
| **B 真实路径边界** | `resolve()` + `relative_to()` | 不误伤任何合法输入 | 无 |
| **C 数据库查表** | 只允许 `FileStore`/`Artifact` 里登记过的名字 | 最严格 | V4 产物未全部登记，会**大面积误伤历史产物** |

**选定 B。**

**理由**：A 违反 M1.2 §5.4「不能通过关闭下载功能来规避漏洞」；C 需要先完成 WP-E 的产物登记，属于跨阶段依赖，会让这条 P0 修复被阻塞数周。

**B 的正确性**：安全问题不是「名字里有奇怪字符」，而是「解析后的位置不在允许目录内」。直接检查后者，就同时覆盖了 `..`、绝对路径、盘符、UNC、符号链接——**因为这些最终都表现为「解析后不在根下」**。

### 1.2 必须避免的做法

| 反模式 | 为什么错 |
|---|---|
| `str(path).startswith(str(root))` | `output` 与 `output_evil` 无法区分 |
| `if ".." in name: reject` | 会误伤 `a..b.stl` 这类合法名；且 `..` 可以被编码绕过 |
| `os.path.abspath()` 而不 `resolve()` | 不解析符号链接 |
| 只校验源、不校验目标 | 目标路径同样可控（`:1272`/`:1274`） |

---

## 2. 设计：单一校验函数

### 2.1 函数定义（新增，约 16 行）

```python
def _safe_join(root: Path, *parts: str) -> Path | None:
    """把用户提供的若干名字拼到 root 下，并校验解析后的真实位置。

    返回 None 表示越界。root 本身会被 resolve()，因此 root 是符号链接也安全。
    """
    root_real = root.resolve()
    for part in parts:
        if not part:                       # 空串
            return None
        if "/" in part or "\\" in part:    # 分隔符（含 Windows 的 /）
            return None
        if "\x00" in part:                 # NUL 截断
            return None
        if part in (".", ".."):            # 纯相对段
            return None
    candidate = root_real.joinpath(*parts).resolve()   # ← 解析符号链接
    try:
        candidate.relative_to(root_real)               # ← 真实边界，不是字符串前缀
    except ValueError:
        return None
    return candidate
```

### 2.2 为什么这四类检查都要有

| 检查 | 拦截什么 | 若无此检查 |
|---|---|---|
| `not part` | 空串 | `root/""` = `root`，后续 `isdir` 可能通过 |
| `"/" in part or "\\" in part` | 显式分隔符 | `resolve()` 也能处理，但**错误信息会变成「越界」而非「非法名字」**，前端无法区分。早期拒绝让语义更准 |
| `"\x00" in part` | NUL 截断 | Windows API 在 NUL 处截断，`resolve()` 行为未定义 |
| `part in (".", "..")` | 纯相对段 | `resolve()` 会跳到父目录，边界检查会拒——但同样是「语义不准」 |
| `relative_to(root_real)` | **`..`、绝对路径、盘符、UNC、符号链接** | **全部漏掉** |

**关键**：前四项是「语义精确性」，第五项才是「安全性」。**只做前四项是不安全的**，因为 `..` 可以出现在 `parts` 的中间段（如果未来有人改成多段拼接）。

### 2.3 一个必须注意的细节

`root_real = root.resolve()` —— **对 root 本身也要 resolve**。

如果 `<ROOT>/output` 是符号链接（例如运维把大容量盘挂到 `output`），`root` 与 `root_real` 不同，`candidate.relative_to(root)` 会失败而 `relative_to(root_real)` 成功。**必须用 `root_real` 做基准**。

---

## 3. 设计：单文件版本改造

### 3.1 现有代码（`app.py:1254-1277`）

```python
def download_to_desktop():
    sample_name = request.form.get("sample_name", "")
    tooth_name = request.form.get("tooth_name", "")
    if not sample_name or not tooth_name:
        return jsonify({"code": 1, "msg": "缺少参数"}), 400

    src_path = os.path.join(OUTPUT_DIR, sample_name, tooth_name)     # ← 漏洞 1
    if not os.path.exists(src_path):
        return jsonify({"code": 1, "msg": f"文件不存在: {tooth_name}"}), 404

    desktop = _get_desktop_path()
    dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)     # ← 漏洞 2
    os.makedirs(dest_dir, exist_ok=True)                            # ← 漏洞 3
    dest_path = os.path.join(dest_dir, tooth_name)                   # ← 漏洞 4
    shutil.copy2(src_path, dest_path)                               # ← 漏洞 5
    return jsonify({"code": 0, "msg": f"已保存到桌面: 牙齿分割结果/{sample_name}/{tooth_name}"})
```

### 3.2 改造后（伪代码，等价于目标实现）

```python
def download_to_desktop():
    sample_name = (request.form.get("sample_name") or "").strip()
    tooth_name = (request.form.get("tooth_name") or "").strip()
    if not sample_name or not tooth_name:
        return jsonify({"code": 1, "msg": "缺少参数"}), 400        # 保留原响应

    out_root = Path(OUTPUT_DIR)
    src_path = _safe_join(out_root, sample_name, tooth_name)
    if src_path is None:
        return jsonify({"code": 1, "msg": "非法的文件名或路径"}), 403   # 新增
    if not src_path.is_file():
        return jsonify({"code": 1, "msg": f"文件不存在: {tooth_name}"}), 404  # 保留

    desktop_root = Path(_get_desktop_path())
    dest_dir = _safe_join(desktop_root, "牙齿分割结果", sample_name)
    if dest_dir is None:
        return jsonify({"code": 1, "msg": "非法的目标路径"}), 403
    dest_path = _safe_join(dest_dir, tooth_name)
    if dest_path is None:
        return jsonify({"code": 1, "msg": "非法的目标文件名"}), 403

    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dest_path)
    except OSError as exc:
        return jsonify({"code": 1, "msg": f"保存失败: {exc.strerror or exc}"}), 500

    return jsonify({"code": 0, "msg": f"已保存到桌面: 牙齿分割结果/{sample_name}/{tooth_name}"})
```

### 3.3 逐项对照 M1.2 §5.3 的十项要求

| # | 要求 | 本设计如何满足 |
|---|---|---|
| 1 | 输入名称白名单 | 不用字符白名单（会误伤中文）。改用**结构性拒绝**：空串 / 分隔符 / NUL / 纯相对段 |
| 2 | 文件名与路径分离 | `_safe_join` 接收「名字段」列表，**不接受完整路径**；调用方不得传含 `/` 的值 |
| 3 | 规范化后的路径边界检查 | `resolve()` 后 `relative_to(root_real)` |
| 4 | 源文件位于允许的产物根 | `_safe_join(out_root, ...)`，`out_root = Path(OUTPUT_DIR)` |
| 5 | 目标文件位于允许的目标目录 | `_safe_join(desktop_root, "牙齿分割结果", ...)` |
| 6 | 符号链接与目录替换 | `resolve()` 解析链接 → 目标若在根外则 `relative_to` 失败。目录替换同理（`resolve` 后路径不同） |
| 7 | 非法路径直接拒绝 | 返回 403 + `{"code":1}`，不进入任何文件操作 |
| 8 | 文件不存在明确错误 | `src_path.is_file()` → 404，保留原文案 |
| 9 | 目标文件覆盖策略 | **保持覆盖**（`copy2` 默认行为），与 V4 现状一致。理由：改名会让用户重复下载产生堆积 |
| 10 | 复制失败清理 | `try/except OSError` → 500 + 明确文案。**不删除已建的空目录**（`makedirs` 创建的目录无害，删除反而可能与并发请求冲突） |

### 3.4 响应契约变化

| 情形 | 修改前 | 修改后 | 是否破坏兼容 |
|---|---|---|---|
| 成功 | `200 {"code":0,"msg":"..."}` | 同 | 否 |
| 缺参数 | `400 {"code":1,"msg":"缺少参数"}` | 同 | 否 |
| 文件不存在 | `404 {"code":1,"msg":"文件不存在: x"}` | 同 | 否 |
| **非法路径** | **`404` 或 `500`（取决于 `exists` 结果）** | **`403 {"code":1,"msg":"非法的..."}`** | **是（新增状态码）** |
| **复制失败** | **`500` + Flask 默认页** | **`500 {"code":1,"msg":"保存失败: ..."}`** | 是（响应体变 JSON） |

**前端兼容性**：前端只判断 `data.code === 0`（`teeth_viewer:4031`），然后 `showToast(data.msg)`。**403 与 500 都不影响前端逻辑**，且 `data.msg` 会被正常显示。

**结论：无需修改前端。**

---

## 4. 设计：批量版本改造

### 4.1 关键差异

批量版本多一层风险：`os.listdir` 返回的名字**本身可信**（来自文件系统），但**目录**可控。此外如果目录里有符号链接文件，`copy2` 会跟随。

### 4.2 改造后（伪代码）

```python
def download_all_to_desktop():
    sample_name = (request.form.get("sample_name") or "").strip()
    if not sample_name:
        return jsonify({"code": 1, "msg": "缺少 sample_name"}), 400

    out_root = Path(OUTPUT_DIR)
    sample_dir = _safe_join(out_root, sample_name)
    if sample_dir is None:
        return jsonify({"code": 1, "msg": "非法的样本名"}), 403
    if not sample_dir.is_dir():
        return jsonify({"code": 1, "msg": f"样本不存在: {sample_name}"}), 404

    desktop_root = Path(_get_desktop_path())
    dest_dir = _safe_join(desktop_root, "牙齿分割结果", sample_name)
    if dest_dir is None:
        return jsonify({"code": 1, "msg": "非法的目标路径"}), 403

    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return jsonify({"code": 1, "msg": f"创建目录失败: {exc.strerror or exc}"}), 500

    count = 0
    try:
        for entry in sample_dir.iterdir():
            if not entry.name.endswith(".stl"):
                continue
            src = _safe_join(sample_dir, entry.name)      # ← 逐个再校验（防符号链接）
            if src is None or not src.is_file():
                continue
            dest = _safe_join(dest_dir, entry.name)
            if dest is None:
                continue
            shutil.copy2(src, dest)
            count += 1
    except OSError as exc:
        return jsonify({"code": 1,
                        "msg": f"部分文件保存失败（已保存 {count} 个）: {exc.strerror or exc}"}), 500

    return jsonify({"code": 0,
                    "msg": f"已保存 {count} 个文件到桌面: 牙齿分割结果/{sample_name}/"})
```

### 4.3 三个设计决策的理由

| 决策 | 理由 |
|---|---|
| `sample_dir.iterdir()` 替代 `os.listdir` | 返回 `Path` 对象，避免再次字符串拼接 |
| **循环内对每个文件再调 `_safe_join`** | 防御「目录内放了符号链接指向外部」。`entry.name` 虽来自文件系统，但该文件可能是链接 |
| 跳过而非中止 | 一个坏文件不应让整批失败。但如果**全部**被跳过，`count=0`，仍返回 `code:0` —— **这是缺陷**，应在实施时改为「`count==0` 时返回 `code:1`」 |

**最后一行是 D06 自我审查发现的问题**，记录在此以便实施时修正。

---

## 5. 修改范围（最小化声明）

| 文件 | 变更 | 行数估计 |
|---|---|---|
| `src/server/app.py` | **新增 `from pathlib import Path`**（当前不存在，且全文件零处使用 `Path(`） | **+1（文件头）** |
| `src/server/app.py` | 新增 `_safe_join`（1 个函数） | +16 |
| `src/server/app.py` | 改 `download_to_desktop` 函数体 | 改 ~12 行 |
| `src/server/app.py` | 改 `download_all_to_desktop` 函数体 | 改 ~20 行 |

**`Path` import 是必须显式声明的「文件头改动」**。已核验：

```
$ grep -n "from pathlib" src/server/app.py
（零命中）
$ grep -c "Path(" src/server/app.py
0
```

`app.py` 全文件用 `os.path`，从未引入 `pathlib`。这意味着本修复是**在该文件第一次引入 `pathlib`**，必须在任务书的「修改范围」里写明，否则实施者会以为「只是改函数体」。

**另一项已核验的事实**：

```
$ grep -n "errorhandler" src/server/app.py
（零命中）
```

**`app.py` 没有注册任何 `errorhandler`。** 因此未捕获的异常会返回 Flask 默认 500 页面（**HTML**，不是 JSON）。前端 `fetch(...).then(r => r.json())` 会抛 `SyntaxError`，`catch` 里显示 `保存失败: Unexpected token '<'`——**用户看到的是乱码级错误**。

**这使 D06 §3.2 的 `try/except OSError` 成为必需项，而不是可选项。**

**禁止修改**：

- ❌ 路由路径与方法
- ❌ 响应字段名（`code` / `msg`）
- ❌ `_get_desktop_path()` 的行为
- ❌ `OUTPUT_DIR` 的定义
- ❌ 其他 22 条路由
- ❌ `src/inference/predictor.py`
- ❌ `src/ui/teeth_viewer_web.html`
- ❌ 任何 V5 文件

**核验项**：`app.py` 是否已 import `Path`。`grep -n "from pathlib" app.py` —— 若没有，需新增一行 import。**这属于「文件头改动」，必须在任务书中显式声明。**

---

## 6. 残余风险（修复后仍然存在）

| # | 风险 | 说明 | 处置 |
|---|---|---|---|
| R-1 | **仍无认证** | 修复只防「越界」，不防「未授权访问」。任何能访问 8000 端口的人仍可把**合法产物**下载到服务器桌面 | `ACCEPTED_RISK`，需独立立项做认证 |
| R-2 | **写入服务器本机桌面** | 这个接口的语义本身就是「写到服务器桌面」，不是「下载到用户浏览器」。在网络部署下没有意义 | 记为产品缺陷（M1 WP-B §7.2 已提），不属于安全修复范围 |
| R-3 | **无速率限制** | 可被反复调用造成磁盘填充 | 不在本次范围 |
| R-4 | `_get_desktop_path` 硬编码 | 桌面被重定向时行为不符预期 | 不在本次范围 |

**R-1 必须写进最终报告**：修复后这条 P0 降级为 P2（需本机/内网权限 + 只能操作合法产物），**不是 CLOSED**。

---

## 7. 与「V4 冻结」原则的关系

用户已批准 `M1.1-N02`：允许对 `POST /api/download-to-desktop` 做最小范围安全修复。

**本设计对该批准的解释**：

| 边界 | 本设计的处理 |
|---|---|
| 批准范围是「下载接口漏洞」 | 包含单文件与批量**两个**同类接口。理由：它们是同一模式的两次复制粘贴，只修一个等于没修 |
| 「最小范围」 | 净增 1 个函数 + 改 2 个函数体，**不动路由、不动响应契约、不动前端** |
| 「不得重构 app.py」 | 不重排文件结构，不提取其他公共函数，不改其他路由 |

**若用户认为「批量版本超出批准范围」**，则本设计降级为「只修单文件版本」，并**必须在风险表中标注：批量版本仍为 P0**。这是一个需要用户裁定的点，列入 D18。

---

## 8. 实施前置条件

| # | 条件 | 状态 |
|---|---|---|
| 1 | 隔离环境就绪（D20） | 未就绪 |
| 2 | `app.py` 是否已 import `Path` | **已核验：没有，需新增一行** |
| 3 | 前端兼容性确认 | **已核验**，无需改前端 |
| 4 | 生产四文件哈希基线 | 已有（`f8d6fd29` / `c223d521` / `46805f36` / `38ea2509`） |
| 5 | 回滚方案 | 单文件改动，`git checkout -- src/server/app.py` 即可 |
| 6 | `errorhandler` 缺失 | **已核验：无**，因此必须显式 `try/except` |

---

## 9. 一句话结论

**修复不需要白名单、不需要数据库、不需要改前端——只需要一个 16 行的函数，把「拼接后假设安全」换成「解析后验证边界」。**
