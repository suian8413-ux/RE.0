# UI：自动 / 手动模式 + 聊天面板

日期：2026-10-23

> **历史记录提示（2026-11-04）**：本文关于"模型版首次聊天时懒加载
> Qwen2-VL-2B / 约 4 GB 显存"的描述已过时。当前 `run.py` 在**启动时**
> 于独立 venv 拉起 VLM 服务，主服务通过 `HttpVLMClient` 调用，不在主进程加载权重；
> 默认模型为 `Qwen3-VL-4B-Instruct` + NF4（显存约 2.71 GB）。
> 以 `README.md` 与 `run.py` 为准。

## 交互

```text
左上角：[手动] [自动]

手动：保留原来的上传 / 分割 / 查看器 / 历史记录 / 高级设置
自动：隐藏手动面板、页头页脚，左侧只剩：
      [手动] [自动]
      RE.0 助手
      聊天消息
      输入框 [发送]
```

右侧 3D 视口在两种模式下都保留。

## 聊天里上传文件（2026-10-23 追加）

输入框左侧新增 📎：

1. 选择 `.obj/.ply/.stl` 后，右侧查看器**立即本地预览**；
2. 输入框上方显示附件 chip，可点 ✕ 移除；
3. 发送时用 multipart 上传到 `/agent/chat`；
4. 服务端先做预检：
   - `JawClassifier` 判上下颌；
   - `chat/preflight.py` 用 `area/hull_volume` + 最大边界环比例做“牙龈/牙冠域”启发式提示；
5. 然后按用户话术路由：
   - “分割” → `run_segmentation`（先确认）；
   - “查看” → 文件已在右侧查看器加载；
   - “有没有牙龈/检查/分析” → 返回预检结果；
   - 没有明确指令 → 返回预检结果并询问“分割还是查看”。
6. 分割确认完成后，后端返回 `sample_name`，前端自动调用
   `loadSampleTeeth(sample_name)`，把每颗牙 GLB 加进右侧 3D 视口，
   并刷新历史记录——不会再只回一句文字；
7. 如果 `output/<样本>` 已有结果，聊天分割会自动改用
   `output/<样本>_chat_<时间戳>`，不再报 `output_exists`，也不覆盖旧结果。

## VLM 自检

```text
GET /agent/vlm/status
```

如果 `RE0_VLM_URL` 已设置，返回独立 VLM 服务的 `/health`（model_path/device）；
否则返回主进程内 VLM 的依赖/权重检查。

`run.py` 启动时会在 Day 1 的 spike venv 里拉起
`scripts/vlm_service.py`，并打印：

```text
[VLM] 启动独立服务: D:\RE.0_vlm_spike\.venv\Scripts\python.exe
[OK] VLM 服务就绪: http://127.0.0.1:8010
```

主服务不需要 transformers；VLM 失败只影响“模型版”，规则版继续可用。

### 预检的边界

- 判颌是训练过的分类器，可靠；
- 牙龈判断是**启发式**（10 例观察阈值），界面/回复必须写“仅供参考”；
- 没有同名标注时，后端不能自动切冠；会按 `mode=no_cut` 处理并在确认文案里说明；
- 输入 “切冠分割” 但无标注时，直接告知无法自动切冠，不静默执行。

## 规则版 / 模型版切换

聊天标题栏右侧新增：

```text
[规则版] [模型版]
```

- 默认规则版；
- 点“模型版”后，请求带 `agent_mode="vlm"`，服务端懒加载 Qwen2-VL-2B；
- 加载失败自动回退规则版，并返回 `agent_warning`；
- 附件消息为了拿到路径/预检结果，固定走规则路由；纯文本走所选模式。

## 新增接口

```text
POST /agent/chat
body: {"message": "...", "session_id": "..."}
resp: {
  "code": 0,
  "session_id": "...",
  "reply": "...",
  "intent": "list_samples",
  "tool_calls": ["list_samples"],
  "citations": [{"path": "...", "heading": "...", "lines": "..."}],
  "pending_action": null,
  "agent_mode": "rule" | "vlm"
}
```

- 每个浏览器 session 一个 `ChatAgent`；
- 全局锁串行执行，避免两个标签页同时调工具；
- `pending_action` 由前端渲染「确认 / 取消」按钮，点击后发送 `y` / `n`；
- SAFE_ACTION（分割/渲染）必须确认后才执行；
- 危险请求在 ChatAgent 层拒绝。

## 默认规则版 / 可选 VLM

默认用规则版 ChatAgent（快、不占显存）。

要启用 Qwen2-VL-2B 路由，启动服务器前设置：

```bat
set RE0_CHAT_VLM=1
python run.py
```

首次聊天会加载 Qwen2-VL-2B（约 4 GB 显存、10 s 左右）；界面右上角显示 `VLM`。
VLM 失败/JSON 非法/低置信度会自动回退规则版。

## 前端实现

- `setUIMode('manual'|'auto')` 切换 `#sidebar.auto-mode` / `#sidebarBody.auto-mode`；
- 自动模式 CSS 隐藏所有 `.sidebar-section`、页头、页脚；
- 聊天消息支持：
  - 用户/助手气泡；
  - 引用 `path:lines`；
  - 确认/取消按钮；
  - 错误气泡；
  - 请求中 typing；
- `session_id` 存在 `sessionStorage`，刷新页面后保持同一会话；
- 分割/渲染完成后自动刷新历史记录。

## 验证

- `node --check`：前端 module 语法 OK；
- Flask test client：
  - `/viewer` 包含 `modeManualBtn`、`modeAutoBtn`、`autoPanel`、`chatMessages`；
  - `/agent/chat` 列出病例 / 解释 FDI / 项目 RAG 均返回 `code=0`；
  - 分割请求返回 `pending_action`，未确认不执行；发送 `n` 取消；
- `tests/test_agent_chat.py` 10/10（含附件路由、预检、分割确认）。

## 已知限制

- 自动模式没有手动面板里的「服务器地址」输入，依赖当前页面 origin；
  远程访问时通过 `http://IP:8000/viewer` 打开即可；
- 聊天 UI 没有流式输出，长任务（渲染约 1 分钟）会一直显示“正在思考…”；
- VLM 默认不加载；要 VLM 需 `RE0_CHAT_VLM=1`；
- QC Evaluator 还没接成聊天工具，暂时只能 CLI 跑。
