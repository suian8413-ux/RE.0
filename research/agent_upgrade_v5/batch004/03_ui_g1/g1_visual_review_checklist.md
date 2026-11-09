# G1 视觉评审清单（B004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：B004-01（子件 4/6）｜权限 R0/R1｜状态 **IMPLEMENTED（清单）/ NEEDS_REVIEW**｜证据等级 VERIFIED（文件事实）/ UNVERIFIED（未做视觉比对）
**目标**：按用户已确认的 U2 v1.1 视觉方向逐项检查，明确比对材料缺口
**执行内容**：只读 `U2_design_system.md`、`01_main_workbench.html`、`tokens.css`、`components.css`、`comparison/`、`screenshots/`
**测试命令**：无｜**证据路径**：本文件 + U2 目录｜**风险**：当前实现与设计令牌冲突｜**未完成**：实现截图与实跑比对｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：补拍实现截图后比对

## 1. 视觉方向（用户已确认，不得自行发挥）

专业医学影像软件 + 现代 AI 工作台 + 三维影像工作站融合；薄荷绿/青色/白色/浅灰医疗科技基调；**专业、清晰、稳定**；**不做普通聊天网站式界面**；3D 视口是核心区域。

## 2. 设计令牌一致性检查（已发现冲突）

| 项 | U2 v1.1 权威 | 当前实现 | 判定 |
|---|---|---|---|
| 主色 | `U2_design_system.md:11` `--primary #0D9488`；`01_main_workbench.html:7` | `tokens.css:4-8` `--teal-deep:#0d9488`、`--teal:#14b8a6` | ⚠ 命名不同，值部分一致 |
| 薄荷绿 | `U2_design_system.md:12` `--mint #99F6E4` | `tokens.css:5` `--mint:#34d399` | ❌ **值不同** |
| 视口底色 | `U2_design_system.md:21` 浅色渐变 `linear-gradient(160deg,#EEF5F3,#E2EEEB)`，**禁止纯黑** | `tokens.css:10-11` `#0f3d33`/`#1e4a34` 深青；`01_main_workbench.html:12` 设计稿本身为深青线性渐变 | ❌ **实现与文档规定冲突**（且 U2 设计稿与自身文档也有差异 → 需用户裁定） |
| 字体/圆角/阴影 | `U2_design_system.md:25-34` | `tokens.css:13-40`、`components.css` | 待逐项比对（未做） |
| 语义色 | `U2_design_system.md:20`（ok/run/wait/fail/review/unsup） | `tokens.css` + `states.js:5-18` | 待比对 |

> **登记为冲突，不擅自选择某一版本覆盖另一版本**（指令第十章）。需用户裁定「U2_design_system.md 文档」与「01_main_workbench.html 设计稿」哪个是视口底色权威。

## 3. 主工作台布局比例（U2 `01_main_workbench.html`）

| 区域 | U2 值 | 检查项 |
|---|---|---|
| topbar | 52px(`:18`) | 高度、导航项、当前页标识 |
| 左栏 side | 148px(`:36`) | 菜单项与可用状态（当前实现 `:165-171` 有 4 个无 href span） |
| 影像缩略列 views | 216px(`:47`) | 三张缩略卡（当前 `workbench.html:178-182` 为空 div） |
| AI 助手列 | 296px(`:87`) | 对话/输入/附件/chips |
| 底部三面板 | 158px(`:125`)；flow 1.6 / taskinfo 1.05 / chart 1(`:129,142,150`) | Plan/Step、任务信息、图表比例 |
| 三列总比 | 约 1:2.3:1.4（`comparison/comparison.html:47`） | **3D 视口必须为主视觉，不得为对话压缩** |

## 4. 视觉比对材料（真实性与缺口）

| 材料 | 实际 | 判定 |
|---|---|---|
| `U2_high_fidelity_design/comparison/reference_image_original.jpg` | 真实存在，202,898 B，`file` 实测 **JPEG 1536×1024** | 可用（但 `U2_reference_image_analysis.md:12` 记 1120×720 → 尺寸矛盾 UNKNOWN） |
| `comparison/comparison.html` | 7,230 B，`:30-31` 内嵌参考图 + `screenshots/01_main_workbench_v1_1_running.png`；`:34-45` 区域映射表 | 具备并排比对结构 |
| `screenshots/` | 6 张真实 PNG（均 1440×900）：`01_main_workbench_v1_1_running.png`、`01_state_confirm.png`、`01_state_empty.png`、`01_state_failed.png`、`02_3d_workspace_v1_1.png`、`08_states_gallery_v1_1.png` | 均为 **U2 设计稿截图** |
| **当前实现 `workbench.html` 运行时截图** | **不存在** | ❌ **G1 视觉比对材料缺失，必须补拍** |
| 文档「已多模态查看/已比对」 | `U2_reference_image_analysis.md:9-13`、`U2_revision_report_v1_1.md:8,10,48` | 均为**文档自述**，本次未复核，不据此宣称已比对 |

## 5. 评审清单（实跑时逐项打勾，当前全部「未执行」）

- [ ] 整体是否呈现专业医学影像软件质感，而非聊天网站
- [ ] 薄荷绿/青/白/浅灰基调是否与用户确认稿一致
- [ ] 3D 视口是否占据核心视觉位置、比例未被对话区挤压
- [ ] Agent 区是否体现「任务组织与执行状态」而非孤立聊天框
- [ ] Plan/Step/Task 状态色是否与 `states.js` 12 态一致且可辨
- [ ] 工具能力区、文件与产物区是否真实呈现（当前缺失 → 不通过）
- [ ] 空/加载/成功/失败/网络异常状态是否有明确视觉区分
- [ ] 字体、圆角、阴影、间距是否与 U2 单一令牌源一致
- [ ] 1440×900 与 1024 窄屏两种尺寸截图是否均无溢出/遮挡
- [ ] 旧版「✦ 使用新版本」按钮（`teeth_viewer_web.html:1348-1370`）位置无重叠

## 6. 截图要求

每个用例：页面全屏 1440×900 + 3D 视口特写 + Agent 对话特写 + 底部面板特写；状态类用例各一张；命名含用例 ID + 时间戳 + HEAD；保存在 `batch004/03_ui_g1/evidence/`（**本批次未创建、未截图**）。

## 7. 风险与未完成

- 令牌冲突与视口底色权威需用户裁定
- 当前实现无运行时截图，视觉比对无法进行
- 3D 视口为静态 SVG，即使比例正确也不满足「真实三维工作站」定位
- 全部实跑与截图需用户单独授权；本批次只做清单
