"""0.8.0 round 2, B2: /assets/ answers 404 for anything that is not a regular file inside branding or uploads.

The HTTP client normalises dot segments before sending ("/assets/.." becomes "/"), so the dangerous paths are sent
straight to the ASGI app with a hand-made scope, exactly as a raw socket client would deliver them.
"""
import asyncio
import base64
from pathlib import Path

import pytest

from app import main
from tests.conftest import TEST_PASSWORD, TEST_USERNAME

STATIC = Path(main.__file__).parent / "static"


def _raw_get(path: str) -> tuple[int, bytes]:
    token = base64.b64encode(f"{TEST_USERNAME}:{TEST_PASSWORD}".encode()).decode()
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
        "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "",
        "headers": [(b"host", b"testserver"), (b"authorization", f"Basic {token}".encode())],
        "client": ("127.0.0.1", 1), "server": ("testserver", 80),
    }
    out: dict = {"status": None, "body": b""}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
        elif message["type"] == "http.response.body":
            out["body"] += message.get("body", b"")

    asyncio.run(main.app(scope, receive, send))
    return out["status"], out["body"]


@pytest.mark.parametrize("path", ["/assets/..", "/assets/.", "/assets/%2e%2e", "/assets/uploads", "/assets/branding", "/assets/nonexistent.png"])
def test_non_files_answer_404_in_slovak(client, path):
    status, body = _raw_get(path)
    assert status == 404, (path, status)
    assert b"S\xc3\xbabor sa nena\xc5\xa1iel" in body  # "Súbor sa nenašiel"


@pytest.mark.parametrize("name", ["..", ".", ""])
def test_handler_refuses_dot_names(name):
    with pytest.raises(main.HTTPException) as info:
        main.assets(name)
    assert info.value.status_code == 404 and info.value.detail == "Súbor sa nenašiel"


@pytest.mark.parametrize("path", ["/assets/..%2f..%2fapp.py", "/assets/%2e%2e%2f%2e%2e%2fmain.py"])
def test_traversal_stays_404(client, path):
    assert client.get(path).status_code == 404


def test_a_real_branding_file_is_still_served(client):
    assert client.get("/assets/airo_default_logo.png").status_code == 200
