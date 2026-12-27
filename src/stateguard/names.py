"""What a tool's name says, for the servers that say nothing about their tools.

Most home-made MCP servers set no annotations, and are on nobody's record. Their tools do have
names. Checked against the 2,373 tools in ``known.json``, whose behaviour was read from source or
documentation (``scripts/check_names.py`` repeats it): of the 510 whose name says "new", none only
reads, and 90% do it again when they are called again. Of the 1,040 whose name says "read", 1,035
only read. The words were chosen with those tools in view, so also on others: on 88 servers that are
not on record and mark their own tools, 295 of 301 "new" names are marked as changing something.

That is good enough to hold a repeat back while nobody knows what the first call did
(``--hold-named``), and to take a look for a look. It is never a reason to repeat a call: that takes
the server's word, the record's or the operator's.
"""

from __future__ import annotations

import re

__all__ = ["CHANGE", "NEW", "READ", "says"]

READ, CHANGE, NEW = "read", "change", "new"

_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")
#: ``new``: a second one makes another. ``change``: a repeat often changes nothing more.
#: ``new_or_noun``: new, unless used as a noun: ``refund_order``, but not ``refund_status``.
_VERB = re.compile(
    r"""(?P<read> get | list | search | read | fetch | find | query | show | describe | view | check
        | count | lookup | retrieve | download | export | preview | validate | inspect | browse
        | wait)
    | (?P<change> update | delete | remove | set | edit | cancel | archive | unarchive | rename
        | move | close | reopen | assign | unassign | enable | disable | toggle | put | patch
        | replace | merge | approve | reject | restore | save | clear | reset | stop | start | pause
        | resume | lock | unlock | mark | modify | configure | link | unlink | revoke | publish
        | run | execute | trigger | write)
    | (?P<new> create | add | send | submit | insert | append | duplicate | clone | resend | deploy
        | buy | purchase | pay | withdraw | notify | initiate | broadcast | push | make)
    | (?P<new_or_noun> refund | charge | transfer | place | post | upload | copy | import | schedule
        | reply | invite | forward | book)
    | (?P<about> status | history | details | info | stats | metrics | report)""",
    re.VERBOSE,
)


def says(tool: str) -> str | None:
    """``read``, ``change`` or ``new``, by the first verb in the name; None if it has none."""
    words = [word.lower() for word in _WORD.findall(tool)]
    if {"or", "and"} & set(words):
        return None  # get_or_create_label
    found = [match.lastgroup for word in words if (match := _VERB.fullmatch(word))]
    verbs = [kind for kind in found if kind != "about"]
    if not verbs:
        return None
    if verbs[0] != "new_or_noun":
        return verbs[0]
    rest = [kind for kind in found if kind != "new_or_noun"]
    return NEW if not rest or rest[0] == NEW else verbs[1] if len(verbs) > 1 else None
