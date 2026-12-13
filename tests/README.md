Local tests on synthetic data only (in-memory SQLite, no server, no network). Run: `<venv>/bin/python -m pytest` from the repo root.
Tests marked xfail(strict) document known bugs on unchanged code; when a bug is fixed its test flips to XPASS(strict) and must lose the marker.
