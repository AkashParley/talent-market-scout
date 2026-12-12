from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from brief import markdown
from runs import Runs, RunError
import workflow


class Input(BaseModel):
    request: str = Field(min_length=2, max_length=600, pattern=r"\S")


class Answer(Input):
    revision: UUID


def create_app(path=Path(__file__).with_name("scout.sqlite3")):
    @asynccontextmanager
    async def lifespan(app):
        app.state.runs = Runs(path)
        try:
            yield
        finally:
            app.state.runs.db.close()

    app = FastAPI(lifespan=lifespan)

    @app.exception_handler(RunError)
    async def run_error(request: Request, exc: RunError):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    @app.get("/api/status")
    def status():
        return {"source": "Adzuna" if workflow.live else "Arbeitnow"}

    def run(response, key, request=None, revision=None):
        response.headers["Cache-Control"] = "no-store"
        state, version = app.state.runs.execute(str(key), request, revision)
        brief = state.get("brief")
        return dict(
            id=key,
            revision=version,
            request=state["request"],
            brief=brief,
            markdown=markdown(brief) if brief else None,
            plan=state["plan"],
            attempts=state.get("attempts", 0),
            market=state.get("market"),
            warning=state.get("warning"),
            jobs=[
                {k: j[k] for k in ("title", "company", "location", "url")}
                for j in state.get("jobs", [])
            ],
        )

    @app.post("/api/research")
    def start(body: Input, response: Response):
        return run(response, uuid4(), body.request)

    @app.post("/api/research/{key}/resume")
    def resume(key: UUID, body: Answer, response: Response):
        return run(response, key, body.request, str(body.revision))

    @app.get("/api/research/{key}")
    def restore(key: UUID, response: Response):
        return run(response, key)

    return app


app = create_app()
