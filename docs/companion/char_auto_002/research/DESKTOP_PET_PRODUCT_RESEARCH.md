# DESKTOP_PET_PRODUCT_RESEARCH.md — 方向 A：桌宠框架候选调研

> 每个 ≥3 候选；许可/维护/集成方式核查；评分 100 分制（功能 20/兼容 20/成熟 15/维护 10/安全 15/性能 5/集成 10/许可 5）

## 候选清单

### C1. MerZlin/dsh-pet-indesktop（当前已采用载体）
- 来源：github.com/MerZlin/dsh-pet-indesktop（MIT，3161★）；上游 PC2005-cloud/dsh-pet（MIT，5803★）
- 技术栈：Python 3.11 + PySide6；维护：活跃（2026-11 仍在发版，v4.4.0）
- 功能：透明置顶窗、106 段状态动作池、气泡/音效/TTS、多实例、**官方自定义 Agent 协议（agent_link.custom_agents，六态+事件名映射）**、全屏避让、鼠标穿透
- 集成：本地 JSONL 文件事件总线（零网络）；平台：Win/macOS/Linux
- 安全：事件文件仅状态元数据；无网络
- **评分：94/100** —— 功能匹配 20、兼容 20（已在役）、成熟 14、维护 10、安全 14、性能 5、集成 10（已接通）、许可 5（MIT）
- **决策：DIRECT_ADOPTION（唯一同时满足"已验证协议+已在役+MIT"的候选）**

### C2. Shimeji-ee（Java 桌宠引擎）
- XML 动作/行为脚本、社区大量 Mascot 包；Windows + Java
- 无外部事件接口（行为由 XML 状态机驱动，无 Agent hook）；引入需自建"文件→脚本注入"桥，破坏其分发形态
- **评分：52/100**（功能匹配 8——无 Agent 通道；集成 4）→ 不采用

### C3. eSheep 64bit（Adrianotiger/desktopPet）
- 来源：adrianotiger.github.io/desktopPet；Microsoft Store 分发；XML 动画
- 单宠物单窗口，无多 Agent/外部事件 API；C#/WPF
- **评分：48/100** → 不采用

### C4. VPet（LorisYounger/VPet，虚拟桌宠模拟器）
- C#/WPF，插件 API（NuGet VPet-Simulator.Core），可嵌入 WPF 应用；**GPL-3.0**
- 功能强（互动喂食/工作/动画丰富）但：① GPL-3 与 RE.0 非 GPL 发行**许可不相容**（若集成则 RE.0 相关组件须 GPL 化）；② 无外部 Agent 事件协议（插件在进程内）；③ 需 C#/WPF 与 RE.0 Python 栈异构
- **评分：41/100，许可证项触发直接淘汰规则** → 不采用（登记：若未来 RE.0 整体接受 GPL 再评估）

### C5. Open-LLM-VTuber（参考架构，非本阶段采用）
- github.com/Open-LLM-VTuber/Open-LLM-VTuber；MIT；Python 后端 + Web/桌面客户端；Live2D/Cubism 5 渲染、ASR/LLM/TTS 管线
- 价值：**架构同构性佐证**——"Agent 服务端与角色渲染端解耦、经协议通信"与 RE.0 Character System 设计一致；其桌面客户端思路是 P5 原创角色渲染的候选基座
- 本阶段不采用（引入 = 重复建设已有展示层）

## 结论

现有桌宠 **足够成熟**（自带官方 Agent 协议 + 六态动作池 + 气泡），**无需新桌宠模块、无需新动画引擎**。全部候选对比表与来源见 CHARACTER_TECHNOLOGY_LANDSCAPE.md 引用的检索记录（2026-11-08）。
