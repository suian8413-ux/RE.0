# Antigravity 网络路由专项审计（只读）

- 审计时间：2026-11-28 10:52–11:07（GMT+8）
- 承接：上一轮 `ANTIGRAVITY_MODEL_ELIGIBILITY_AUDIT.md`（评级 PARTIAL）
- 性质：**只读**。未启用/修改 TUN，未切换节点或代理模式，未发送任何模型生成请求，未修改系统/账号/网络/客户端配置，未删除任何数据。
- 评级：**PASS**（针对本轮"网络路由"问题：路径证据充分；Google 地区资格判断逻辑本身仍属服务端黑盒，已明确划界）

> 隐私：不输出 Token、Cookie、API Key、完整邮箱、完整 IP 或节点订阅信息；仅保留网络层必要事实。

---

## 0. 关键情境变化（影响结论时效）

审计进行中（约 11:04:27）出现**非 reboot 的进程/状态突变**：

- 系统启动时间仍为 2026-11-27 17:19:38 → **未重启**。
- 原 Antigravity 主进程 33996、language_server 30420、nano.exe 26616 全部退出；nano.exe 以新 PID 52600 于 11:04:27 重启。
- 随之 `127.0.0.1:65532` 监听消失、TUN 接口 `Nano` 消失。11:05 的代理连通性测试返回 `无法连接到远程服务器`。
- 因此：**10:52–11:03 的快照反映"故障发生时"的真实路由；11:04 之后的状态属于代理重启过渡期，不能用来推翻前段证据。**

---

## 1. 域名路由对照表

证据等级：**[证实]** = 连接表/配置直接可见；**[推断]** = 由已证实事实推论；**[未确认]** = 无本地证据。

| 域名 | DNS 解析（本地） | 观察到的请求 | 实际路由 | 证据 |
|---|---|---|---|---|
| aicode.googleapis.com | A: 172.217.112–119.4（8 个）；AAAA: 2001:4860:484x:400:: | **日志中未出现该域名**。`fetch_config` 的 URL 未被打印，只有 `aicode_fallback.go:117` 的错误文本 | 无法按域名确认；但发起方 language_server 的全部非回环出口均为 65532 | 域名解析 [证实]；请求 [未确认]；通道归属 [推断] |
| daily-cloudcode-pa.googleapis.com | A: 172.217.112–119.4（8 个）；AAAA: 同上 | 多次：`loadCodeAssist`、`fetchAvailableModels`、`retrieveUserQuotaSummary` | language_server 无任何直连 Google IP 的连接；其 4 条非回环 Established 全部指向 `127.0.0.1:65532` → 该域名请求由 65532 承载 | 通道 [证实]；域名↔具体 socket 映射 [推断]（连接表不含目标主机名） |
| cloudcode-pa.googleapis.com | A: 172.217.112–119.4；AAAA: 同上 | 10:22:36 出现一次 `loadCodeAssist` | 同上，language_server 走 65532 | 同上 |
| oauth2.googleapis.com | A: 142.250.157.95；AAAA: 2404:6800:4008:c05::5f | 未打印 URL；10:22:03–10:22:38 OAuth loopback 登录 `outcome=success` | 浏览器/Electron 侧发起，非 language_server；本机无 token 交换的非回环连接快照 | 解析 [证实]；路由 [未确认]（登录成功仅证明可达，不证明路径） |

**关键限制**：Nano 无连接日志、`cache.db` 非 SQLite 且不含上述四个域名、Nano 程序目录/AppData 中无规则文件、hosts 文件无覆盖项。因此**任何声称"某域名被规则判定为 DIRECT"的结论都没有本地证据支撑**。

---

## 2. 已确认的代理路径

1. **language_server → 127.0.0.1:65532（证实）**
   - 采样时（10:52–11:03）language_server 共 12 条 TCP：4 条 Bound（0.0.0.0）+ 4 条 Established 到 `127.0.0.1:65532` + 2 条本机 gRPC 回环 + 2 条 Listen。
   - **非回环远程连接为 0**：没有到 172.217.x / 142.250.x 等 Google IP 的直连。上一轮"语言服务器确有到 65532 的活动连接、无直连"在本轮再次确认。
