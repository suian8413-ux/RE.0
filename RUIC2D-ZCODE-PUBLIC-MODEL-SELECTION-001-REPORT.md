# RUIC2D-ZCODE-PUBLIC-MODEL-SELECTION-001 报告

- 日期：2026-11-14
- 执行：ZCode（GLM）
- 状态：**已完成**——用户已选定公模 **Kujira（p01）**，实验基线已建立，原始公模校验零改动
- 保护边界确认：未修改 RE.0 生产代码；未修改 RuiC-2D 核心源码；未修改任何原始公模；无上传、无训练、无购买。

---

## 第一阶段：环境审计 ✅

### 项目位置

| 项 | 值 |
| --- | --- |
| 项目根 | `D:\RuiC2D_ABTEST\RuiC-2D\` |
| 项目性质 | 本地 2D 虚拟形象编辑器（单图 → 分层可动角色） |
| 许可 | 代码 MIT；示例角色素材归作者所有 |
| 版本 | package.json 0.1.0 |

### 依赖审计

| 项 | 要求 | 实测 | 结论 |
| --- | --- | --- | --- |
| Node.js | 20+ | v24.15.0（npm 11.12.1） | ✅ |
| Python | 3.10+ | 系统 3.11.3；项目配套 venv **3.13.18** | ✅ |
| Python 图像栈 | Pillow≥10.4 / numpy≥2 / opencv-python-headless≥4.10 | PIL 13.0.0 / numpy 2.5.4 / cv2 5.0.0（venv 内） | ✅ |
| npm install | 不需要（README 明示，前端与运行库随仓库提供） | 未执行 | ✅ |

### 服务状态与启动

- 审计时**无服务运行**（87xx/808x 端口均无监听）。
- 按项目原有方式启动：`node server.mjs`（即 `npm start`），并通过 `YOUXING_PYTHON` 指向项目配套 venv 的 python.exe（`D:\RuiC2D_ABTEST\venv\Scripts\python.exe`），与该 ABTEST 目录的历史运行方式一致（`server.log` 历史记录同为 8796）。
- **实际端口：8796**（`server.mjs` 中 `YOUXING_PORT||8796`，未假设 8790）。仅绑定 `127.0.0.1`。

### HTTP 验证

```
TCP  127.0.0.1:8796   LISTENING  (PID 28312)
GET http://127.0.0.1:8796/          → HTTP 200, 11286 bytes
GET http://127.0.0.1:8796/api/projects → 200 JSON，5 个工程
```

浏览器实测编辑器首页正常：工程切换器（5 工程）、画布工具、动作预览面板、「角色案例库」区块、图片导入入口全部就绪。

---

## 第二阶段：打开 RuiC-2D ✅

- 编辑器首页 `http://127.0.0.1:8796/`：正常加载（标题「RuiC-2D · 一张图片，让形象动起来」）。
- 角色库页 `http://127.0.0.1:8796/livliv.html`：正常加载，左侧角色列表 **21 位 LivLiv 精选 + 5 个本机工程**，右侧实时预览画布。
- 播放器实测（选 Yui/d01）：模型载入渲染正常，控制面板出现 **表情（自然/笑/害羞/生气/难过）** 与 **动作（点头/摇头/歪头/跳一下/害羞）** 按钮，另有 麦克风口型 / 摄像头面部追踪 / 背景 / OBS / 截图 / 回正；右下角自动绘制水印「角色：LivLiv（livliv.ai）」。
- 工程入口：首页工程切换器 + 「从图片制作」导入 + 「打开已有角色包」+ 角色案例库点击即演。

---

## 第三阶段：公模清单 ✅

### 工程格式（全部公模一致）

- **格式**：`livliv-model v4`（`.livliv` 文件 = ZIP 包）
- **包结构**：`model.json`（rig 绑定 + anchors 锚点 + expressions 表情 + layers 图层清单）+ `textures/*.webp`（独立分层贴图）+ `avatar.webp`（头像）
- **可直接使用的工程文件**：`.livliv` 本身即可编辑角色包，播放器与编辑器直接打开，无需转换。
- **许可内嵌**：每个 `model.json` 的 `meta.license` 自带许可文本（LivLiv Featured Characters License 1.0）与水印要求。

### 可控动画参数（rig，全部公模一致）

| 组 | 参数 |
| --- | --- |
| 头部 | `yaw` `pitch` `roll`（转头三轴）、`neck.twist` `neck.reach`、`jaw` |
| 身体 | `body.yaw` `body.roll` `body.breath` `body.bust`（呼吸/起伏） |
| 眼睛 | 双眼独立眨眼（`eye_L/R_closed`）、眼球 `iris_L/R` 追踪 |
| 眉毛 | `brow` |
| 头发物理 | `hair.front` `hair.back`（摆动幅度/周期/重力）、`hair_limit`、`wind` |
| 物理 | `sway` `bulge` `bulge_extent` |
| 口型 | `mouth_f0`–`mouth_f4` 5 帧音素嘴型（麦克风音量驱动） |
| 表情 | 4 个表情差分（笑/害羞/生气/难过）+ 自然态，各有 talk 变体 |
| 动作 | 播放器内置：点头 / 摇头 / 歪头 / 跳一下 / 害羞 + 呼吸 / 眨眼 / 发丝摆动常驻 |
| 追踪 | MediaPipe 本地 CPU 面部追踪（转头 + 表情跟随） |

