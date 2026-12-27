"""``names.says``: what a tool's name says, for servers that say nothing."""

from __future__ import annotations

from collections import Counter

import pytest

from stateguard import names
from stateguard.names import elsewhere, things
from stateguard.known import servers


@pytest.mark.parametrize(
    ("said", "tools"),
    [
        (
            names.NEW,
            "issue_refund createRefund refund_order jira_create_issue sendEmail book_table",
        ),
        (names.NEW, "post_message place_order make_payment orders-create importContacts"),
        (names.READ, "get_refunds search list-orders jira_get_issue book_search refund_list"),
        (names.READ, "getUpdates"),
        (names.CHANGE, "update_post delete_order cancelBooking set_title run_report trigger_build"),
        (None, "refund_status schedules place_details get_or_create_label ping x 17 _"),
    ],
)
def test_the_first_verb_decides(said: str | None, tools: str) -> None:
    found = {tool: names.says(tool) for tool in tools.split()}
    assert set(found.values()) == {said}, found


def test_a_name_that_joins_two_verbs_says_nothing() -> None:
    assert names.says("find_and_replace") is None
    assert names.says("create_or_update_file") is None


def test_against_every_tool_on_record() -> None:
    """The reason to trust names at all; scripts/check_names.py prints the exceptions."""
    said: dict[str | None, Counter[str]] = {names.NEW: Counter(), names.READ: Counter()}
    for server in servers():
        for tool, kind in server.kinds.items():
            said.setdefault(names.says(tool), Counter())[kind] += 1
    new, read = said[names.NEW], said[names.READ]
    assert new.total() > 400
    assert new["read"] <= 2
    assert new["write"] / new.total() > 0.85
    assert read["read"] / read.total() > 0.98


@pytest.mark.parametrize(
    ("look", "call", "other"),
    [
        ({"order_id": 43}, {"order_id": 42, "amount": 5}, True),
        ({"order_id": "42"}, {"order_id": 42}, False),
        ({"limit": 5}, {"order_id": 42}, False),
        ({"status": "open"}, {"status": "closed", "id": 4}, False),
        ({"refund_id": 7}, {"order_id": 42}, False),  # it may well be the refund of that order
        ({"repo": "a", "issueNumber": 2}, {"repo": "a", "issueNumber": 1}, True),
        ({"ids": [1, 2]}, {"ids": [2]}, False),
        ({"arguments": {"orderId": 1}}, {"arguments": {"orderId": 2}}, True),  # in a runner
        ({"page_number": 2, "pageNumber": 2}, {"page_number": 1, "pageNumber": 1}, False),
        ({"paid": True, "id": None}, {"paid": False, "id": 1}, False),
        (None, {"id": 1}, False),
        ({"id": ""}, "text", False),
    ],
)
def test_a_look_at_another_thing_is_told_from_one_at_this(
    look: object, call: object, other: bool
) -> None:
    assert elsewhere(things(look), things(call)) is other


@pytest.mark.parametrize(
    "name", ["paid", "valid", "monkey", "keyword", "grid", "number_of", "RAPID"]
)
def test_what_does_not_say_which_one(name: str) -> None:
    assert things({name: "x"}) == {}
