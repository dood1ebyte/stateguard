"""``stateguard.near``: which calls do the same, and which only look alike."""

from __future__ import annotations

from typing import Any

import pytest

from stateguard.near import promised, same_action

ONE, TWO = "7d0c9c3e-2f0b-4a51-9a57-0c8f7f8f1a11", "0b1f6a52-93c4-4f0e-8d5a-5b6f2f0f9c22"


def _same(tool: str, one: Any, two: Any, **listing: Any) -> bool:
    first, second = same_action(tool, one, **listing), same_action(tool, two, **listing)
    return first is not None and second is not None and first[0] == second[0]


REFUND = {"order_id": "A-42", "amount": 30}


@pytest.mark.parametrize(
    "field",
    [
        "idempotency_key",
        "idempotencyKey",
        "Idempotency-Key",
        "idempotent_id",
        "dedupe_key",
        "client_token",
        "clientToken",
        "clientRequestToken",
        "client_request_id",
        "nonce",
        "correlation_id",
        "x-trace-id",
        "tool_call_id",
        "sent_at",
        "requestedAt",
        "request_timestamp",
        "reason",
        "justification",
    ],
)
def test_a_field_that_belongs_to_the_try_is_set_aside(field: str) -> None:
    assert _same("refund", {**REFUND, field: "one"}, {**REFUND, field: "two"})
    assert _same("refund", {**REFUND, field: "one"}, REFUND)  # or is left out the second time
    found = same_action("refund", {**REFUND, field: "one"})
    assert found is not None and found[1] == {field: '"one"'}


@pytest.mark.parametrize(
    "field",
    [
        "order_id",
        "transaction_id",
        "external_id",
        "message_id",
        "operation_id",
        "timestamp",
        "send_at",
        "attempt",
        "note",
        "memo",
        "message",
        "description",
        "key",
        "token",
        "client_id",
        "reasons",
        "reason_code",
    ],
)
def test_any_other_field_counts(field: str) -> None:
    assert not _same("refund", {**REFUND, field: "one"}, {**REFUND, field: "two"})


def test_another_amount_order_or_tool_is_another_action() -> None:
    assert not _same("refund", REFUND, {**REFUND, "amount": 31})
    assert not _same("refund", REFUND, {**REFUND, "amount": 30.5})
    assert same_action("refund", REFUND) != same_action("charge", REFUND)


@pytest.mark.parametrize(
    "written",
    [
        {"order_id": "A-42", "amount": 30.0},
        {"order_id": "A-42", "amount": "30"},
        {"order_id": " A-42 ", "amount": "30.00"},
        {"amount": 30, "order_id": "A-42", "note": None},
    ],
)
def test_the_same_values_written_in_another_way(written: dict[str, Any]) -> None:
    assert _same("refund", REFUND, written)
    assert same_action("refund", written)[1] == {}  # type: ignore[index]


@pytest.mark.parametrize(
    ("one", "two"),
    [("1.1", "1.10"), ("007", "7"), ("C0aB", "C0Ab"), (True, 1), ("", None), ([1, 2], [2, 1])],
)
def test_values_that_only_look_alike_are_not_the_same(one: Any, two: Any) -> None:
    assert not _same("deploy", {"app": "web", "value": one}, {"app": "web", "value": two})


def test_a_default_written_out_is_the_same_as_one_left_out() -> None:
    schema = {
        "properties": {"currency": {"type": "string", "default": "usd"}, "now": {"default": True}}
    }
    full = {**REFUND, "currency": "usd", "now": True}
    assert _same("refund", REFUND, full, schema=schema)
    assert not _same("refund", REFUND, full)
    assert not _same("refund", REFUND, {**REFUND, "currency": "eur"}, schema=schema)
    assert not _same("refund", REFUND, {**REFUND, "now": 1}, schema=schema)


def test_fields_inside_objects_and_lists_are_found() -> None:
    def call(key: str, amount: int = 30) -> dict[str, Any]:
        return {"method": "pay", "request": {"idempotency_key": key, "items": [{"nonce": key,
                "amount": amount}]}}  # fmt: skip

    assert _same("make_api_request", call("k1"), call("k2"))
    assert not _same("make_api_request", call("k1"), call("k2", 31))
    found = same_action("make_api_request", call("k1"))
    assert found is not None
    assert sorted(found[1]) == ["request.idempotency_key", "request.items[0].nonce"]


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("cancel_payment", {"idempotency_key": ONE}),  # Square cancels by the key
        ("think", {"reasoning": "a"}),
        ("refund", {"reason": "a", "amount": None}),
        ("refund", {"reason": "a", "partial": True}),
        ("refund", {}),
        ("refund", None),
        ("refund", ["a"]),
    ],
)
def test_a_call_that_says_nothing_else_is_compared_as_it_stands(tool: str, arguments: Any) -> None:
    assert same_action(tool, arguments) is None


@pytest.mark.parametrize(
    ("tool", "field"),
    [
        ("set_refund_reason", "reason"),
        ("cancel_by_idempotency_key", "idempotency_key"),
        ("close_trace", "trace_id"),
    ],
)
def test_a_field_that_the_tool_is_named_after_counts(tool: str, field: str) -> None:
    assert not _same(tool, {**REFUND, field: "one"}, {**REFUND, field: "two"})