### 全部 21 位公模总表

体型档位：`anime_half`=动漫半身（头到大腿），`chibi`=Q 版全身，`painterly`=水彩画风。全部 1024×1536 画布、格式 v4、4 表情 + 5 帧口型 + 全套 rig。

| ID | 名称 | 体型 | 图层数 | 视觉描述 | 配饰要点 | 特殊许可 |
| --- | --- | --- | --- | --- | --- | --- |
| char06 | Aoi | anime_half | 23 | 蓝长直发紫瞳，白衬衫+蝴蝶结+百褶裙学生制服 | 蝴蝶结 | 标准 |
| char07 | Sora | anime_half | 22 | 棕短发蓝瞳男高中生，黑色立领学生服 | — | 标准 |
| d01 | **Yui** | anime_half | 23 | 棕褐短发温柔女生，米色开衫+白T+牛仔裤 | 项链+耳环 | 标准 |
| d02 | Leo | anime_half | 24 | 黑发成熟男性，军绿飞行夹克+黑帽衫 | 项链 | 标准 |
| d03 | Nana | anime_half | 23 | 粉发双马尾，蓝白运动外套（LivLiv 吉祥物标准版） | 星星发夹+颈链 | **吉祥物限制** |
| d03ft | Nana | anime_half | **47** | 同上，**豪华版：兽耳+双尾**，分层最复杂 | 星星发夹+颈链+兽耳+双尾 | **吉祥物限制** |
| k01 | Sena | anime_half | 25 | 蓝黑渐变长发光女，偶像风白外套+黑高领 | 月亮耳饰+蓝丝带+发饰 | 标准 |
| k02 | Elio | anime_half | 26 | 棕发金瞳时尚男性，黑金外套+领带 | 颈挂耳机+耳饰+吊带 | 标准 |
| p01 | **Kujira** | anime_half | 24 | 蓝卷发鲨鱼耳女仆装（社区角色「鲸鱼娘」） | 女仆头饰+蝴蝶结+围裙 | **CC BY-NC-SA 4.0** |
| p02 | Kujira Q | chibi | 23 | 同上 Q 版，抱西瓜 | 女仆头饰+蝴蝶结 | **CC BY-NC-SA 4.0** |
| p03 | Pen | chibi | 20 | 企鹅连体服（粉丝角色「咕咕嘎嘎」） | 企鹅帽+回形针 | **LivLiv 不持有权利** |
| q02 | **Mochi** | chibi | 24 | 粉长卷发 Q 版小女孩，粉裙，**全身含腿脚** | 蝴蝶结 | 标准 |
| q03 | Kotaro | chibi | 25 | 橙色猫耳帽衫 Q 版男孩，工装裤 | 猫耳帽 | 标准 |
| s01 | Hana | painterly | 23 | 水彩画风黑短发小女孩，蓝裙子 | 黄色发夹 | 标准 |
| v01 | Aster | anime_half | 24 | 白发挑染蓝长直发，白色机能外套+黑色抹胸 | 颈挂耳机+发夹+挂带 | 标准 |
| v03 | Mira | anime_half | 24 | 粉金渐变侧马尾，白色洋装 | 翅膀发饰+紫蝴蝶结+颈饰 | 标准 |
| v04 | Kai | anime_half | 24 | 白发绿瞳男性，黑绿机能夹克 | 头戴耳机+胸挂 | 标准 |
| v05 | **Lilith** | anime_half | 24 | 紫粉长卷发哥特恶魔系，黑色洋装 | **恶魔角+蝙蝠翼发饰+十字架×3** | 标准 |
| v06 | Usa | anime_half | 23 | 紫挑染短发+大白兔耳朵，白色帽衫 | 兔耳+兔耳耳机+颈链 | 标准 |
| v07 | Stella | anime_half | 24 | 粉棕超长卷发，白紫星月礼服裙+权杖 | 星月发饰×6+权杖+耳饰 | 标准 |
| w01 | Max | anime_half | 19 | 美式卡通红发男生，绿夹克+背包 | 背包 | 标准 |

预览图（已转为 PNG，原始 webp 未动）：`D:\RuiC2D_ABTEST\zcode-preview-tmp\<id>.png`

### 许可与 4B 接入的边界（重要）

1. **非商业 + 署名**：全部角色要求非商业使用，界面/简介须署名「角色：LivLiv（livliv.ai）」。
2. **禁止 AI 训练**：许可明确「不可拿精选角色去训练或微调 AI 模型，或生成别的角色」。
   → **合规路径**：4B 多模态模型作为**驱动端**输出表情/动作/口型参数，公模作为**被驱动的形象资产**在播放器中渲染——这属于「在其他软件里使用角色」，不是训练。
   → **违规红线**：不得把公模贴图/渲染帧作为 4B 模型的训练数据。
