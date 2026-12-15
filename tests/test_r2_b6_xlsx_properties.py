"""0.8.0 round 2, B6: the export files carry only neutral file properties (checked positively, no personal string needed)."""
import io
import re
import zipfile

import pytest

from helpers import add_manual_trips

def _parts(response) -> tuple[str, str]:
    assert response.status_code == 200, response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        app = z.read("docProps/app.xml").decode("utf-8") if "docProps/app.xml" in z.namelist() else ""
        return z.read("docProps/core.xml").decode("utf-8"), app


@pytest.mark.parametrize("path", ["/month-plans/{pid}/trips.xlsx", "/month-plans/{pid}/full-export.xlsx", "/trips.xlsx"])
def test_export_core_properties_are_neutral(client, seed, path):
    add_manual_trips(client, seed["plan_id"], 2)
    core, app = _parts(client.get(path.format(pid=seed["plan_id"])))
    assert re.search(r"<dc:creator>Kniha jázd</dc:creator>", core), core
    assert re.search(r"<cp:lastModifiedBy>Kniha jázd</cp:lastModifiedBy>", core), core
    for tag in ("dc:title", "dc:subject", "cp:keywords", "dc:description", "cp:category"):
        assert not re.search(rf"<{tag}>[^<]+</{tag}>", core), (tag, core)
    for tag in ("Company", "Manager"):
        for text in re.findall(rf"<{tag}>([^<]*)</{tag}>", app):
            assert text in ("", "Kniha jázd"), (tag, text, app)


def test_export_cells_are_unchanged_by_the_property_reset(client, seed):
    from openpyxl import load_workbook

    add_manual_trips(client, seed["plan_id"], 2, km=12.5)
    wb = load_workbook(io.BytesIO(client.get(f"/month-plans/{seed['plan_id']}/trips.xlsx").content))
    values = [c.value for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value is not None]
    assert 12.5 in values or "12.5" in [str(v) for v in values]
