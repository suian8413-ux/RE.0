"""Agent 工具：网格指标（metrics）与多视图渲染（render）。

两个模块按需直接导入，避免仅用 metrics 时被 pyvista 依赖牵连：
    from src.agent.tools.metrics import compute_tooth_metrics
    from src.agent.tools.render import render_sample
"""
