import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../kit'))
from slides import write_post

S = [
('''<div class="kicker">Build log · week of 5 October</div>
<h1>Repairing tool calls <span class="accent">without guessing</span></h1>
<p class="sub">Models drift against a tool's schema: a renamed parameter, a number sent as a string. This week we taught StateGuard to fix that at the MCP boundary, and to refuse when the evidence is thin.</p>''', False),

('''<h2>What a repair looks like</h2>
<pre class="code"><span class="c"># the model sent</span>
{"loc": "Mumbai", "days": "5"}

<span class="c"># StateGuard forwards</span>
{"location": "Mumbai", "days": 5,
 "unit": "celsius"}

<span class="k">FORWARD</span>: Repaired 2 field(s)
  location &lt;- loc  [rename, trust 0.85]
  days  [coerce, trust 1.00]</pre>
<p class="sub">Every decision comes with its evidence. When the evidence is not decisive, the call is escalated, not guessed.</p>''', 'Example output from the README · not production data'),

('''<h2>The bug we cared about most</h2>
<ul class="bullets">
<li>max_price → <span class="accent">min_price</span></li>
<li>last_name → <span class="accent">first_name</span></li>
<li>unlock → <span class="accent">lock</span></li>
<li>no_cache → <span class="accent">cache</span><small>Close spelling, opposite meaning. A fuzzy matcher scores these as near matches, so the call would be sent meaning the reverse.</small></li>
</ul>''', False),

('''<div class="kicker">After the fix</div>
<div class="big">0<span class="of"> / 152</span></div>
<p class="label">opposite-meaning renames forwarded in our synthetic MCP probe. An opposite is now recorded as a contradiction, which can only turn a repair into an escalation.</p>
<p class="sub">Limit: pairs outside the word list and prefix rules can still slip through. A hold-out set found 4, now covered.</p>''', 'synthetic'),

('''<h2>Then: a relay in the call path</h2>
<ul class="bullets">
<li>Fails open<small>A StateGuard error forwards the original call once, unmodified.</small></li>
<li>Effects are declared by the operator, never inferred<small>MCP annotations are recorded as hints and never decide a retry.</small></li>
<li>Retries only what was declared safe to repeat</li>
<li>Checks tool results, never alters them</li>
<li>Bounds schema $ref expansion<small>A ~2 KB tools/list schema could otherwise hang a proxy.</small></li>
</ul>''', 'synthetic'),
]
write_post(os.path.dirname(os.path.abspath(__file__)), '5–11 Oct 2026', S)
