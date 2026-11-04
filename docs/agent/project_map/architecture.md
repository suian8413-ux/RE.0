# 架构地图

> 基准 commit：`f45e21b` ｜ 与 docs/project_kb/01_architecture.md 同源，补充 Agent 层现状

## 分割主链路

```text
输入网格 (.obj/.stl/.ply)
  → find_annotation（同名标注 JSON）
  → 有标注: trim_crown_only 切牙冠域 / 无标注: mode=no_cut（精度下降）
  → normalize_and_align（PCA 对齐、y/z 镜像、缩放、clip）
  → voxelize 128³
  → build_model_input（2 通道：占据 + 凹度）
  → UNet3D（base_channels=16，约 5.65M 参数，输出 15×128³）
  → 后处理 → 单牙 STL/GLB → metrics → render
```

## Agent 层现状（V2.0 任务书八阶段 + 增强轮成果）

```text
用户查询
  → AgentRouter（src/agent/router/router.py）
      前置拦截：权限意图（F2）→ 视觉边界（F3）→ sample_id 直调（F1 过滤后）
      三层分类：skill / ambiguous（消解表 4 组） / unknown→检索回退
  → Skills（8 个）或 ToolRegistry（11 工具）或 RAG（search_expanded）
  → 4B（Qwen3-VL-4B-Instruct NF4）合成回答（带 来源: path）
  → AuditLogger 审计落盘
```

- 权限：READ 直调 / SAFE_ACTION 交互确认 / DANGEROUS 不注册
- 生产配置 C2：裸 4B + RAG 增强（事实 90%，LoRA 全系未上生产）

## 单向依赖

preprocess ← train ← inference ← server/agent；agent 不修改分割核心。
