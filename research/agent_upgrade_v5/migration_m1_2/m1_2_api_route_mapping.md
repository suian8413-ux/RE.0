# M1.2 D12 · API 路由映射

**文档编号：** V5-M1.2-D12
**所属工作包：** WP-D
**基线：** `main@83c28979`

---

## 0. 一个必须先纠正的基线数字

**M0 / M1 / M1.1 / M1.2 计划书均称「V4 已有 25 条路由」。实测为 24 条。**

核查过程：

```bash
$ grep -rn "@[a-z_]*\.route\|@app\.get\|@app\.post\|add_url_rule" src/ --include=*.py | wc -l
34

$ grep -c "@app.route" src/server/app.py
24

$ grep -c "@bp.route" src/server/v5_agent_api.py
10

24 + 10 = 34   ✅ 与总数一致
```

**为什么不是 25**：如果 `app = Flask(__name__)` 使用默认参数，Flask 会自动注册 `/static/<path:filename>` 路由，那就是第 25 条。但实测：

```python
# src/server/app.py:49
app = Flask(__name__, static_folder=None)
```

**`static_folder=None` 显式禁用了内置静态路由。** 因此 V4 是 24 条。

**这个数字被四代文档沿用而从未实测。** 不影响任何安全结论，但影响「改动面 = 24 条不变 + 10 个装饰器重构 + N 条新增」的准确表述。

**后续本文件一律使用实测值。**

---

## 1. V4 路由（`src/server/app.py`，24 条，全部不变）

| # | 路由 | 方法 | 行号 | M2 是否改 | 说明 |
|---|---|---|---|---|---|
| R01 | `/agent/chat` | POST | `:254` | **是**（S-P0-7） | 移除 `_YES` 授权语义 |
| R02 | `/api/identity` | GET | `:333` | 否 | — |
| R03 | `/api/files` | POST | `:386` | 否 | V4 上传（已安全） |
| R04 | `/api/files/<file_id>` | GET | `:416` | 否 | — |
| R05 | `/agent/v3/chat` | POST | `:426` | **是**（S-P0-7） | `confirm=true` 改为 `find_waiting` |
| R06 | `/api/tasks/<task_id>` | GET | `:510` | 否 | — |
| R07 | `/api/tasks/<task_id>/confirm` | POST | `:519` | **是**（S-P0-7） | 内部签发 Grant |
| R08 | `/api/tasks/<task_id>/cancel` | POST | `:530` | 否 | — |
| R09 | `/api/tasks/<task_id>/events` | GET | `:539` | 否 | — |
| R10 | `/api/qc/<sample_id>` | GET | `:572` | **是**（S-P0-2） | 补路径边界（D04 A-13） |
| R11 | `/api/mcp/status` | GET | `:583` | 否 | — |
| R12 | `/api/tasks` | GET | `:636` | 否 | 无认证枚举（P1，见 D18） |
| R13 | `/agent/vlm/status` | GET | `:694` | 否 | — |
| R14 | `/` | GET | `:744` | 否 | — |
| R15 | `/viewer` | GET | `:750` | 否 | — |
| R16 | `/segment` | POST | `:763` | 否 | — |
| R17 | `/segment-enhanced` | POST | `:872` | 否 | — |
| R18 | `/api/samples` | GET | `:972` | 否 | — |
| R19 | `/api/teeth/<sample_name>` | GET | `:996` | **是**（S-P0-2） | 补路径边界（D04 A-12） |
| R20 | `/preprocess-view` | POST | `:1045` | 否 | — |
| R21 | `/cut-preview` | POST | `:1148` | 否 | — |
| R22 | `/output/<path:filepath>` | GET | `:1233` | 否 | `send_from_directory` 已安全 |
| R23 | `/api/download-to-desktop` | POST | `:1253` | **是**（S-P0-2b） | P0 修复 |
| R24 | `/api/download-all-to-desktop` | POST | `:1280` | **是**（S-P0-2b） | P0 修复 |

**统计**：24 条中，**7 条被 M2 修改**，17 条不变。

**「不变」的含义**：路由路径、方法、请求格式、响应格式都不变。**不排除内部实现调用方式变化**（如 R07 内部签发 Grant，但外部契约不变）。

