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


def test_without_skipped_rows_the_count_is_still_said():
    # Changed in 0.8.0 FIXES-PAGE (Y3): this test pinned "handed on unchanged", which made every bulk delete without skipped rows say "Hotovo."
    # (the page turns raw JSON into "Hotovo."). The owner wants clear delete messages with the number. A non-numeric `deleted` is still handed on.
    out = run_node("", ["bulkDeleteMessage"], """
        const t = {deleted: true};
        console.log(JSON.stringify({ a: bulkDeleteMessage({deleted: 3}), b: bulkDeleteMessage({deleted: 3, skipped: []}), t: bulkDeleteMessage(t) === t }));""")
    assert out == {"a": "Zmazané: 3.", "b": "Zmazané: 3.", "t": True}, out


def test_every_bulk_delete_goes_through_the_message():
    from ui_helpers import inline_script
    script = inline_script()
    for endpoint in ["vehicles", "drivers", "customers", "month-plans", "trips", "refuels"]:
        # FIXES-PAGE (Y3): plans, trips and refuels keep the message in a constant and say it again after the list reload (the reload can clear the line),
        # so the `show(` in front of the call moved; the call is still wrapped by bulkDeleteMessage.
        wrapper = "bulkDeletePlansMessage" if endpoint == "month-plans" else "bulkDeleteMessage"   # round 2 V6: the plans' own wrapper (it calls bulkDeleteMessage)
        assert f'{wrapper}(await callApi("/{endpoint}/bulk-delete"' in script, endpoint


def test_plan_bulk_delete_message_says_trips_and_refuels_went_too():
    out = run_node("", ["bulkDeleteMessage", "bulkDeletePlansMessage"], """
      console.log(JSON.stringify([1, 2, 4, 5, 0].map(n => bulkDeletePlansMessage({ deleted: n })).concat([bulkDeletePlansMessage({ deleted: 2, skipped: [{ reason: "x" }] }), bulkDeletePlansMessage({ deleted: true })])));""")
    assert out[:5] == ["Zmazané: 1 plán (aj s jazdami a tankovaniami).", "Zmazané: 2 plány (aj s jazdami a tankovaniami).", "Zmazané: 4 plány (aj s jazdami a tankovaniami).",
                       "Zmazané: 5 plánov (aj s jazdami a tankovaniami).", "Zmazané: 0 plánov (aj s jazdami a tankovaniami)."], out
    assert out[5] == "Zmazané: 2 plány (aj s jazdami a tankovaniami). Preskočené: 1 (x)." and out[6] == {"deleted": True}


def test_single_plan_delete_confirm_is_plain():
    from ui_helpers import inline_script
    assert 'confirm("Zmazať tento plán? Zmažú sa aj všetky jeho jazdy a tankovania. Vrátiť sa to nedá.")' in inline_script()
