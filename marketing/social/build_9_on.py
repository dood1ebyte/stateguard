"""Part 9 of the build story and the posts after it. Reuses the pieces of build_4_8.py."""
import os
from build_4_8 import DARK, GIT, GLOW, KICK, REPO, ROOT, kicker, mid
from helpers import page

def foot(text): return f'<div class="foot">{text}</div>'
def label(text): return f'<div class="kicker">{text}</div>'
GL = '<defs><filter id="gl" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="10" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>'
P = {}

# 9: the first release with the relays
P["build-story-9"] = [((GLOW + KICK + ".s{position:absolute;left:300px;top:300px;width:480px;height:440px}.h{position:absolute;left:0;right:0;top:780px;text-align:center;font-size:140px}",
 f"""<div class="bg"></div>{kicker(9)}
<svg class="s" viewBox="0 0 480 440">{GL}
<path d="M240 40 L420 125 V315 L240 405 L60 315 V125 Z" fill="none" stroke="#fff0e4" stroke-width="18" stroke-linejoin="round" filter="url(#gl)"/>
<path d="M60 125 L240 210 L420 125 M240 210 V405" fill="none" stroke="#fff0e4" stroke-width="18" stroke-linejoin="round" filter="url(#gl)"/>
<path d="M150 82 L330 168 V240" fill="none" stroke="#ff6a2b" stroke-width="18" stroke-linecap="round" stroke-linejoin="round"/></svg>
<div class="h anton">Install it.<br><span class="orange">Then break it.</span></div>
<div class="sub" style="top:1100px">Version 0.2.0, and the first test<br>somebody else wrote.</div><div class="vignette"></div>"""), "Swipe"),
 ((mid("85%", "100%") + ".lab{position:absolute;left:72px;right:72px;font-size:34px;line-height:1.3;color:rgba(244,241,238,.92)}", f"""<div class="bg"></div>
<div class="head anton" style="font-size:104px">Money moved<br><span class="orange">twice.</span></div>
<div class="big anton" style="top:470px;font-size:210px;opacity:.5">6/22</div><div class="lab" style="top:702px;opacity:.7">test cells, with version 0.2.0</div>
<div class="big anton" style="top:800px;font-size:270px">0/22</div><div class="lab" style="top:1090px">with identical repeats held</div>
{foot("Controlled test on local stand-ins · not real payments")}"""), "Swipe"),
 ((DARK + """.g{position:absolute;left:40px;top:100px;width:1000px;height:820px;background:radial-gradient(ellipse 46% 46% at 50% 55%,rgba(255,140,70,.55) 0%,rgba(255,95,35,.2) 48%,rgba(0,0,0,0) 100%)}
.sun{position:absolute;left:340px;top:350px;width:400px;height:400px;border-radius:50%;background:linear-gradient(180deg,#fff6ee 0%,#ffc188 55%,#ff7a3a 100%)}
.sea{position:absolute;left:0;right:0;top:600px;height:300px;background:linear-gradient(180deg,#0a0810 0%,#0a0a12 100%)}
.li{position:absolute;height:6px;border-radius:3px;background:rgba(255,170,110,.75)}""",
 f"""<div class="bg"></div><div class="g"></div><div class="sun"></div><div class="sea"></div>
<div class="li" style="left:300px;width:480px;top:598px"></div><div class="li" style="left:370px;width:340px;top:640px;opacity:.6"></div><div class="li" style="left:430px;width:220px;top:682px;opacity:.35"></div>
<div class="h anton" style="top:860px">That's the story<br><span class="orange">up to today.</span></div>
<div class="sub" style="top:1120px;font-size:32px">Progress updates from here.<br>{REPO}</div><div class="vignette"></div>"""), "Link in bio")]

# Notes: a lost reply
P["2027-01-06-notes-timeout"] = [((GLOW + KICK + """.q{position:absolute;left:0;right:0;top:285px;text-align:center;font-size:450px;line-height:1;background:linear-gradient(180deg,#fff 0%,#ffd9c4 45%,#ff7a3a 100%);-webkit-background-clip:text;color:transparent;filter:drop-shadow(0 0 40px rgba(255,100,40,.5))}
.h{position:absolute;left:0;right:0;top:810px;text-align:center;font-size:140px}""",
 f"""<div class="bg"></div>{label("Notes")}<div class="q anton">?</div>
<div class="h anton">No reply is<br><span class="orange">not a failure.</span></div>
<div class="sub" style="top:1130px">What a timeout does not tell an agent.</div><div class="vignette"></div>"""), "Swipe"),
 ((mid("10%", "100%") + """.card{position:absolute;left:72px;right:72px;border-radius:28px;padding:38px 44px;border:1px solid rgba(255,255,255,.16);background:rgba(255,255,255,.05)}
.card h3{font:500 30px "JetBrains Mono";letter-spacing:.04em;color:rgba(244,241,238,.62);margin-bottom:16px}.card p{font-size:46px;font-weight:600;line-height:1.22}
.card i{font-style:normal;color:#ff8a55}""", f"""<div class="bg"></div>
<div class="head anton">One timeout.<br><span class="orange">Two stories.</span></div>
<div class="card" style="top:510px"><h3>1</h3><p>Refund made.<br><i>Reply lost.</i></p></div>
<div class="card" style="top:790px"><h3>2</h3><p><i>Request lost.</i><br>No refund.</p></div>
<div class="note" style="top:1090px">The agent sees the same thing in both.</div>
{GIT}"""), "Swipe"),
 ((DARK + """.g{position:absolute;left:90px;top:120px;width:900px;height:760px;background:radial-gradient(ellipse 48% 46% at 50% 50%,rgba(255,120,50,.40) 0%,rgba(255,90,30,.14) 48%,rgba(0,0,0,0) 100%)}
.n{position:absolute;left:0;right:0;text-align:center;line-height:1}.w{font-size:150px;color:rgba(244,241,238,.42);text-decoration:line-through;text-decoration-thickness:10px;text-decoration-color:#ff6a2b}
.y{font-size:250px;background:linear-gradient(180deg,#fff 0%,#ffd9c4 45%,#ff7a3a 100%);-webkit-background-clip:text;color:transparent;filter:drop-shadow(0 0 36px rgba(255,100,40,.45))}""",
 f"""<div class="bg"></div><div class="g"></div>
<div class="n w anton" style="top:290px">Rs 9998</div><div class="n y anton" style="top:500px">Rs 4999</div>
<div class="h anton" style="top:850px">One refund.<br><span class="orange">Paid once.</span></div>
<div class="sub" style="top:1100px;font-size:32px">A demo you can run, with a practice server.<br>{REPO}</div>
{foot("Synthetic demo · not real payments")}<div class="vignette"></div>"""), "Link in bio")]

