import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit2"))
from helpers import page

# Motif: glowing shield
cover = ("""
.bg { position:absolute; inset:0; background:
  radial-gradient(ellipse 60% 45% at 50% 44%, rgba(255,106,43,.50) 0%, rgba(170,45,14,.25) 45%, rgba(0,0,0,0) 75%), #07080d; }
.shield { position:absolute; left:390px; top:300px; width:300px; height:360px; }
.kicker { position:absolute; top:230px; left:0; right:0; text-align:center; font: 500 24px "JetBrains Mono";
  letter-spacing:.2em; color: rgba(255,240,230,.8); text-transform:uppercase; }
.h { position:absolute; left:0; right:0; top:740px; text-align:center; font-size:140px; }
""", """
<div class="bg"></div>
<div class="kicker">The build story · Part 3</div>
<svg class="shield" viewBox="0 0 300 360">
  <defs>
    <linearGradient id="sg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff4ec"/><stop offset="1" stop-color="#ffb27a"/></linearGradient>
    <filter id="gl" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="10" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <path d="M150 20 L270 65 L270 170 C270 250 215 310 150 340 C85 310 30 250 30 170 L30 65 Z" fill="none" stroke="url(#sg)" stroke-width="14" stroke-linejoin="round" filter="url(#gl)"/>
  <circle cx="150" cy="160" r="34" fill="none" stroke="#ff6a2b" stroke-width="12"/>
  <path d="M150 194 L150 262 M150 232 L178 232 M150 252 L170 252" stroke="#ff6a2b" stroke-width="12" stroke-linecap="round" fill="none"/>
</svg>
<div class="h anton">Same key.<br><span class="orange">Same answer.</span></div>
<div class="sub" style="top:1060px">A contract that lets a server spot a repeat.</div>
<div class="vignette"></div>
""")

contract = ("""
.bg { position:absolute; inset:0; background:
  radial-gradient(circle at 90% 100%, rgba(255,90,30,.45) 0%, rgba(160,40,12,.25) 30%, transparent 55%),
  radial-gradient(circle at 0% 0%, rgba(80,60,200,.16) 0%, transparent 40%), #07080d; }
.head { position:absolute; top:200px; left:72px; font-size:120px; }
.code { position:absolute; top:520px; left:72px; right:72px; background: rgba(255,255,255,.05);
  border:1px solid rgba(255,255,255,.14); border-radius:24px; padding:30px 36px;
  font: 500 28px/1.5 "JetBrains Mono"; color: rgba(244,241,238,.9); }
.code .k { color:#ff8a55; }
.code .c { color: rgba(244,241,238,.5); }
.chips { position:absolute; top:800px; left:72px; right:72px; display:flex; flex-wrap:wrap; gap:16px;
  font: 500 30px "JetBrains Mono"; }
.chip { background: rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.14); border-radius:999px; padding:12px 28px; }
.hot { border-color: rgba(255,106,43,.8); color:#ff8a55; background: rgba(255,106,43,.10); }
.note { position:absolute; left:72px; right:72px; top:1000px; font-size:34px; line-height:1.35; color: rgba(244,241,238,.85); }
""", """
<div class="bg"></div>
<div class="head anton">One key<br><span class="orange">per call.</span></div>
<div class="code"><span class="c">// tools/call params._meta</span><br><span class="k">"io.stateguard/idempotencyKey"</span>: "…"<br><span class="c">// a resend keeps the same key</span></div>
<div class="chips"><span class="chip">executed</span><span class="chip">replayed</span><span class="chip hot">in_doubt</span><span class="chip">rejected_mismatch</span></div>
<div class="note">An in_doubt call is never run again automatically.</div>
<div class="foot">github.com/dood1ebyte/stateguard</div>
""")

# Motif: light beam
beam = ("""
.bg { position:absolute; inset:0; background: linear-gradient(180deg, #05060b 0%, #0a0a12 55%, #120806 100%); }
.beam { position:absolute; left:470px; top:0; width:140px; height:860px;
  background: linear-gradient(180deg, rgba(255,240,220,0) 0%, rgba(255,200,140,.55) 45%, rgba(255,130,60,.95) 100%); }
.cone { position:absolute; left:240px; top:120px; width:600px; height:760px;
  background: radial-gradient(ellipse 40% 60% at 50% 100%, rgba(255,120,50,.35) 0%, rgba(255,90,30,.12) 50%, rgba(0,0,0,0) 80%); }
.pool { position:absolute; left:290px; top:820px; width:500px; height:90px; border-radius:50%;
  background: radial-gradient(ellipse at 50% 50%, rgba(255,180,110,.75) 0%, rgba(255,110,40,.35) 45%, rgba(0,0,0,0) 72%); }
.h { position:absolute; left:0; right:0; top:930px; text-align:center; font-size:112px; }
""", """
<div class="bg"></div><div class="cone"></div><div class="beam"></div><div class="pool"></div>
<div class="h anton">Send it twice.<br><span class="orange">Run it once.</span></div>
<div class="sub" style="top:1170px; font-size:32px">On servers that honour the key.<br><span style="color:rgba(244,241,238,.6)">github.com/dood1ebyte/stateguard</span></div>
<div class="vignette"></div>
""")

for i, (body, tag) in enumerate([(cover, "Swipe"), (contract, "Swipe"), (beam, "Link in bio")], 1):
    with open(os.path.join(HERE, f"slide-{i}.html"), "w") as f:
        f.write(page(body, tag))
print("ok")
