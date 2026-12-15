"""0.8.0 X7: /ui/ (trailing slash) serves the page itself instead of an absolute redirect to http://host:port/ui."""


def test_ui_with_trailing_slash_is_the_page_not_a_redirect(client):
    r = client.get("/ui/", follow_redirects=False)
    assert r.status_code == 200, (r.status_code, r.headers.get("location"))
    assert r.headers["content-type"].startswith("text/html")
    assert r.content == client.get("/ui").content


def test_ui_without_slash_is_unchanged(client):
    assert client.get("/ui", follow_redirects=False).status_code == 200
