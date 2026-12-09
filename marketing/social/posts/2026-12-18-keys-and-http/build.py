import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../kit'))
from slides import write_post

S = [
('''<div class="kicker">Build log · week of 2 November</div>
<h1>Keys land, and a relay for <span class="accent">Streamable HTTP</span></h1>
<p class="sub">The idempotency contract went into git. Then two gaps: Python servers could not get keys without code changes, and HTTP servers had no coverage at all.</p>''', False),

('''<h2>Keys without touching the server</h2>
<div class="flow">
<div class="box">An unmodified Python MCP server<small>mcp 1.x or 2.x</small></div>
<div class="arrow">started through StateGuard's injector</div>
<div class="box hl"><b>Key contract attached at startup</b><small>the same contract as the TypeScript preload</small></div>
<div class="arrow">relay sends a key; a resend keeps it</div>
<div class="box">Server replays the recorded result<small>instead of running the write again</small></div>
</div>''', False),

('''<h2>What the HTTP relay does</h2>
<ul class="bullets">
<li>A request that never reached the server is sent again</li>
<li>A session the server lost is reopened<small>The client's handshake is replayed, then the request is sent on the new session.</small></li>
<li>A cut response stream is resumed<small>With Last-Event-ID, where the server numbers its events.</small></li>
<li>Everything else uncertain is answered "outcome unknown"</li>
</ul>''', False),

('''<h2>A race we found in the connection pool</h2>
<ul class="bullets">
<li>The relay reused an idle connection the server was just closing<small>The request was lost unread. To the relay it looked exactly like a crash after execution.</small></li>
<li>Cause: the pool's idle time equalled the server's keep-alive</li>
<li>Fix: keep idle connections for less time than the server does</li>
</ul>
<pre class="code">stateguard relay http <span class="k">--pool-idle-timeout 1</span> ...</pre>''', False),

('''<h2>Internal errors, handled narrowly</h2>
<ul class="bullets">
<li>A server's internal error (-32603) is retried once<small>Only for a keyed call or a tool declared read-only or idempotent.</small></li>
<li>Otherwise it is delivered as the server sent it<small>An internal error may come after the effect.</small></li>
<li>Every other JSON-RPC error is still never retried</li>
</ul>''', False),
]
write_post(os.path.dirname(os.path.abspath(__file__)), '2–8 Nov 2026', S)
