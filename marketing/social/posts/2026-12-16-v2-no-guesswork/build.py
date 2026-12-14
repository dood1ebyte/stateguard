import os
HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = """<svg viewBox="0 0 100 100"><defs><linearGradient id="bar" x1="0" x2="1">
<stop offset="0" stop-color="#47d6c4"/><stop offset="1" stop-color="#8b7cf6"/></linearGradient></defs>
<path d="M70.5,29.4 A32,32 0 1,0 70.5,70.6" fill="none" stroke="#f4f1ee" stroke-width="15" stroke-linecap="round"/>
<rect x="50" y="43" width="42" height="14" rx="7" fill="url(#bar)"/></svg>"""
ARROW = """<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round">
<path d="M6 6 L18 18 M18 8 L18 18 L8 18"/></svg>"""
def page(body, tag="Swipe"):
    return f"""<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="../../kit2/base.css">
<style>{body[0]}</style></head><body><div class="slide">
{body[1]}
<div class="logo">{LOGO}<span>StateGuard</span></div>
<div class="tag">{tag} {ARROW}</div>
<div class="grain"></div></div></body></html>"""
cover = ("""
.bg { position:absolute; inset:0; background:
  radial-gradient(circle at 50% 47%, #ff7a3a 0%, #f2471b 22%, #9c1f0c 45%, #2a0a07 70%, #0b0608 100%); }
.disk { position:absolute; width:520px; height:520px; left:280px; top:370px; border-radius:50%; background:#fffaf6;
  box-shadow: 0 0 18px 4px rgba(255,236,222,.9); }
.halo { position:absolute; left:40px; top:130px; width:1000px; height:1000px; border-radius:50%; background:
  radial-gradient(circle, rgba(255,230,212,1) 0%, rgba(255,214,190,.95) 27%, rgba(255,140,80,.85) 33%, rgba(255,95,40,.55) 45%, rgba(200,55,18,.22) 62%, rgba(0,0,0,0) 72%); }
.word { position:absolute; left:0; right:0; top:595px; text-align:center; font: 600 64px "Inter Display";
  letter-spacing:.38em; padding-left:.38em; }
.w1 { color:#fff4ec; }
.w2 { color:#e2401a; clip-path: circle(260px at 540px 35px); }
.kicker { position:absolute; top:250px; left:0; right:0; text-align:center; font: 500 24px "JetBrains Mono";
  letter-spacing:.2em; color: rgba(255,240,230,.8); text-transform:uppercase; }
""", """
<div class="bg"></div><div class="halo"></div><div class="disk"></div>
<div class="kicker">Build log · week of 5 Oct</div>
<div class="word w1">NO GUESSWORK</div><div class="word w2">NO GUESSWORK</div>
<div class="sub" style="top:1010px">When an AI agent's tool call breaks, StateGuard fixes it only when the evidence is clear.</div>
<div class="vignette"></div>
""")
number = ("""
.bg { position:absolute; inset:0; background:
  radial-gradient(circle at 85% 100%, rgba(255,90,30,.55) 0%, rgba(160,40,12,.35) 28%, transparent 55%),
  radial-gradient(circle at 0% 10%, rgba(80,60,200,.18) 0%, transparent 40%), #07080d; }
.head { position:absolute; top:190px; left:72px; font-size:118px; }
.pairs { position:absolute; top:578px; left:72px; display:flex; gap:16px; }
.pair { font: 500 30px "JetBrains Mono"; color: rgba(244,241,238,.9); background: rgba(255,255,255,.06);
  border: 1px solid rgba(255,255,255,.14); border-radius: 999px; padding: 14px 30px; width:max-content; }
.pair b { color:#ff7a3a; font-weight:500; }
.big { position:absolute; left:64px; top:720px; font-size:300px; line-height:1;
  background: linear-gradient(180deg, #ffffff 0%, #ffd9c4 45%, #ff7a3a 100%); -webkit-background-clip:text; color:transparent;
  filter: drop-shadow(0 0 40px rgba(255,100,40,.45)); }
.biglabel { position:absolute; left:72px; top:1050px; font-size:36px; line-height:1.3; color: rgba(244,241,238,.92); width:760px; }
""", """
<div class="bg"></div>
<div class="head anton">Looks right.<br><span class="orange">Means the<br>opposite.</span></div>
<div class="pairs"><div class="pair">max_price <b>&rarr;</b> min_price</div><div class="pair">unlock <b>&rarr;</b> lock</div></div>
<div class="big anton">0/152</div>
<div class="biglabel">opposite-meaning renames let through after this week's fix</div>
<div class="foot">Synthetic test · not production data</div>
""")
door = ("""
.bg { position:absolute; inset:0; background: linear-gradient(180deg, #05060b 0%, #0b0a12 55%, #120806 100%); }
.aura { position:absolute; left:40px; top:60px; width:1000px; height:1000px; border-radius:50%;
  background: radial-gradient(ellipse 38% 50% at 50% 50%, rgba(255,150,70,.5) 0%, rgba(255,100,35,.28) 40%, rgba(255,80,20,.1) 70%, rgba(0,0,0,0) 100%); }
.horizon { position:absolute; left:0; right:0; top:800px; height:2px; background: linear-gradient(90deg, transparent, rgba(255,150,80,.55), transparent); }
.door { position:absolute; left:420px; top:250px; width:240px; height:550px;
  background: linear-gradient(180deg, #ffe7a8 0%, #ffbb55 45%, #ff7f2e 100%); box-shadow: 0 0 22px 6px rgba(255,200,130,.8); }
.refl { position:absolute; left:420px; top:803px; width:240px; height:120px; opacity:.35;
  background: linear-gradient(180deg, rgba(255,150,60,.9), rgba(255,90,30,0)); }
.spill { position:absolute; left:190px; top:760px; width:700px; height:120px; border-radius:50%;
  background: radial-gradient(ellipse at 50% 40%, rgba(255,130,50,.35), rgba(0,0,0,0) 70%); }
.h { position:absolute; left:0; right:0; top:880px; text-align:center; font-size:120px; }
""", """
<div class="bg"></div><div class="aura"></div><div class="spill"></div><div class="horizon"></div><div class="refl"></div><div class="door"></div>
<div class="h anton">Fix it.<br><span class="orange">Or flag it.</span></div>
<div class="sub" style="top:1150px; font-size:32px">Open source. Building in public.<br><span style="color:rgba(244,241,238,.6)">github.com/dood1ebyte/stateguard</span></div>
<div class="vignette"></div>
""")
for i, (body, tag) in enumerate([(cover, "Swipe"), (number, "Swipe"), (door, "Link in bio")], 1):
    with open(os.path.join(HERE, f"slide-{i}.html"), "w") as f:
        f.write(page(body, tag))
print("ok")
