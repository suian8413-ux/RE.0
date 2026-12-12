# RE0-AI-AVATAR-M6 · 角色资源可替换系统报告

- 任务：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 · 阶段 M6
- 日期：2026-11-14
- 裁定：**M6 阶段门通过**（6/6：确定性基线/运行时切换/新角色能力/能力协商/白名单强制/回滚）

---

## 1. 交付物（纯新增）

```
src/character/avatar/manifests/ruic2d_char06_aoi.json   第二角色 manifest（Aoi，char06 工程实测能力）
src/character/avatar/manifests/characters.json           角色注册表（受信路径白名单，自举生成）
src/character/avatar/registry.py                         注册表加载/解析/白名单强制
src/character/avatar/integration.py（扩展）               switch_character() 运行时切换
src/server/app.py（扩展 guard）                           POST /api/v5/character/avatar/switch
lab 页 avatar-control-m6.js（扩展）                        load op 参数化 + boot 活动角色恢复 + 回落默认
evals/avatar/m6_gate.py                                   阶段门脚本
```

## 2. 更换角色流程（计划 §10.4 逐步落地并实测）

新角色接入三步（以 Aoi/char06 实证）：
1. 角色工程入注册表白名单目录（lab characters/，原始文件零修改）；
2. 建独立 manifest（从 char06.livliv model.json 实测提取：livliv-model v4、
   表情 smile/shy/angry/sad、许可 LicenseRef-LivLiv-Samples）；
3. registry 登记 → `POST /api/v5/character/avatar/switch` 即刻切换。

**切换动作链**（单端点完成）：registry 白名单校验 → 适配器以新 manifest 重初始化
（能力协商随之切换）→ 状态复位 → 渲染端 Player.load 换装（同 canvas，无需刷新）。

## 3. 阶段门证据（m6_gate_20261114_205911.json）

| 门 | 内容 | 结果 |
| --- | --- | --- |
| 1 确定性基线 | 切回 p01（CC-BY-NC-SA-4.0） | ✅ |
| 2 运行时切换 | char06 加载 + **adapter manifest 同步变为 ruic2d_char06_aoi_test** | ✅ |
| 3 新角色能力 | smile/nod 在新角色上工作 | ✅ |
| 4 能力协商 | 非法表情切换后仍被拒 | ✅ |
| 5 白名单强制 | `../../etc/passwd` 与未知 id 均拒绝（§12.8 受信路径） | ✅ |
| 6 回滚 | 切回 p01（§10.4 保留旧角色可回滚） | ✅ |

## 4. 过程中修复的缺陷（全部回归验证）

1. **注册表自举映射错误**：manifest 文件名字符串推导（char06_aoi.json）≠ 实际文件名
   （ruic2d_char06_aoi.json）→ 改显式映射表；错误自举产物已清除。
2. **切换未传递 manifest**：switch 重初始化走 bundled 回退（渲染端换了、能力协商层
   仍是 p01）→ registry.resolve 返回 manifest_path，经 profile.asset_ref 传入 →
   门 2 断言升级为 adapter manifest 必须随切换变化。
3. **刷新丢失切换结果**：boot 硬编码 p01 → localStorage 持久化活动角色 +
   boot 恢复 + 失效回落默认（跨刷新/跨重启保持）。
4. **双渲染实例竞争消费桥命令队列**（本阶段最隐蔽）：avatar.html 的 iframe 与直连
   控制页都是控制页实例、都轮询 /next——命令在两个实例间随机分配，门结果翻转。
   → 清理为单渲染实例（关直连页）；此为 M5 架构决策的落地纪律：**一个命令通道
   只能有一个消费者**，已写入集成纪律。

## 5. 与计划逐条对照（§10）

| 计划要求 | 状态 |
| --- | --- |
| §10.1 资源与决策彻底分离 | ✅（M2 起架构即如此：ACP 协议层无角色概念，M6 实证切换不改决策系统） |
| §10.2 独立 manifest | ✅ 每角色一份（Kujira/Aoi 两份实证） |
| §10.3 能力协商 | ✅ manifest 双层校验（brain 契约 + BridgeRenderer）+ 协商日志 |
| §10.4 更换流程 | ✅ 三步实证 + 回滚验证 |
| §10.5 运行时切换（默认/测试/临时/正式 + 配置权限） | ✅ registry role 字段承载角色定位；受信白名单即权限边界；"正式角色"待未来原创角色接入（M8 生产化） |

## 6. 未提交状态与边界

- 所有 M6 改动停留在工作区，等用户审核（同 M0-M5）；
- 原始角色工程零修改（校验基线在档）；
- 切换端点仅接受注册表内 id——受信路径外一律拒绝。
