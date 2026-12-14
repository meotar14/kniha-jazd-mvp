"""Correction round 1 for the Mesačný sprievodca: logic cut out of app/static/index.html and run under node. NOT run in a browser."""
import json

from ui_helpers import needs_node, run_node

pytestmark = needs_node


def test_a_tick_survives_a_refresh_and_the_options_follow_a_changed_plan():
    out = run_node("""
function mkEl(v = "") { return { value: v, checked: false }; }
const x_mid = mkEl(), x_private_km = mkEl();
let allPlansCache = [{ id: 1, private_km_enabled: false }, { id: 2, private_km_enabled: true }];
let generateOptionsPlan = null;
""", ["syncGenerateOptionsFromPlan"], """
      x_mid.value = "1"; syncGenerateOptionsFromPlan();
      const initial = x_private_km.checked;
      x_private_km.checked = true;                       // the user ticks
      syncGenerateOptionsFromPlan(); syncGenerateOptionsFromPlan();   // refreshes render again
      const afterRefresh = x_private_km.checked;
      x_mid.value = "2"; syncGenerateOptionsFromPlan();  // another plan: its own value
      const plan2 = x_private_km.checked;
      x_mid.value = "1"; syncGenerateOptionsFromPlan();
      console.log(JSON.stringify({ initial, afterRefresh, plan2, back: x_private_km.checked }));
    """)
    assert out == {"initial": False, "afterRefresh": True, "plan2": True, "back": False}
