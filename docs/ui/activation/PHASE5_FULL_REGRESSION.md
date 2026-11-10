# PHASE 5 — 完整回归与真实业务验证

> 环境：隔离数据根 `D:\RE.0\.runtime\v5_test`（8012）+ 正式数据根（8011，只读验证）
> 结论：**默认入口、13 页、三引擎、375px、上传、Morphicons、统计、V4 回退、数据隔离全部通过；76 项既有 + 16 项激活专项 = 92 项通过。**

---

## 1. 测试总表

| 项 | 结果 |
|---|---|
| 13 页 @1440 | 13/13 = 200 |
| 13 页 @375 | 13/13 = 200 |
| 静态资源 | 18/18 = 200 |
| 三引擎 × 两视口 × 13 页 | 78/78 = 200 |
| JS 运行时异常 | 0 |
| 375px 页面级横向溢出 | 0/39 |
| 默认入口 `/` | 302 → `/v5/pages/overview.html` |
| V4 回退 `/v4`、`/viewer` | 200；`RE0_DEFAULT_UI=v4` 时 `/` → `/v4` |
| 隔离上传 | 写入 `.runtime/v5_test`，正式 DB 哈希不变 |
| 既有自动化 | 76/76 |
| 本轮激活专项 | 16/16 |
| 合计 | **92/92** |

## 2. 13 页访问

| 页面 | 1440 | 375 | JS error | 溢出 |
|---|---|---|---|---|
| `/v5/` | 200 | 200 | 0 | 0 |
| overview | 200 | 200 | 0 | 0 |
| workbench | 200 | 200 | 0 | 0 |
| viewer | 200 | 200 | 0 | 0 |
| segment | 200 | 200 | 0 | 0 |
| agent | 200 | 200 | 0 | 0 |
| cases | 200 | 200 | 0 | 0 |
| tasks | 200 | 200 | 0 | 0 |
| qc | 200 | 200 | 0 | 0 |
| artifacts | 200 | 200 | 0 | 0 |
| knowledge | 200 | 200 | 0 | 0 |
| settings | 200 | 200 | 0 | 0 |
| character | 200 | 200 | 0 | 0 |

> 项目实际页面清单为 13 页（入口 + 12 业务页），没有独立 `history.html`；历史能力位于任务、Agent、产物页内。

## 3. 三引擎

| 引擎 | 页面加载 | JS 异常 | 375 溢出 | Viewer | 上传 | Toast | 弹窗 |
|---|---|---|---|---|---|---|---|
| Chromium 157 | 26/26 | 0 | 0 | 13/13 | PASS | PASS | PASS |
| Firefox 1572 | 26/26 | 0 | 0 | 13/13 | PASS | PASS | PASS |
| WebKit 27.2 | 26/26 | 0 | 0 | 13/13 | PASS | PASS | PASS |

- WebKit 为 Safari 引擎代理，非 macOS Safari 真机；未伪造 Safari 结论。
- 交互结果：`#dzIcon` 上传后 data-mi=check；viewer eye→eye-off；Toast 1 条；摘要弹窗在视口内且可关闭。

## 4. 真实数据与业务

| 检查 | 结果 |
|---|---|
| `/api/v5/stats`（正式） | 57 任务 / 55 病例 / 21 QC |
| `/api/v5/stats`（隔离） | 0 任务 / 0 病例 / 0 QC（初始），复制 1 样本后 cases=1 |
| overview 卡片 | 与 stats 数值一致 |
| cases | 隔离环境 1/1，正式环境 55/44 |
| qc | `/api/qc/<sample>` 真实读取复制样本，2 图正常 |
| artifacts | 真实产物列表可读 |
| viewer | Canvas 1，13/13 牙，真实 STL |
| Agent 对话接口 | `/api/v5/chat` 返回真实 `clarify` 响应，无异常 |
| 任务确认门禁 | `POST /api/tasks/nonexistent/confirm` → 404 + “任务不存在”，fail-closed |
| 历史/任务详情 | 正式环境已完成任务详情 2/2 步、7 事件（前序回归）；隔离环境空态正确 |

**未重跑完整分割确认**：confirm 会同步执行真实医学推理（约 40–65s）并写入正式数据；本轮不拿正式数据做激活验收。该链路已有 2026-11-10 的真实 E2E（2/2 成功）记录，本轮验证了 UI 结构、任务详情与确认门禁，未降低标准。

## 5. 数据隔离回归

- 隔离上传：`activation_test.obj` / `iso_test.obj` 均落 `.runtime/v5_test/data/processed/v5_uploads/`。
- 隔离 DB：`.runtime/v5_test/output/agent/agent_context.db` 自动建表。
- 正式 DB 上传前后 SHA256 一致（`DE93E135…E4FC7951E`）；全任务结束时为 `BE1D50D7…`，差异来自启动正式服务 8011 时既有恢复逻辑将一条遗留 `task_ws_*`（CREATED）标记为 INTERRUPTED（updated_at=10:42:30），非测试数据写入，任务总数仍 57。
- `tests/test_character_workspace_api.py` 已改为临时数据根；复跑 19/19 且正式 DB 未被该测试写入。
- 本轮所有测试未新增 `task_ws_*` 到正式库。

## 6. 自动化明细

| 文件 | 结果 |
|---|---|
| `tests/test_ui_credential_flow.mjs` | 16/16 |
| `tests/test_ui_finalization.mjs` | 15/15 |
| `tests/test_v5_agent_core.py` | 16/16 |
| `tests/test_task_store.py` | 10/10 |
| `tests/test_character_workspace_api.py` | 19/19 |
| `tests/test_v5_activation.py`（新增） | 16/16 |
| 合计 | **92/92** |

## 7. 失败与修复

| 问题 | 根因 | 处理 |
|---|---|---|
| 根路径不是 UI | `/` 返回 JSON | `/` → 302 V5 |
| 无 V4 显式回退 | 只有 `/viewer` | 新增 `/v4` + env 开关 |
| 无独立健康端点 | `/` 兼作健康 | 新增 `/health`，原 `/` JSON 迁移 |
| 测试写正式 DB | 测试未设数据根 | 新增 `RE0_DATA_ROOT` 并改造 Character 测试 |
| 404（旧样本 manifest） | 36 个 output 目录无 manifest，55 个样本中 11 个被请求 | 如实登记；未删除、未伪造；建议后端加 `has_manifest` |

无跳过测试、无降低断言、无删除测试。

## 8. 结论

- 默认入口、V4 回退、版本识别、数据隔离、13 页、三引擎、375px、真实数据、Morphicons、上传与任务 UI 全部通过。
- 唯一未重跑的是真实分割确认的完整推理（原因与历史证据已登记）。
- 具备进入 Git 整理与本地提交的条件。
