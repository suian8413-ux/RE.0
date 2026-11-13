# M1.1 医学影像迁移审查

- **文档编号**：`V5-M1.1-MED-001`
- **被审对象**：`m1_medical_migration_architecture.md`（WP-B，770 行）
- **审查方式**：真实代码 + 真实产物交叉核验
- **日期**：2026-11-07
- **性质**：只读审查，**未修改代码，未下载任何资源**

---

## 0. 结论摘要

| # | 发现 | 影响 |
|---|---|---|
| **G-1** | 产物目录**同时含 STL 与 GLB**（14+14），M1 的「用 STL 以省掉 GLTFLoader」论证**前提有误**（GLB 本来就有），但**结论仍成立** | 决策不变，理由需重写 |
| **G-2** | `TaskExecutor` 是 **`max_workers=1` 单 worker**，M1 的异步化方案**假设了并发但当前是串行** | 状态机设计需增加"排队"语义与容量说明 |
| **G-3** | 任务状态存在**内存 set**（`_running` / `_cancelled`），重启即丢 → DB 中 `RUNNING` 任务**永久卡住** | M1 未提出「启动时扫描 stale RUNNING」 |
| **G-4** | 取消只在**步骤边界**生效（`should_cancel()` 在 `execute_plan` 内轮询），25s 的分割**中途不可取消** | 「取消」语义需明确定义为"步骤级" |
| **G-5** | `manifest.input.path` 与 `model.path` 均为**绝对路径**（实测 `D:\RE.0\data\...`） | M1 的 R-31 确凿，H11 必须转换 |
| **G-6** | 单颗牙 STL 293 KB vs GLB 110 KB，**GLB 小 62%**；14 个 STL ≈ 4.1 MB、14 个请求 | STL 方案的**传输代价 M1 未量化** |

**总判断：M1 的医学影像架构方向正确，四项决策（vendor / 异步化 / STL / lazy）全部可以维持，但其中两项的论证需要修正，两项的实施约束被低估。**

---

## 1. 事实层

### 1.1 three.js 本地化现状

```bash
$ find . -iname "*three*" -not -path "./.venv/*" -not -path "./node_modules/*"
./output/.../agent/renders/overview/three_view.png     ← 渲染出的 PNG，不是库
（共 10 个匹配，全部是 three_view.png）
```

**确认：本地零 three.js 库文件。** 与 M1 结论一致。

V4 的依赖方式：

```html
<!-- src/ui/teeth_viewer_web.html:1786-1790 -->
<script type="importmap">
  {
    "three": "https://unpkg.com/three@0.160.0/build/three.module.js",
    "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/"
  }
</script>
```

**这是 `importmap` 的 CDN 映射，不是本地文件。** 无网络时 V4 三维页面**完全不可用**——这一点 M1 说得对，但要注意：**V4 当前就是这样的，不是 V5 引入的问题**。V5 本地化是**改进**，不是**修复回归**。

### 1.2 真实产物结构（M1 未核验的部分）

```bash
$ ls output/00OMSZGW_v431_20261105_085804/
manifest.json
tooth_31.stl  tooth_31.glb
tooth_32.stl  tooth_32.glb
... （共 14 组）
```

| 事实 | 数值 |
|---|---|
| STL 文件数 | **14** |
| GLB 文件数 | **14** |
| `tooth_31.stl` | 293 KB |
| `tooth_31.glb` | 110 KB |
| 单颗牙 STL/GLB 体积比 | **2.66 : 1** |
| 全套 STL 估算 | ≈ **4.1 MB** |
| 全套 GLB 估算 | ≈ **1.5 MB** |

**manifest.json 的真实字段**：

```
schema_version / sample_id / jaw / mode / status / input / model /
re0_git / fdi_ids / teeth / warnings / detected
```

`fdi_ids` 实测为 `[31,32,33,34,35,36,37,41,42,43,44,45,46,47]`（14 颗，下颌左侧 + 右侧）。

**`input.path` 实测**：

```json
{"path": "D:\\RE.0\\data\\processed\\agent_uploads\\v431\\16d74d9b4983\\00OMSZGW_lower.obj",
 "sha256": "b13261f8f5dbadfd..."}
```

**绝对路径确凿**（M1 的 R-31 / G-5）。H11 若不转换，直接把 `manifest.input.path` 透出，就泄漏了开发机目录结构。

