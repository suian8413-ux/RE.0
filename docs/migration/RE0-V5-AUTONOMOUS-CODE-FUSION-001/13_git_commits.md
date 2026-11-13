# 13 Git 提交记录（feature/v5-integration）

```
a98961e fix(e2e): G-P8 批次——浏览器真实 E2E 闭环四缺陷 + 幂等恢复票据 + 任务级产物关联
15d0198 fix(fusion): G-P0-01/G-P5 批次——HTTP 确认循环修复 + D3 进度反馈 + 前端授权统一
ed24874 merge(fusion): main@755c84e 融入 imaging 线——九文件语义级融合 + 统一授权内核
cf0a046 audit(truth-001) + docs(g6g7): 分割真实性审计取证报告与前端确认链修复   ← 融合前分支头
```

## 各提交要点

### ed24874（merge 提交）
- 九冲突文件语义级融合（imaging 基体 + main 增量，逐文件见 02 章）
- agent_core 终态凭据作废（自 main 移植）；authorization_denied→error 映射
- 删除 src/agent/v5/confirmation.py（零存活消费者）
- CLI/skills 确认链票据化收口（planner 回调批准→签发；human_approved）
- 冲突现场证据入库（conflict_evidence/，9 blob）
- 九文件 LF 规范化

### 15d0198
- G-P0-01：TaskService._run_inner 经 grant_provider 逐步骤签发票据
  （修复 HTTP 确认无限循环——票据被消费但工具门禁拒绝的断裂）
- G-P0-02：api_client.js character 方法孤儿成员（全模块 SyntaxError）修复
- workbench D3 事件轮询/耗时/恢复确认；B006-R01 双形状态
- test_char_full_chain 统一 API 移植；test_ui_credential_flow 统一语义移植

### a98961e
- G-P8-01 详情端点匿名降级（不再 GrantError 500）
- G-P8-02 GrantAuthority.find_live 幂等恢复票据（重签压制不再吞掉恢复票）
- G-P8-03 TaskService._link_plan_artifacts（任务级路径产物关联）
- G-P8-04 单轮询器纪律；CHAT_TIMEOUT 900s 对齐工具预算；确认即开轮询
- truth_e2e 端口环境变量覆盖 + v5 关联探针路径修正

## 工作树纪律

每阶段收尾即提交；全程未 push、未合并 main、未改 main/imaging 分支。
隔离区运行日志与 m2/m3 数据库随提交更新（沿袭 imaging 线惯例）。
