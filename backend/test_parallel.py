"""Exercise actual Send workers and SQLite checkpoints without external calls."""

from threading import Barrier, Lock
from uuid import uuid4
from unittest.mock import Mock

import pytest
import workflow
from market import aggregate, analyse, extract_batch
from runs import Runs


def test_parallel_evidence(monkeypatch, tmp_path):
    jobs = [
        dict(
            company=f"Employer {i}",
            title="Data Analyst",
            location="Boston",
            description="Postgres PostgreSQL SQL AWS AWS",
            url=f"https://example.org/jobs/{i}",
            minimum=50000 + i * 500,
            predicted=False,
        )
        for i in range(201)
    ]
    monkeypatch.setattr(workflow, "live", False)
    monkeypatch.setattr(workflow, "preview", lambda plan: jobs)
    # The first three workers must overlap. A serial implementation times out.
    barrier = Barrier(3, timeout=5)
    guard = Lock()
    calls = []
    failed_model = Mock()
    failed_model.with_structured_output.return_value.invoke.side_effect = ValueError

    def monitored(docs, llm):
        with guard:
            calls.append(min(docs))
            early = len(calls) <= 3
        if early:
            barrier.wait()
        return extract_batch(docs, failed_model if 101 in docs else None)

    monkeypatch.setattr(workflow, "extract_batch", monitored)
    path = tmp_path / "parallel.sqlite3"
    runs = Runs(path)
    key = str(uuid4())
    events = []
    try:
        _, revision = runs.execute(key, "Data Analyst, Boston", review=True)
        state, _ = runs.execute(key, {"country": "us"}, revision, notify=events.append)
    finally:
        runs.db.close()
    assert sorted(calls) == list(range(1, 202, 20))
    assert sum("Skills extracted" in msg for msg in events) == 11
    assert sum("Analysis complete" in msg for msg in events) == 1
    market = state["market"]
    assert market.fallback_batches == 1
    reference = analyse(jobs, "us")
    assert market.median_pay == reference.median_pay == 100000
    assert market.middle_half == reference.middle_half
    assert [(s.name, s.postings) for s in market.skills] == [
        (s.name, s.postings) for s in reference.skills
    ]
    assert (
        aggregate(jobs, "us", list(reversed(state["batches"]))).skills
        == reference.skills
    )
    assert state["brief"].sources == [j["url"] for j in jobs]
    reopened = Runs(path)
    try:
        assert reopened.execute(key)[0]["market"] == market
    finally:
        reopened.db.close()


def test_reject_invalid_coverage():
    batch = extract_batch({1: "AWS"})
    with pytest.raises(ValueError, match="Duplicate"):
        aggregate([{}], "us", [batch, batch])
    with pytest.raises(ValueError, match="cover"):
        aggregate([{}, {}], "us", [batch])
