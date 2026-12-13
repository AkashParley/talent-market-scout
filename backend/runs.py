from langgraph.store.sqlite import SqliteStore

"""One process owns the graph. SQLite checkpoints survive local restarts."""

import logging
import sqlite3
from contextlib import contextmanager
from math import ceil
from threading import BoundedSemaphore, Lock

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

import quota
import workflow
from brief import Advice, Brief, Exchange, Insight, Notes, Outlook
from market import BATCH_SIZE, Evidence, Market

log = logging.getLogger(__name__)


class RunError(Exception):
    def __init__(self, status, detail):
        self.status = status
        self.detail = detail


class Runs:
    def __init__(self, path, capacity=4, queue_size=8, wait_seconds=5):
        self.db = sqlite3.connect(path, check_same_thread=False)
        types = (
            workflow.Plan,
            Brief,
            Exchange,
            Insight,
            Notes,
            Advice,
            Outlook,
            Market,
            Evidence,
        )
        serde = JsonPlusSerializer(
            allowed_msgpack_modules=[(t.__module__, t.__name__) for t in types]
        )
        self.saver = SqliteSaver(self.db, serde=serde)
        self.memory = sqlite3.connect(
            ":memory:" if str(path) == ":memory:" else f"{path}.plans.sqlite3",
            check_same_thread=False,
        )
        self.store = SqliteStore(self.memory)
        self.store.setup()
        self.memory.commit()
        self.graph = workflow.builder.compile(checkpointer=self.saver, store=self.store)
        self.admission = BoundedSemaphore(capacity + queue_size)
        self.wait_seconds = wait_seconds
        self.slots = BoundedSemaphore(capacity)
        self.lock = Lock()
        self.active = set()

    @contextmanager
    def claim(self, key, read_only=False):
        with self.lock:
            if key in self.active:
                raise RunError(409, "This run is already processing.")
            if not self.admission.acquire(blocking=False):
                raise RunError(503, "Research capacity reached. Retry shortly.")
            self.active.add(key)
        acquired = False
        try:
            if not read_only:
                acquired = self.slots.acquire(timeout=self.wait_seconds)
                if not acquired:
                    raise RunError(
                        503, "All research slots are busy. Please retry shortly."
                    )
            yield
        finally:
            if acquired:
                self.slots.release()
            with self.lock:
                self.active.remove(key)
                self.admission.release()

    def compact(self, key, revision):
        """Final SQLite snapshots are self-contained. Never prune paused runs."""
        try:
            with self.saver.lock, self.db:
                self.db.execute(
                    "DELETE FROM writes WHERE thread_id=? AND checkpoint_ns='' AND checkpoint_id<>?",
                    (key, revision),
                )
                self.db.execute(
                    "DELETE FROM checkpoints WHERE thread_id=? AND checkpoint_ns='' AND checkpoint_id<>?",
                    (key, revision),
                )
                self.db.execute(
                    "UPDATE checkpoints SET parent_checkpoint_id=NULL WHERE thread_id=? AND checkpoint_ns='' AND checkpoint_id=?",
                    (key, revision),
                )
        except sqlite3.Error:
            log.warning("Could not compact completed run")

    def execute(
        self,
        key,
        request=None,
        revision=None,
        review=False,
        notify=None,
        deep=False,
        profile=None,
    ):
        config = {"configurable": {"thread_id": key}, "max_concurrency": 3}
        completed = total = 0
        with self.claim(key, read_only=request is None):
            if revision is not None or request is None:
                snapshot = self.graph.get_state(config)
                if not snapshot.values:
                    raise RunError(404, "Research session not found.")
                if request is None:
                    return self.result(snapshot)
                if (
                    not snapshot.interrupts
                    or snapshot.config["configurable"]["checkpoint_id"] != revision
                ):
                    raise RunError(
                        409,
                        "This question is no longer active. Refresh to load the latest result.",
                    )
                if snapshot.values.get("live_mode") != workflow.is_live():
                    raise RunError(
                        409, "Provider settings changed. Start a new search."
                    )
                if ("approval" in snapshot.next) != isinstance(request, dict):
                    raise RunError(409, "Wrong response for this step.")
                data = Command(resume=request)
            else:
                data = {
                    "request": request,
                    "original": request,
                    "live_mode": workflow.is_live(),
                    "review": review or bool(profile),
                    "deep": deep,
                    "profile": profile,
                }
            try:
                for update in self.graph.stream(data, config, stream_mode="updates"):
                    if notify:
                        if "approval" in update:
                            notify("Plan approved. Searching listings…")
                        if "fetch" in update:
                            batch = update["fetch"]
                            if batch.get("warning"):
                                notify("Search stopped. Checking available evidence…")
                            else:
                                count = len(batch["jobs"])
                                total = ceil(count / BATCH_SIZE)
                                action = (
                                    "Expanding search"
                                    if workflow.route(batch) == "fetch"
                                    else "Analysing postings"
                                )
                                notify(
                                    f"Round {batch['attempts']} · {count} unique matches. {action}…"
                                )
                        if "extract_skills" in update:
                            completed += 1
                            if total > 1:
                                notify(
                                    f"Skills extracted for {completed} of {total} batches"
                                )
                        if "analysis" in update:
                            notify("Analysis complete. Writing the brief…")
            except Exception as exc:  # noqa: BLE001 - redact SDK exceptions at the graph boundary
                cause = exc
                while cause is not None:
                    if isinstance(cause, quota.Limited):
                        raise RunError(429, str(cause)) from None
                    cause = cause.__cause__
                log.error("Research failed (%s)", type(exc).__name__)
                raise RunError(
                    502, "Research failed. Check provider configuration and retry."
                ) from None
            state, version = self.result(self.graph.get_state(config))
            if state.get("brief"):
                self.compact(key, version)
            return state, version

    @staticmethod
    def result(snapshot):
        state = snapshot.values
        if not snapshot.interrupts and not state.get("brief"):
            raise RunError(409, "Run interrupted. Start a new search.")
        return state, snapshot.config["configurable"]["checkpoint_id"]