def _request_ids(tool: str, described: str | None = None, one: str = ONE, two: str = TWO) -> bool:
    schema = {"properties": {"request_id": {"description": described}}} if described else None
    more = {"order_id": "A-42", "amount": 30}
    return _same(
        tool, {**more, "request_id": one}, {**more, "request_id": two}, schema=schema
    )  # fmt: skip


def test_a_request_id_is_what_its_description_says() -> None:
    # Both as real servers describe it.
    made_up = "Client-generated unique ID for this request to ensure idempotency"
    assert _request_ids("book", made_up, "r1", "r2")
    assert not _request_ids("refund", "The access request's ID.")
    in_the_tool = "Refund an order.\n\nArgs:\n  order_id: the order\n  request_id: used to dedupe"
    arguments = [{**REFUND, "request_id": value} for value in ("r1", "r2")]
    assert _same("refund", *arguments, description=in_the_tool)
    assert not _same("refund", *arguments, description=in_the_tool.replace("used to dedupe", "it"))


def test_an_undescribed_request_id_counts_unless_the_call_reads_like_one_that_makes_it_up() -> None:
    assert _request_ids("create_refund")
    assert _request_ids(
        "create_refund", None, "req_9f8b7c6d5e4f3a2b1c0d", "req_0a1b2c3d4e5f6a7b8c9d"
    )
    # As models make them up, and with a description that leaves it open.
    made_up = ("refund-A-42-30-damaged-20270101", "refund-a-42-20270101")
    assert _request_ids("create_refund", None, *made_up)
    assert _request_ids("create_refund", "Unique request ID", *made_up)
    assert not _request_ids("approve", "The request's unique ID", *made_up)
    assert not _request_ids("create_refund", "The refund request", *made_up)
    assert not _request_ids("create_refund", None, "1041", "1042")  # a number somebody gave out
    assert not _request_ids("create_refund", None, "internationalization", "characterizations12x")
    assert not _request_ids("approve")  # a request that is there already
    assert not _request_ids("approve_request")
    assert not _request_ids("create_request_comment")
    nothing_named = [{"amount": 30, "request_id": value} for value in (ONE, TWO)]
    assert not _same("create_refund", *nothing_named)


def test_odd_input_does_not_raise() -> None:
    for schema in (
        {"properties": []},
        {"properties": {"a": 1}},
        {"properties": {"a": {"items": 3}}},
    ):
        assert same_action("refund", {"a": {1: 2}, "b": [None]}, schema=schema) is not None


def _promised(said: str, key: str = "request_id", *, tool: str = "") -> list[str]:
    schema = {"properties": {key: {"type": "string", **({"description": said} if said else {})}}}
    return promised({key: "abc-1", "order": "7"}, schema=schema, description=tool)


@pytest.mark.parametrize(
    "said",
    [  # all but the last from servers that are on record
        "A unique identifier for this request, used to ensure idempotency.",
        "Client-generated unique ID for this request to ensure idempotency",
        "Optional unique key that prevents duplicate sends on retries (sent as the Idempotency-Key "
        "header). Use the same key when retrying; use a new key for a different email.",
        "Unique idempotent key, if not passed, idempotent processing cannot be achieved",
        "A custom string sequence used to request deduplication when sending messages.",
        "Used to avoid repeated creation of leave records.",
        "Client-generated unique ID for this request, to prevent duplicates",
    ],
)
def test_an_id_that_the_tool_says_it_does_only_once(said: str) -> None:
    assert _promised(said) == ["request_id"]


@pytest.mark.parametrize(
    "said",
    [
        "",
        "Unique request ID",
        "The access request's ID",
        "Not used for deduplication.",
        "Request id. Does not prevent duplicate orders.",
        "Idempotency is ignored by this service.",
        "Meant to prevent duplicates. It isn't enforced yet, so idempotency is up to you, not us.",
    ],
)
def test_an_id_that_promises_nothing(said: str) -> None:
    assert _promised(said) == []


@pytest.mark.parametrize(
    ("key", "said", "once"),
    [  # of an id of something else, "no duplicates" is advice
        ("customer_id", "The customer. Avoid duplicate customers.", False),
        ("client_id", "Avoid duplicate clients.", False),
        ("order_id", "The service avoids duplicate refunds.", False),
        ("parent_id", "Parent page. Use this to avoid creating duplicate pages.", False),
        ("thread_id", "Reply in this thread to avoid duplicate threads.", False),
        ("user_id", "Deduplicated user id.", False),
        ("note", "Kept for idempotency.", False),
        ("idempotency_key", "A key. Not supported yet.", False),
        ("idempotency_key", "A key. Currently ignored.", False),
        ("idempotency_key", "Duplicates are ignored.", True),
        ("external_id", "Your own id (idempotent only).", True),
        ("client_token", "Prevents duplicate launches.", True),
        ("uuid", "A string used to request deduplication.", True),
        ("operationId", "Makes the call safe to retry.", True),
    ],
)
def test_whose_id_it_is_matters(key: str, said: str, once: bool) -> None:
    assert _promised(said, key) == [key] * once


def test_where_a_promise_is_found() -> None:
    assert _promised("", "idempotencyKey") == ["idempotencyKey"]
    assert _promised("Ignored: idempotency is not supported.", "idempotency_key") == []
    assert _promised("", tool="Refunds.\n request_id: prevents duplicates") == ["request_id"]
    assert _promised("The tags, deduplicated.", "tags") == []
    nested = {"body": {"idempotency_key": "k"}, "idempotency_key": " "}
    assert promised(nested) == ["body.idempotency_key"]
    assert promised("x") == []