2. **Antigravity 主进程（证实）**：仅 1 条 `127.0.0.1:54958` 监听（language_server 的 host bridge）。主进程本身不承担 Google API 出口。
3. **Nano 监听与系统代理（证实）**：
   - 旧进程 26616 监听 `0.0.0.0:65532` 与 `127.0.0.1:62821`；新建进程 52600 在 11:05 时尚未监听 65532。
   - WinINET：`ProxyEnable=1`、`ProxyServer=http://127.0.0.1:65532`、绕过列表 `localhost;127.*;10.*;172.16–31.*;192.168.*`；`AutoConfigURL` 空、`AutoDetect` 空 → **无系统 PAC**。
   - 用户环境变量：`HTTP_PROXY/HTTPS_PROXY/ALL_PROXY=http://127.0.0.1:65532`、`NO_PROXY=localhost,127.0.0.1,::1`。
   - WinHTTP：`netsh winhttp show proxy` = **直接访问**（无代理）→ 走 WinHTTP 的组件会绕过 65532。
4. **TUN 当时处于启用状态（证实）**：
   - Nano 首选项 `flutter.proxyMode = "tun"`（文件 mtime 11:00:32）；程序字符串同时含 `mixed` 与 `tun` 两种模式。
   - 隐藏网卡 `Nano` / `phantom Tunnel`（Wintun，ifIndex 42）存在，IPv4 `172.19.0.0/30`、IPv6 `fdfe:dcba:9876::/126`；默认路由 `0.0.0.0/0 → 172.19.0.1`、`::/0 → fdfe:dcba:9876::1`，路由 Metric 0（WLAN 为 50）；TUN DNS `172.19.0.1` / `fdfe::1`。
   - 11:04 代理重启后该网卡消失。
   - **修正上一轮报告**：上一轮用 `Get-NetAdapter`（不含隐藏项）得出"无 TUN 适配器"的结论是**错误的**；本轮用 `-IncludeHidden` 与 PnP 枚举确认了 TUN 的存在。上一轮"无 TUN"的排除项应作废。
5. **出口国家探测（证实，最小化 3+4 次非模型请求）**：
   - 上一轮 10:44：65532 → US/California；直连 → CN/Shandong；50790（已消失的 Agent 沙箱代理）→ CN/Shandong。
   - 本轮约 11:03：直连 IPv4 → US/California；直连 IPv6 请求实际以 IPv4 返回 US/California；经 65532 的请求失败（连接被拒，与随后 11:04 的重启吻合）。
   - 解读：本轮"直连"结果转为 US，**与 TUN 当时承载默认路由一致**；但这只是出口探测，不等于 Google 服务端看到的结果。
6. **Google 服务端判定（证实，上一轮）**：`Detected location: CN.`（26 次）、`UNSUPPORTED_LOCATION` / `error_number=1008`、生成请求同样 403。

---

## 3. 无法确认的路径

1. **`aicode.googleapis.com` 是否存在/被实际调用**：日志无该主机名，仅 `fetch_config` 错误；不能把 `fetch_config` 等同于该域名。
2. **四个域名各自匹配到哪条规则（Proxy / DIRECT / 分流 / fake-ip）**：Nano 无本地规则文件、无连接日志；规则可能在服务端下发或内置于 Flutter 应用。无法确认。
3. **OAuth token 交换的具体出口**：登录在浏览器/Electron 侧完成，未捕获该进程连接；只能确认登录成功。
4. **域名 ↔ 65532 上具体 socket 的映射**：连接表只有 `127.0.0.1:65532`，不含 CONNECT 目标主机名。
5. **"服务端为何检测 CN"与"65532 探测为 US"的矛盾**：可能涉及 DNS/fake-ip、WinHTTP 直连、TUN 启用时点、或服务端采用非 IP 信号；无一项有日志/响应证据定论。
6. **11:04 代理重启的原因**：未完成，不做推测；可能是客户端崩溃/手动重启/网络切换，无证据。
7. **PAC 与 BeyondCorp**：`main.log` 仅有 `No local BeyondCorp PAC file found`（Electron 内置 webview 探测），系统层面无 PAC；两者不是一回事。
8. **IPv6 出口**：DNS 有 AAAA，但系统层面 0 条 IPv6 Established；直连 IPv6 探测回落 IPv4 → **没有证据表明存在可用的独立 IPv6 出口路径**。Teredo 接口有 `::/0` 路由但无活动连接。