### 1.3 后台执行器的真实约束（M1 完全未涉及）

```python
# src/agent/runtime/executor.py:17-23
class TaskExecutor:
    def __init__(self, max_workers: int = 1) -> None:      # ← 单 worker
        self._pool = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="re0-task")
        self._cancelled: set[str] = set()                  # ← 内存 set
        self._running: set[str] = set()                    # ← 内存 set
```

模块 docstring（`:4-7`）明确说明这是**有意设计**：

> 分割等重任务进入单 worker 队列，**避免 GPU/IO 竞争**，但不阻塞其他会话。

| 约束 | 后果 | M1 是否提及 |
|---|---|---|
| `max_workers=1` | 同一时刻只跑 1 个任务；两个 25s 分割 = 50s | **否** |
| `_running` 在内存 | 服务重启后 DB 中 `RUNNING` 无法被识别为"孤儿" | **否** |
| `cancel()` 只加标志 | 实际停止依赖 `should_cancel()` 被轮询到 | **否** |
| `should_cancel` 在 `execute_plan` 步骤边界检查 | **步骤内不可中断**，25s 分割中途取消无效 | **否** |
| `shutdown(wait=False, cancel_futures=True)` | 关闭时不等待在途任务 | **否** |

---

## 2. 对 M1 四项决策的评估

### 2.1 M1B-D01：three.js 本地 vendor —— ✅ 维持，但需补可追溯方案

**M1 的论证**：V4 走 CDN，V5 必须本地化，否则无网络不可用。

**审查意见**：论证成立。但 M1 没有给出**如何合法取得文件**的完整方案，只说「vendor 三个文件」。M1.1 补充：

| 项 | 要求 |
|---|---|
| 来源 | `https://unpkg.com/three@0.160.0/build/three.module.js`（与 V4 importmap **完全相同的 URL**，保证版本一致） |
| 许可证 | three.js 为 **MIT**。必须把 `LICENSE` 文件一并 vendor，不能只放 `.js` |
| 版本锁定 | `0.160.0` 硬编码；`build/three.module.js` 内应含版本串，安装后 `grep` 验证 |
| 完整性 | 记录 `sha256` 到 `src/ui/vendor/three/PROVENANCE.md` |
| 无网络验证 | 断网后加载三维页，`F12 → Network` 中**零外域请求** |

**一个必须澄清的执行问题**：**下载 three.js 属于哪类授权？**

M1.1 的判断：这属于「**环境准备**」而非「代码实施」，但**不属于 M1.1 授权范围**（M1.1 只允许读代码/写文档）。必须在 `m2_authorization_request.md` 中**单独列项**，并明确：

- 下载源、文件名、预期 sha256
- 落盘位置（建议 `src/ui/vendor/three/`）
- 不执行 `npm install`（避免引入 `node_modules`）
- 只放 3 个文件 + LICENSE，不做打包

**风险提示**：若执行环境无外网，vendor 无法完成，则 P1/P3/P4 全部阻塞。**这是 M2 的第一个物理前置条件，必须在授权申请中显式标注。**

### 2.2 M1B-D02：分割异步化 —— ✅ 必须做，但 M1 的状态机需要三处补充

M1 建议的状态：

```
QUEUED → RUNNING → QC_RUNNING → SUCCEEDED / FAILED / CANCELLED
```

**审查意见：方向对，但缺三项。**

| 缺失 | 为什么必须有 |
|---|---|
| **`INTERRUPTED`（重启中断）** | `TaskExecutor._running` 在内存，重启后 DB 里的 `RUNNING` 永远不变。必须有一个终态收容它。**`store.py` 的 `TERMINAL` 已含 `INTERRUPTED`**（`service.py` 的 `_PLAN_TO_TASK` 用到），说明这个概念已存在，只是没有写入路径 |
| **`QC_RUNNING` 是否独立状态存疑** | QC 是计划中的一个 step（`planner_v5.py:89`），不是一个独立阶段。把它提升为任务级状态会造成**任务状态与 step 状态双源**——这正是 D05 禁止的 |
| **取消的语义** | 当前只能在步骤边界停。若状态机写 `CANCELLED` 但线程还在跑，就是**谎报状态** |

**M1.1 修正后的状态机**：

