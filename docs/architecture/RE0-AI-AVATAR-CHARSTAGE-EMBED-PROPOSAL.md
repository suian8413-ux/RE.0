# RE0-AI-AVATAR · char-stage 看板娘嵌入提案（待协调后应用）

- 目的：让 `character.html` 的"角色展示"舞台（char-stage）显示真实看板娘（替换 😊 占位）
- 状态：**提案未应用**——character.html 归 Character 并行线，按 M0 边界"协调后再动"；
  本提案给出精确 diff，用户或并行线确认后一次性应用（约 5 分钟）。

## 提案 diff（唯一触碰点：src/ui/v5/pages/character.html 角色展示 tab 的舞台块）

现状（约 127 行）：

```html
<div class="char-stage" id="stStage">
  <div class="glyph"><span id="stGlyph">😊</span></div>
  <div class="bubble" id="stBubble"></div>
</div>
```

改为（glyph 保留为加载失败兜底，iframe 叠加其上）：

```html
<div class="char-stage" id="stStage" style="position:relative; min-height:420px">
  <div class="glyph"><span id="stGlyph">😊</span></div>
  <div class="bubble" id="stBubble"></div>
  <iframe id="stAvatarFrame" src="http://127.0.0.1:8797/avatar-control.html?embed=1"
          style="position:absolute; inset:0; width:100%; height:100%; border:0"
          title="看板娘渲染（RuiC-2D 运行时）" allow="autoplay"
          loading="lazy"></iframe>
</div>
```

配套（可选，同一文件顶部样式或 character.css 追加）：

```css
#stStage { position: relative; min-height: 420px; }
#stStage .glyph, #stStage .bubble { position: relative; z-index: 1; }
#stStage iframe { z-index: 2; background: transparent; }
```

## 行为说明

- iframe 渲染与主 avatar.html 页同一渲染端（8797）——**两处显示同一角色实例的独立画布**；
  控制命令仍只有服务端一个消费者（avatar.html 页面），舞台 iframe 仅显示；
  注意：若 avatar.html 页未打开，舞台 iframe 自身会成为命令消费者（新 JS 已带保活与恢复）。
- `?embed=1` 参数（待渲染端支持）：隐藏徽标/水印之外的全部 chrome，纯角色显示；
  当前渲染端无此参数时显示完整控制页（功能不受影响，后续 1 行加回）。
- 许可署名：舞台下方保留"角色：LivLiv（livliv.ai）"文本（Kujira 为 CC BY-NC-SA 4.0）。

## 回滚

删除 iframe 块即回到 😊 占位（零残留）。
