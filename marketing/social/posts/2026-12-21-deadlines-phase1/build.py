import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../kit'))
from slides import write_post

S = [
('''<div class="kicker">Build log · week of 9 November</div>
<h1>A deadline must never turn a <span class="accent">slow success</span> into a failure</h1>
<p class="sub">Deadlines, garbled answers and overhead, measured on pinned servers. Phase 1 closed at the end of the week.</p>''', False),

('''<h2>The deadline bug</h2>
<ul class="bullets">
<li>A slow keyed write hit the relay's deadline<small>The server said "still running". The relay gave up and told the client it failed, while the write went on to succeed.</small></li>
<li>Fix: while the server says the keyed call is running, wait for it</li>
<li>Then a default: on HTTP, a recoverable call unanswered after 30 s is sent once more<small>The first attempt stays open. Only keyed calls, declared reads and calls that change nothing.</small></li>
</ul>''', False),

('''<div class="kicker">After the fix</div>
<div class="big">0<span class="of"> / 12</span></div>
<p class="label">slow keyed writes (10 s, under a 2 s deadline) reported as failures. Before the fix it was 12 of 12.</p>
<p class="sub">One controlled cell on a pinned server, with a deliberately slow tool. It shows the bug and the fix, not a rate.</p>''', 'Controlled test, deliberately slow tool · not production data'),

('''<h2>Answers that are not valid JSON-RPC</h2>
<ul class="bullets">
<li>If the call is safe to resend, resend it<small>A declared read, an honoured key, or a request that changes nothing.</small></li>
<li>Otherwise answer "outcome unknown"<small>Passing the bad answer through made the client report failure for a call that ran.</small></li>
<li>Shadow mode still passes it through unchanged</li>
</ul>''', False),

('''<div class="kicker">Overhead, final Phase 1 code</div>
<div class="big" style="font-size:200px">&lt;1<span class="of"> ms</span></div>
<p class="label">added per call by a running stdio relay. A keyed write adds about 4 to 5 ms: the key store's commit.</p>
<p class="sub">Paired against a raw client, one idle machine, no faults. Process start is extra.</p>''', 'Controlled overhead test, no faults · not production data'),
]
write_post(os.path.dirname(os.path.abspath(__file__)), '9–15 Nov 2026', S)