```
CREATED
  → QUEUED          （submit 到单 worker 队列）
  → RUNNING         （worker 取到，开始第一步）
  → WAITING_FOR_CONFIRMATION   （遇到 needs_confirmation 步骤，暂停）
  → RUNNING         （确认后继续）
  → COMPLETED / FAILED / CANCELLED / INTERRUPTED
```

**QC 不作为任务级状态**，它是 `steps[].status` 的一部分。H19 返回的 `steps` 数组已经能表达"QC 正在跑"。

**取消语义必须写明**：

> `POST /cancel` 只设置取消标志。任务在**下一个步骤边界**停止并转为 `CANCELLED`。若取消请求发生在某个 step 执行中，该 step 会**执行完毕后**才停止。**前端不得在收到 cancel 响应后立即显示"已取消"。**

**这是 M1 没有的诚实说明。** 没有它，实施者会写出「点取消就显示已取消、实际后台还在跑 25s」的界面。

**重启恢复的最小可行方案**（M1 未给）：

```
启动时：
  查询 status IN ('RUNNING','QUEUED','WAITING_FOR_CONFIRMATION')
  且 updated_at 早于 (now - 2×最长工具超时)
  → 标记 INTERRUPTED，写事件 task_interrupted
  → 不自动重跑（重跑会产生重复产物）
```

**「不自动重跑」是有意的**：分割 25s、可能已写了一半文件。自动重跑会产生 `output/<sample_id>/` 冲突。**恢复应当是"告知用户中断了，让用户重新发起"，而不是"悄悄重跑"。**

### 2.3 M1B-D03：STL 还是 GLB —— ✅ 结论正确，**但 M1 的论证前提是错的**

**M1 的论证**（WP-B §3.2）：

> 本项目「牙齿分色」不是文件内颜色而是按 mesh 分配，14 颗牙 = 14 个独立文件，STL 完全够用，**可省掉 `GLTFLoader` 及其 `BufferGeometryUtils` 依赖**。

**审查发现**：**GLB 已经存在。** 每个产物目录都有 14 个 `.glb`，与 STL 一一对应。

所以「为避免生成 GLB 而选 STL」这个前提**不成立**——GLB 不是需要额外生产的东西，它已经在磁盘上。

**但结论仍然正确**，理由应改为：

| 真实理由 | 说明 |
|---|---|
| ① **V4 已在用 STLLoader** | `teeth_viewer_web.html` 的 importmap 里已映射 `three/addons/`，但**只 import 了 STLLoader**（4 处）。改用 GLB 需要新增 `GLTFLoader`（+12 KB）及其依赖 `BufferGeometryUtils`，**净增约 20 KB** |
| ② **STL 语义更简单** | STL 只有几何，没有材质/动画/节点树。医学牙齿就是纯几何 + 按 mesh 分色，STL 的语义刚好吻合 |
| ③ **与 V4 产物格式一致** | 迁移期两套前端读同一批文件，格式一致降低验证成本 |

**M1 未说的代价**（必须补进文档）：

| 代价 | 数值 |
|---|---|
| 传输体积 | STL 全套 ≈ **4.1 MB**，GLB 全套 ≈ **1.5 MB**（**2.7 倍**） |
| 请求数 | STL 需 **14 个** HTTP 请求，GLB 也需 14 个（除非做场景合并） |
| 解析开销 | STL 是纯三角形列表，14 个文件解析时间可接受 |

**M1.1 判断：单机部署下 4.1 MB / 14 请求可接受，STL 决策维持。** 但若未来做远程部署，应重新评估。这一点写进文档，避免后人误以为"STL 更优"是普遍结论。

### 2.4 M1B-D04：病例列表 lazy migration —— ✅ 维持

理由同 WP-C 的 `M1C-D02`。无新发现。

---

## 3. M1 医学迁移方案的缺口

### 3.1 缺口：H11 的 `stl_url` 转换规则 —— **本节为 M1 平反**

> **修正留痕**：本文件初稿曾断言「未找到 `/output/<path>` 的静态路由，H11 的 `stl_url` 可能 404」。
> **该断言是错的。** 复核后确认路由存在：
>
> ```python
> # src/server/app.py:1233-1236
> @app.route("/output/<path:filepath>")
> def serve_output(filepath):
>     """提供输出目录下的 GLB/STL 文件下载。"""
>     return send_from_directory(OUTPUT_DIR, filepath)
> ```
>
> 且 `app.py:241-242` 已有工具函数 `_output_url()`：「把 OUTPUT_DIR 下的本地文件转成 `/output/...` 静态 URL」。
>
> **M1 的假设是正确的，错的是我。** 保留此段是为了记录：审查者也会犯"未执行就断言"的错，这正是 M1.1 要求「引用真实代码」的原因。

