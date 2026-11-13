# M1 失败记录（保留，不删除）

**原则**：用户要求「每项功能必须保留实际代码证据、测试证据和失败记录」。所有失败与重跑结果原样登记，禁止删除失败日志或降低断言。

---

## 外部资产获取失败（M1 设计阶段）

| # | 尝试 | 实际结果 | 处置 |
|---|---|---|---|
| F-01 | `raw.githubusercontent.com` 下载 Khronos glTF-Sample-Models `Avocado.glb` | `curl: (7) CONNECT tunnel failed, response 502`，`code=000 size=0` | 换源 |
| F-02 | `cdn.jsdelivr.net/gh/...` 镜像 | `curl: (35) schannel: failed to receive handshake` | 放弃该源 |
| F-03 | Khronos `Avocado.glb` / `Duck.glb` | 均 FAIL | 换源 |
| F-04 | `threejs.org/examples/models/gltf/DamagedHelmet/glTF-Binary/DamagedHelmet.glb` | FAIL（路径不存在） | 改用 threejs.org 的 Flamingo / Horse / Parrot，成功 |
| F-05 | 在 `three@0.160.0` npm 包的 `examples/` 内查找 `.glb/.stl/.obj` | meta 中零命中（npm 包不含 model assets） | 采用官方示例 GLB + 隔离环境 trimesh 生成 STL/OBJ |

原始输出见 `logs/` 与 `m1_design_decisions.md §8`。

---

## F-06 · 牙位图谱单元测试首轮 4/12 失败

| 字段 | 内容 |
|---|---|
| 时间 | 2026-11-08 M1 步骤 2 |
| 命令 | `node docs/migration/v4_to_v5/m1_evidence/test_teeth_map.mjs` |
| 结果 | `RESULT pass=8 fail=4`，`EXIT=1` |
| 失败用例 | T1 / T3 / T4 / T6 |
| 报错 | `detected=undefined`，`undefined !== 0` |
| 日志 | `logs/step2_teeth_map.log`（**原始失败日志保留，未删除**） |

**根因**：`countByState(cells)` 用 `reduce` 只累计出现过的状态，未出现的 `detected` 键缺失，返回 `undefined` 而不是 `0`。属于**计数 API 契约不完备**，不是牙位状态逻辑错误（T2/T5/T7/T8 均通过，证明空态与真实数据分支本身正确）。

**修复**：`src/ui/v5/js/teeth_map.js` 新增 `TOOTH_STATES` 常量，`countByState` 以全部 5 态预置 0 并对未知状态抛错。

**复验**：`node .../test_teeth_map.mjs` → `RESULT pass=12 fail=0`，`EXIT=0`，日志 `logs/step2_teeth_map_rerun.log`。断言未降低、失败用例未删除。

---

## 事实纠错（非测试失败，属审计结论修正）

| # | 内容 |
|---|---|
| C-01 | M0-D02 / M0-D06 沿用旧审计表述「牙位图谱 16 格全绿 / 12 颗牙已检出 / 18,28,38,48 标 unsupported」。**实测**：旧 `up` 数组为 `[11..17,'',21..27,'']`，共 16 项 = 14 个 FDI 数字 + 2 个空位，**不含 18/28/38/48**，因此 `[18,28,38,48].includes(t)` 是**死代码**，真实行为是 **14 格全部 `t-detected`**。单测 `FACT` 行已打印该事实（`智齿位数量 = 0`）。M1 报告将按实测数字描述，M0 文档保留原样作为历史证据不回改。 |

---

## F-07 · E2E 脚本首轮崩溃（`URL` 命名遮蔽）

| 字段 | 内容 |
|---|---|
| 命令 | `node e2e_m1.mjs --phase=load`（run1） |
| 结果 | `TypeError: URL is not a constructor`，进程退出 `EXIT=1`，**0 条断言执行** |
| 日志 | `logs/e2e_load_console.log` 被后续覆盖；原始输出见本报告描述，run2 起另存 |
| 根因 | 常量 `const URL = 'http://127.0.0.1:8099/...'` 遮蔽了全局 `URL` 构造函数，网络诊断回调 `new URL(r.url)` 抛错；listener 未捕获异常导致进程崩溃、finally 未执行 |
| 修复 | 常量改名 `VIEWER_URL`；CDP listener 加 try/catch；`new URL()` 加 try 保护 |
| 复验 | run2 起脚本正常执行完整断言 |

## F-08 · favicon 404 造成 2 项误报失败

| 字段 | 内容 |
|---|---|
| 命令 | `node e2e_m1.mjs --phase=load`（run2） |
| 结果 | `pass=14 fail=2`：N1 页面无 JS 异常、N4 无网络失败，均因浏览器自动请求 `/favicon.ico` 返回 404 |
| 日志 | `logs/e2e_load_run2_console.log`（原始失败日志保留） |
| 根因 | 独立测试服务未提供 favicon；属**测试环境噪声**，非功能缺陷 |
| 修复 | `serve_test.py` 增加 `/favicon.ico` → 204；`Log.entryAdded` 过滤故意注入的 `DOES_NOT_EXIST` 404 |
| 复验 | run3 `pass=17 fail=0`，日志 `logs/e2e_load_run3_console.log` |

