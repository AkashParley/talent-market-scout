from concurrent.futures import ThreadPoolExecutor
from threading import Event
import httpx
import pytest
from fastapi.testclient import TestClient
from main import create_app
import providers
import workflow


@pytest.fixture(autouse=True)
def preview(monkeypatch):
    monkeypatch.setattr(workflow, "live", False)
    monkeypatch.setattr(workflow, "preview", lambda plan: [])


def test_restart_and_stale_answer(tmp_path):
    path = tmp_path / "test.sqlite3"
    with TestClient(create_app(path)) as client:
        first = client.post(
            "/api/research", json={"request": "Engineer, Berlin"}
        ).json()
    url = "/api/research/" + first["id"]
    with TestClient(create_app(path)) as client:
        assert client.get(url).json() == first
        answer = {"revision": first["revision"], "request": "Developer, Berlin"}
        second = client.post(url + "/resume", json=answer).json()
        assert second["revision"] != first["revision"]
        assert client.post(url + "/resume", json=answer).status_code == 409
        answer.update(revision=second["revision"], request="Web Developer, Berlin")
        done = client.post(url + "/resume", json=answer).json()
        assert len(done["brief"]["run_notes"]["clarifications"]) == 2
    with TestClient(create_app(path)) as client:
        assert client.get(url).json() == done


def test_simultaneous_resume(monkeypatch):
    started, release = Event(), Event()

    def blocked(plan):
        started.set()
        assert release.wait(5)
        return []

    monkeypatch.setattr(workflow, "preview", blocked)
    with TestClient(create_app(":memory:")) as client, ThreadPoolExecutor() as pool:
        first = client.post(
            "/api/research", json={"request": "Engineer, Berlin"}
        ).json()
        url = "/api/research/" + first["id"] + "/resume"
        data = {"revision": first["revision"], "request": "Web Developer, Berlin"}
        task = pool.submit(client.post, url, json=data)
        try:
            assert started.wait(3)
            assert client.post(url, json=data).status_code == 409
            other = client.post(
                "/api/research", json={"request": "Manager, Austin"}
            ).json()
            assert other["id"] != first["id"]
        finally:
            release.set()
        assert task.result().status_code == 200


def test_retry(monkeypatch):
    url = "https://example.org"
    codes = iter([429, 503, 200, 401])
    delays = []
    monkeypatch.setattr(providers, "sleep", delays.append)
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url: httpx.Response(next(codes), request=httpx.Request("GET", url)),
    )
    assert providers.get_jobs(url).status_code == 200
    with pytest.raises(httpx.HTTPStatusError):
        providers.get_jobs(url)
    assert delays == [0.5, 1]


def test_review_stream(monkeypatch, tmp_path):
    import json

    calls = []
    monkeypatch.setattr(workflow, "preview", lambda p: calls.append(p.role) or [])
    path = tmp_path / "review.sqlite3"
    with TestClient(create_app(path)) as c:
        a = c.post(
            "/api/research", json={"request": "Engineer, Berlin", "review": True}
        ).json()
        url = "/api/research/" + a["id"]
        plan = c.post(
            url + "/resume",
            json={"request": "Software Engineer, Berlin", "revision": a["revision"]},
        ).json()
        assert plan["awaiting_approval"] and calls == []
    with TestClient(create_app(path)) as c:
        assert c.get(url).json() == plan
        assert (
            c.post(
                url + "/resume",
                json={"revision": plan["revision"], "request": "wrong step"},
            ).status_code
            == 409
        )
        edits = dict(revision=plan["revision"], role="Web Developer", location="Munich")
        r = c.post(
            url + "/approve", json=edits, headers={"accept": "text/event-stream"}
        )
        events = [
            json.loads(line[6:])
            for line in r.text.splitlines()
            if line.startswith("data: ")
        ]
        assert [e["type"] for e in events] == ["progress"] * 3 + ["result"]
        final = events[-1]["value"]
        assert (
            final == c.get(url).json()
            and "Web Developer in Munich" in final["markdown"]
        )
        assert c.post(url + "/approve", json=edits).status_code == 409
        assert calls == ["Web Developer"]
