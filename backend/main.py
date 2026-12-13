import asyncio
import json
import os
from contextlib import asynccontextmanager
from contextvars import copy_context
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

import hosted
import workflow
from brief import markdown
from runs import RunError, Runs


class Input(BaseModel):
    request: str = Field(min_length=2, max_length=600, pattern=r"\S")


class Start(Input):
    review: bool = False
    deep: bool = False
    profile: UUID | None = None


Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
]


class Approval(BaseModel):
    revision: UUID
    role: Text
    location: Text
    variants: list[Text] = Field(default_factory=list, max_length=4)
    country: str = Field(default="", pattern="^([a-z]{2})?$")


class Answer(Input):
    revision: UUID


DEFAULT_DB = Path(__file__).with_name("scout.sqlite3")


def create_app(path=DEFAULT_DB, dist=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.runs = Runs(path)
        try:
            yield
        finally:
            app.state.runs.memory.close()
            app.state.runs.db.close()

    app = FastAPI(lifespan=lifespan, openapi_url=None if dist else "/openapi.json")

    @app.get("/healthz")
    def health():
        app.state.runs.db.execute("SELECT 1").fetchone()
        return {"ok": True}

    @app.exception_handler(RunError)
    async def run_error(request: Request, exc: RunError):
        return JSONResponse(
            {"detail": exc.detail},
            status_code=exc.status,
            headers={"Retry-After": "3"} if exc.status == 503 else None,
        )

    @app.get("/api/status")
    def status():
        return {
            "temporary": bool(dist),
            "source": "Adzuna" if workflow.live else "Arbeitnow",
            "provider": workflow.selected() if workflow.live else None,
        }

    def run(
        response,
        key,
        request=None,
        revision=None,
        review=False,
        notify=None,
        deep=False,
        profile=None,
    ):
        response.headers["Cache-Control"] = "no-store"
        state, version = app.state.runs.execute(
            hosted.scoped(key), request, revision, review, notify, deep, profile
        )
        brief = state.get("brief")

        # Older checkpoints may contain provider tracking parameters.
        def source_url(url):
            return url.split("?", 1)[0] if state.get("live_mode") else url

        if brief:
            brief = brief.model_copy(
                update={"sources": [source_url(u) for u in brief.sources]}
            )
        return {
            "id": key,
            "remembered": state.get("remembered", False),
            "awaiting_approval": state.get("review", False)
            and not state.get("approved")
            and not state["plan"].questions,
            "revision": version,
            "request": state["request"],
            "brief": brief,
            "markdown": markdown(brief) if brief else None,
            "plan": state["plan"],
            "attempts": state.get("attempts", 0),
            "market": state.get("market"),
            "warning": state.get("warning"),
            "jobs": [
                {
                    "title": j["title"],
                    "company": j["company"],
                    "location": j["location"],
                    "url": source_url(j["url"]),
                }
                for j in state.get("jobs", [])
            ],
        }

    @app.post("/api/research")
    def start(body: Start, response: Response):
        return run(
            response,
            uuid4(),
            body.request,
            review=body.review or bool(dist and workflow.is_live()),
            deep=body.deep and not dist,
            profile=hosted.scoped(body.profile) if body.profile else None,
        )

    @app.post("/api/research/{key}/resume")
    def resume(key: UUID, body: Answer, response: Response):
        return run(response, key, body.request, str(body.revision))

    @app.post("/api/research/{key}/approve")
    async def approve(key: UUID, body: Approval, request: Request, response: Response):
        if workflow.is_live() != bool(body.country) or (
            not workflow.is_live() and body.variants
        ):
            raise RunError(422, "Check country and variants for the current provider.")
        edits = body.model_dump(exclude={"revision"})

        def execute(notify=None):
            return run(response, key, edits, str(body.revision), notify=notify)

        if "text/event-stream" not in request.headers.get("accept", ""):
            return await asyncio.to_thread(execute)

        async def stream():
            loop = asyncio.get_running_loop()
            queue = asyncio.Queue()

            def publish(kind, value):
                loop.call_soon_threadsafe(queue.put_nowait, (kind, value))

            def worker():
                try:
                    result = execute(lambda msg: publish("progress", msg))
                    publish("result", jsonable_encoder(result))
                except RunError as exc:
                    publish("error", exc.detail)
                except Exception:  # noqa: BLE001 - prevent provider secrets reaching the event stream
                    publish(
                        "error",
                        "Could not complete the run. Refresh to check its status.",
                    )

            loop.run_in_executor(None, copy_context().run, worker)
            while True:
                try:
                    kind, value = await asyncio.wait_for(queue.get(), 10)
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                yield "data: " + json.dumps({"type": kind, "value": value}) + "\n\n"
                if kind != "progress":
                    break

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/research/{key}")
    def restore(key: UUID, response: Response):
        return run(response, key)

    if dist:
        hosted.install(app, dist, workflow.live)
    return app


app = create_app(path=os.getenv("SCOUT_DB", DEFAULT_DB), dist=os.getenv("SCOUT_DIST"))
