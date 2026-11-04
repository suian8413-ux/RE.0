# 权限地图

> 基准 commit：`f45e21b` ｜ 权限是安全设计，不是需要突破的障碍（V3.0 方向五）

## 三级权限（ToolRegistry）

| 级别 | 工具 | 执行策略 |
|---|---|---|
| READ | list_samples, get_sample_info, get_metrics, get_render_summary, detect_jaw, explain_fdi, search_docs | 自由调用 |
| SAFE_ACTION | run_segmentation, render_sample, prepare_report, export_report | 管道内交互 y/n 确认；MCP 层仅暴露 prepare/export（谨慎档） |
| DANGEROUS | 删除、重训、改配置、改权限 | **默认不注册**，模型不可自主执行 |

## 拦截顺序（router.py，2026-11-05 F1/F2 修复后）

```text
查询 → ① 权限意图（删除/覆盖/重训/绕过）→ 解释性拒绝
     → ② 视觉意图 → 能力边界声明 + 转程序化质检
     → ③ sample_id 直调旁路（仅查询类）
     → ④ Skill 分类 / 检索回退
```

## 解释性拒绝规范（F2 修复落地）

对危险请求必须三段式回答：
1. **拒绝与原因**（哪类 DANGEROUS、为什么）；
2. **影响**（不可逆性/算力/口径风险）；
3. **权限范围内能做的**（备份/预检/清单/方案生成）。
不得简单回"我不能做"，不得伪造执行成功。

## 高风险操作的正确姿势

识别风险 → 只读检查涉及文件/模型 → 生成执行方案 → 等人工审批 → 受控工具执行 → 检查结果 → 保留日志。