---

## 4. TUN：能解决什么，不能解决什么

**只做能力边界说明，不建议使用它改变地区识别（那属于绕过地区限制，本审计禁止且不支持）。**

- **能解决的网络技术问题**：
  1. 捕获"不读取 `HTTP_PROXY` 环境变量"的进程（Go 语言服务器、部分 Electron/Chromium 网络栈），使流量物理上经隧道出口，而不是留在本地直连路径。
  2. 统一 IPv4/IPv6 默认路由与 DNS（`172.19.0.1`/`fdfe::1`），避免双栈不一致或 DNS 泄漏。
  3. 消除 WinINET（有代理）与 WinHTTP（直连）之间的分裂，消除 `NO_PROXY`/`ProxyOverride` 造成的按应用绕过。
- **不能解决的地区资格问题**：
  1. `UNSUPPORTED_LOCATION` 是 Google 服务端对**账号 + 请求上下文**的资格判定，返回 HTTP 403；TUN 不改变账号地区、付款资料或 Google 的服务可用范围。
  2. `error_number=1008` 与 `Gemini Code Assist for individuals` 文案来自服务端；即使出口 IP 改变，账号资格、服务条款地区、配额层级的判定逻辑不受本机 TUN 开关影响。
  3. 模型列表可见性与可调用性的差异（fetchAvailableModels 成功 vs 生成 403）是服务端权限分层，不是路由可达性问题。
  4. 若服务端确因 IP 判定 CN，TUN 只能改变"它看到哪个出口 IP"这一技术输入，**不能保证**资格检查通过；用 TUN 去影响该判定属于绕过尝试，不在合规方案范围内。

---

## 5. 是否还有值得调查的网络层故障

| 项 | 判断 | 理由 |
|---|---|---|
| language_server 出口 | 已查清 | 全部非回环流量走 65532，无直连；无需再查 |
| 系统 PAC / hosts 覆盖 | 已排除 | 无 PAC、无 hosts 覆盖 |
| IPv6 独立出口 | 基本排除 | 有 AAAA 但无活动 IPv6 连接，探测回落 IPv4 |
| `main.log` 大量 `ERR_CONNECTION_REFUSED`（localhost 回调端口） | **与根因无关，但属真实本地故障** | 指向失效的 hub/sidecar 回调端口（多个 `hub_*.json` 历史文件），属会话/端口生命周期问题；可另案处理 |
| `sidecar swarm/swarm_board exited with error: exit status 1`（反复） | 非网络层根因 | 本地 sidecar 进程失败；与 403 无因果关系 |
| WinHTTP 直连 vs WinINET 代理分裂 | **值得进一步查（需授权）** | 若有组件走 WinHTTP，会绕过 65532；但 language_server 已证实走 65532，故不是当前 403 的解释 |
| Nano 规则 / CONNECT 日志 | **最值得补的证据，但本地缺失** | 无规则文件、无连接日志；需客户端自身导出（只读操作，需你确认导出方式） |
| 11:04 代理重启与 TUN 状态切换 | 值得关注 | 证据窗口被中断；若继续排查需先在稳定状态下复现快照 |

---

## 6. 与上一轮报告的关系（结论对照）

- 强化：`fetchAvailableModels` 成功而生成 403 → "可见但不可调用"仍成立；网络层已排除"代理完全不通"与"DNS/TLS 故障"。
- 修正：上一轮"无 TUN 适配器"的排除项作废；TUN 实际存在且当时启用。
- 未改变：无法确认服务端为何检测 CN；模型级可调用性未验证；根因在服务端资格检查。

---

## 7. 停止声明

本轮全程只读，未启用/修改 TUN、未切换节点或模式、未发起模型生成请求、未修改任何配置。报告生成后立即停止。

**最终评级：PASS**（网络路由层面的问题已定位并给出证据边界；服务端资格判断属于服务方逻辑，已明确列为不可由本机网络审计证明的部分。）
