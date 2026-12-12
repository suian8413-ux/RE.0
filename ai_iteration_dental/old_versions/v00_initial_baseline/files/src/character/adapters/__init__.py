# -*- coding: utf-8 -*-
"""Character Adapter 实现集合。

第一批包含：
  - WorkbenchCharacterAdapter   工作台出口（产出前端可直接消费的 JSON）
  - DesktopCompanionAdapter     桌宠出口（能力探测，当前恒 NONE）

后续批次（需单独授权，涉及数据库）：
  - AgentEventAdapter           从 task_events 增量拉取事件
  - TaskStateAdapter            读取 tasks 状态 / 反查 conversation_id
"""
