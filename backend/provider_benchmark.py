"""Concurrent live-path simulation including model calls, real LangChain tool and cache."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
from time import perf_counter, sleep
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import workflow
from main import create_app
from market import Extraction, Row


def scenario(client, repeat, workers=12):
    counter = Counter()
    guard = Lock()

    def cost(kind, delay):
        with guard:
            counter[kind] += 1
        sleep(delay)

    def feed(url, params, **kwargs):
        cost("jobs", 0.12)
        return SimpleNamespace(
            json=lambda: {
                "results": [
                    {
                        "title": params["what"],
                        "company": {"display_name": f"Firm {i}"},
                        "location": {"display_name": "London"},
                        "description": "SQL Python " * 40,
                        "redirect_url": f"https://example.org/{i}?utm_source=test",
                        "created": "2026-01-01T00:00:00Z",
                        "salary_min": 40000 + 1000 * i,
                        "salary_is_predicted": 0,
                    }
                    for i in range(50)
                ]
            }
        )

    class SimulatedModel:
        def bind_tools(self, tools, tool_choice):
            def invoke(prompt):
                cost("tool", 0.05)
                title = json.loads(prompt[prompt.index("{") :])["role"]
                return SimpleNamespace(tool_calls=[{"args": {"title": title}}])

            return SimpleNamespace(invoke=invoke)

        def with_structured_output(self, schema):
            def invoke(messages):
                cost(schema.__name__, 0.10 if schema is Extraction else 0.05)
                if schema is workflow.Plan:
                    return schema(
                        role=messages[-1][1],
                        location="London",
                        country="gb",
                        variants=[],
                        questions=[],
                    )
                if schema is Extraction:
                    return schema(
                        rows=[
                            Row(index=int(i), skills=["SQL", "Python"])
                            for i in json.loads(messages[-1][1])
                        ]
                    )
                return schema(highlight_index=0, skill_indices=[0])

            return SimpleNamespace(invoke=invoke)

    sync = Barrier(workers, timeout=10)

    def request(i):
        role = "Data Analyst" if repeat else f"Data Analyst {i}"
        sync.wait()
        t = perf_counter()
        r = client.post("/api/research", json={"request": role})
        if r.status_code == 200:
            data = r.json()
            assert data["brief"]["recommendations"]["suggested_title"] == role
            assert len(data["jobs"]) == 50 and data["market"]["median_pay"] == 64500
            assert (
                data["market"]["fallback_batches"] == 0
                and len(data["market"]["skills"]) == 2
            )
            assert all("?" not in link for link in data["brief"]["sources"])
        else:
            assert r.status_code == 503 and r.headers.get("Retry-After")
        return r.status_code, perf_counter() - t

    with (
        patch.object(workflow, "model", SimulatedModel),
        patch.object(workflow, "get_jobs", feed),
        ThreadPoolExecutor(workers) as pool,
    ):
        results = list(pool.map(request, range(workers)))
    print(
        "Identical" if repeat else "Distinct",
        Counter(k for k, t in results),
        counter,
        "max latency",
        round(max(t for k, t in results), 2),
        flush=True,
    )
    if repeat:
        assert counter["jobs"] == 1 and counter["Extraction"] == 3


if __name__ == "__main__":
    with (
        TemporaryDirectory() as temp,
        patch.object(workflow, "live", True),
        patch.object(workflow, "selected", lambda: "groq"),
        patch.dict("os.environ", {"ADZUNA_APP_ID": "test", "ADZUNA_APP_KEY": "test"}),
        patch.object(
            httpx.HTTPTransport,
            "handle_request",
            side_effect=AssertionError("network disabled"),
        ),
        TestClient(create_app(Path(temp) / "test.sqlite3")) as client,
    ):
        scenario(client, False)
        scenario(client, True)
