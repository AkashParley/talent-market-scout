from brief import Brief, Exchange, build_brief, markdown
from market import Market, analyse
import os
import re
from typing import TypedDict
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from langchain.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, END, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field

load_dotenv()
app = FastAPI()
live = all(os.getenv(k) for k in ("OPENAI_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"))


class Plan(BaseModel):
    role: str
    location: str
    country: str = Field(
        description="Two-letter lowercase Adzuna country code or empty if unknown"
    )
    variants: list[str]
    questions: list[str] = Field(max_length=3)


class State(TypedDict, total=False):
    request: str
    plan: Plan
    attempts: int
    jobs: list[dict]
    warning: str
    market: Market
    original: str
    history: list[Exchange]
    brief: Brief


def model():
    return ChatOpenAI(
        model=os.getenv("OPENAI_MODEL") or "gpt-4o-mini", timeout=25, max_retries=1
    )


def intake(s: State):
    if live:
        plan = (
            model()
            .with_structured_output(Plan)
            .invoke(
                [
                    (
                        "system",
                        "Extract a job search. Ask 1-3 concise questions only for missing location, "
                        "unknown country or ambiguous role like Engineer. Otherwise questions must be empty. "
                        "Keep location as city or region. Provide two equivalent title variants.",
                    ),
                    ("human", s["request"]),
                ]
            )
        )
    else:
        parts = re.split(r",|\s+in\s+", s["request"], maxsplit=1, flags=re.I)
        role, place = parts[0].strip(), parts[-1].strip() if len(parts) > 1 else ""
        questions = []
        if not role or role.lower() in {"engineer", "developer", "manager", "analyst"}:
            questions.append("Which specific role or specialisation do you need?")
        if not place:
            questions.append("Which city or region should we search?")
        plan = Plan(
            role=role, location=place, country="", variants=[], questions=questions
        )
    return {"plan": plan}


def clarify(s: State):
    answer = interrupt(s["plan"].questions)
    return {
        "request": answer,
        "history": [
            *s.get("history", []),
            Exchange(questions=s["plan"].questions, answer=answer),
        ],
    }


@tool
def search_jobs(title: str, location: str, country: str, days: int) -> list[dict]:
    """Search Adzuna for one role and location within the given number of days."""
    if not re.fullmatch("[a-z]{2}", country):
        raise ValueError("Invalid country")
    response = httpx.get(
        f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
        params=dict(
            app_id=os.environ["ADZUNA_APP_ID"],
            app_key=os.environ["ADZUNA_APP_KEY"],
            what=title,
            where=location,
            max_days_old=days,
            results_per_page=50,
        ),
        timeout=15,
    )
    response.raise_for_status()
    return [
        dict(
            title=j["title"],
            company=j["company"]["display_name"],
            location=j["location"]["display_name"],
            url=j["redirect_url"],
            description=j.get("description", ""),
            created=j.get("created"),
            minimum=j.get("salary_min"),
            maximum=j.get("salary_max"),
            predicted=j.get("salary_is_predicted"),
        )
        for j in response.json()["results"]
    ]


def preview(plan):
    response = httpx.get("https://www.arbeitnow.com/api/job-board-api", timeout=15)
    response.raise_for_status()
    return [
        dict(
            title=j["title"],
            company=j["company_name"],
            location=j["location"],
            url=j["url"],
            description=j["description"],
            created=j["created_at"],
        )
        for j in response.json()["data"]
        if plan.location.casefold() in j["location"].casefold()
        and plan.role.casefold() in j["title"].casefold()
    ]


def fetch(s: State):
    p, n = s["plan"], s.get("attempts", 0)
    try:
        if live:
            days = [30, 45, 60][n]
            agent = model().bind_tools([search_jobs], tool_choice="search_jobs")
            call = agent.invoke(
                f"Choose one relevant title for round {n + 1}, using an equivalent "
                f"variant on retries. Search last {days} days. {p.model_dump_json()}"
            )
            args = call.tool_calls[0]["args"]
            jobs = search_jobs.invoke(
                dict(
                    title=args["title"],
                    location=p.location,
                    country=p.country,
                    days=days,
                )
            )
        else:
            jobs = preview(p)
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        return {
            "warning": "The jobs service could not complete this search. Try again later."
        }
    unique = {}
    for j in s.get("jobs", []) + jobs:
        key = tuple(j[k].strip().casefold() for k in ("title", "company", "location"))
        if j["url"].startswith("https://"):
            unique[key] = j
    return {"jobs": list(unique.values()), "attempts": n + 1}


def route(s: State):
    if live and not s.get("warning") and len(s["jobs"]) < 30 and s["attempts"] < 3:
        return "fetch"
    return "analysis"


def analysis(s: State):
    jobs = s.get("jobs", [])
    market = analyse(jobs, s["plan"].country, model() if live else None)
    if not live or len(jobs) < 30 or s.get("warning"):
        for skill in market.skills:
            skill.confidence = "Low"
    return {"market": market}


def report(s: State):
    return {"brief": build_brief(s, live, model() if live else None)}


builder = StateGraph(State)
for node in (intake, clarify, fetch, analysis, report):
    builder.add_node(node)
builder.add_edge(START, "intake")
builder.add_conditional_edges(
    "intake",
    lambda s: "clarify" if s["plan"].questions else "fetch",
    ["clarify", "fetch"],
)
builder.add_edge("clarify", "intake")
builder.add_conditional_edges("fetch", route, ["fetch", "analysis"])
builder.add_edge("analysis", "report")
builder.add_edge("report", END)
graph = builder.compile(checkpointer=MemorySaver())


class Input(BaseModel):
    request: str = Field(min_length=2, max_length=600, pattern=r"\S")


@app.get("/api/status")
def status():
    return {"source": "Adzuna" if live else "Arbeitnow"}


@app.post("/api/research")
@app.post("/api/research/{run_id}/resume")
def run(body: Input, run_id: str | None = None):
    thread = run_id or str(uuid4())
    config = {"configurable": {"thread_id": thread}}
    if run_id and not graph.get_state(config).next:
        raise HTTPException(409, "Session expired. Start a new search.")
    data = (
        Command(resume=body.request)
        if run_id
        else {"request": body.request, "original": body.request}
    )
    try:
        state = graph.invoke(data, config)
    except Exception:
        raise HTTPException(
            502, "Research failed. Check provider configuration and retry."
        ) from None
    return dict(
        brief=state.get("brief"),
        markdown=markdown(state["brief"]) if "brief" in state else None,
        id=thread,
        plan=state["plan"],
        attempts=state.get("attempts", 0),
        market=state.get("market"),
        warning=state.get("warning"),
        jobs=[
            {k: j[k] for k in ("title", "company", "location", "url")}
            for j in state.get("jobs", [])
        ],
    )
