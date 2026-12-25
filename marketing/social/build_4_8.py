import os, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "kit2"))
from helpers import page
REPO = '<span style="color:rgba(244,241,238,.6)">github.com/dood1ebyte/stateguard</span>'
CTRL = '<div class="foot">Controlled tests with injected faults · not production data</div>'
GIT = '<div class="foot">github.com/dood1ebyte/stateguard</div>'
KICK = """.kicker { position:absolute; top:230px; left:0; right:0; text-align:center; font: 500 24px "JetBrains Mono";
  letter-spacing:.2em; color: rgba(255,240,230,.8); text-transform:uppercase; }
"""
def kicker(n): return f'<div class="kicker">The build story · Part {n}</div>'
GLOW = """.bg { position:absolute; inset:0; background:
  radial-gradient(ellipse 65% 45% at 50% 44%, rgba(255,106,43,.50) 0%, rgba(170,45,14,.25) 45%, rgba(0,0,0,0) 75%), #07080d; }
"""
def mid(x, y): return f""".bg {{ position:absolute; inset:0; background:
  radial-gradient(circle at {x} {y}, rgba(255,90,30,.48) 0%, rgba(160,40,12,.27) 30%, transparent 55%),
  radial-gradient(circle at 0% 0%, rgba(80,60,200,.16) 0%, transparent 40%), #07080d; }}
.head {{ position:absolute; top:200px; left:72px; font-size:120px; }}
.chip {{ background: rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.14); border-radius:999px; padding:14px 30px; }}
.hot {{ border-color: rgba(255,106,43,.8); color:#ff8a55; background: rgba(255,106,43,.10); }}
.dim {{ color: rgba(244,241,238,.55); }}
.flow {{ position:absolute; left:72px; right:72px; display:flex; flex-direction:column; gap:22px; font: 500 34px "JetBrains Mono"; }}
.row {{ display:flex; align-items:center; gap:22px; }}
.note {{ position:absolute; left:72px; right:72px; font-size:36px; line-height:1.35; color: rgba(244,241,238,.88); }}
.big {{ position:absolute; left:64px; line-height:1; background: linear-gradient(180deg, #ffffff 0%, #ffd9c4 45%, #ff7a3a 100%);
  -webkit-background-clip:text; color:transparent; filter: drop-shadow(0 0 40px rgba(255,100,40,.45)); }}
.code {{ position:absolute; left:72px; right:72px; background: rgba(255,255,255,.05); border:1px solid rgba(255,255,255,.14);
  border-radius:24px; padding:34px 40px; font: 500 33px/1.55 "JetBrains Mono"; color: rgba(244,241,238,.92); white-space:pre; }}
.code b {{ color:#ff8a55; font-weight:500; }}
"""
DARK = """.bg { position:absolute; inset:0; background: linear-gradient(180deg, #05060b 0%, #0a0a12 55%, #120806 100%); }
.h { position:absolute; left:0; right:0; text-align:center; font-size:112px; }
"""
P = {}

