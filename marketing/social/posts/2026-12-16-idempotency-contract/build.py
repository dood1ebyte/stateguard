import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../kit'))
from slides import write_post

S = [
('''<div class="kicker">Build log · 19 October – 1 November</div>
<h1>Two quiet weeks in git, <span class="accent">one contract</span> on paper</h1>
<p class="sub">No commits landed in these two weeks. The work was written up on 25 and 26 October and committed on 2 November. Here is what it was.</p>''', False),

('''<h2>The wall we hit</h2>
<ul class="bullets">
<li>A relay alone cannot tell whether a lost write ran</li>
<li>So those calls stay "outcome unknown"<small>Correct, but the agent is still stuck.</small></li>
<li>MCP's tools/call carries no idempotency key</li>
<li>Closing the gap needs the server's cooperation</li>
</ul>''', False),

('''<h2>The wire contract</h2>
<pre class="code"><span class="c"># tool definition _meta: the server opts in</span>
"io.stateguard/idempotency": {"version": 1}

<span class="c"># tools/call params._meta: same key on resend</span>
"io.stateguard/idempotencyKey": "&lt;uuid&gt;"

<span class="c"># result _meta: what the server did</span>
"io.stateguard/idempotencyOutcome": <span class="k">"replayed"</span></pre>
<p class="sub">Namespaced in _meta, so unmodified clients and servers are unaffected.</p>''', False),

('''<h2>Outcomes a client can tell apart</h2>
<table class="t">
<tr><td>executed</td><td>Done, and recorded.</td></tr>
<tr><td>replayed</td><td>Done earlier; here is the recorded result.</td></tr>
<tr><td>recovered</td><td>An earlier attempt was cut off; the server found this key's own effect.</td></tr>
<tr><td>in_doubt</td><td>It may have acted. Never re&#8209;executed automatically.</td></tr>
<tr><td>rejected_mismatch</td><td>Same key, different tool or arguments.</td></tr>
</table>''', False),

('''<h2>What was built, and its limits</h2>
<ul class="bullets">
<li>The store contract, a Python MCP SDK adapter and reference servers<small>Tested with real process crashes.</small></li>
<li>A TypeScript adapter for the TypeScript SDK 1.x</li>
<li>Limit: a server that advertises keys and does not honour them can still duplicate effects</li>
<li>Limit: Node servers on the TypeScript SDK v2 still run unkeyed today</li>
</ul>''', False),
]
write_post(os.path.dirname(os.path.abspath(__file__)), '19 Oct – 1 Nov 2026', S)
