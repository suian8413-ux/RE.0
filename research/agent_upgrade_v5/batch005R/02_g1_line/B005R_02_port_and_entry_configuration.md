# B005R-02 端口与四层地址配置

**批次**：`V5-BATCH-20261107-005R`｜**任务**：B005R-02
**权限**：R0 只读｜**本文件未启动任何服务**
**目标**：确认「8031」是真实监听端口，还是仅浏览器入口地址
**结论（先说）**：**`run.py` 的监听端口硬编码为 8000，无法通过任何环境变量修改。`RE0_ENTRY_URL` 只改浏览器打开的地址，不改监听端口。因此「设 `RE0_ENTRY_URL=...:8031` 就能在 8031 验收」是不成立的。**
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 四层地址必须分开讨论

指令要求区分四者。逐层实测：

| 层 | 定义 | 实际来源 | 是否可配置 | 代码位置 |
|---|---|---|---|---|
| **L1 浏览器入口地址** | 启动后自动打开的 URL | `os.environ.get("RE0_ENTRY_URL", default)` | ✅ **可配** | `run.py:77-79` |
| **L2 HTTP 监听地址** | `app.run(host, port)` | `PORT = 8000` **硬编码**；`host="0.0.0.0"` 硬编码 | ❌ **不可配** | `run.py:74,200`；`app.py:1339` |
| **L3 API 请求地址** | 前端 `fetch` 的 base | `new URL(path, window.location.origin)` | ✅ **自动跟随页面** | `api_client.js:7` |
| **L4 SSE 连接地址** | 未来 `EventSource` 的 URL | 同 L3（契约要求） | ✅ 自动跟随 | `B005_01 §2.1`（契约） |

### 1.1 L1 的真相

```javascript
// run.py:74
PORT = 8000
// run.py:77-79
URL = os.environ.get(
    "RE0_ENTRY_URL",
    f"http://localhost:{PORT}/v5/pages/workbench.html")
```

`URL` 只被 `open_browser()`（`run.py:91-94`）使用 → `webbrowser.open(URL)`。

**所以 `RE0_ENTRY_URL` 的唯一作用是「启动 1.5 秒后让系统浏览器打开某个地址」。它不参与任何服务绑定。**

### 1.2 L2 的真相

```python
# run.py:200
app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False)

# app.py:1339（__main__ 分支，run.py 不走这里）
app.run(host="0.0.0.0", port=8000, debug=False)
```

**两处硬编码，都是 8000。**

**实测环境变量全集**（`grep -rhoE "RE0_[A-Z_]+" src/ run.py scripts/`）：

```
RE0_AGENT_PYTHON   RE0_CHAT_VLM   RE0_ENTRY_URL   RE0_OUTPUT_DIR
RE0_SEG_TIMEOUT    RE0_VLM_AUTOSTART   RE0_VLM_MAX_PIXELS   RE0_VLM_MODEL
RE0_VLM_PORT       RE0_VLM_PYTHON   RE0_VLM_QUANTIZE   RE0_VLM_URL
```

**没有 `RE0_PORT`，也没有 `RE0_HOST`。**

### 1.3 L3/L4 的真相（这是设计上的好消息）

```javascript
// api_client.js:7
const url = new URL(path, window.location.origin);
```

前端**全部使用相对路径 + 页面 origin**。因此：

- 若页面在 `http://localhost:8031/...` → API 自动请求 `http://localhost:8031/api/v5/...`
- 若页面在 `http://localhost:8000/...` → API 自动请求 `8000`

**L3/L4 无需任何配置。** 这消除了「前端硬编码后端地址」这一类常见故障。

---

## 2. 因此：当前无法在 8031 验收 —— 因果链