---

## 2. V5 路由（`src/server/v5_agent_api.py`，10 个装饰器 / 8 个逻辑端点）

### 2.1 拆分前的现状

| # | 路由 | 行号 | 逻辑端点 |
|---|---|---|---|
| V01 | `/api/v5/chat` | `:94` | 1 |
| V02 | `/api/v5/files` | `:220` | 2 |
| V03 | `/api/v5/sessions` | `:275` | 3 |
| V04 | `/api/v5/sessions/<session_id>/messages` | `:280` | 4 |
| V05 | `/api/v5/plans/<plan_id>` | `:292` | 5 |
| V06 | `/api/v5/capabilities` | `:304` | 6 |
| V07 | `/api/v5/health` | `:311` | 7 |
| V08a | `/v5/` | `:333` | 8 |
| V08b | `/v5` | `:334` | 8（同上） |
| V08c | `/v5/<path:filename>` | `:338` | 8（同上） |

**10 个装饰器 → 8 个逻辑端点。`/v5` 与 `/v5/` 是同一端点的两个装饰器（避免尾斜杠重定向）。**

### 2.2 拆分后的归属

| # | 路由 | 新文件 | 拆分后是否改 |
|---|---|---|---|
| V01 | `/api/v5/chat` | `v5_chat_api.py` | **是**（S-P0-7：确认分支 + 移除硬编码） |
| V02 | `/api/v5/files` | `v5_files_api.py` | **是**（S-P0-3：`session_id` + `not_validated`） |
| V03 | `/api/v5/sessions` | `v5_history_api.py` | 否 |
| V04 | `/api/v5/sessions/<sid>/messages` | `v5_history_api.py` | 否 |
| V05 | `/api/v5/plans/<plan_id>` | `v5_history_api.py` | 否 |
| V06 | `/api/v5/capabilities` | `v5_system_api.py` | 否 |
| V07 | `/api/v5/health` | `v5_system_api.py` | 否 |
| V08 | `/v5`、`/v5/`、`/v5/<path>` | `v5_system_api.py` | 否 |

**2 条改，6 条不变。**

### 2.3 蓝图的五个名字（必须唯一）

| 文件 | 蓝图名 |
|---|---|
| `v5_chat_api.py` | `v5_chat` |
| `v5_files_api.py` | `v5_files` |
| `v5_history_api.py` | `v5_history` |
| `v5_system_api.py` | `v5_system` |
| `v5_render_api.py` | `v5_render` |

**原名 `v5_agent` 不再使用。** 若保留会导致「注册两次」错误。

**验收断言**：`len({r.endpoint.split('.')[0] for r in app.url_map.iter_rules()}) == 5`。

---

## 3. 新增端点

| # | 路由 | 方法 | 归属文件 | 引入 Step | 状态 |
|---|---|---|---|---|---|
| N01 | `/api/v5/render-manifest/<sample_id>` | GET | `v5_render_api.py` | `S-P1-2` | 设计已定（M1 WP-B §3.6） |
| N02 | `/api/v5/cases` | GET | `v5_case_api.py` | `S-P2-4` | **未定，待 WP-E** |
| N03 | `/api/v5/cases/<case_id>` | GET | `v5_case_api.py` | `S-P2-4` | 未定 |
| N04 | `/api/v5/artifacts/<artifact_id>` | GET | `v5_case_api.py` | `S-P2-4` | 未定 |

**M1 契约曾列 12 条新增，其中 H08 已取消（`M1.1-N01`）。剩余条目在 M1.2 阶段不再细化**——因为 WP-E 的数据契约（D14-D17）尚未定稿，此时确定 cases/artifacts 端点形状属于「先设计接口再设计数据」。

**M1.2 的立场**：**只确认 N01（H11），其余推迟到 WP-E 完成后再定。**

---

## 4. 总数与变更面

| 类别 | 数量 |
|---|---|
| V4 路由（不变） | 17 |
| V4 路由（改） | 7 |
| V5 装饰器（不变） | 8 |
| V5 装饰器（改） | 2 |
| 新增（N01） | 1 |
| 新增（N02-N04，未定） | 3（预留） |
| **已确定的端点总数** | **34 + 1 = 35 个装饰器** |
| **已确定需要修改的** | **9 个** |

