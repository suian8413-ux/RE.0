# Antigravity 模型调用地区资格异常 — 只读诊断报告

- 审计时间：2026-11-28 10:38–10:44（GMT+8）
- 审计性质：**只读**。未修改系统、账号、网络、DNS、防火墙或 Antigravity 配置；未删除任何日志/缓存/会话/用户数据；未进行身份验证、未切换账号、未购买订阅、未绕过地区限制。
- 审计对象：Google Antigravity 桌面客户端（Windows，用户 `岁安`）
- 评级：**PARTIAL**（已定位到错误产生的服务与阶段，但"服务端为何将请求识别为 CN"的关键证据仍不足）

> 隐私声明：本报告不包含 OAuth Token、Cookie、API Key、完整邮箱、完整 IP 或个人身份信息。所有 IP 仅保留国家/省级信息并做掩码；账号标识一律以 `[REDACTED]` 表示。

---

## 0. 结论摘要

**已证实**：报错并非账号年龄、OAuth 登录、DNS 或代理连接故障，而是 **Google 后端在资格/配额检查阶段返回 HTTP 403 `PERMISSION_DENIED`**。服务端在一条错误中明确写明 `Detected location: CN.`；在另一条中返回 `UNSUPPORTED_LOCATION`（`error_number: 1008`，域 `cloudaicompanion.googleapis.com`）。模型列表获取（`fetchAvailableModels`）成功，但实际生成请求在 10:42:19、10:42:26 两次收到同源 403 —— 即"可见但不可调用"成立。

**尚未确定**：当前出口代理（127.0.0.1:65532）经最小化探测为美国加州出口，与服务端"检测到 CN"矛盾。矛盾原因（按域名分流、子进程代理环境差异、服务端采用非 IP 信号、或探测时点与故障时点状态不同）**没有日志或响应证据可以定论**。由于只读原则及"不得大量发起真实模型请求"的要求，本阶段未做模型级验证。

---

## 1. 实际故障链路

完整链路（时间来自 `language_server.log`，均为 2026-11-28）：

| 阶段 | 时间 | 事件 | 结果 |
|---|---|---|---|
| 启动 | 10:21:46.973 | 语言服务器 2.36.0 启动（PID 30420，父进程 Antigravity 主进程 33996） | 成功 |
| 认证 | 10:21:47.133 | `Auth succeeded, refreshing features and managers` | 成功 |
| 账号状态 | 10:21:47 / 10:22:38 | `SetProjectID/SetLocation/SetUserTier` 均为空；`has_token=true`、`valid=true` | 认证有效，但未加载项目/层级上下文 |
| 登录 | 10:22:03–10:22:38 | `attempt=2` 完整 OAuth loopback 流程，`outcome=success` | 成功 |
| 模型列表 | 10:21:50.819 起，共 7 次 | `GET .../v1internal:fetchAvailableModels` | 成功（日志无错误），模型列表可见 |
| 路由开关 | 10:21:50.862 | `UseAICodeMendel routing switch changed: false -> true` | 启用 AICode 通道 |
| **首次资格拒绝** | 10:21:52.442 | `aicode_scope.go:335: AICode rejected request with LOCATION_NOT_ELIGIBLE; hiding AICode-backed flags on CCPA fallback` | 客户端隐藏 AICode 特性 |
| **服务端地区拒绝** | 10:22:38.601 起，每约 60 秒重复 | `fetch_config` 403：`Your location is not eligible for this service at this time. Detected location: CN.` → `falling back to CCPA` | AICode 通道不可用，回退 CCPA |
| **配额/资格拒绝** | 10:22:39.471 起反复 | `retrieveUserQuotaSummary` 403：完整 JSON 错误体（见第 3.4 节） | 缓存刷新失败 |
| **实际模型请求被拒** | 10:42:19.502、10:42:26.529 | `agent executor error: generating and executing: transport error (PermissionDenied, HTTP 403): Your current account is not eligible for Gemini Code Assist for individuals…` | 请求阶段被服务端拒绝，**非**仅"列表可见" |
| 缓存重试 | 10:22–10:43 持续 | `cache.go:169 Singleflight refresh failed`、`cache.go:201 Failed to refresh cache in background` | 非一次性旧缓存，属持续实时失败 |