```
用户设 RE0_ENTRY_URL=http://localhost:8031/v5/pages/workbench.html
        ↓
run.py 读入 URL = http://localhost:8031/...
        ↓
但 PORT 仍为 8000 → app.run(port=8000)
        ↓
浏览器 1.5s 后打开 http://localhost:8031/...
        ↓
8031 无监听 → ERR_CONNECTION_REFUSED
        ↓
G1 验收在第 1 步（服务真实启动）即失败
```

**这不是「配置没设对」，是「配置项不存在」。必须列为 G1 启动前置项。**

---

## 3. 四个候选方案（本批次只评估，不执行、不改代码）

### 方案 1：改 `run.py`（R3）

```python
PORT = int(os.environ.get("RE0_PORT", "8000"))
HOST = os.environ.get("RE0_HOST", "0.0.0.0")
app.run(host=HOST, port=PORT, ...)
```

| 维度 | 评估 |
|---|---|
| 改动量 | 2 行 |
| 是否改业务逻辑 | 否（纯配置化） |
| 风险 | **低**，但属 R3 |
| 是否需重新评审 | 是（改主仓启动入口） |
| 优点 | 一劳永逸；后续所有隔离环境都能用 |

### 方案 2：`flask --app` 启动（零改动）

```bash
cd D:/RE.0_v5_g1
"D:/RE.0/.venv/Scripts/python.exe" -m flask --app src.server.app run \
    --host 127.0.0.1 --port 8031
```

| 维度 | 评估 |
|---|---|
| 改动量 | 0 |
| 依赖 | `create_app()` 已存在（`app.py:1315-1318`）→ Flask CLI 能发现 factory |
| 副作用差异 | **不执行** `run.py` 的：依赖自检、模型预加载、浏览器自动打开、VLM 启动 |
| 模型加载 | `get_model` 是 **lazy**（`app.py:145-146`）→ 首次请求才加载，首请求会慢数十秒 |
| 端口 | ✅ 由 `--port 8031` 控制 |
| 风险 | Flask CLI 在不同版本对 factory/`app` 全局的发现顺序不同；需实测确认它调用 `create_app()` 而非直接拿 `app`（两者结果相同，但 `create_app` 会 `makedirs(OUTPUT_DIR)`） |
| 是否需 R3 | **否** |
| 备注 | `--host 127.0.0.1` 足够本地验收；若要 0.0.0.0 需显式指定 |

### 方案 3：`python -c` 内联启动（零改动，最可控）

```bash
cd D:/RE.0_v5_g1
"D:/RE.0/.venv/Scripts/python.exe" -c "
import os, sys
sys.path.insert(0, os.getcwd())
from src.server.app import create_app
app = create_app()
app.run(host='127.0.0.1', port=8031, debug=False, use_reloader=False)
"
```

| 维度 | 评估 |
|---|---|
| 改动量 | 0 |
| 端口控制 | ✅ 显式，不依赖 CLI 行为 |
| 副作用 | 同方案 2（无预加载、无浏览器、无 VLM） |
| 风险 | 需 `cwd` 正确 + `src` 可导入；`python -c` 的 `sys.path[0]` 是 `''`（cwd），通常已足够 |
| 是否需 R3 | **否** |
| 优点 | 行为完全确定，不受 Flask CLI 版本影响 |

### 方案 4：接受 8000，不做隔离端口

| 维度 | 评估 |
|---|---|
| 前提 | 端口 8000 **当前无监听**（实测确认） |
| 风险 | **高**。若主仓服务同时启动，两者抢 8000；若主仓先起，隔离服务起不来（或反之）；且「访问 8000」无法区分是隔离服务还是生产服务 → **验收结论不可信** |
| 结论 | **不推荐**。8031 的价值不在端口号本身，而在「可区分」 |

---

## 4. 方案对比与建议