---

## 5. 端点 × 认证 × 授权 矩阵

**这张表是 M1.2 的核心安全检查表。**

| 端点 | 认证 | 授权机制（改造后） | 副作用 | 严重度残留 |
|---|---|---|---|---|
| R01 `/agent/chat` | **无** | **移除授权语义** | 读 + 可能写 | 降为 P3 |
| R05 `/agent/v3/chat` | **无** | `find_waiting` + Grant | 写（任务/产物） | 降为 P2 |
| R07 `/api/tasks/<id>/confirm` | **无** | 状态检查 + 签发 Grant | 写（执行） | 降为 P2 |
| R16 `/segment` | **无** | 无（但只写 output） | 写 | **P2 保留** |
| R17 `/segment-enhanced` | **无** | 无 | 写 | **P2 保留** |
| R20 `/preprocess-view` | **无** | 无（写临时目录） | 写临时 | P3 |
| R21 `/cut-preview` | **无** | 无 | 写 | **P2 保留** |
| R23 `/api/download-to-desktop` | **无** | PathPolicy | 复制到桌面 | **降为 P2** |
| R24 `/api/download-all-to-desktop` | **无** | PathPolicy | 复制到桌面 | **降为 P2** |
| V01 `/api/v5/chat` | **无** | 指纹 + Grant | 写 | 降为 P2 |
| V02 `/api/v5/files` | **无** | 三段式校验 | 写 | 降为 P3 |
| R03 `/api/files` | **无** | 已有（安全） | 写 | P3 |
| 其余只读 | **无** | — | 读 | P2~P3 |

**「降为 P2」的含义**：仍需本机/内网权限才能利用，且只能操作合法范围内的数据。**不是 CLOSED。**

**R16/R17/R21 保持 P2 的原因**：这三个路由**直接调用 `inference/predictor`，不经过 Tool Registry**，因此 Grant 机制覆盖不到。它们写 `output/` 下的新目录，不能写任意位置（`predictor.py:1711` 用 `OUTPUT_DIR` 拼接），但**消耗 GPU/CPU 资源**（DoS 面）。

**这是一个必须承认的缺口**：**Grant 只保护「经过 registry 的工具」，不保护「直接调用推理的路由」。**

---

## 6. 路由注册顺序与冲突

**Flask 路由匹配规则**：先注册先匹配，但**静态段优先于动态段**（Werkzeug 的排序规则）。

| 潜在冲突 | 分析 |
|---|---|
| `/api/v5/sessions` vs `/api/v5/sessions/<sid>/messages` | 无冲突（段数不同） |
| `/v5` vs `/v5/<path:filename>` | 无冲突（精确优先） |
| `/api/tasks` vs `/api/tasks/<task_id>` | 无冲突 |
| `/output/<path:filepath>` vs 新增的任何 `/output/*` | **无新增** |

**拆分后的注册顺序不影响匹配**，因为没有任何两个路由的静态前缀重叠到「谁先谁赢」的程度。

**唯一需要注意的**：`/v5` 与 `/v5/` 是同一端点的两个装饰器，不是两个端点。拆到 `v5_system_api.py` 时必须**保留双装饰器**，否则 `/v5`（无斜杠）会 404。

---

## 7. 前端调用点对照

**每一个被修改的端点，都必须确认前端调用方式不变。**

| 端点 | 前端调用点 | 是否需改前端 |
|---|---|---|
| R01 `/agent/chat` | `teeth_viewer_web.html:3103` | **否**（响应文案变化，逻辑不变） |
| R05 `/agent/v3/chat` | `:3052` | **否**（Q9.2 已核验，前端支持 `needs_confirmation`） |
| R07 | **无前端调用** | — |
| R23/R24 | `:4027`、`:4053` | **否**（只判断 `data.code`） |
| V01 | `workbench.html` | **待核验**（M1.2 未读 V5 前端调用） |
| V02 | `workbench.html` | **待核验** |

**R07 无前端调用是一个重要事实**：V4 前端的确认按钮走的是 R05 重发，不是 R07。**这印证了 D08 Q9.1 的发现。**

---

## 8. 未验证项（本轮已核验 1 项，结果改变了方案）

