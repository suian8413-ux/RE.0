# RE0-FUTURE-CAPABILITIES-UI — 缺牙与修复工作区前端设计

任务：RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001（Phase 7 交付）
基线：`feature/v5-central-intelligence-001` @ `41664f4`

---

## 1. 页面与路由

| 页面 | 路径 | 能力状态 |
|---|---|---|
| 缺牙分析工作区 | `/v5/pages/missing.html` | 几何证据引擎 v1 可用（trained 模型未接入，页面顶栏明示） |
| 牙齿修复工作区 | `/v5/pages/restoration.html` | **未接入**（dental_restoration = NOT_IMPLEMENTED） |

- 入口：workbench 顶部导航（「缺牙分析」「修复（未接入）」）；`missing.html` 的「让助手分析」跳转 workbench 并携带意图参数。
- 视觉：复用 `tokens.css` / `components.css` 既有医学工作站风格；未做全站重构、未引入 gooey/metaball（任务书 §11.4）；导航与内容区独立。
- 旧 URL 兼容：不涉及任何既有路由变更；两页为纯新增。

## 2. 缺牙工作区布局（任务书 §11.2 六区）

| 区 | 实现 | 数据来源 |
|---|---|---|
| 病例与原始影像区 | sample_id/jaw/牙位数/模型来源 kv 卡 | `GET /api/v5/samples/<sid>/missing`（报告） |
| FDI 牙位状态区 | 八列牙位网格，七态着色（在位绿/缺失红/疑似黄/证据不足灰/不支持默认） | report.findings[].state |
| 三维 Viewer 区 | **未接入空态**：明示「原始 CBCT 读取：未接入（审计 G7），输入为 OBJ/STL/PLY」 | —（诚实占位） |
| 证据展示区 | 逐牙位证据卡：state 徽章 + 置信度 + evidence 种类（instance/bone/gap）+ rationale | findings[].evidence |
| 人工复核区 | UNDETERMINED 计数提示；标注「人工标注版本化存储、不可被自动结论覆盖」 | findings 统计 |
| 预期缺牙位置展示区 | MISSING/SUSPECTED 牙位的 position_estimate（center_mm/arch_t/method/置信），无缺位时显示「0 个 UNDETERMINED 待补充证据」 | findings[].position_estimate |

**空态纪律**：报告不存在（API 404 not_analyzed）→ 全区显示「尚未执行缺牙分析」，
不展示任何虚构病例数据（任务书 §11.2 硬约束）。v1 限制（修复体/阻生检测器未接入）
以醒目警示条常驻页顶。

## 3. 修复工作区布局（任务书 §11.3 六区 + 契约说明）

全部结果区（三维设计预览/修复方案/质量检查/结果交付）为**未接入空态**；
唯一有内容的是：
- 修复任务类型卡（六类业务边界：filling / missing_replacement / crown / bridge / implant / prosthesis_design——按 §9.2 不统称「补牙模型」）；
- 底部接入契约说明（tool_id、预留输入输出、reserved_tools.py 注册路径）。

无任何虚构修复体、假成功状态或占位三维模型。

## 4. 数据契约与状态语义

- 前端唯一 API 出口仍是 `api_client.js`（新增 `sampleMissing()`），禁止自行 fetch（既有纪律）；
- 状态词表来自 `/api/v5/capabilities` 的 `states` 下发（本任务收敛），页面不硬编码任务状态枚举；
- 错误 envelope 与全站一致（`{ok:false, error_code, error_message}`）。

## 5. 验证记录

- HTTP：missing 报告 200（00OMSZGW 真实数据）/ 未分析样本 404 not_analyzed / 两页静态 200；
- 浏览器实测（IAB 1280×900）：空态正确 → 输入 00OMSZGW 加载 → FDI 网格 14 在位 +
  智齿 4 颗「不支持评估」+ 证据卡带 SHA 溯源 + 复核区「无需复核项」；
- 截图：`docs/frontend_rebuild/screenshots/`（后续批次归档）。

## 6. 未来接入指引

缺牙 trained 模型完成后：按 `RE0-MODEL-ADAPTER-CONTRACT.md` checklist 注册
（tool_id 不变 missing_tooth_analysis）→ 本页面结构不变，仅模型来源徽章与
警告条内容更新。修复同理（restoration.html 已把契约写在页面上）。