# 4: keys with no code change, and HTTP
P[4] = [((GLOW + KICK + ".c{position:absolute;left:330px;top:300px;width:420px;height:420px}.h{position:absolute;left:0;right:0;top:770px;text-align:center;font-size:140px}",
 f"""<div class="bg"></div>{kicker(4)}
<svg class="c" viewBox="0 0 420 420"><defs>
<linearGradient id="cg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff4ec"/><stop offset="1" stop-color="#ffb27a"/></linearGradient>
<filter id="gl" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="12" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<path d="M311 109 A143 143 0 1 0 311 311" fill="none" stroke="url(#cg)" stroke-width="34" stroke-linecap="round" filter="url(#gl)"/>
<circle cx="214" cy="210" r="36" fill="none" stroke="#ff6a2b" stroke-width="18"/>
<path d="M250 210 H392 M346 210 V244 M382 210 V238" stroke="#ff6a2b" stroke-width="18" stroke-linecap="round" fill="none"/></svg>
<div class="h anton">Add the key.<br><span class="orange">Not the code.</span></div>
<div class="sub" style="top:1090px">Safe retries for a Python server<br>nobody had to edit.</div><div class="vignette"></div>"""), "Swipe"),
 ((mid("100%", "100%"), f"""<div class="bg"></div>
<div class="head anton">Lost unread.<br><span class="orange">Looked like<br>a crash.</span></div>
<div class="flow" style="top:640px">
<div class="row"><span class="chip">idle connection</span><span class="dim">&larr; server closing it</span></div>
<div class="row"><span class="chip">request sent</span><span class="dim">&rarr; never read</span></div>
<div class="row"><span class="chip hot">did it run?</span></div></div>
<div class="note" style="top:950px">The fix: let go of an idle connection before the server does.</div>
{GIT}"""), "Swipe"),
 ((DARK + """.d{position:absolute;top:290px;width:200px;height:480px;background:linear-gradient(180deg,#ffe7a8 0%,#ffbb55 45%,#ff7f2e 100%);box-shadow:0 0 22px 6px rgba(255,200,130,.75)}
.r{position:absolute;top:773px;width:200px;height:90px;opacity:.32;background:linear-gradient(180deg,rgba(255,150,60,.9),rgba(255,90,30,0))}
.a{position:absolute;left:40px;top:60px;width:1000px;height:1000px;background:radial-gradient(ellipse 48% 46% at 50% 48%,rgba(255,150,70,.45) 0%,rgba(255,100,35,.22) 45%,rgba(0,0,0,0) 100%)}
.l{position:absolute;left:0;right:0;top:770px;height:2px;background:linear-gradient(90deg,transparent,rgba(255,150,80,.55),transparent)}
.t{position:absolute;top:500px;width:200px;text-align:center;font:700 34px "JetBrains Mono";color:#5a1c06}""",
 f"""<div class="bg"></div><div class="a"></div><div class="l"></div>
<div class="d" style="left:290px"></div><div class="d" style="left:590px"></div><div class="r" style="left:290px"></div><div class="r" style="left:590px"></div>
<div class="t" style="left:290px">stdio</div><div class="t" style="left:590px">HTTP</div>
<div class="h anton" style="top:900px">Two ways in.<br><span class="orange">One rule.</span></div>
<div class="sub" style="top:1160px;font-size:32px">Not sure it ran? Say so.<br>{REPO}</div><div class="vignette"></div>"""), "Link in bio")]

# 5: deadlines
P[5] = [((GLOW + KICK + ".c{position:absolute;left:310px;top:290px;width:460px;height:460px}.h{position:absolute;left:0;right:0;top:780px;text-align:center;font-size:150px}",
 f"""<div class="bg"></div>{kicker(5)}
<svg class="c" viewBox="0 0 460 460"><defs><filter id="gl" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="11" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<circle cx="230" cy="230" r="175" fill="none" stroke="rgba(255,255,255,.14)" stroke-width="18"/>
<path d="M230 55 A175 175 0 1 1 78 143" fill="none" stroke="#fff0e4" stroke-width="18" stroke-linecap="round" filter="url(#gl)"/>
<path d="M230 230 V120" stroke="#fff0e4" stroke-width="16" stroke-linecap="round"/><path d="M230 230 L152 185" stroke="#ff6a2b" stroke-width="16" stroke-linecap="round"/>
<circle cx="230" cy="230" r="15" fill="#ff6a2b"/></svg>
<div class="h anton">Slow is<br><span class="orange">not failed.</span></div>
<div class="sub" style="top:1120px">A deadline should rescue a stuck call,<br>not misreport a slow one.</div><div class="vignette"></div>"""), "Swipe"),
 ((mid("85%", "100%") + ".lab{position:absolute;left:72px;right:72px;font-size:34px;color:rgba(244,241,238,.92)}", f"""<div class="bg"></div>
<div class="head anton" style="font-size:104px">Slow writes<br><span class="orange">called failures.</span></div>
<div class="big anton" style="top:480px;font-size:210px;opacity:.5">12/12</div><div class="lab" style="top:712px;opacity:.7">before the fix</div>
<div class="big anton" style="top:800px;font-size:270px">0/12</div><div class="lab" style="top:1100px">after the fix, in the same test cell</div>
{CTRL}"""), "Swipe"),
 ((DARK + """.g{position:absolute;left:90px;top:120px;width:900px;height:900px;background:radial-gradient(circle,rgba(255,120,50,.42) 0%,rgba(255,90,30,.15) 42%,rgba(0,0,0,0) 68%)}
.d{position:absolute;top:510px;width:120px;height:120px;border-radius:50%;background:#fff4ec;box-shadow:0 0 20px 5px rgba(255,190,140,.8)}""",
 f"""<div class="bg"></div><div class="g"></div>
<div class="d" style="left:270px"></div><div class="d" style="left:480px;opacity:.65"></div><div class="d" style="left:690px;opacity:.3"></div>
<div class="h anton" style="top:880px">Still running?<br><span class="orange">Then wait.</span></div>
<div class="sub" style="top:1140px;font-size:32px">Open source. Building in public.<br>{REPO}</div><div class="vignette"></div>"""), "Link in bio")]

