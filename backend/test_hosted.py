import pytest
from fastapi.testclient import TestClient

import workflow
from main import create_app


def test_hosted(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "live", False)
    monkeypatch.setattr(workflow, "preview", lambda p: [])
    for key in ("GROQ_API_KEY", "OPENAI_API_KEY", "ADZUNA_APP_KEY", "ADZUNA_APP_ID"):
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


def test_protected(tmp_path, monkeypatch):
    from unittest.mock import Mock
    import quota

    code = "demo-code-only-for-tests-123"
    for k, v in {
        "SCOUT_DIST": str(tmp_path),
        "SCOUT_ACCESS_CODE": code,
        "SCOUT_QUOTA_URL": "fixture",
        "GROQ_API_KEY": "fixture",
        "LLM_PROVIDER": "groq",
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(workflow, "live", True)
    monkeypatch.setattr(workflow, "preview", lambda p: [])
    model = Mock()

    def get_model():
        assert quota.authorized.get()
        return model

    monkeypatch.setattr(workflow, "model", get_model)
    model.with_structured_output.return_value.invoke.return_value = workflow.Plan(
        role="Data Analyst", location="Berlin", country="de", variants=[], questions=[]
    )
    with TestClient(
        create_app(":memory:", tmp_path), base_url="https://testserver"
    ) as c:
        body = {"request": "Data Analyst, Berlin", "deep": True}
        url = "/api/research"
        assert (
            c.post(url, json=body, headers={"X-Scout-Code": "wrong"}).status_code == 403
        )
        assert c.post(url, json=body).json()["brief"]
        model.with_structured_output.assert_not_called()
        a = c.post(url, json=body, headers={"X-Scout-Code": code}).json()
        assert a["awaiting_approval"] and a["plan"]["country"] == "de"
        assert not quota.authorized.get()


def test_fail_closed(monkeypatch):
    import quota

    monkeypatch.delenv("SCOUT_QUOTA_URL", raising=False)
    with pytest.raises(quota.Limited):
        quota.reserve("groq")
    token = quota.authorized.set(True)
    try:
        with pytest.raises(quota.Limited):
            quota.reserve("adzuna")
    finally:
        quota.authorized.reset(token)
