import pytest
from fastapi.testclient import TestClient

import workflow
from main import create_app


def test_hosted(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "live", False)
    monkeypatch.setattr(workflow, "preview", lambda p: [])
    for key in ("GROQ_API_KEY", "OPENAI_API_KEY", "ADZUNA_APP_KEY"):
        monkeypatch.delenv(key, raising=False)
    dist = tmp_path / "public"
    dist.mkdir()
    (dist / "index.html").write_text("Scout")
    app = create_app(tmp_path / "demo.sqlite3", dist)
    with TestClient(app, base_url="https://testserver") as c:
        assert c.get("/").text == "Scout"
        assert c.get("/healthz").json()["ok"]
        assert c.get("/docs").status_code == 404
        assert (
            c.post(
                "/api/research", json={}, headers={"sec-fetch-site": "cross-site"}
            ).status_code
            == 403
        )
        a = c.post(
            "/api/research", json={"request": "Data Analyst, Berlin", "review": True}
        ).json()
        url = "/api/research/" + a["id"]
        r = c.post(
            url + "/approve",
            json={
                "role": "Data Analyst",
                "location": "Berlin",
                "revision": a["revision"],
            },
            headers={"accept": "text/event-stream"},
        )
        assert '"type": "result"' in r.text
        assert c.get(url).json()["brief"]
        c.cookies.clear()
        assert c.get(url).status_code == 404
        for _ in range(28):
            c.post("/api/research", json={})
        assert c.post("/api/research", json={}).status_code == 429
    monkeypatch.setenv("GROQ_API_KEY", "fixture")
    with pytest.raises(RuntimeError):
        create_app(":memory:", dist)