| 判据 | 方案 1（改代码） | 方案 2（flask CLI） | 方案 3（python -c） | 方案 4（用 8000） |
|---|---|---|---|---|
| 需 R3 | **是** | 否 | 否 | 否 |
| 端口可控 | ✅ | ✅ | ✅ | ❌ |
| 行为确定性 | 高 | 中（依赖 CLI） | **高** | — |
| 保留完整启动流程 | ✅ | ❌（无预加载/无自检） | ❌ | ✅ |
| 可区分生产/隔离 | ✅ | ✅ | ✅ | **❌** |
| 建议 | 中期采纳 | 备选 | **首选（G1 第一阶段）** | 否决 |

**建议路径**：

1. **G1 第一阶段用方案 3**（零改动、端口确定），验证「隔离是否真的隔离」——这一阶段**不需要**完整启动流程，只需要「服务能起 + 路径正确 + 生产哈希不变」；
2. **G1 第二阶段仍用方案 3**（浏览器验收不需要预加载；模型 lazy 加载可接受）；
3. **若后续需要完整启动流程**（含预加载、VLM、自动开浏览器），再走方案 1 的 R3 变更。

**为什么不让方案 1 成为前置**：G1 的目的是验证隔离，不是改代码。用零改动方案先拿到结论，比先改代码再验证更符合「最小侵入」原则。且若隔离本身有问题，改代码只是延后暴露。

---

## 5. 必须写入 G1 的端口断言

| # | 断言 | 检查方式 |
|---|---|---|
| P1 | 启动前 8031 **无 LISTENING** | `netstat -ano \| findstr :8031` 为空 |
| P2 | 启动前 8000 **无 LISTENING** | 同上（防止误连生产） |
| P3 | 服务实际监听 **8031** | 启动后 `netstat` 出现 `0.0.0.0:8031` 或 `127.0.0.1:8031` LISTENING |
| P4 | 监听进程 PID **属于本次启动的子进程** | 对比 `netstat` 的 PID 与 `Popen.pid` |
| P5 | `GET http://127.0.0.1:8031/api/v5/health` 返回 200 | 端点存在（`v5_agent_api.py:311`） |
| P6 | `GET http://127.0.0.1:8000/` **连接被拒** | 证明没有意外占用 8000 |
| P7 | 浏览器 `window.location.origin` == `http://127.0.0.1:8031` | DevTools Console 输出 |

**P3 与 P4 必须同时满足**：只看端口开放不够（可能是别的进程）；只看 PID 也不够（可能监听在别的端口）。

---

## 6. `RE0_ENTRY_URL` 的正确用法（若用方案 3）

方案 3 不走 `run.py`，因此 `RE0_ENTRY_URL` **完全不生效**（它是 `run.py` 的变量）。

若需要自动打开浏览器，可用方案 3 + 手动 `start http://127.0.0.1:8031/v5/pages/workbench.html`，或在验收脚本中用 headless 浏览器直接导航（`G1-A3`）。

**结论**：`RE0_ENTRY_URL` 在 G1 中**不应出现**在启动命令里——它会造成「设了但无效」的误解。

---

## 7. 本文件不能证明的事

| 事项 | 为什么 |
|---|---|
| 方案 2 / 方案 3 是否真能启动 | **未实测**（本批次禁止启动服务）。必须由 G1 第一阶段验证 |
| `create_app()` 是否会在无 `output/` 时正常 `makedirs` | 读码推断可以（`app.py:1317`），未实测 |
| Flask CLI 是否优先用 factory | 未实测；方案 3 正是为绕开此不确定性 |
| 8031 是否被其他工具占用 | 实测当前无监听，但验收时需复查 |

---

## 8. 状态

| 项 | 状态 |
|---|---|
| 8031 是否当前可配 | **否**（硬编码 8000） |
| 是否已修改启动代码 | **否** |
| 是否已启动服务 | **否** |
| 推荐启动方式 | **方案 3（`python -c` 显式端口）**，G1 第一阶段验证 |
| 是否需 R3 | **本批次不需要**；长期建议方案 1 |
| 当前 | `READY_FOR_USER_REVIEW` |
