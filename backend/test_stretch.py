from unittest.mock import Mock
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

import workflow
from main import create_app


def test_plan_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "live", False)
    monkeypatch.setattr(workflow, "preview", lambda p: [])
    path = tmp_path / "demo.sqlite3"
    body = {"request": "Data Analyst, Berlin", "profile": str(uuid4())}
    with TestClient(create_app(path)) as c:
        a = c.post("/api/research", json=body).json()
        assert a["awaiting_approval"] and not a["remembered"]
        r = c.post(
            "/api/research/" + a["id"] + "/approve",
            json={
                "revision": a["revision"],
                "role": "Data Analyst",
                "location": "Munich",
            },
        )
        assert r.json()["brief"]
    with TestClient(create_app(path)) as c:
        b = c.post("/api/research", json=body).json()
        assert b["id"] != a["id"] and b["remembered"] and b["awaiting_approval"]
        assert b["plan"]["location"] == "Munich"
        body["profile"] = str(uuid4())
        assert c.post("/api/research", json=body).json()["plan"]["location"] == "Berlin"


def test_pages(monkeypatch):
    monkeypatch.setattr(workflow, "live", True)
    monkeypatch.setenv("ADZUNA_APP_ID", "test")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test")
    model = Mock()
    monkeypatch.setattr(workflow, "model", lambda: model)
    calls = []

    def page(url, **kwargs):
        n = int(url.split("/")[-1])
        calls.append(n)
        if kwargs["params"]["what"].startswith("Partial") and n == 2:
            raise httpx.ReadTimeout("mock")
        return Mock(
            json=lambda: {
                "results": [
                    {
                        "title": f"Job {n}-{i}",
                        "location": {"display_name": "Austin"},
                        "company": {"display_name": "Demo"},
                        "redirect_url": f"https://example.org/{n}/{i}",
                    }
                    for i in range(50)
                ]
            }
        )

    monkeypatch.setattr(workflow, "get_jobs", page)
    for prefix in ("Full", "Partial"):
        title = prefix + str(uuid4())
        model.bind_tools.return_value.invoke.return_value.tool_calls = [
            {"args": {"title": title}}
        ]
        state = {
            "plan": workflow.Plan(
                role=title, location="Austin", country="us", variants=[], questions=[]
            ),
            "deep": True,
        }
        result = workflow.fetch(state)
        if prefix == "Full":
            assert calls == [1, 2, 3, 4, 5] and len(result["jobs"]) == 250
            assert len(workflow.dispatch(result)) == 13
        else:
            assert result["warning"] and len(result["jobs"]) == 50
