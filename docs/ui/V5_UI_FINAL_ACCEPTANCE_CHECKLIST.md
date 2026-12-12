# RE.0 V5 UI 最终验收清单

> 任务：RE0-V5-UI-FINALIZATION-002
> 分支 / HEAD：`feature/v5-ui-morphicons-001` / `8a37d9c`
> 结论：**PASS_WITH_WARNINGS**
> 勾选口径：仅在具备真实证据时勾选；未验证项明确标注。

---

## A. 现场保护

- [x] 分支、HEAD、worktree 已核实
- [x] `474b780`、`8a37d9c` 存在且内容已核对
- [x] 20 项未提交文件已逐项归属
- [x] 建立哈希基线（`PHASE0_WORKTREE_PROTECTION.md` §6）
- [x] 他人文件结束时哈希未变（7 项校验）
- [x] 未执行 checkout/reset/clean/批量恢复
- [x] 未 add/commit/merge/push 他人文件

## B. 交付审计

- [x] 上一轮报告完成声明逐项核查
- [x] Morphicons 生产接线有代码证据
- [x] 事件驱动（无定时器/悬停伪造）
- [x] 静态降级实测（vendor 404 → 静态 SVG）
- [x] reduced motion 实测（reduce 60ms 内终态）
- [x] 图表数据源为真实 API，无 Mock
- [x] API 失败存在诚实空态/错误态
- [x] 13 页无入口断链（17 个内部链接 200）
- [x] 61 项既有测试可复现（61/61）
- [x] **勘误**：上一轮“21 条全部 WARNING”不成立，实际 20 WARNING + 1 FAIL

## C. QC 根因

- [x] 21 条记录逐条提取（task/sample/qc_type/check/detail）
- [x] 分类 A=0 / B=20 / D=1 / E=0
- [x] 根因定位到 `src/agent/qc.py:188-199` 可选报告目录
- [x] 唯一 FAIL 关联历史规则提交 `b652b8b`
- [x] 无重复病例、无统计重复计数
- [x] 5 条无 QC 步骤的完成任务已解释（不计入 21）
- [x] 前端与后端数值一致（PASS 0 / WARNING 20 / FAIL 1）
- [x] 未修改 QC 规则/阈值、未删记录、未改 PASS
- [x] 前端仅优化展示文案（警告 20 / 失败 1）
- [x] `QC_WARNING_CLASSIFICATION.csv` 已生成（21 行）

## D. 跨浏览器

- [x] Chromium 157：13 页 200、JS error 0、3D 13/13
- [x] Firefox 1572：13 页 200、JS error 0、3D 13/13
- [x] WebKit 27.2（Safari 代理）：13 页 200、JS error 0、3D 13/13
- [x] SVG / Morphicons / 图表 / Toast / 上传 / 弹窗三引擎通过
- [x] 玻璃材质 `backdrop-filter` 三引擎生效
- [ ] **Safari 真机未验收（环境限制，未伪造）**
- [ ] **物理移动设备未验收（仅 375 视口模拟）**

## E. 375px 响应式

- [x] 页面级横向溢出 0（三引擎 × 13 页）
- [x] 导航折叠 68px 图标栏可用
- [x] 统计卡合理换行
- [x] 表格可横向滚动（overview/segment/tasks/settings/cases）
- [x] 图表宽度 263px 不裁切
- [x] 弹窗完全在视口内
- [x] 病例下拉/筛选/按钮不被遮挡
- [x] 三维工作站窄屏布局可用
- [x] 桌面端布局未被窄屏规则破坏

## F. 遗留收敛

- [x] 双 Toast 统一为 `ui.js` 单一实现
- [x] `.v5-toast*` 样式已删除
- [x] `viewer.css` 零引用确认并删除
- [x] 弹窗关闭 `✕` → SVG
- [x] Morphicons 重复触发/竞争/高频点击无异常
- [x] 五色体系与 emoji 徽章规则保持
- [x] Liquid Glass 使用范围未扩大
- [x] 新增 15 项 UI 收尾守卫

## G. 回归

- [x] 13/13 页面访问 200
- [x] 18/18 静态资源 200
- [x] JS error 0（三引擎 × 两视口）
- [x] 真实统计与页面数值一致（57/55/21）
- [x] 图表渲染与数据来源核验
- [x] 上传 → check morph
- [x] Toast 交互
- [x] 弹窗打开/关闭
- [x] 任务详情 2/2 步、SVG 对勾、事件 7 条
- [x] 任务牙数 `0 颗` → `13 颗` 修复
- [x] 既有 61/61 通过
- [x] 新增 15/15 通过
- [x] 无跳过测试、无降低断言

## H. 交付

- [x] `PHASE0_WORKTREE_PROTECTION.md`
- [x] `PHASE1_DELIVERY_AUDIT.md`
- [x] `PHASE2_QC_ROOT_CAUSE_REPORT.md`
- [x] `QC_WARNING_CLASSIFICATION.csv`
- [x] `PHASE3_BROWSER_RESPONSIVE_REPORT.md`
- [x] `PHASE4_UI_CLEANUP_REPORT.md`
- [x] `PHASE5_REGRESSION_REPORT.md`
- [x] `V5_UI_FINALIZATION_REPORT.md`
- [x] 本清单

## I. 提交与合并

- [ ] 本地提交（混合归属文件未确认，本轮未提交）
- [ ] 合并 main
- [ ] push
- [ ] 部署

## J. 未闭环项

| # | 项 | 状态 |
|---|---|---|
| 1 | `app.css` / `overview.html` 混合归属 | 待确认 |
| 2 | 旧样本 manifest 404（11×2） | 非阻塞，建议后端加 `has_manifest` |
| 3 | 测试写入 2 条 `task_ws_*` | 保留，建议隔离 DB |
| 4 | confirm 同步无中间态 | 保留，待后端异步化 |
| 5 | Safari / 物理移动端 | 未验收 |
| 6 | 统计历史快照 vs QC 实时口径 | 已登记建议 |
| 7 | 旧 `/viewer` V4 深色界面 | 不属 V5 |

---

**最终裁定：PASS_WITH_WARNINGS。**
