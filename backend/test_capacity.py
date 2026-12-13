from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

import providers
import workflow
from main import create_app
from runs import RunError, Runs


def test_limits_and_cleanup():
    runs = Runs(":memory:", capacity=1, queue_size=1, wait_seconds=0.01)
    try:
        with runs.claim("first"):
            with pytest.raises(RunError) as err, runs.claim("second"):
                pytest.fail("oversubscribed")
            assert err.value.status == 503
            with runs.claim("read", read_only=True):
                with pytest.raises(RunError) as full, runs.claim("extra"):
                    pytest.fail("unbounded queue")
                assert full.value.status == 503
        with runs.claim("second"):
            pass
    finally:
        runs.db.close()


def test_reusable_checkpoint_after_compaction(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "live", False)
    monkeypatch.setattr(workflow, "preview", lambda p: [])
    path = tmp_path / "history.sqlite3"
    with TestClient(create_app(path)) as client:
        first = client.post(
            "/api/research", json={"request": "Engineer, Berlin"}
        ).json()
        url = "/api/research/" + first["id"]
        done = client.post(
            url + "/resume",
            json={"request": "Web Developer, Berlin", "revision": first["revision"]},
        ).json()
        assert done["brief"]
    with TestClient(create_app(path)) as client:
        assert client.get(url).json() == done
    import sqlite3

    db = sqlite3.connect(path)
    assert db.execute("SELECT COUNT(*) FROM checkpoints").fetchone() == (1,)
    db.close()


def test_shared_cache(monkeypatch):
    clock = [0]
    monkeypatch.setattr(providers, "monotonic", lambda: clock[0])
    started, release = Event(), Event()
    calls = []

    @providers.shared_lookup(ttl=5, size=1)
    def load(role):
        calls.append(role)
        started.set()
        assert release.wait(2)
        if role == "failure":
            raise ValueError()
        return [role]

    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = [pool.submit(load, "Engineer") for _ in range(6)]
        assert started.wait(1)
        release.set()
        assert all(t.result() == ["Engineer"] for t in tasks)
    assert calls == ["Engineer"]
    clock[0] = 6
    load("Engineer")
    load("Analyst")
    load("Engineer")
    assert len(calls) == 4
    for _ in range(2):
        with pytest.raises(ValueError):
            load("failure")
    assert calls.count("failure") == 2
