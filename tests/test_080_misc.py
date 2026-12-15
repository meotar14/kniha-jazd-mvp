"""0.8.0 B7: `/` redirect, HEAD on the exempt routes, /ui with a query string, 422 without input/ctx."""
import pytest

from auth_helpers import anon_client


def test_root_redirects_to_ui_without_a_login(client):
    for method in ("GET", "HEAD"):
        r = anon_client().request(method, "/", follow_redirects=False)
        assert r.status_code == 302 and r.headers["location"] == "/ui", method
    r = anon_client().get("/?x=1", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/ui"


def test_root_redirect_is_followed_to_the_page(client):
    r = anon_client().get("/")
    assert r.status_code == 200 and "<html" in r.text.lower()


def test_post_to_root_is_not_exempt(client):
    assert anon_client().post("/").status_code in (401, 403)


@pytest.mark.parametrize("path", ["/health", "/meta", "/ui", "/ui?x=1"])
def test_head_is_supported_without_a_login(client, path):
    g, h = anon_client().get(path), anon_client().head(path)
    assert g.status_code == 200 and h.status_code == 200 and h.content == b""
    assert h.headers["content-type"] == g.headers["content-type"]


def test_ui_with_a_query_string_is_open_but_health_and_meta_are_not(client):
    c = anon_client()
    assert c.get("/ui?x=1").status_code == 200 and c.get("/ui?next=%2Ftrips").status_code == 200
    assert c.get("/health?x=1").status_code == 401 and c.get("/meta?x=1").status_code == 401 and c.head("/health?x=1").status_code == 401


def test_422_has_only_type_loc_msg_everywhere(client):
    r = client.post("/vehicles", json={"plate_number": "X", "secret-looking-field": "tajne-heslo-xyz", "model": ""})
    assert r.status_code == 422
    for error in r.json()["detail"]:
        assert set(error) == {"type", "loc", "msg"}
    assert "tajne-heslo-xyz" not in r.text


@pytest.mark.parametrize("path,payload", [
    ("/auth/password", {"current_password": 1, "new_password": {"x": "tajne-heslo-xyz"}}),
    ("/auth/login", {"name": ["a"], "password": "tajne-heslo-xyz"}),
    ("/users", {"name": "anna", "password": {"x": "tajne-heslo-xyz"}}),
])
def test_auth_and_users_errors_never_contain_the_submitted_value(client, path, payload):
    r = client.post(path, json=payload)
    assert r.status_code in (400, 401, 403, 422)
    assert "tajne-heslo-xyz" not in r.text
