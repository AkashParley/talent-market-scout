import workflow as main
from main import create_app
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    with TestClient(create_app(":memory:")) as c:
        yield c


def test_resume(monkeypatch, client):
    monkeypatch.setattr(main, "live", False)
    monkeypatch.setattr(main, "preview", lambda p: [])
    paused = client.post("/api/research", json={"request": "Engineer, Berlin"}).json()
    assert paused["plan"]["questions"] and not paused["attempts"]
    path = f"/api/research/{paused['id']}/resume"
    answer = {"revision": paused["revision"], "request": "Product Engineer, Berlin"}
    done = client.post(path, json=answer).json()
    assert done["id"] == paused["id"] and done["attempts"] == 1
    assert not done["plan"]["questions"]
    assert client.post(path, json=answer).status_code == 409


def test_clear(monkeypatch, client):
    monkeypatch.setattr(main, "live", False)
    job = dict(
        title="Web Developer", company="A", location="Berlin", url="https://example.org"
    )
    monkeypatch.setattr(main, "preview", lambda p: [job, job])
    result = client.post(
        "/api/research", json={"request": "Web Developer, Berlin"}
    ).json()
    assert result["jobs"] == [job]


def test_retry_limit(monkeypatch, client):
    monkeypatch.setattr(main, "live", True)
    assert main.route(dict(jobs=[], attempts=2)) == "fetch"
    assert main.route(dict(jobs=[], attempts=3)) == "analysis"


def test_report_after_pause(monkeypatch, client):
    monkeypatch.setattr(main, "live", False)
    monkeypatch.setattr(main, "preview", lambda p: [])
    a = client.post("/api/research", json={"request": "Engineer, Berlin"}).json()
    assert a["brief"] is None
    b = client.post(
        f"/api/research/{a['id']}/resume",
        json={"revision": a["revision"], "request": "Product Engineer, Berlin"},
    ).json()
    notes = b["brief"]["run_notes"]
    assert notes["original_request"] == "Engineer, Berlin"
    assert notes["clarifications"][0]["answer"] == "Product Engineer, Berlin"
    assert "Product Engineer, Berlin" in b["markdown"]
