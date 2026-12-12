# M1.2 D05 · V4 下载端点安全复核

**文档编号：** V5-M1.2-D05
**所属工作包：** WP-B
**基线：** `main@83c28979`
**目标接口：** `POST /api/download-to-desktop`、`POST /api/download-all-to-desktop`
**证据等级：** 全部 `CODE_CONFIRMED`（含前端调用方）

---

## 1. 目标接口的真实注册

| 路由 | 装饰器行号 | 函数 | 行号范围 |
|---|---|---|---|
| `POST /api/download-to-desktop` | `app.py:1253` | `download_to_desktop()` | `:1254-1277` |
| `POST /api/download-all-to-desktop` | `app.py:1280` | `download_all_to_desktop()` | `:1281-1308` |

**M1.2 计划书 §5.1 只列了第一个。实测存在第二个，且同一模式。**

---

## 2. 参数来源与全部上游

### 2.1 单文件版本

```python
# app.py:1261-1277
sample_name = request.form.get("sample_name", "")     # ← 无任何校验
tooth_name  = request.form.get("tooth_name", "")      # ← 无任何校验

if not sample_name or not tooth_name:
    return jsonify({"code": 1, "msg": "缺少参数"}), 400   # ← 唯一检查：非空

src_path = os.path.join(OUTPUT_DIR, sample_name, tooth_name)
if not os.path.exists(src_path):                      # ← 第二次检查：存在
    return jsonify({"code": 1, "msg": f"文件不存在: {tooth_name}"}), 404

desktop = _get_desktop_path()
dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)   # ← 目标也拼 sample_name
os.makedirs(dest_dir, exist_ok=True)                  # ← 任意建目录
dest_path = os.path.join(dest_dir, tooth_name)         # ← tooth_name 再次拼入

shutil.copy2(src_path, dest_path)                     # ← 复制
```

**三处路径拼接全部使用未校验外部输入。**

### 2.2 批量版本

```python
# app.py:1287-1303
sample_name = request.form.get("sample_name", "")
if not sample_name: return 400

sample_dir = os.path.join(OUTPUT_DIR, sample_name)
if not os.path.isdir(sample_dir): return 404          # ← 只要求「是目录」

desktop = _get_desktop_path()
dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)   # ← 目标也拼
os.makedirs(dest_dir, exist_ok=True)

for fname in os.listdir(sample_dir):                  # ← 枚举整个目录
    if fname.endswith(".stl"):
        shutil.copy2(os.path.join(sample_dir, fname),
                     os.path.join(dest_dir, fname))
```

**没有 `tooth_name`，因此攻击面更大**：任意目录下的全部 `.stl` 都会被复制。

### 2.3 上游：只有前端，无其他调用方

```
$ grep -rn "download-to-desktop\|download-all-to-desktop" src/ui/
src/ui/teeth_viewer_web.html:4027:  fetch('/api/download-to-desktop', {
src/ui/teeth_viewer_web.html:4053:  fetch('/api/download-all-to-desktop', {
```

**只有 V4 前端调用，无后端内部调用，无其他脚本调用。**

这意味着**修改这两个接口的契约，影响面只有一处前端**——这是「最小修改范围」可行的关键前提。

---

## 3. 桌面目录如何确定

```python
# app.py:1243-1250
def _get_desktop_path():
    if platform.system() == "Windows":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    elif platform.system() == "Darwin":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    else:
        return os.path.join(os.path.expanduser("~"), "桌面")
```

**事实**：
- 硬编码 `~/Desktop` 或 `~/桌面`，**不读取系统真实桌面路径**（未使用 `SHGetKnownFolderPath` / `$XDG_DESKTOP_DIR`）
- 如果用户把桌面重定向到 `D:\Desktop`，该函数仍返回 `C:\Users\<name>\Desktop`
- 不会抛异常；若目录不存在，`os.makedirs` 会创建

**对修复设计的影响**：目标根目录是 `os.path.expanduser("~")/Desktop`。修复时**不应改变这个行为**（属于 V4 业务语义），只应在其下做边界。

---

## 4. 输出根目录

```python
# src/utils/paths.py:62
OUTPUT_DIR = os.path.join(ROOT_DIR, "output")
```

`ROOT_DIR` 由同文件推导（项目根）。因此：

- 源根 = `<项目根>/output`
- 目标根 = `<用户主目录>/Desktop/牙齿分割结果`

**这两个根都必须在修复中被显式使用，且不允许被外部输入改写。**

---

## 5. 正常业务输入的兼容性分析

这是「不能靠关闭功能来规避漏洞」的判定依据。

