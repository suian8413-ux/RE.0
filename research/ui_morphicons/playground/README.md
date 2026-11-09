# RE.0 Morphicons Playground

RE0-UI-MORPHICONS-001 · Phase 3 独立验证原型。与生产 UI（`src/ui/v5/**`）完全隔离。

## 运行

```bash
node serve.mjs        # → http://127.0.0.1:8765/
# 或
python -m http.server 8765 --directory .
```

无构建、零 CDN、零 npm 依赖。Node 仅用于起静态服务器；页面本身是纯静态 ESM。

## 页面

| 页面 | 内容 |
|---|---|
| `index.html` | ① 五组核心图标 ② Level 2/3 图标对 ③ 参数调节（spring/尺寸/描边）④ 三档弹簧对比 ⑤ reduced-motion 三态 ⑥ 连续点击/中断测试（自动连点 10×80ms、20×30ms）⑦ 静态降级模拟 |
| `degrade.html` | 纯静态降级样例（不加载任何 morphicons 模块） |
| `stress.html` | 性能压力测试（N=10~200 图标同时动画、帧率采样、longtask 计数、heap 观察） |

## 五组核心图标对（任务书要求）

| 图标 | 状态 A | 状态 B | 数据来源 |
|---|---|---|---|
| Navigation | menu | x (close) | Lucide |
| Panel | panel-left-open | panel-left-close | Lucide |
| Visibility | eye | eye-off | Lucide |
| Task | play | pause | Lucide |
| Completion | plus | check | Lucide |

## 目录

```
js/vendor/morphicons/   morphicons@2.0.2 官方 dist（npm 包原样复制，含 LICENSE）
js/icons.js             Lucide SVG 数据（tools/gen-icons.mjs 生成，ISC 声明在内）
js/playground.js        交互逻辑（真实官方 API：morphTo / spring / reducedMotion）
css/playground.css      独立浅色玻璃风格（仅视觉参考，不引用生产文件）
serve.mjs               零依赖静态服务器
```

## 许可证

- morphicons：MIT（`js/vendor/morphicons/LICENSE`）
- 图标数据：Lucide（ISC，声明见 `js/icons.js` 头部）

## 环境要求

现代浏览器（Chrome/Edge ≥ 93、Firefox ≥ 92、Safari ≥ 15.4，ESM + class 私有字段基线）。