**结论**：故障链路为 `选择模型 → 客户端生成请求 → 服务端资格/地区检查（fetch_config 与 quota summary 先失败）→ 请求被 403 拒绝 → 客户端回退/隐藏特性 → UI 显示错误文案`。错误文案来自 Google 后端响应体，由 Antigravity 客户端呈现，**不是客户端凭空映射出的本地字符串**（`http_helpers.go:1026` 记录了 Google 返回的原始 JSON）。

---

## 2. 模型可见性与可调用性对照表

> 说明：日志中的错误行**未打印具体模型名**，因此无法在本阶段给出 Gemini/Claude 各型号的逐一结论。表中"未知"项不做推测。

| 分类 | 证据状态 | 具体依据 | 结论 |
|---|---|---|---|
| 模型列表可见 | 已证实 | `fetchAvailableModels` 被调用 7 次且无错误输出；UI 中 Gemini/Claude 均可见（用户报告） | 列表来自服务端接口，非硬编码；**可见性不等于可用性** |
| 请求前被资格检查拦截 | 已证实 | `aicode_scope.go:335` 在 AICode 请求阶段隐藏 flags；`fetch_config` 403 后回退 CCPA；`retrieveUserQuotaSummary` 403 | 资格检查发生在**生成请求之前/伴随**的配置与配额阶段 |
| 请求发送后收到服务端错误 | 已证实 | `agent executor error ... transport error (PermissionDenied, HTTP 403)` 两次（10:42:19、10:42:26） | 至少有实际生成请求被服务端拒绝；该错误文案与 quota 错误同源 |
| 能够正常发起请求（成功返回） | **未知** | 日志中没有任何生成成功记录 | 不能因可见就认定可用 |
| Gemini 与 Claude 是否使用不同认证/通道 | **未知** | 仅见平台级双通道：AICode（fetch_config）与 CCPA 回退、`UseAICodeMendel` 开关；未见按模型名的路由记录 | 存在通道切换机制，但无法归属到具体模型 |
| 仅显示在列表 | 已证实（当前会话） | 所有观察到的生成尝试均失败；无成功生成记录 | 当前会话中"可见但不可调用" |

---

## 3. 四层证据

### 3.1 账号层

- **已证实**：认证成功（`Auth succeeded`；`has_token=true`；`valid=true`）。`login_telemetry.go:232 outcome=success session_mode=loopback`。
- **已证实**：本会话只有一个登录身份上下文（`app_storage.json` 中一个 `lastLoginUsername`，已脱敏），`lastLoginIsGcpTos=false`，与个人版 "Gemini Code Assist for individuals" 的错误文案一致。
- **已证实**：错误触发后 `SetProjectID/SetLocation/SetUserTier` 均为空，说明项目/层级上下文未被填充。
- **未知**：当前账号是否与"此前查看 Google 服务条款页面"的账号一致 —— 本地无任何此前检查记录，无法核对。`main.log` 中多次 `AuthBootstrap`/不同本地 hub 端口属于多次客户端启动，不构成多账号证据。
- **已排除**：OAuth 登录失败/token 失效（日志显示成功）；年龄验证问题（无任何相关日志或服务端 reason）。

### 3.2 地区层

- **已证实**：服务端明确返回 `Detected location: CN.`（`aicode_fallback.go:117`，共 26 处），这是**服务端响应文本**，不是客户端推测文案。
- **已证实**：另一次服务端响应为 `UNSUPPORTED_LOCATION`，`domain=cloudaicompanion.googleapis.com`，`error_number=1008`，`uiMessage=true`，HTTP 403 / `PERMISSION_DENIED`。
- **已证实**：客户端传给服务端的 `SetLocation` 值为空字符串 —— 服务端检测不来自客户端显式提交的位置参数。
- **已证实**：账号关联国家/地区为美国 —— 来自用户陈述，**本地无独立证据可复核**（未读取 Google 账号页面）。
- **未知**：服务端"检测 CN"具体依据的是该请求出口 IP、账号注册/付款地区、token 签发上下文，还是其他信号。日志未提供。

### 3.3 网络层（严格只读）