## F-09 · GLB 归一化错误导致 3 个模型几乎不可见（真实功能缺陷）

| 字段 | 内容 |
|---|---|
| 发现方式 | 查看 `screenshots/m1_load_ready.png`（run2 截图） |
| 现象 | L1–L12 全通过（5 对象、4968 三角形、像素非背景），但截图里 3 个 GLB 只是几个小点，只有 STL/OBJ 球体与圆环清晰可见 —— **"断言通过但视觉不可见"** |
| 根因 1 | `wrapContent()` 直接 `content.scale/position = ...` 覆盖了 GLB 根节点自带变换；而 `Box3.setFromObject` 已包含该变换，造成二次变换 |
| 根因 2 | 克隆材质后调用 `disposeMaterial(src)` 释放原材质，其 texture 与 clone 共享 → GLB 贴图失效 |
| 修复 | 改为外层 `centering` + `scaler` 两级 Group 归一化，content 自身变换不动；删除提前 dispose；视觉参数 `spacing 3.2→2.9`、`target 2.2→2.4`、`fit 1.55→1.2` |
| 新增防回归断言 | `L6b`：每个对象的**屏幕投影包围盒**面积 > 800 且宽高 > 12（仅"有 geometry"不算可见） |
| 复验 | run3 非背景像素 5406→12375，L6b 5 个对象全部通过 |

## F-10 · 状态栏「渲染三角形 0」与真实渲染不一致

| 字段 | 内容 |
|---|---|
| 现象 | run2 截图状态栏显示 0，但 `getState()` 读到 4968 |
| 根因 | `emit()` 在 `renderFrame()` 之前上报，读到上一帧的 `renderer.info.render.triangles` |
| 修复 | `emit()` 开头先 `renderFrame()` 再读真实当帧值 |
| 复验 | run3 截图状态栏显示 4968；最终 show 41006 |

## F-11 · 骨骼动画 GLB 静态姿态几何稀疏，不适合做可见性主样本

| 字段 | 内容 |
|---|---|
| 现象 | 修复 F-09 后 3 个公开 GLB（Flamingo/Horse/Parrot）仍只是细线/小点；L6b 投影面积通过但视觉稀疏 |
| 根因 | 这 3 个是 three.js **骨骼动画角色模型**，静态姿态下几何分布稀疏，非加载器缺陷（L4 已证解析成功） |
| 处置 | 改用 threejs.org 静态致密公开模型 `Nefertiti.glb`(1.2 MB) / `LeePerrySmith.glb`(405 KB) + 隔离生成的 `test_tooth.glb` 作为可见性主样本；3 个动画 GLB 保留，新增 `L4b` 单列验证 GLTFLoader 兼容性 |
| 复验 | 最终截图 5 个对象全部清晰可见；非背景像素 20349，渲染三角形 41006 |

## F-12 · 工作台空态角标显示英文 `idle`

| 字段 | 内容 |
|---|---|
| 命令 | `node e2e_m1.mjs --phase=workbench`（run1） |
| 结果 | `pass=15 fail=1`，W3 失败：期望「空态」，实际「视口：idle」 |
| 日志 | `logs/e2e_workbench_run1_console.log`（原始失败日志保留） |
| 修复 | `onState` 增加 phaseLabel 中英映射（idle→空态 / loading→加载中 / partial→部分加载 / error→加载失败） |
| 复验 | `W3 视口：空态` 通过 |

## F-13 · 对抗审查发现注释数字与实测不一致

| 字段 | 内容 |
|---|---|
| 发现 | 重读 `teeth_map.js` 注释仍写「12 个牙位」，但 C-01 已实测为 14 |
| 修复 | 注释改为「14 个牙位（16 格中另有 2 空格；旧 [18,28,38,48] 分支为死代码）」 |
| 复验 | 单测 `step2_teeth_map_final.log` 12/12 通过（断言未降低） |

---

## 各轮 E2E 结果汇总（失败日志全部保留）

| 轮次 | 命令 | 结果 | 日志 |
|---|---|---|---|
| run1 | `--phase=load` | FATAL（`URL` 遮蔽） | 见 F-07 |
| run2 | `--phase=load` | `14/16`（favicon 404） | `logs/e2e_load_run2_console.log` |
| run3 | `--phase=load` | `17/17` | `logs/e2e_load_run3_console.log` |
| run4 | `--phase=load`（静态致密资产） | `18/18` | `logs/e2e_load_console.log` |
| interaction | `--phase=interaction` | `17/17` | `logs/e2e_interaction_console.log` |
| workbench run1 | `--phase=workbench` | `15/16`（W3 文案） | `logs/e2e_workbench_run1_console.log` |
| all run1 | `--phase=all` | `43/43` | `logs/e2e_all_run1_console.log` |
| **all final** | **`--phase=all`（+3 条回归断言）** | **`46/46`，`EXIT=0`** | `logs/e2e_all_console.log` / `e2e_all.log` / `e2e_all.json` |

**没有任何失败用例被删除、没有降低断言阈值、没有修改预期结果制造 PASS。** F-09/F-10/F-11 是真实功能缺陷，均已修复并补充了防回归断言（L6b、L7 状态一致性）。