3. **Nana（d03/d03ft）吉祥物附加条款**：不可作为自己或其他产品/服务/品牌的形象。**若接入 RE.0 灵动岛作为产品门面角色，Nana 有合规风险，不建议**。
4. **Kujira/Kujira Q（p01/p02）**：CC BY-NC-SA 4.0，署名须写「Kujira：上善无形、ZipZipPipe（CC BY-NC-SA 4.0）；模型：LivLiv」。
5. **Pen（p03）**：LivLiv 不持有权利也不授予权利，法律地位不明，**不建议接入**。
6. 其余 16 位标准许可角色：署名 + 非商业即可使用，最适合作为接入实验对象。

### 推荐候选（3-5 个代表，覆盖不同风格与体型）

| 推荐序 | 角色 | 理由 |
| --- | --- | --- |
| ⭐ 1 | **Yui（d01）** | 分层干净规范、休闲日常风气质百搭、标准许可最干净；「温柔日常助手」形象与 RE.0 调性契合 |
| ⭐ 2 | **Aoi（char06）** | 日系校园典型形象，蓝长直发三组完整分层（前发/侧发/内发），发丝物理效果最直观 |
| ⭐ 3 | **Lilith（v05）** | 配饰极端丰富（恶魔角/蝙蝠翼/十字架），可充分检验多部件分层驱动能力；个性最强 |
| ⭐ 4 | **Mochi（q02）** | 唯二 Q 版全身（含腿脚）之一，与 anime_half 比例完全不同，可验证全身驱动路线 |
| ⭐ 5 | **Kujira（p01）** | 中文社区认知度最高的鲸鱼娘，女仆装+兽耳配饰丰富；但需额外 CC 署名，许可稍重 |

其余 16 位均可通过 ID 指定选择（见总表）；Nana/d03ft（吉祥物条款）与 Pen（无权利保障）不建议。

---

## 第四阶段：用户确认 ✅

已向用户展示全部 21 位候选（含预览图与完整对照表）。用户明确选择：**Kujira（p01）**——鲸鱼娘·女仆装，anime_half，24 层，社区角色（CC BY-NC-SA 4.0）。

---

## 第五阶段：保存实验基线 ✅

1. **公模名称与来源**：Kujira（p01），RuiC-2D 内置 LivLiv 精选角色库；角色「鲸鱼娘」基于上善无形（原创角色溟月）与 ZipZipPipe（女仆设计）的作品，模型由 LivLiv 借助 AI 制作。许可 **CC BY-NC-SA 4.0**，署名格式：「Kujira：上善无形、ZipZipPipe（CC BY-NC-SA 4.0）；模型：LivLiv」。
2. **原始工程路径**：`D:\RuiC2D_ABTEST\RuiC-2D\characters\p01.livliv`。
3. **工程文件结构**：livliv-model v4 ZIP 包——`model.json`（rig/anchors/expressions/layers）+ 41 个 `textures/*.webp` 分层贴图 + `avatar.webp`；24 图层分组 hair_back(-0.35)/body/head/hair_inner/hair_front(0.07)/hair_side(0.1)；表情 smile/shy/angry/sad（各带 talk 变体）；口型 f0-f4。明细见实验目录 `PROJECT-STRUCTURE.md`。
4. **独立实验副本**：`D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\`（项目目录之外，含 p01.livliv 完整副本 + LICENSE/CREDITS 副本 + PROJECT-STRUCTURE.md + BASELINE.md），未覆盖、未修改任何原始文件。
5. **校验值**：
   - 基线（复制前）SHA-256：`188cd18312de8705c7b9a9d41eff4302b9a87581f10d37f14c5efcf42d732831`（`D:\RuiC2D_ABTEST\ruic-zcode-baseline-sha256.txt`）
   - 原始文件（复制后复测）= 基线 ✅
   - 实验副本 = 原始 = 基线，三方一致 ✅
6. **原始公模未修改的最终确认**：对 `characters/` 全目录 24 个文件（21 个 .livliv + index.json + LICENSE.md + CREDITS.md）执行 `sha256sum -c`，**全部 OK，零改动**。

---

## 交付物清单

| 交付物 | 路径 |
| --- | --- |
| 本报告 | `D:\RE.0\RUIC2D-ZCODE-PUBLIC-MODEL-SELECTION-001-REPORT.md` |
| 实验基线记录 | `D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\BASELINE.md` |
| 独立实验副本 | `D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\p01.livliv` |
| 工程结构文档 | `D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\PROJECT-STRUCTURE.md` |
| 全库校验基线 | `D:\RuiC2D_ABTEST\ruic-zcode-baseline-sha256.txt` |
| 21 位公模预览图 | `D:\RuiC2D_ABTEST\zcode-preview-tmp\<id>.png`（原始 webp 未动） |
| 运行中的服务 | `http://127.0.0.1:8796`（后台进程，关闭方式：结束 PID 28312 或随任务终止） |

## 后续边界

本任务到此停止。4B 多模态小模型接入（作为驱动端向 p01 输出表情/动作/口型参数）不在本次范围内，待用户另行立项。使用 Kujira 时必须遵守 CC BY-NC-SA 4.0 署名与非商业条款，且不得将其贴图用于 AI 训练。