### 5.1 `sample_name` 的真实取值

| 来源 | 代码 | 值形态 |
|---|---|---|
| 前端赋值 | `teeth_viewer_web.html:4024` `formData.append('sample_name', currentSampleName)` | 变量 |
| `currentSampleName` 赋值 | `:3130-3132` `if (data.sample_name) { currentSampleName = ... }` | 来自 `/segment` 响应 |

**`/segment` 响应中的 `sample_name` 由后端生成**，代码在 `app.py:800-830` 区间（本次未逐行读取，但形态由 `output/` 实测目录名确定）：

```
实测 output/ 下真实目录名示例：
00OMSZGW_v431_20261105_085804
```

**形态**：`<上传文件 basename>_v431_<YYYYMMDD>_<HHMMSS>`

### 5.2 `tooth_name` 的真实取值

| 来源 | 代码 |
|---|---|
| 前端赋值 | `:4022` `formData.append('tooth_name', item.name)` |
| `item` 来源 | `serverTeethData[currentServerToothIndex]` |
| `serverTeethData` 来源 | `/api/teeth/<sample_name>` 响应 |
| 响应中的 `name` | `app.py:1014` `{"name": fname.replace(".glb", ".stl")}` |

**形态**：`tooth_<FDI>.stl`（如 `tooth_31.stl`）

### 5.3 兼容性结论（已核验，非推测）

**`sample_name` 的真实生成链**（本轮补查，`CODE_CONFIRMED`）：

```
/segment                                    app.py:798
  upload_name = os.path.basename(file.filename)     ← 只剥路径，不做 secure_filename
  → predict_single(base_name=upload_name)           app.py:812
       → output_dir = os.path.join(
             OUTPUT_DIR,
             output_sample_name(file_path, jaw_type, base_name))   predictor.py:1711-1712
            → base_name_of(base_name or path_or_name)              predictor.py:224
                 = splitext(basename(...))[0]
                   然后 replace(".obj"/".stl"/".ply"/"_lower"/"_upper", "")
            → jaw_type == "upper" 时追加 "_upper"                  predictor.py:225-226
```

**结论**：

| 事实 | 值 |
|---|---|
| 是否含 `_v431_<timestamp>` | **否**。该后缀只在 `planner.py:114`（V3 规划管道）生成 |
| 是否经过 `secure_filename` | **否**，只经过 `os.path.basename` |
| 可能包含的字符 | 中文、空格、括号、点、连字符、下划线、数字、字母 |
| 可能包含 `/` 或 `\` | **否**（`basename` 已剥离） |
| 可能等于 `..` | **否**（`splitext("..")[0]` = `"."`，且 basename 后无分隔符） |
| 可能含 `..` 子串 | **是**（如上传文件名为 `a..b.stl`） |

**这否决了 D06 草案中的「ASCII 白名单」方案。** 使用 `^[A-Za-z0-9][A-Za-z0-9._-]*$` 会让所有中文文件名的下载功能失效——这正是 M1.2 §5.4 禁止的「通过关闭功能来规避漏洞」。

**`tooth_name` 的真实生成链**：

```
predictor.export_tooth                     predictor.py:511-526
  stl_path = os.path.join(output_dir, f"{name}.stl")   ← name 由 FDI 生成
