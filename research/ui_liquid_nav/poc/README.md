# Liquid Nav PoC

3 页可交互原型，验证 RE.0 V5 导航液态桥与 MPA 页面圆幕。

## 运行

在仓库根目录：

```bash
python -m http.server 8040
```

打开：

```
http://127.0.0.1:8040/research/ui_liquid_nav/poc/index.html
```

必须通过 HTTP 运行；`poc-shell.js` 复用 `/src/ui/v5/js/morphicon.js` 与本地 Morphicons vendor。

## 验证点

- 点击左侧总览/病例/任务：pill 与桥弹簧移动、Morphicons 形变、圆幕扩张/收缩。
- 快速连续点击：最终只进入最后一项。
- 375px：图标栏 + 缩小桥，无横向溢出。
- 系统 reduced-motion：无圆幕、无弹簧。
- `window.__pocLiquid` 可驱动桥弹簧做视觉调试（不触发导航）。

详细报告：`docs/ui/liquid_nav/POC_REPORT.md`。