# Notes: the whole product, and the vision
P["2027-01-06-notes-one-layer"] = [((GLOW + KICK + """.s{position:absolute;left:190px;top:290px;width:700px;height:470px}.h{position:absolute;left:0;right:0;top:800px;text-align:center;font-size:140px}""",
 f"""<div class="bg"></div>{label("Notes")}
<svg class="s" viewBox="0 0 700 470">{GL}
<g stroke="rgba(255,240,228,.42)" stroke-width="7" stroke-linecap="round" fill="none"><path d="M20 90 H300"/><path d="M20 190 H300"/><path d="M20 290 H300"/><path d="M20 390 H300"/></g>
<rect x="318" y="20" width="64" height="440" rx="32" fill="#fff0e4" filter="url(#gl)"/>
<g stroke="#ff6a2b" stroke-width="9" stroke-linecap="round" fill="none"><path d="M400 90 H670"/><path d="M400 190 H670"/><path d="M400 290 H670"/><path d="M400 390 H670"/></g></svg>
<div class="h anton">One layer for<br><span class="orange">every action.</span></div>
<div class="sub" style="top:1120px">What StateGuard does today,<br>and where it is going.</div><div class="vignette"></div>"""), "Swipe"),
 ((mid("90%", "0%") + """.card{position:absolute;left:72px;right:72px;height:158px;border-radius:28px;padding:30px 40px;border:1px solid rgba(255,255,255,.16);background:rgba(255,255,255,.05)}
.card p{font-size:44px;font-weight:600;line-height:1.15}.card span{display:block;margin-top:12px;font-size:31px;line-height:1.3;color:rgba(244,241,238,.78)}""", f"""<div class="bg"></div>
<div class="head anton" style="font-size:112px">Four things<br><span class="orange">it does today.</span></div>
<div class="card" style="top:486px"><p>Stops repeats</p><span>One payment, one email, one booking.</span></div>
<div class="card" style="top:664px"><p>Repairs wrong calls</p><span>A misspelt field, a number sent as text.</span></div>
<div class="card" style="top:842px"><p>Restarts crashed servers</p><span>The agent can go on using them.</span></div>
<div class="card" style="top:1020px"><p>Shows what changed</p><span>When a tool rewrites its instructions.</span></div>
{GIT}"""), "Swipe"),
 ((DARK + """.door{position:absolute;left:400px;top:250px;width:280px;height:470px;background:linear-gradient(180deg,#fff6ee 0%,#ffc188 55%,#ff7a3a 100%);border-radius:10px 10px 0 0;box-shadow:0 0 34px rgba(255,140,70,.7)}
.g{position:absolute;left:40px;top:60px;width:1000px;height:860px;background:radial-gradient(ellipse 46% 48% at 50% 50%,rgba(255,140,70,.5) 0%,rgba(255,95,35,.18) 48%,rgba(0,0,0,0) 100%)}
.fl{position:absolute;left:0;right:0;top:720px;height:200px;background:linear-gradient(180deg,rgba(255,150,80,.34) 0%,rgba(255,110,50,.05) 60%,rgba(0,0,0,0) 100%);clip-path:polygon(37% 0,63% 0,86% 100%,14% 100%)}""",
 f"""<div class="bg"></div><div class="g"></div><div class="door"></div><div class="fl"></div>
<div class="h anton" style="top:790px;font-size:136px">Agents you<br><span class="orange">can trust.</span></div>
<div class="sub" style="top:1085px;font-size:36px">Where we want to go: a record that shows<br>which agent can be trusted with which job.</div>
<div class="foot">A plan, not a feature yet · github.com/dood1ebyte/stateguard</div><div class="vignette"></div>"""), "Link in bio")]

for name, slides in P.items():
    for i, (body, tag) in enumerate(slides, 1):
        with open(os.path.join(ROOT, "posts", name, f"slide-{i}.html"), "w") as out:
            out.write(page(body, tag))
