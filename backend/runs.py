"""One process owns the graph. SQLite checkpoints survive local restarts."""

from contextlib import contextmanager
import logging
from math import ceil
import sqlite3
from threading import Lock, BoundedSemaphore

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.types import Command
import workflow
from brief import Brief, Exchange, Insight, Notes, Advice, Outlook
from market import Market, Evidence, BATCH_SIZE

log = logging.getLogger(__name__)


class RunError(Exception):
    def __init__(self, status, detail):
        self.status = status
        self.detail = detail


class Runs:
    def __init__(self, path, capacity=4):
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
        self.graph = workflow.builder.compile(
            checkpointer=SqliteSaver(self.db, serde=serde)
        )
        self.slots = BoundedSemaphore(capacity)
        self.lock = Lock()
        self.active = set()

    @contextmanager
    def claim(self, key):
        with self.lock:
            if key in self.active:
                raise RunError(409, "This run is already processing.")
            if not self.slots.acquire(blocking=False):
                raise RunError(503, "Research capacity reached. Retry shortly.")
            self.active.add(key)
        try:
            yield
        finally:
            with self.lock:
                self.active.remove(key)
                self.slots.release()

    def execute(self, key, request=None, revision=None, review=False, notify=None):
        config = {"configurable": {"thread_id": key}, "max_concurrency": 3}
        completed = total = 0
        with self.claim(key):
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
                if snapshot.values.get("live_mode") != workflow.live:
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
                    "live_mode": workflow.live,
                    "review": review,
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
            except Exception as exc:
                log.error("Research failed (%s)", type(exc).__name__)
                raise RunError(
                    502, "Research failed. Check provider configuration and retry."
                ) from None
            return self.result(self.graph.get_state(config))

    @staticmethod
    def result(snapshot):
        state = snapshot.values
        if not snapshot.interrupts and not state.get("brief"):
            raise RunError(409, "Run interrupted. Start a new search.")
        return state, snapshot.config["configurable"]["checkpoint_id"]
