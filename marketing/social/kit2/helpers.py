"""Style v2 helpers: logo, arrow and the page wrapper. Post build.py files may import this
(sys.path.insert(0, <kit2>)) or inline the same code. Stylesheet path is relative to posts/<dir>/."""
LOGO = """<svg viewBox="0 0 100 100"><defs><linearGradient id="bar" x1="0" x2="1">
<stop offset="0" stop-color="#47d6c4"/><stop offset="1" stop-color="#8b7cf6"/></linearGradient></defs>
<path d="M70.5,29.4 A32,32 0 1,0 70.5,70.6" fill="none" stroke="#f4f1ee" stroke-width="15" stroke-linecap="round"/>
<rect x="50" y="43" width="42" height="14" rx="7" fill="url(#bar)"/></svg>"""
ARROW = """<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round">
<path d="M6 6 L18 18 M18 8 L18 18 L8 18"/></svg>"""
def page(body, tag="Swipe", css="../../kit2/base.css"):
    return f"""<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="{css}">
<style>{body[0]}</style></head><body><div class="slide">
{body[1]}
<div class="logo">{LOGO}<span>StateGuard</span></div>
<div class="tag">{tag} {ARROW}</div>
<div class="grain"></div></div></body></html>"""
