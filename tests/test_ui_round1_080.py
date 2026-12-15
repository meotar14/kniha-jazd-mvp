"""0.8.0 page correction round 1 (reviews of the integrated branch): behaviour tests under node, written red first."""
import json
import re

import pytest

from ui_helpers import INDEX_HTML, extract_function, inline_script, needs_node, run_node

HTML = INDEX_HTML.read_text(encoding="utf-8")
SCRIPT = inline_script()


# ---------------------------------------------------------------- 1: the restore text follows the selection

RESTORE_STUBS = """
const els = { backup_replace: { checked: false }, backup_restore_line: { textContent: "", classList: { toggle() {} } }, backup_import_file: { files: [{}] } };
let selected = [];
let confirmText = null, posted = null;
const document = { activeElement: null, getElementById: id => els[id] || null };
const backup_replace = els.backup_replace, backup_restore_line = els.backup_restore_line;
function getSelectedBackupSections() { return selected; }
function confirm(t) { confirmText = t; return false; }
function showError() {}
"""
ALL8 = ["settings", "drivers", "vehicles", "customers", "month_plans", "trips", "refuels", "holidays"]


def _restore(replace, sections):
    scenario = f"""
    backup_replace.checked = {json.dumps(replace)}; selected = {json.dumps(sections)};
    updateRestoreLine();
    await importBackupJson();
    console.log(JSON.stringify({{line: backup_restore_line.textContent, confirm: confirmText}}));"""
    return run_node(RESTORE_STUBS, ["restoreModeInfo", "updateRestoreLine", "importBackupJson"], scenario)


@needs_node
def test_restore_line_and_confirm_name_the_mode_of_the_current_selection():
    off = _restore(False, ALL8[:3])
    assert "zlúč" in off["line"].lower() and "bez mazania" in off["line"] and "Úplná obnova" not in off["line"], off
    assert "bez mazania" in off["confirm"], off
    part = _restore(True, ALL8[:5])
    assert "Nahradia sa jazdy a tankovania" in part["line"] and "ostatné sekcie sa zlúčia" in part["line"] and "Úplná obnova" not in part["line"], part
    assert "nahradia" in part["confirm"] and "zlúčia" in part["confirm"], part
    full = _restore(True, ALL8)
    assert full["line"].startswith("Úplná obnova: celá databáza sa nahradí obsahom súboru"), full
    assert "zlúč" not in full["line"].lower(), full
    assert "úplná obnova" in full["confirm"].lower() and "nahraden" in full["confirm"], full


def test_restore_line_exists_and_label_makes_no_static_promise():
    assert 'id="backup_restore_line"' in HTML and 'aria-live="polite"' in re.search(r'<p[^>]*id="backup_restore_line"[^>]*>', HTML).group(0)
    label = re.search(r'<label>\s*<input id="backup_replace"[^>]*/>\s*([^<]*)</label>', HTML).group(1)
    assert "len zlúčia" not in label
    assert re.search(r'addEventListener\("change"[^\n]*\n[^\n]*\n[^\n]*backup_replace[^\n]*backup_sections_import[^\n]*updateRestoreLine', SCRIPT)