### 8.1 V5 前端如何调用 V01（已核验）

```javascript
// src/ui/v5/js/api_client.js:44-48
chat({ sessionId, message, clientMsgId, action, confirmStep, fileIds }) {
  return request('POST', '/api/v5/chat', {
    body: { session_id: sessionId, message, client_msg_id: clientMsgId,
            action: action || null,
            confirm_step: confirmStep || null,     // ← 只有 step_id
            file_ids: fileIds || [] },
  });
}
```

```javascript
// src/ui/v5/pages/workbench.html:426-429
async function confirmStep(stepId) {
  const d = await api.chat({ sessionId: store.sessionId,
    message: `确认步骤 ${stepId}`, action: 'confirm',
    confirmStep: stepId, clientMsgId: newClientMsgId() });
}
```

**结论：V5 前端确认时只传 `confirm_step`，不传任何指纹。**

**这导致 D08 的指纹方案会直接打破 V5 工作台**：加了 `fingerprint` 校验后，前端不传 → 403 → 用户点「✓ 确认执行」无反应。

### 8.2 三个可选方案

| 方案 | 做法 | 前端改动 | 安全性 |
|---|---|---|---|
| **A 后端下发指纹，前端回传** | `waiting_confirmation` 响应加 `confirm_fingerprint`；前端存下并在确认时回传 | **4 处小改动** | **高** |
| B 用 `client_msg_id` 当指纹 | 前端已传 `client_msg_id` | 0 | **低**：它是客户端生成的随机串，与操作无绑定，等于没加 |
| C 指纹可选，缺失时只校验 `step_id` | 不改前端 | 0 | **中**：保留 EM-03 的「5 词盲打」漏洞 |

**选定 A。** 理由：B 完全不解决问题；C 保留了 D04 A-5 的核心漏洞。

### 8.3 方案 A 的具体改动（4 处）

| # | 文件 | 改动 | 行数 |
|---|---|---|---|
| 1 | `src/server/v5_chat_api.py` | `waiting_confirmation` 响应加 `confirm_fingerprint` | +2 |
| 2 | `src/ui/v5/js/api_client.js` | `chat()` 增加 `fingerprint` 参数并放进 body | +2 |
| 3 | `src/ui/v5/pages/workbench.html:411-419` | 渲染确认按钮时保存指纹到 `store` | +2 |
| 4 | `src/ui/v5/pages/workbench.html:426-429` | `confirmStep()` 传入指纹 | +1 |

**这是一次「后端安全改造引发的必要前端改动」。**

**它必须记入 D13 的文件冲突矩阵**，因为：
- `workbench.html` 与 `api_client.js` 在 M1 的实施计划里**从未被任何 Step 列入修改范围**
- 如果不登记，实施时会出现「后端改完，前端不可用」的僵局

### 8.4 对 `S-P0-7` 范围的影响

`S-P0-7`（四入口接入 + E4 移除授权）的改动文件从 **3 个增至 5 个**：

| 原计划 | 实际需要 |
|---|---|
| `v5_agent_api.py` | `v5_chat_api.py`（拆分后） |
| `app.py` | `app.py` |
| `chat/agent.py` | `chat/agent.py` |
| — | **`src/ui/v5/js/api_client.js`**（新） |
| — | **`src/ui/v5/pages/workbench.html`**（新） |

**这是 M1.2 的一个实质性发现：安全改造会波及前端，而 M1 的实施计划没有为此留出位置。**

---

## 9. 其余未验证项

| # | 项 | 说明 |
|---|---|---|
| 1 | `/api/v5/plans/<plan_id>` 的 O(n) 遍历是否有性能问题 | 200 条任务时约 200 次 dict 比较，**当前可接受** |
| 2 | 是否存在外部脚本调用 V4 路由 | 未知；若有，R05 的行为变化会影响它 |
| 3 | `workbench.html` 是否有其他确认入口 | 需 `grep` 全文确认（本轮只看了 `:411-429`） |

---

## 9. 一句话结论

**35 个已确定端点里，9 个要改，其中 7 个在 V4、2 个在 V5；而真正需要动前端的只有 1 个——`workbench.html`，因为 V5 的确认流程要新增指纹。**