# 6: one command
P[6] = [((GLOW + KICK + """.p{position:absolute;left:0;right:0;top:330px;text-align:center;font:800 300px/1 "JetBrains Mono";color:#fff4ec;text-shadow:0 0 34px rgba(255,150,90,.75)}
.p i{font-style:normal;color:#ff6a2b}.h{position:absolute;left:0;right:0;top:760px;text-align:center;font-size:150px}""",
 f"""<div class="bg"></div>{kicker(6)}<div class="p">&gt;<i>_</i></div>
<div class="h anton">Now it's<br><span class="orange">one command.</span></div>
<div class="sub" style="top:1100px">From test scripts to something<br>anyone can run.</div><div class="vignette"></div>"""), "Swipe"),
 ((mid("15%", "100%"), f"""<div class="bg"></div>
<div class="head anton">Put it in front<br><span class="orange">of your server.</span></div>
<div class="code" style="top:520px"><b>stateguard relay stdio</b> \\
  --retry auto --keys auto \\
  -- python server.py</div>
<div class="flow" style="top:800px;font-size:32px">
<div class="row"><span class="chip">stateguard capture</span><span class="dim">records</span></div>
<div class="row"><span class="chip">stateguard report</span><span class="dim">counts</span></div></div>
<div class="note" style="top:1030px">Recordings are masked by default.</div>
{GIT}"""), "Swipe"),
 ((DARK + """.g{position:absolute;left:90px;top:80px;width:900px;height:900px;background:radial-gradient(circle,rgba(255,170,110,.95) 0%,rgba(255,120,50,.7) 27%,rgba(255,90,30,.25) 42%,rgba(0,0,0,0) 66%)}
.m{position:absolute;left:310px;top:300px;width:460px;height:460px;border-radius:50%;background:#07080d;box-shadow:0 0 14px 4px rgba(255,214,180,.9)}""",
 f"""<div class="bg"></div><div class="g"></div><div class="m"></div>
<div class="h anton" style="top:890px">Watch first.<br><span class="orange">Act later.</span></div>
<div class="sub" style="top:1145px;font-size:32px">Shadow Mode never changes a call.<br>{REPO}</div><div class="vignette"></div>"""), "Link in bio")]

# 7: ten public servers
P[7] = [((GLOW + KICK + """.n{position:absolute;left:0;right:0;top:300px;text-align:center;font-size:430px;line-height:1;background:linear-gradient(180deg,#fff 0%,#ffd9c4 45%,#ff7a3a 100%);-webkit-background-clip:text;color:transparent;filter:drop-shadow(0 0 40px rgba(255,100,40,.5))}
.h{position:absolute;left:0;right:0;top:800px;text-align:center;font-size:130px}""",
 f"""<div class="bg"></div>{kicker(7)}<div class="n anton">10</div>
<div class="h anton">Servers we<br><span class="orange">didn't write.</span></div>
<div class="sub" style="top:1110px">Testing StateGuard on public MCP servers.</div><div class="vignette"></div>"""), "Swipe"),
 ((mid("90%", "100%"), f"""<div class="bg"></div>
<div class="head anton">Unsafe<br><span class="orange">outcomes.</span></div>
<div class="big anton" style="top:480px;font-size:300px">0/315</div>
<div class="note" style="top:810px">test rows, on 10 public MCP servers</div>
<div class="flow" style="top:930px;font-size:32px">
<div class="row"><span class="chip hot">2</span><span>pass</span></div>
<div class="row"><span class="chip">8</span><span>pass, with a documented limitation</span></div></div>
{CTRL}"""), "Swipe"),
 ((DARK + """.g{position:absolute;left:40px;top:80px;width:1000px;height:900px;background:radial-gradient(ellipse 48% 45% at 50% 50%,rgba(255,120,50,.42) 0%,rgba(255,90,30,.15) 50%,rgba(0,0,0,0) 100%)}
.b{position:absolute;bottom:590px;width:44px;border-radius:22px;background:linear-gradient(180deg,#fff0e4,#ff7f2e);box-shadow:0 0 14px 3px rgba(255,150,90,.55)}""",
 '<div class="bg"></div><div class="g"></div>' + "".join(f'<div class="b" style="left:{188+i*73}px;height:{h}px"></div>' for i,h in enumerate([210,300,250,380,320,430,290,360,240,330])) +
 f"""<div class="h anton" style="top:860px">See each result.<br><span class="orange">And each limit.</span></div>
<div class="sub" style="top:1120px;font-size:32px">The full matrix is in the repository.<br>{REPO}</div><div class="vignette"></div>"""), "Link in bio")]