- **已证实**：Antigravity 主进程 PID 33996（父进程 explorer.exe，10:21:45 启动）；语言服务器 PID 30420。
- **已证实**：系统/用户代理配置为 `http://127.0.0.1:65532`（注册表 `ProxyEnable=1`、`ProxyServer`；用户环境变量 `HTTP_PROXY/HTTPS_PROXY/ALL_PROXY` 亦为 65532）。该端口由 `nano.exe`（PID 26616，父进程 explorer.exe）监听，存在大量活动连接。
- **已证实**：语言服务器 PID 30420 与 65532 之间存在多个 `Established` 连接；无到 Google 公网 IP 的直连连接（非回环连接为空）。说明语言服务器流量确实经过该代理。
- **已证实**：本 Agent shell 中的 `http(s)_proxy=127.0.0.1:50790` 属于 WorkBuddy 沙箱进程（`sandbox-cli.exe` PID 48424），**不应假定为 Antigravity 继承的代理**。
- **已证实（最小化探测）**：经 65532 出口探测得到 `country=US, region=California`；直连与 50790 得到 `country=CN, region=Shandong`。仅做 3 次普通 HTTP 探测，未发起任何模型请求、未消耗模型额度。
- **已证实**：DNS 正常解析 `daily-cloudcode-pa.googleapis.com` 等至 Google IP（172.217.x.x），无 DNS 劫持迹象。
- **已证实**：错误全部为应用层 HTTP 403，未见 TLS 握手失败、连接超时、`ERR_NAME_NOT_RESOLVED` 等网络层错误。
- **推测（证据不足）**：由于当前代理探测为 US 而服务端报告 CN，可能存在按域名分流（googleapis.com 走 CN 直连而其他域名走 US）、子进程环境变量差异、探测时点与故障时点代理状态不同、或服务端采用非 IP 信号。四者均**未被证实**。
- **已排除**：代理"完全不可用"（有活动连接且探测成功）；DNS 故障；TLS/连接超时。
- **旁证（与根因无关）**：`main.log` 中大量 `Failed to proxy request to http://localhost:<port>/?token=... net::ERR_CONNECTION_REFUSED`，指向本地 hub/sidecar 回调端口（存在多个 `hub_*.json` 历史文件）。属于本地会话端口失效，**与 Google 403 无因果关系**。

### 3.4 模型服务层

- 服务端原始错误体（`daily-cloudcode-pa.googleapis.com/v1internal:retrieveUserQuotaSummary`）：
  - `code: 403`；`status: PERMISSION_DENIED`
  - `message: Your current account is not eligible for Gemini Code Assist for individuals because it is not currently available in your location.`
  - `reason: UNSUPPORTED_LOCATION`；`domain: cloudaicompanion.googleapis.com`
  - `metadata: { "uiMessage": "true", "error_number": "1008" }`
- 第二个服务端错误（`fetch_config`）：`PERMISSION_DENIED (code 403): Your location is not eligible for this service at this time. Detected location: CN.`
- 第三个服务端错误（生成请求）：`transport error (PermissionDenied, HTTP 403)` — 同一资格文案。
- **已证实**：三个不同接口（配置、配额、生成）返回同一资格类拒绝，说明问题在**服务级资格判定**，不是单接口故障。
- **已排除**：配额耗尽（`RESOURCE_EXHAUSTED`/quota exceeded 类文案未出现，仅有 quota summary 被 403 拒绝）；模型服务不可达。

---

## 4. 真实根因判断

### 已证实
1. 直接根因：**Google 后端对当前账号/请求执行 Gemini Code Assist for individuals 的地区资格检查并返回 HTTP 403 `UNSUPPORTED_LOCATION`**；服务端同时明确报告检测到 CN。
2. 模型列表获取成功而生成失败：**可见性与可调用性被不同的服务接口控制**（`fetchAvailableModels` 成功 vs 配置/配额/生成 403）。
3. 认证、年龄、代理连通性、DNS、TLS、配额耗尽均**不是**本次故障原因。

### 推测（未证实，不作为结论）
1. 服务端看到的出口与当前探测到的 65532 美国出口不一致，可能源于按域名分流或不同子进程继承不同代理环境。
2. 服务端可能综合使用账号地区/付款资料等信号，而不仅是请求 IP。

