"""Local workload with synthetic data. No provider credentials or network required."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter, sleep
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import workflow
from main import create_app


def listings(plan):
    sleep(0.12)
    return [
        {
            "company": f"Employer {i}",
            "title": plan.role,
            "location": plan.location,
            "description": "SQL Python Postgres AWS Docker " + "Sample posting. " * 30,
            "url": f"https://example.org/jobs/{i}",
            "created": "2026-01-01T00:00:00Z",
        }
        for i in range(int(plan.location))
    ]


def bench(client, workers, size, rounds):
    statuses = Counter()
    times = []

    def request(i):
        sync.wait(timeout=10)
        start = perf_counter()
        r = client.post("/api/research", json={"request": f"Data Analyst {i}, {size}"})
        took = perf_counter() - start
        if r.status_code == 200:
            d = r.json()
            assert (
                len(d["jobs"]) == size
                and d["brief"]["run_notes"]["postings_analysed"] == size
            )
            assert d["plan"]["role"] == f"Data Analyst {i}"
            assert d["market"]["skills"][0]["postings"] == list(range(1, size + 1))
        return r.status_code, took

    with ThreadPoolExecutor(max_workers=workers) as pool:
        begin = perf_counter()
        for _ in range(rounds):
            sync = Barrier(workers)
            for code, t in pool.map(request, range(workers)):
                statuses[code] += 1
                if code == 200:
                    times.append(t)
    duration = perf_counter() - begin
    print(
        f"{size} postings x {workers} clients: {dict(statuses)}, median {median(times) * 1000:.0f} ms, p95 {sorted(times)[ceil(0.95 * len(times)) - 1] * 1000:.0f} ms, {len(times) / duration:.1f} completed/s",
        flush=True,
    )
    assert not set(statuses) - {200, 503}


def main():
    with (
        TemporaryDirectory() as temp,
        patch.object(workflow, "live", False),
        patch.object(workflow, "preview", listings),
        patch.object(
            httpx.HTTPTransport,
            "handle_request",
            side_effect=AssertionError("outbound HTTP disabled"),
        ),
    ):
        path = Path(temp) / "load.sqlite3"
        with TestClient(create_app(path)) as c:
            for concurrency in (1, 4, 12):
                bench(c, concurrency, 50, 6)
            bench(c, 4, 201, 3)
            start = perf_counter()
            paused = c.post(
                "/api/research", json={"request": "Engineer, Berlin", "review": True}
            ).json()
            url = "/api/research/" + paused["id"]
            review = c.post(
                url + "/resume",
                json={"request": "Data Analyst, 201", "revision": paused["revision"]},
            ).json()
            stream = c.post(
                url + "/approve",
                json={
                    "role": "Data Analyst",
                    "location": "201",
                    "revision": review["revision"],
                },
                headers={"accept": "text/event-stream"},
            )
            events = [
                json.loads(line[6:])
                for line in stream.iter_lines()
                if line.startswith("data: ")
            ]
            assert (
                events[-1]["type"] == "result"
                and c.get(url).json() == events[-1]["value"]
            )
            print(
                f"Pause + approval + SSE + restore: {1000 * (perf_counter() - start):.0f} ms, {len(events)} events"
            )
        print(f"SQLite on close: {path.stat().st_size / 1024**2:.2f} MiB")

    # Separate database keeps the primary storage comparison reproducible.
    with (
        patch.object(workflow, "live", False),
        patch.object(workflow, "preview", listings),
        TestClient(create_app(":memory:")) as c,
    ):
        bench(c, 24, 50, 2)


if __name__ == "__main__":
    main()