→ /api/teeth 响应 name = fname.replace(".glb", ".stl")  app.py:1014
→ 前端 formData.append('tooth_name', item.name)        teeth_viewer:4022
```

**形态**：`tooth_<FDI>.stl`，**完全由后端生成，不含用户输入**。可安全使用严格白名单。

---

## 6. 逐项事实核实（对照 M1.2 §5.2）

| # | 要求核实的事实 | 结果 | 证据 |
|---|---|---|---|
| 1 | 路由真实注册位置 | `app.py:1253`、`:1280` | `CODE_CONFIRMED` |
| 2 | `sample_name` / `tooth_name` 来源 | `request.form`，无其他来源 | `CODE_CONFIRMED` |
| 3 | 是否存在其他校验 | **仅非空 + 存在性**，无格式/边界校验 | `CODE_CONFIRMED` |
| 4 | `os.path.join` 后如何使用 | ① 源路径传给 `os.path.exists` / `shutil.copy2`；② 目标目录传给 `os.makedirs`；③ 目标文件传给 `shutil.copy2` | `CODE_CONFIRMED` |
| 5 | 文件复制的实际源和目标 | 源 `<ROOT>/output/<sample_name>/<tooth_name>`；目标 `~/Desktop/牙齿分割结果/<sample_name>/<tooth_name>` | `CODE_CONFIRMED` |
| 6 | 桌面目录如何确定 | `_get_desktop_path()` 硬编码 `~/Desktop`（Linux 为 `~/桌面`） | `CODE_CONFIRMED` |
| 7 | 是否允许访问符号链接 | **允许**。`os.path.exists` 跟随链接；`shutil.copy2` 读链接目标 | `CODE_CONFIRMED` |
| 8 | 异常是否被正确处理 | **否**。无 `try/except`。`copy2` 抛异常时 Flask 返回 500 并附完整 traceback（`debug=False` 时返回通用 500 页，但 `app.py` 未注册 errorhandler，实际行为 `NOT_VERIFIED`） | 部分 |
| 9 | 正常 V4 用户依赖的请求格式 | `multipart/form-data`，字段 `sample_name` + `tooth_name` | `CODE_CONFIRMED`（前端） |

---

## 7. 漏洞的精确形状

### 7.1 单文件版本

| 攻击输入 | 源路径 | 目标路径 | 结果 |
|---|---|---|---|
| `sample_name=..`, `tooth_name=..\..\x.stl` | `<ROOT>/output/../../x.stl` = `<ROOT>/x.stl` | `~/Desktop/牙齿分割结果/../../x.stl` = `~/x.stl` | **任意读 + 任意写** |
| `sample_name=<绝对路径>` | `os.path.join` 遇绝对路径**丢弃前缀** → 直接是该绝对路径 | 同上 | **任意读 + 任意写** |

**`os.path.join` 的行为是漏洞放大器**：`os.path.join("D:/a", "C:/Windows/x")` → `"C:/Windows/x"`（Windows 上第二个参数含盘符时丢弃第一个）。

### 7.2 批量版本

| 攻击输入 | 结果 |
|---|---|
| `sample_name=../../../某目录` | 枚举该目录全部 `.stl`，复制到 `~/桌面/牙齿分割结果/../../../某目录/` |

**批量版本不需要知道文件名**，因此即使修复了单文件版本，批量版本仍然是完整 P0。

### 7.3 可利用性判定

| 环节 | 判定 | 依据 |
|---|---|---|
| 无认证可达 | **是** | `app.py` 全文件零认证；`host="0.0.0.0"`（`run.py:200`、`app.py:1339`） |
| 参数可控制 | **是** | `request.form.get`，无过滤 |
| 路径可穿越 | **是** | `os.path.join` 不防穿越；`isdir`/`exists` 对 `..` 后的合法路径返回 True |
| 可写任意位置 | **是** | `makedirs` + `copy2` |
| 实际复现 | **否** | 本阶段禁止发送攻击请求 |

**综合判定**：`STATICALLY_INFERRED` 的 P0。**代码结构已完全支持利用，未验证的只是 Windows 上 `..\` 与 `/` 混合的具体归一化行为**（`os.path.join` 在 Windows 上接受 `/` 作为分隔符，因此 `../../x` 同样有效）。

---

## 8. 与 M1.1 结论的差异

| 项 | M1.1 | M1.2 |
|---|---|---|
| 发现数量 | 1 个（`F-8`，单文件版） | **2 个**（单文件 + 批量） |
| 对 `tooth_name` 的判断 | 提到「`tooth_name` 无校验」 | 确认它**同时进入目标路径**（`:1274`），这是 M1.1 未提的 |
| 对 `os.path.join` 的判断 | 说「不防穿越」 | 补充：**绝对路径会丢弃前缀**，这是更强的利用方式 |
| 修复范围 | 未定 | 必须**两个一起修**，否则批量版仍是 P0 |

---

## 9. 未验证项

| # | 项 | 影响 | 验证方式 |
|---|---|---|---|
| ~~1~~ | ~~`sample_name` 生成处是否 `secure_filename`~~ | **已核验**：不经过 `secure_filename`，因此不能用 ASCII 白名单 | 见 §5.3 |
| 2 | `app.py` 是否注册 `errorhandler` | 决定异常时是否泄露 traceback | `grep -n errorhandler app.py` |
| 3 | Windows 上 `os.path.join` + `..` 的实际归一化 | 决定利用的具体 payload 形态 | 隔离环境 `python -c` 验证（**本阶段禁止**） |

**§5.3 的核验结果改变了修复方案的形状**：从「字符白名单」改为「路径边界检查」。这是 D06 的核心决策，依据在此。

---

## 10. 一句话结论

**两条路由、五个未校验的路径拼接、零认证、`0.0.0.0` 绑定——这是一个「按设计调用就能复制任意文件到任意位置」的接口，而它的批量版本比 M1.1 发现的那个更难防，因为它连文件名都不用知道。**
