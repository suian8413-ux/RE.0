# -*- coding: utf-8 -*-
"""VISUAL-001 V1 收尾：character.css 舞台玻璃化（对齐 v2 mockup）"""
from pathlib import Path

p = Path("src/ui/v5/css/character.css")
s = p.read_text(encoding="utf-8")
add = """
/* ── VISUAL-001 V1：舞台玻璃化 + 全局组件精緻化（Liquid Glass） ── */
.stage{background:linear-gradient(160deg,#d9f7ec 0%,#c7f2ea 40%,#dbe7ff 100%);
  border:1px solid rgba(255,255,255,.9);box-shadow:inset 0 2px 20px rgba(255,255,255,.7),0 14px 40px rgba(13,148,136,.14)}
.stage::before{content:"";position:absolute;width:420px;height:420px;border-radius:50%;
  background:radial-gradient(circle,rgba(255,255,255,.85),rgba(255,255,255,0) 68%);top:-60px;right:-80px}
.stage::after{content:"";position:absolute;width:300px;height:300px;border-radius:50%;
  background:radial-gradient(circle,rgba(45,212,191,.25),rgba(45,212,191,0) 70%);bottom:-80px;left:-60px}
.stage .glyph{background:rgba(255,255,255,.75);backdrop-filter:blur(16px);
  border:1.5px solid rgba(255,255,255,.95);box-shadow:0 20px 50px rgba(13,148,136,.30)}
.stage .bubble{background:rgba(255,255,255,.82);backdrop-filter:blur(16px);
  border:1px solid rgba(255,255,255,.95);box-shadow:0 14px 36px rgba(13,148,136,.18)}
.char-widget{background:rgba(255,255,255,.72);backdrop-filter:blur(18px);
  border:1px solid rgba(255,255,255,.95);box-shadow:0 16px 40px rgba(31,64,55,.24)}
"""
if "VISUAL-001 V1：舞台玻璃化" not in s:
    p.write_text(s + add, encoding="utf-8")
    print("character.css patched")
else:
    print("already patched")
