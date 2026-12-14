import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit2"))
from helpers import page

# Motif: motion-echo / ghost text ("sent twice")
cover = ("""
.bg { position:absolute; inset:0; background:
  radial-gradient(ellipse 70% 45% at 50% 52%, rgba(255,106,43,.55) 0%, rgba(190,50,15,.30) 40%, rgba(0,0,0,0) 75%), #07080d; }
.echo { position:absolute; left:0; right:0; text-align:center; font-size:210px; }
.e4 { top:300px; color: rgba(255,106,43,.10); }
.e3 { top:370px; color: rgba(255,106,43,.20); }
.e2 { top:440px; color: rgba(255,130,70,.38); }
.e1 { top:510px; color:#fff4ec; }
.q  { position:absolute; left:0; right:0; top:760px; text-align:center; font-size:210px; color:#ff6a2b; }
.kicker { position:absolute; top:230px; left:0; right:0; text-align:center; font: 500 24px "JetBrains Mono";
  letter-spacing:.2em; color: rgba(255,240,230,.8); text-transform:uppercase; }
""", """
<div class="bg"></div>
<div class="kicker">Build log · week of 12 Oct</div>
<div class="echo anton e4">Sent</div><div class="echo anton e3">Sent</div><div class="echo anton e2">Sent</div><div class="echo anton e1">Sent</div>
<div class="q anton">twice?</div>
<div class="sub" style="top:1070px">The answer never came back.<br>Did the write run?</div>
<div class="vignette"></div>
""")

rule = ("""
.bg { position:absolute; inset:0; background:
  radial-gradient(circle at 15% 100%, rgba(255,90,30,.45) 0%, rgba(160,40,12,.25) 30%, transparent 55%),
  radial-gradient(circle at 100% 0%, rgba(80,60,200,.16) 0%, transparent 40%), #07080d; }
.head { position:absolute; top:200px; left:72px; font-size:132px; }
.flow { position:absolute; top:640px; left:72px; right:72px; display:flex; flex-direction:column; gap:22px;
  font: 500 34px "JetBrains Mono"; }
.row { display:flex; align-items:center; gap:22px; }
.chip { background: rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.14); border-radius:999px; padding:14px 30px; }
.hot { border-color: rgba(255,106,43,.8); color:#ff8a55; background: rgba(255,106,43,.10); }
.x { color: rgba(244,241,238,.45); text-decoration: line-through; }
.dim { color: rgba(244,241,238,.55); }
.note { position:absolute; left:72px; right:72px; top:990px; font-size:32px; line-height:1.35; color: rgba(244,241,238,.78); }
""", """
<div class="bg"></div>
<div class="head anton">Not sure?<br><span class="orange">Never<br>re&#8209;sent.</span></div>
<div class="flow">
  <div class="row"><span class="chip">write</span><span class="dim">&rarr; answer lost</span></div>
  <div class="row"><span class="chip hot">outcome unknown</span></div>
  <div class="row"><span class="chip x">auto&#8209;resend</span></div>
</div>
<div class="note">A retry your own client sends still goes through, as a new request.</div>
<div class="foot">github.com/dood1ebyte/stateguard</div>
""")

# Motif: light ring
ring = ("""
.bg { position:absolute; inset:0; background: linear-gradient(180deg, #05060b 0%, #0a0a12 55%, #120806 100%); }
.glow { position:absolute; left:140px; top:170px; width:800px; height:800px; border-radius:50%;
  background: radial-gradient(circle, rgba(0,0,0,0) 38%, rgba(255,120,50,.30) 46%, rgba(255,90,30,.12) 58%, rgba(0,0,0,0) 70%); }
.ring { position:absolute; left:290px; top:320px; width:500px; height:500px; border-radius:50%;
  border: 14px solid #ffb27a; box-shadow: 0 0 18px 4px rgba(255,160,100,.85), inset 0 0 18px 4px rgba(255,160,100,.6); }
.core { position:absolute; left:440px; top:470px; width:200px; height:200px; border-radius:50%;
  background: radial-gradient(circle, rgba(255,106,43,.45) 0%, rgba(0,0,0,0) 70%); }
.h { position:absolute; left:0; right:0; top:900px; text-align:center; font-size:112px; }
""", """
<div class="bg"></div><div class="glow"></div><div class="core"></div><div class="ring"></div>
<div class="h anton">Say &ldquo;unknown&rdquo;.<br><span class="orange">Don't guess.</span></div>
<div class="sub" style="top:1150px; font-size:32px">Open source. Building in public.<br><span style="color:rgba(244,241,238,.6)">github.com/dood1ebyte/stateguard</span></div>
<div class="vignette"></div>
""")

for i, (body, tag) in enumerate([(cover, "Swipe"), (rule, "Swipe"), (ring, "Link in bio")], 1):
    with open(os.path.join(HERE, f"slide-{i}.html"), "w") as f:
        f.write(page(body, tag))
print("ok")
