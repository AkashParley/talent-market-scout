import main
from fastapi.testclient import TestClient

client = TestClient(main.app)


def test_resume(monkeypatch):
    monkeypatch.setattr(main, "live", False)
    monkeypatch.setattr(main, "preview", lambda p: [])
    paused = client.post("/api/research", json={"request":"Engineer, Berlin"}).json()
    assert paused["plan"]["questions"] and not paused["attempts"]
    path = f"/api/research/{paused['id']}/resume"
    answer = {"request":"Product Engineer, Berlin"}
    done = client.post(path, json=answer).json()
    assert done["id"] == paused["id"] and done["attempts"] == 1
    assert not done["plan"]["questions"]
    assert client.post(path, json=answer).status_code == 409


def test_clear(monkeypatch):
    monkeypatch.setattr(main,"live",False)
    job = dict(title="Web Developer", company="A", location="Berlin", url="https://example.org")
    monkeypatch.setattr(main,"preview",lambda p:[job,job])
    result = client.post("/api/research",json={"request":"Web Developer, Berlin"}).json()
    assert result["jobs"] == [job]


def test_retry_limit(monkeypatch):
    monkeypatch.setattr(main,"live",True)
    assert main.route(dict(jobs=[],attempts=2)) == "fetch"
    assert main.route(dict(jobs=[],attempts=3)) == "analysis"
