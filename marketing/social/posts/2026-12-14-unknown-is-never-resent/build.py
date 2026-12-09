import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../kit'))
from slides import write_post

S = [
('''<div class="kicker">Build log · week of 12 October</div>
<h1>An unknown outcome is <span class="accent" style="white-space:nowrap">never re&#8209;sent</span></h1>
<p class="sub">The answer to a tool call never came back. Did it run? This week we made the relay say "we don't know" instead of guessing, and took it to a real MCP server for the first time.</p>''', False),

('''<h2>The rule, as of 12 October</h2>
<div class="flow">
<div class="box">Agent calls a write tool</div>
<div class="arrow">connection drops, or no answer by the deadline</div>
<div class="box hl"><b>Outcome unknown</b><small>It may have run. A resend could run it twice.</small></div>
<div class="arrow">StateGuard does not resend</div>
<div class="box">Client gets an explicit "outcome unknown" error<small>not a false success, not a false failure</small></div>
</div>
<p class="sub">Later, a declared read or a write the server deduplicates by key became safe to resend. Any other uncertain write still never is.</p>''', False),

('''<h2>What still gets retried</h2>
<ul class="bullets">
<li>A known failure on a tool the operator declared safe to repeat<small>A tool error answered by the server, within a one-retry budget.</small></li>
<li>Never an auth failure<small>401/403 and OAuth errors are classified and never retried.</small></li>
<li>Never anything undeclared<small>Tools default to "unknown effect".</small></li>
</ul>''', False),

('''<h2>First real capture</h2>
<ul class="bullets">
<li>An official reference server (mcp-server-git), relay in shadow mode, 18 scripted calls</li>
<li>Found: our relay listed tools before the session's initialize<small>An SDK 2.x client probe looked like a stateless session. Invisible in synthetic data.</small></li>
<li>Fixed: the relay learns the session's era from the server's answers, and sends nothing before the session is ready</li>
</ul>''', 'Scripted calls on a pinned real server · not production data'),

('''<h2>Captures are masked by default</h2>
<pre class="code"><span class="c"># a one-time code under an ordinary key</span>
{"code": 482913}

<span class="c"># what a real capture keeps</span>
{"code": 100000}</pre>
<p class="sub">Every number is reduced to sign and order of magnitude, so a PIN or OTP never reaches a capture file. Protocol structure is kept; content is not.</p>''', 'Illustrative value · masking rule from the code'),
]
write_post(os.path.dirname(os.path.abspath(__file__)), '12–18 Oct 2026', S)
