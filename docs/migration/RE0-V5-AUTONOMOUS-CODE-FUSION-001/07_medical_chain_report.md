# 07 医学业务链路报告

## 闭环范围（全链真实执行，融合树 8133 隔离服务）

上传 → 文件校验 → Agent 规划 → 用户确认 → 服务端授权 → 分割 →
产物收集 → Manifest → QC → Artifact → 三维查看 → 历史查询 → 下载 → 页面恢复

## 逐环证据

| 环节 | 证据 |
|---|---|
| 上传/校验 | 浏览器真实 multipart POST /api/v5/files（21.3MB upper / 20.6MB lower）；M5-A 上传守卫 PASS；输入路径 path_guard |
| Agent 规划 | segment→collect→qc 三步计划；缺参诚实 needs_input（agent_core 11/11） |
| 确认→授权 | chat 步骤级票据（双确认点）+ 任务级恢复票据；403/409 语义（m3 HTTP 回归） |
| 分割 | **真实 U-Net 推理**：upper 23.0s、lower 23.0s（浏览器触发）、g3 45s——非 Mock 非 fixture |
| 产物收集 | collect 登记产物 27 件（truth/g3/browser 三链一致） |
| Manifest | viewport manifest 13 对象（upper）/13（lower）；前端不拼路径（manifest 发 url） |
| QC | 四类记录 input/output/result/task 齐全；overall=WARNING 如实呈现不降级；S-F2 input 显式 NOT_EVALUATED 带原因 |
| Artifact | artifact_id/SHA256/受控端点；下载正向 200(203KB GLB)+负向 404/防穿越 404 |
| 三维查看 | 浏览器 WebGL 视口 13 对象加载；牙位图上颌 13 颗真实 FDI 渲染 |
| 历史查询 | tasks.html 真实任务列表/详情（判颌=上颌、QC=WARNING、产物核验=一致、事件时间线完整） |
| 下载 | 浏览器单牙下载链接（13 个，URL 全部来自 manifest）点击 → 浏览器 download 事件捕获成功 |
| 页面恢复 | 刷新→启动横幅→恢复确认→任务级端点→COMPLETED→视口自动加载（浏览器两度闭环） |

## 重点修复项核对（任务书 Phase 6 清单）

- `fdi_ids` 字段兼容 ✅（G3-38 边数 27/27；fdi_id 入登记行）
- 分割成功被误判失败 ✅（判读链修复自 be07e4e 继承 + G3 回归）
- QC 未执行 ✅（qc 步骤依赖 collect 成功；M5 场景覆盖）
- Manifest 与 Artifact 不一致 ✅（产物核验「manifest 与产物一致」+G3-40 无断裂边）
- 重复确认 ✅（重签压制/单次消费/_authorized_tasks 一次性/UI 点击即禁用）
- 任务进度空白 ✅（D3 事件轮询，见 06）
- 刷新后任务丢失 ✅（启动横幅+恢复确认闭环）

## 医学边界（诚实声明）

- 分割算法与模型权重**冻结未动**（predictor.py blob 与基线一致）。
- 医学正确性（Dice/牙位语义/cut 模式）**NOT_VERIFIED**——本报告只证明
  工程链路通；QC 的 WARNING 判定原样呈现。
- 测试病例为本仓既有工程验证样本（00OMSZGW/01343APK），本机内复制，
  原件零改动。

结论：**医学业务链路（工程）PASS；医学结论 NOT_VERIFIED**。
