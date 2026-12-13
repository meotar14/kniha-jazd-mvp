def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ui_is_served_with_no_cache(client):
    r = client.get("/ui")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "Kniha" in r.text or "<html" in r.text.lower()
    assert r.headers.get("cache-control") == "no-cache", r.headers
    # the file response keeps its validators, so no-cache means "revalidate", not "never cache"
    assert "etag" in r.headers and "last-modified" in r.headers
