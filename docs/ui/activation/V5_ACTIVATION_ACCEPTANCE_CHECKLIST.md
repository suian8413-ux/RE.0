# V5 激活验收清单

> 任务：RE0-V5-FULL-AUTONOMOUS-ACTIVATION-001
> 分支：`feature/v5-ui-morphicons-001` · 代码 HEAD `0fd9dda`
> 结论：`ACTIVATED_WITH_WARNINGS`

## A. 默认入口

- [x] `python run.py` 打开 `http://localhost:8000/`
- [x] `/` 返回 302 → `/v5/pages/overview.html`
- [x] 浏览器最终落地 V5 “工作台总览”
- [x] `/v5/` 与全部 V5 子页面可访问
- [x] `/health` 返回 `ui.default=v5`
- [x] `/api/v5/health` 返回 `ui.default=v5`
- [x] 启动日志包含 UI 默认版本、V4 回退入口、回退开关

## B. V4 回退

- [x] `/v4` 返回 V4 查看器（标题“牙齿 3D 可视化”）
- [x] `/viewer` 仍然可用
- [x] `RE0_DEFAULT_UI=v4` 时 `/` → `/v4`
- [x] v4 模式下 `/v5/` 仍可访问
- [x] 移除变量后恢复 `/` → V5
- [x] 同进程 v5→v4→v5 切换实测
- [x] V4/V5 无共享 CSS/JS，仅一个显式切换链接

## C. 页面

- [x] 13/13 页面 HTTP 200（入口 + 12 业务页）
- [x] 18/18 静态资源 200
- [x] JS 运行时异常 0
- [x] 375px 页面级横向溢出 0
- [x] 三引擎 78/78 加载 200
- [x] Viewer 13/13 STL、Canvas 可用
- [x] Morphicons viewer 13 / segment 1
- [x] 上传 → check morph
- [x] Toast 单实现
- [x] 弹窗打开/关闭/视口内

## D. 真实数据

- [x] `/api/v5/stats` 真实返回（正式 57/55/21）
- [x] 图表绑定真实 API，无 Mock
- [x] cases/overview/tasks/qc 数值与接口一致
- [x] QC 21 条根因已定性（B=20/D=1，A=0）
- [x] 未修改 QC 规则/阈值，未删除历史

## E. 数据隔离

- [x] `RE0_DATA_ROOT` 覆盖 DB/上传/产物/计划/统计
- [x] 隔离上传写入 `.runtime/v5_test`
- [x] 隔离 DB 自动建表
- [x] 隔离上传未写入正式 DB（正式库仅因启动恢复将一条遗留测试任务 CREATED→INTERRUPTED，任务总数仍 57）
- [x] `test_character_workspace_api.py` 使用临时数据根
- [x] `.runtime/` 已加入 `.gitignore`

## F. 自动化

- [x] `test_ui_credential_flow.mjs` 16/16
- [x] `test_ui_finalization.mjs` 15/15
- [x] `test_v5_agent_core.py` 16/16
- [x] `test_task_store.py` 10/10
- [x] `test_character_workspace_api.py` 19/19
- [x] `test_v5_activation.py` 16/16
- [x] 合计 92/92
- [x] 无跳过、无降低断言、无删除测试

## G. Git

- [x] 6 个本地提交
- [x] 混合文件按 hunk 拆分
- [x] `overview.html` 保留提交并标注归属
- [x] 并行 `charts.js`/规范/截图/日志保留未提交
- [x] 未 `git add .`
- [x] 未 checkout/reset/clean
- [x] 未 push、未合并 main、未部署

## H. 未验收 / 遗留

- [ ] Safari 真机
- [ ] 物理移动设备
- [ ] 完整分割确认链路本轮重跑（避免真实推理写正式数据；有既往 E2E）
- [ ] 旧样本 manifest 404 消除（后端 `has_manifest` 建议）
- [ ] 并行文档/截图/`charts.js` 提交（需并行负责人确认）
- [ ] QC optional 报告规则决策（产品/医学 QC 负责人）

## I. 结论

- 默认启动已真正进入 V5，V4 可回退。
- 13 页、Morphicons、真实数据、隔离与回归通过。
- 遗留项均为非阻塞或需外部授权。

**裁定：`ACTIVATED_WITH_WARNINGS`。**

