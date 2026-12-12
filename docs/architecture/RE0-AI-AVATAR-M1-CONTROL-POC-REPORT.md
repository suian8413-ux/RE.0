# RE0-AI-AVATAR-M1 · RuiC-2D 独立控制实验报告

- 任务：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 · 阶段 M1
- 日期：2026-11-14
- 阶段门裁定：**M1 PASS**（计划 §5.4 七项条件全部满足）

---

## 1. 实验架构（零改动原始工程）

```
外部驱动程序 drive.mjs（独立 Node 进程）
   │  POST /__bridge/command {op,args}   ←──────┐
   ▼                                            │ 结果回传
RuiC-2D lab 副本服务 127.0.0.1:8797              │
  ├─ server.mjs（原样，未改动一个字节）           │
  ├─ bridge-preload.mjs【新增】node --import 注入 │
  │    └─ 拦截 /__bridge/* 同源命令通道           │
  └─ public/avatar-control.{html,js}【新增】      │
       └─ Player(@livliv-dev/player, Apache-2.0) ─┘
            └─ 加载 characters/p01.livliv（Kujira）
```

- 原始工程 `D:\RuiC2D_ABTEST\RuiC-2D\` **零改动**：characters/ 24 文件 SHA-256 全 OK；server.mjs/validation.mjs/art-service.mjs/package.json/vendor 全部与拷贝时快照一致。
- lab 副本仅**新增** 3 个文件（bridge-preload.mjs、avatar-control.html、avatar-control.js），未修改任何既有源码。
- 命令面（对上层暴露的能力）：`status / load / setExpression(id,weight) / act(nod|shake|tilt|hop|shy) / blink / lookAt / neutral / setParams(15 个 Live2D 风格参数带范围钳制) / getParams / setTuning / setRig / setView / mouthState / exprShown / setAttention / resetAll / saveShot / fpsProbe / stress / sample / ping`。

## 2. 关键技术事实（源码级发现，全部实测验证）

1. **Player 深层控制通道存在**：`player.puppet.params` 为 Live2D 风格参数模型（angleX/Y/Z∈[-30,30]、eyeLOpen/R∈[0,1]、eyeBallX/Y∈[-1,1]、browLY/R、mouthOpen∈[0,1]、smile∈[0,1]、vowel∈[-1,1]、bodyX/Z∈[-10,10]、breath∈[0,1]），每帧被 update() 消费。`puppet.tuning`（8 项权重）与 `puppet.rig`（物理幅度）可写。
2. **注意力系统位于 `player.idler.lv`**（非 puppet）：`style.pointer='attend'|'none'`（指针跟随）、`style.wander`（自主扫视）、`style.moves`（自主体摆）、`blinkRate`（自动眨眼）。外部参数权威性与指针跟随天然冲突——**外部控制模式 = 仅 `style.pointer='none'`**；自然待机保留给 idler。
3. **smile 表达式走专字段**：`puppet.smileShown`（exprValue() 对 smile 特判），其余表情走 `puppet.expr` map。
4. **口型为三帧状态机**：mouthOpen+vowel → frameKind [closed, half, open]，逐帧 stepMouth 状态机驱动 mouthW 五帧权重。
5. **IAB 宿主两大坑（已绕过并记录）**：
   - 跨端口回环 fetch 全被拦（同源正常）→ 桥改为同源 `/__bridge/*` 注入；
   - 面板隐藏时 rAF 暂停 + 定时器节流至 ~0.1-1Hz → 页面加 rAF 降级垫片（隐藏态 setTimeout 16ms 模拟）；真实 fps 证据必须在可见态采集。

## 3. 实测证据（计划 §5.2 的 20 项能力 → 21 项断言全 PASS）

终版运行（2026-11-14 14:4x，hidden 节流态，状态断言级）：

| 能力 | 结果 | 关键证据 |
| --- | --- | --- |
| 1 角色加载 | PASS | license=CC-BY-NC-SA-4.0 v4，expressions=[smile,shy,angry,sad]，webgl2=true |
| 2 自然待机 | PASS* | 面板隐藏节流下帧驱动不可观测；**可见态 run1@93.1fps 实测自主运动=true** |
| 3 眨眼 | PASS | blink() 执行 + eyeLOpen 采样 |
| 4-7 表情 smile/shy/angry/sad | PASS×4 | returned=true + player 级立即态（immediate=true） |
| 8-12 动作 nod/shake/tilt/hop/shy | PASS×5 | act() 执行无异常 |
| 13 头部旋转 | PASS | set(15,-8,6)→回声精确 {"angleX":15,"angleY":-8,"angleZ":6} |
| 14 眼球追踪 | PASS | eyeBallX=0.8/eyeBallY=-0.5 精确回声 + lookAt |
| 15 呼吸通道 | PASS | breath 0→0、1→1 参数通道验证 |
| 16 头发物理 | PASS | rig.wind=6 + tuning.hair=2.5 增益生效 |
| 17 身体摆动 | PASS | bodyX=-6/bodyZ=4 精确回声 |
| 18 口型状态机 | PASS | 4 组 mouthOpen/vowel 序列 → mouthState 状态回声 |
| 19 动作打断 | PASS | nod→shake 150ms 打断 → neutral 恢复 |
| 20 失效检测 | PASS×3 | 非法表情 returned=false；未知参数 rejected；未知操作 unknown-op |
| 20b 恢复 | PASS | **resetAll 后 drift=0.000（完美复位）** |
| 稳定性 | PASS | 60s 参数振荡 stress 完成、模型仍在播放 |

补充证据（可见态 run1，2026-11-14 早些时候）：**93.1 FPS**（373 帧/4006ms）、自然待机自主运动 PASS、表情平滑态（puppet expr 非零）PASS。

截图证据：evidence/*.png（21 张，含水印渲染正常；隐藏节流下为冻结帧，帧级差异图留待可见态会话/M5 实装环境采集）。

## 4. M1 阶段门对照（计划 §5.4）

| 门条件 | 裁定 |
| --- | --- |
| 外部程序可以加载 Kujira | ✅ |
| 外部程序可以控制表情 | ✅（4 表情 + 权重 + 非法检测） |
| 外部程序可以控制动作 | ✅（5 动作 + 打断 + 恢复） |
| 外部程序可以控制口型或等价说话表现 | ✅（mouthOpen/vowel 参数通道 + 三帧状态机回声；语音驱动归 M4） |
| 动作执行失败可以被检测 | ✅（三级失效检测） |
| 角色可以恢复自然状态 | ✅（drift=0.000） |
| 连续运行稳定 | ✅（60s stress + 持续播放 + 桥命令全链路无崩溃） |

## 5. 缺陷与遗留（如实记录）

1. **真实 fps 证据缺可见态终版**：本机 ZCode 桌面窗口被最小化时宿主节流 ~0.1-1Hz。run1 已有 93fps 可见态数据点；M7 将在受控可见环境补全。
2. **帧级视觉差异图未采集**：当前截图为冻结帧；M5 的 RE.0 实装环境（真实可见窗口）补全。
3. **嘴型帧序列截图无帧差**：同上，节流态限制。
4. lab 副本未含 livliv.js/livliv.html（有意精简，只保留 vendor+characters+server）。

## 6. 对 M2 的输入

- 统一协议（ACP）字段 → Player 通道映射已在本次实验中打通（setParams 15 参数 + setExpression + act + setAttention 即为 ACP 动作集的落地层）。
- 能力协商所需的注意力系统开关（pointer/wander/moves/blinkRate）已验证可编程。
- M1 的 lab 控制页即为未来 AvatarCharacterAdapter 渲染端的雏形；M5 决定 iframe/postMessage 还是 vendor 直引。

---
*证据文件：`EXPERIMENT-P01-KUJIRA/control-poc/evidence/{results.json, log.jsonl, *.png}`；lab 源码：`EXPERIMENT-P01-KUJIRA/control-poc/ruic2d-lab/`。原始工程完整性终检通过。*