**修正后的实际结论**：

| 项 | 状态 |
|---|---|
| `/output/<path>` 是否存在 | ✅ 存在（`app.py:1233`） |
| 是否防路径穿越 | ✅ **有**（`send_from_directory` 内置 `safe_join`，拒绝 `..`） |
| 是否有现成的 URL 转换工具 | ✅ **有**（`_output_url()`，`app.py:241`） |
| H11 是否可直接复用 | ✅ **应当复用 `_output_url()`，不要新写转换逻辑** |

**因此 H11 的实现建议修正为**：

```python
# 复用既有工具，不新造
stl_url = _output_url(str(sample_dir / f"tooth_{fdi}.stl"))
```

**M1.1 要求**：H11 必须复用 `_output_url()`，因为该函数已经处理了 `OUTPUT_DIR` 前缀与分隔符归一化（`app.py:242` 的注释明确其职责）。

**但发现一个新的安全问题**（与本节的 H11 无关，属安全域，详见 `m1_1_security_review.md §1.7`）：

同文件 `app.py:1253-1277` 的 `POST /api/download-to-desktop` 使用 `os.path.join(OUTPUT_DIR, sample_name, tooth_name)`，**`os.path.join` 不防穿越**，且 `sample_name`/`tooth_name` 全部来自 `request.form` 无校验。该端点可被用于**任意文件复制 + 任意位置写入**。**这是 M1 完全未发现的一条 V4 路由级漏洞。**

### 3.2 缺口：未说明 V4 三维页的坐标/尺度约定

M1 的六模块设计里，`ModelLoader` 要做「坐标系归一」。但**归一化到什么标准**没有定义。

**风险**：14 个 STL 若各自有不同原点，直接加载会导致牙齿散开。V4 是怎么处理的？M1 没有引用 V4 的实现。

**M1.1 要求**：B2 实施前，必须读 V4 的 `loadTooth` / 场景装配代码，**照抄其坐标处理**，而不是重新设计。

### 3.3 缺口：`fdi_ids` 与 `teeth` 两个字段的关系未澄清

manifest 同时有 `fdi_ids`（14 个整数）和 `teeth`（应是对象数组）。M1 的 H11 契约只用了 `teeth[]`。

**需要确认**：`fdi_ids` 是 `teeth[].fdi_id` 的冗余投影，还是有独立含义？

若是冗余，H11 只需返回 `teeth`，`fdi_ids` 可由前端推导。M1 未说明。

---

## 4. 对 31 Step 中 P1/P3 的修正建议

| 原 Step | 修正 |
|---|---|
| S-P1-0 vendor | 增加「PROVENANCE.md + LICENSE + 断网验证」三项验收 |
| S-P1-1 `V5Viewport` 骨架 | 增加「坐标约定来自 V4，不得自创」 |
| S-P1-3 STL 加载 + 分色 | 增加「14 个文件全部加载成功且位置正确」的断言 |
| S-P1-6 dispose | 增加「切换 3 次模型后 `renderer.info.memory.geometries` 归零」 |
| **S-P3-1 分割异步化** | **增加「单 worker 排队」与「重启后 INTERRUPTED 扫描」两个子项；删除 `QC_RUNNING` 状态** |
| S-P3-2 牙位图谱数据化 | 不变 |
| S-P3-4 导出三通道 | 不变 |

---

## 5. 本文件不能证明的事

1. **未实际加载任何 STL。** 坐标系、尺度、原点是否一致**未验证**。
2. **未确认 `/output/` 是否静态可访问。** §3.1 是明确的未验证项。
3. **未测量真实的浏览器加载耗时。** 4.1 MB / 14 请求是字节估算，不是实测。
4. **未验证 V4 的牙齿装配逻辑。** §3.2 的"照抄 V4"是建议，没有读那段代码。
5. **未验证 GLB 与 STL 是否几何一致。** 只核对了文件数（14:14），没有比对同一个 `tooth_31` 在两个格式里的三角形数。

---

**医学影像迁移审查完成。结论：四项决策全部维持，但 STL 论证需重写、异步状态机需三项补充、`/output/` 静态可访问性必须验证。**