### 未知（关键缺口）
1. 服务端为何在代理当前显示 US 出口的情况下仍检测到 CN。
2. Gemini 与 Claude 各型号是否走不同认证/请求通道，以及是否存在任一型号当前可用。
3. 当前账号是否与用户此前查看 Google 服务条款页面时的账号一致。
4. 客户端缓存的模型列表是否来自更早的可用状态（无法在只读前提下确认缓存新鲜度）。

---

## 5. 客户端错误映射与缓存问题

- **存在客户端错误映射，已证实**：`aicode_scope.go:335` 明确将服务端的 `LOCATION_NOT_ELIGIBLE` 映射为"隐藏 AICode-backed flags"，并回退 CCPA（`aicode_fallback.go:117`）。这解释了"列表可见但特性被隐藏/不可用"的 UI 表现。
- **存在缓存机制，已证实**：`cache.go:169/201` 显示 `retrieveUserQuotaSummary` 的刷新与后台刷新均失败。
- **不是"旧缓存导致误报"，已证实**：403 在 10:22–10:43 持续、实时重复出现，且生成请求也收到同源 403；不能归因于陈旧缓存。
- **仍未知**：模型列表缓存是否陈旧（见第 4 节未知项 4）。

---

## 6. 最小风险解决方案（仅符合 Google 官方规则）

> 本阶段**未执行**以下任何一项；以下为建议，需你明确授权或自行决定。

1. **先核实资格来源（零风险）**：在 Google 官方渠道确认该个人账号在**你实际所在地区**是否属于 Gemini Code Assist for individuals 的受支持范围；核对此前服务条款页面所用账号与 Antigravity 登录账号是否为同一账号。不要修改账号国家/地区、付款资料或年龄。
2. **仅在官方支持范围内使用**：若该个人服务在你实际所在地不受支持，应停止依赖它，改用 Google 官方提供的、与你实际情况相符的其他合规途径；**不要**通过伪造所在地、切换账号或第三方绕过手段尝试恢复。
3. **如需进一步诊断（需你授权）**：在允许的前提下做一次受控对照——记录单次真实模型请求的时间点、同时抓取代理侧连接日志，以确认 Google 观察到的出口。该操作会产生一次模型请求，可能消耗少量额度；在获得你的明确许可前不会执行。
4. **联系官方支持**：可携带 `error_number=1008`、`UNSUPPORTED_LOCATION`、`Detected location: CN` 这些非敏感字段向 Google 官方支持咨询资格判定依据。

---

## 7. 下一步需要补充的证据

1. **语言服务器进程的环境变量**：需在不违反本机安全策略的前提下，读取 PID 30420 是否继承 `HTTPS_PROXY=127.0.0.1:65532` 或其它值（本次受工具安全策略限制未能读取）。
2. **代理客户端（nano.exe）的路由规则**：确认 `*.googleapis.com` 是否被排除在 US 出口之外；本次未找到可读取的配置文件，进程路径/命令行不可访问。
3. **一次受控模型请求的相关性证据**：请求时间戳 + 代理连接日志 + 服务端响应，用于确认服务端实际看到的出口（需授权，可能消耗额度）。
4. **账号一致性核对**：此前 Google 服务条款页面对应的账号（可用脱敏方式，如域名/后缀）与 `agy.onboarding.lastLoginUsername`（已脱敏）是否一致。
5. **模型级通道归属**：若可行，确认 Claude 与 Gemini 是否分别走 AICode / CCPA 通道，以及是否存在任一型号可成功调用。
6. **更早的历史日志**：当前仅有两个日志文件（`main.log`、`language_server.log`，均始于 11-27/11-28）；若此前有 OAuth 修复过程的日志，可能补充账号上下文线索。

---

## 最终评级

**PARTIAL** —— 已定位故障发生在服务端地区资格检查（证据充分：原始 403 JSON、`Detected location: CN`、生成请求同源 403），并排除了年龄、OAuth、DNS、TLS、代理失效、配额耗尽等因素；但"服务端为何识别为 CN"这一关键问题缺乏直接证据，且模型级可调用性未验证，因此不满足 PASS 条件。
