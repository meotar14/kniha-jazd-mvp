"""0.7.0 B2: the message after a bulk delete says how many rows were deleted and, when some were skipped, how many and why.
Logic cut out of app/static/index.html and run under node. NOT run in a browser."""
import json

import pytest

from ui_helpers import needs_node, run_node

pytestmark = needs_node


def _message(result_js):
    return run_node("", ["bulkDeleteMessage"], f"console.log(JSON.stringify({{ msg: bulkDeleteMessage({result_js}) }}));")["msg"]


def test_skipped_rows_are_counted_and_the_reasons_are_given():
    msg = _message('{deleted: 2, skipped: [{id: 5, reason: "používa sa v jazdách"}, {id: 6, reason: "používa sa v jazdách"}, {id: 9, reason: "je hlavným vodičom vozidla"}]}')
    assert msg == "Zmazané: 2. Preskočené: 3 (2× používa sa v jazdách, je hlavným vodičom vozidla).", msg


def test_nothing_deleted_and_all_skipped_still_says_so():
    msg = _message('{deleted: 0, skipped: [{id: 5, reason: "používa sa v mesačných plánoch"}]}')
    assert msg == "Zmazané: 0. Preskočené: 1 (používa sa v mesačných plánoch).", msg


def test_without_skipped_rows_the_answer_is_handed_on_unchanged():
    out = run_node("", ["bulkDeleteMessage"], """
        const a = {deleted: 3}, b = {deleted: 3, skipped: []};
        console.log(JSON.stringify({ a: bulkDeleteMessage(a) === a, b: bulkDeleteMessage(b) === b, t: bulkDeleteMessage({deleted: true}) }));""")
    assert out == {"a": True, "b": True, "t": {"deleted": True}}, out


def test_every_bulk_delete_goes_through_the_message():
    from ui_helpers import inline_script
    script = inline_script()
    for endpoint in ["vehicles", "drivers", "customers", "month-plans", "trips", "refuels"]:
        assert f'show(bulkDeleteMessage(await callApi("/{endpoint}/bulk-delete"' in script, endpoint
