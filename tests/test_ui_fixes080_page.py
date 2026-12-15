"""0.8.0 FIXES-PAGE: defects found by the own test of 0.7.0 (restore card, CSV result, bulk delete, field errors, selection, focus, new plan, start errors).

Node/static checks like the other test_ui_* files: functions are cut out of the page by name and run with stubs; layout is checked in headless Chromium by hand (see the report), not here.
"""
import json
import re

import pytest

from ui_helpers import INDEX_HTML, inline_script, needs_node, run_node

HTML = INDEX_HTML.read_text(encoding="utf-8")
SCRIPT = inline_script()


def _tag(element_id):
    m = re.search(rf"<[a-z]+[^>]*\bid=\"{element_id}\"[^>]*>", HTML)
    assert m, element_id
    return m.group(0)


# ---------------------------------------------------------------- Y1: restore card

def test_full_restore_checkbox_is_off_by_default():
    assert "checked" not in _tag("backup_replace")


def test_red_warning_next_to_the_restore_button():
    m = re.search(r'<p class="warn-danger"[^>]*>Úplná obnova zmaže všetky aktuálne dáta a nahradí ich súborom\.</p>\s*<button[^>]*importBackupJson\(\)', HTML)
    assert m, "the red warning must stand right before the restore button"
    assert re.search(r"\.warn-danger\s*\{[^}]*color:\s*var\(--danger\)", HTML)


def test_backup_and_logo_file_inputs_have_a_visible_label():
    # a plain label of the field (the picker button next to it keeps its own text "Vybrať súbor")
    assert '<label for="backup_import_file">Súbor zálohy (JSON)</label>' in HTML
    assert '<label for="s_logo_file">Súbor s logom</label>' in HTML


def test_replace_option_says_what_it_really_does():
    label = re.search(r'<label>\s*<input id="backup_replace"[^>]*/>\s*([^<]*)</label>', HTML).group(1).strip()
    # backup.py: ticking every section + this box wipes everything; with fewer sections only trips and refuels of the plans in the file are replaced
    assert "jazdy a tankovania" in label.lower() and "zlúč" in label.lower(), label
    assert "Úplná obnova vybraných sekcií" not in HTML
    hint = re.search(r'id="backup_restore_hint">([^<]*)<', HTML).group(1)
    assert "iba jazdy a tankovania" in hint and "zlúčia" in hint, hint


@needs_node
def test_restore_result_names_sections_in_slovak_and_never_says_sekcie_vsetky_sekcie():
    def pretty(d):
        return run_node("", ["tripsWord", "formatNumberSk", "backupSectionsSk", "prettyLog"], f"console.log(JSON.stringify(prettyLog({json.dumps(d)})));")
    base = {"imported": True, "vehicles": 1, "drivers": 2, "customers": 3, "month_plans": 4, "trips": 5, "refuels": 6, "holidays": 7}
    full = pretty({**base, "mode": "replace_all"})
    assert full.startswith("Úplná obnova: všetky sekcie."), full
    assert "sekcie všetky" not in full
    part = pretty({**base, "mode": "replace_selected", "sections": ["settings", "drivers", "month_plans", "trips", "refuels"]})
    assert part.startswith("Obnova vybraných sekcií: Nastavenia, Vodiči, Plány mesiacov, Jazdy, Tankovania."), part
    merge = pretty({**base, "mode": "merge", "sections": ["vehicles", "customers", "holidays"]})
    assert merge.startswith("Doplnenie/aktualizácia: Autá, Zákazníci, Sviatky."), merge
    for key in ("settings", "drivers", "vehicles", "customers", "month_plans", "trips", "refuels", "holidays"):
        assert key not in " ".join(w for w in (full + part + merge).replace(".", " ").replace(",", " ").split()), key


@needs_node
def test_server_error_about_missing_sections_uses_slovak_names():
    out = run_node("", ["tripsWord", "backupSectionsSk", "apiErrorText", "validationDetailText", "validationItemText", "fieldLabelSk"], """
      const payload = { detail: "Úplné obnovenie vyžaduje kompletnú zálohu. Chýbajúce sekcie: settings, month_plans, trips. Nič sa nezmenilo." };
      console.log(JSON.stringify(apiErrorText(400, payload)));""")
    assert "Chýbajúce sekcie: Nastavenia, Plány mesiacov, Jazdy." in out and "settings" not in out and "month_plans" not in out, out


def test_confirm_text_of_a_partial_replace_matches_backup_py():
    assert "Jazdy a tankovania plánov zo súboru sa nahradia, ostatné vybrané sekcie sa zlúčia." in SCRIPT
