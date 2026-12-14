# RE.0 云端 AI 配置使用说明（即插即用）

## 一、最快上手（用户只需填一次）

1. 启动工作站：`scripts/start_re0_workstation.bat`（或 `.venv\Scripts\python.exe run.py`）。
2. 浏览器打开 `http://localhost:8000/` → **系统设置 → AI 配置**（也可直接访问 `/v5/pages/ai.html`）。
3. 在「添加 / 修改模型服务」中填写：
   - **供应商名称**（自定义，如 `deepseek`）；
   - **协议**：OpenAI Compatible（多数服务）或 Anthropic；
   - **API 地址**：如 `https://api.deepseek.com/v1`；
   - **API Key**：只写入本机加密文件，**不回显、不进日志、不进 Git**；
   - **模型名称 / ID**：如 `deepseek-chat`；逻辑名称可留空自动生成。
4. 点击 **一键配置并启用**：自动完成格式校验 → 凭证加密保存 → 连通性测试 →
   拉取/验证模型 → 能力检查 → 保存并激活路由 → **一次真实调用**确认可用。
5. 在「任务使用模型」为各任务选择模型 → **保存任务分配**（立即生效）。

完成后，Agent 对话、中央决策、VLM 图像理解、角色大脑全部走你配置的云端 API。
无需安装本地 LLM/VLM、无需改代码、无需重启服务。

## 二、接口与协议

- **OpenAI Compatible**：`POST {base_url}/chat/completions`，Bearer key；
  适用于 OpenAI、DeepSeek、Moonshot、通义兼容模式、自建 vLLM 等。
- **Anthropic**：`POST {base_url}/messages`，`x-api-key` + `anthropic-version`。
- 拉取模型列表：`GET {base_url}/models`（只读，不产生费用）。

## 三、任务路由

`default`、`brain.decide`（中央决策）、`chat.reply`（对话）、`chat.route`（意图）、
`vlm.qc`/`vlm.describe`（图像）、`avatar.decide`（角色大脑）。
每个任务可独立指定模型；未指定的走 `default`。

## 四、安全与隐私

- API Key 使用 Windows DPAPI 加密存 `configs/.ai_keys.enc`（非 Windows 用本机随机 key），
  该文件与 `configs/ai_models.json` 均已 gitignore；前端只见 `key_set` 布尔。
- **患者影像外发默认关闭**。QC 链路默认不发影像；如需外发，勾选「允许将患者影像发送
  到已配置的云端模型」，并自行确认目标供应商的数据处理合规与授权边界。
  每次外发决策写入 `logs/aiapi/privacy_audit.jsonl`（只记元数据，不记正文/路径/患者标识）。
- 调用统计（次数/token/延迟/费用）在 AI 配置页底部；无单价不编造费用。

## 五、可靠性开关（环境变量，可选）

| 变量 | 默认 | 作用 |
|---|---|---|
| `RE0_AI_MODE` | `auto` | `auto` 云端优先/本地回退；`cloud` 强制云端；`local` 强制本地 |
| `RE0_AI_ALLOW_EXTERNAL_IMAGES` | 关 | 显式开启患者影像外发（等同界面勾选） |
| `RE0_AI_RPM` | 60 | 每供应商每分钟调用上限（超限明确拒绝，不排队扣费） |
| `RE0_AI_MAX_CONCURRENCY` | 4 | 每供应商并发上限 |
| `RE0_AI_MAX_COST_PER_CALL_USD` | 无限 | 单次调用费用上限（需配置单价才生效） |
| `RE0_AI_DAILY_COST_USD` | 无限 | 当日累计费用上限 |
| `RE0_AI_LOCAL_DISABLE` | 关 | 退出本地小模型：设为 1 后不再加载本地 LLM/VLM，未配云端则明确报错 |
| `RE0_AI_NO_PROXY` | 关 | 云端请求直连（排障用） |

## 六、本地小模型退出（推荐顺序）

1. 按第一节完成云端配置并通过「一键配置并启用」真实调用验证。
2. 运行一段时间，确认「调用状态与费用」有真实记录、各任务模型正常工作。
3. 设置 `RE0_AI_LOCAL_DISABLE=1`：此后 `run.py` 不再拉起本地 VLM，业务入口
   也不再加载本地 2B/4B 模型；未配云端时会明确报错而非静默回退。
4. 医学 3D U-Net / 网格处理 / 病例数据**不受影响**，继续本地运行。
5. 权重与历史代码暂不删除（保留可恢复快照）；确认无其他依赖后再单独清理。

## 七、故障排查

- 「连接状态=未配置」：检查 `configs/ai_models.json` 是否存在、provider/model 是否启用。
- 「供应商健康=异常」：查看错误原因（多为 base_url 错误、Key 无效或网络/代理）。
- 配置修改后无需重启：客户端按 revision 自动热加载；也可点「刷新」。
- API 不可用时系统**明确报错并回退规则层**，不会伪造成功。