# 8: a fixed test plan
P[8] = [((GLOW + KICK + """.s{position:absolute;left:290px;top:310px;width:500px;height:400px}.h{position:absolute;left:0;right:0;top:770px;text-align:center;font-size:140px}""",
 f"""<div class="bg"></div>{kicker(8)}
<svg class="s" viewBox="0 0 500 400"><defs><filter id="gl" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="10" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<rect x="100" y="170" width="300" height="205" rx="30" fill="none" stroke="#fff0e4" stroke-width="18" filter="url(#gl)"/>
<path d="M160 170 V115 A90 90 0 0 1 340 115 V170" fill="none" stroke="#fff0e4" stroke-width="18" filter="url(#gl)"/>
<circle cx="250" cy="255" r="24" fill="#ff6a2b"/><path d="M250 262 V318" stroke="#ff6a2b" stroke-width="18" stroke-linecap="round"/></svg>
<div class="h anton">Rules first.<br><span class="orange">Then the test.</span></div>
<div class="sub" style="top:1090px">We fixed the pass marks<br>before the first run.</div><div class="vignette"></div>"""), "Swipe"),
 ((mid("85%", "100%") + ".lab{position:absolute;left:72px;right:72px;font-size:34px;line-height:1.3;color:rgba(244,241,238,.92)}", f"""<div class="bg"></div>
<div class="head anton" style="font-size:104px">Safety<br><span class="orange">violations.</span></div>
<div class="big anton" style="top:470px;font-size:210px;opacity:.5">292</div><div class="lab" style="top:702px;opacity:.7">27 runs of a plain client</div>
<div class="big anton" style="top:800px;font-size:270px">0</div><div class="lab" style="top:1090px">27 StateGuard runs, on the fixed code</div>
{CTRL}"""), "Swipe"),
 ((DARK + """.g{position:absolute;left:90px;top:90px;width:900px;height:900px;background:radial-gradient(circle,rgba(255,120,50,.38) 0%,rgba(255,90,30,.14) 45%,rgba(0,0,0,0) 68%)}
.s{position:absolute;left:290px;top:290px;width:500px;height:500px}""",
 f"""<div class="bg"></div><div class="g"></div>
<svg class="s" viewBox="0 0 500 500"><defs><filter id="gl" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="11" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<path d="M420 170 A190 190 0 1 0 438 270" fill="none" stroke="#ffb27a" stroke-width="20" stroke-linecap="round" filter="url(#gl)"/>
<path d="M430 82 V178 H334" fill="none" stroke="#ff6a2b" stroke-width="20" stroke-linecap="round" stroke-linejoin="round"/></svg>
<div class="h anton" style="top:880px">Failed. Fixed.<br><span class="orange">Ran it all again.</span></div>
<div class="sub" style="top:1140px;font-size:32px">Both rounds are published.<br>{REPO}</div><div class="vignette"></div>"""), "Link in bio")]

for n, slides in P.items():
    d = os.path.join(ROOT, "posts", f"build-story-{n}")
    for i, (body, tag) in enumerate(slides, 1):
        open(os.path.join(d, f"slide-{i}.html"), "w").write(page(body, tag))
