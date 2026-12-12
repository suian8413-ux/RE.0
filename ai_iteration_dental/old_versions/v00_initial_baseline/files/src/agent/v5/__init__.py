# -*- coding: utf-8 -*-
"""RE.0 V5.0 Phase 2：Agent 核心模块包。

组成：
  - intent.py              意图与目标理解（规则驱动，区分问答/知识/能力/工具任务）
  - context.py             会话与任务上下文管理
  - capability_resolver.py 真实能力解析（四态，来自 capability_report）
  - planner_v5.py          动态规划 + 计划版本 + 重规划（保留已成功步骤）
  - executor_v5.py         统一执行 + 逐步评估 + 失败处理（经统一工具系统）
  - agent_core.py          V5Agent 门面（意图 → 直答 / 规划执行 / 澄清）

约束：
  - 不依赖大模型规划能力（4B 规划评测为 UNVERIFIED，见 Q6）；
  - 全部工具调用经 UnifiedToolService（Phase 1.2），不绕过工具系统；
  - 用户确认门禁来自工具 spec.requires_confirmation；
  - 不修改前端、不改生产数据。
"""
