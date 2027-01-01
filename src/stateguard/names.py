"""What a tool's name says, for the servers that say nothing about their tools.

Most home-made MCP servers set no annotations, and are on nobody's record. Their tools do have
names. Checked against the 3,201 tools in ``known.json``, whose behaviour was read from source or
documentation (``scripts/check_names.py`` repeats it): of the 666 whose name says "new", none only
reads, and 90% do it again when they are called again. Of the 1,417 whose name says "read", 1,411
only read. The words were chosen with the first 2,373 of those tools in view, and hold on the rest:
of 156 "new" names none only reads, and 376 of 377 "read" names do. Also on 88 servers that are not
on record and mark their own tools: 295 of 301 "new" names are marked as changing something.

That is good enough to hold a repeat back while nobody knows what the first call did
(``--hold-named``), and to take a look for a look. It is never a reason to repeat a call: that takes
the server's word, the record's or the operator's.

``things`` is about a call's arguments instead: what it names. A look at order 43 says nothing about
a refund of order 42.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

__all__ = ["CHANGE", "NEW", "READ", "elsewhere", "says", "things"]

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


#: Arguments that say which one is meant: ``order_id``, ``issueNumber``, ``email``, not ``limit``.
_WHICH = re.compile(
    r"(?:.*[_-])?(?:ids?|uuid|guid|key|ref|sku|email|repo|channel)|(?!page_)(?:.*[_-])?number"
    r"|.*[a-z0-9](?:I[dD]s?|U(?:uid|UID)|Key|Ref|Email)|(?!page).*[a-z0-9]Number"
)


def things(arguments: Any) -> dict[str, frozenset[str]]:
    """What a call names: the values of the arguments that say which one is meant."""
    found: dict[str, set[str]] = {}
    _collect(arguments, found, depth=3)  # a runner has the arguments of the tool inside in its own
    return {name: frozenset(values) for name, values in found.items()}


def _collect(arguments: Any, found: dict[str, set[str]], depth: int) -> None:
    for name, value in arguments.items() if isinstance(arguments, Mapping) else ():
        if isinstance(value, Mapping):
            if depth > 1:
                _collect(value, found, depth - 1)
        elif isinstance(name, str) and _WHICH.fullmatch(name):
            values = value if isinstance(value, list) else [value]
            said = {str(v).lower() for v in values if isinstance(v, str | int) and v != ""}
            if said:
                found.setdefault(name, set()).update(said)


def elsewhere(look: Mapping[str, frozenset[str]], call: Mapping[str, frozenset[str]]) -> bool:
    """Whether *look* names another thing than *call*: one argument, with no value in common."""
    return any(look[name].isdisjoint(call[name]) for name in look.keys() & call.keys())
