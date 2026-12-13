import operator
import os
import re
from hashlib import sha256
from threading import BoundedSemaphore
from typing import Annotated, TypedDict

import httpx
from dotenv import load_dotenv
from langchain.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Send, interrupt
from pydantic import BaseModel, Field

import quota
from brief import Brief, Exchange, build_brief
from llm import chat as model
from llm import selected
from market import BatchResult, Market, aggregate, documents, extract_batch
from providers import get_jobs, shared_lookup

load_dotenv()

live = bool(selected()) and all(
    os.getenv(k) for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")
)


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
    batches: Annotated[list[BatchResult], operator.add]
    market: Market
    deep: bool
    profile: str | None
    remembered: bool
    review: bool
    approved: bool
    live_mode: bool
    original: str
    history: list[Exchange]
    brief: Brief


def is_live():
    return bool(live and (not quota.hosted() or quota.authorized.get()))


def memory_key(s):
    namespace = ("plans", s["profile"], "live" if is_live() else "preview")
    key = sha256(s["request"].strip().casefold().encode()).hexdigest()
    return namespace, key


def intake(s: State, runtime: Runtime):
    if s.get("profile") and runtime.store:
        saved = runtime.store.get(*memory_key(s))
        if saved:
            return {"plan": Plan.model_validate(saved.value), "remembered": True}
    if is_live():
        plan = (
            model()
            .with_structured_output(Plan)
            .invoke(
                [
                    (
                        "system",
                        (
                            "Extract a job search. Ask 1-3 concise questions only for missing location, "
                            "unknown country or ambiguous role like Engineer. Otherwise questions must be empty. "
                            "Keep location as city or region. Provide two equivalent title variants. Never ask market research questions. A specific role and city is sufficient. Software Engineer and Data Analyst are specific roles. Never request a narrower specialization for them. Only generic Engineer without a discipline needs a specialty question. Infer two-letter lowercase country from geography, such as in for India and us for Texas."
                        ),
                    ),
                    ("human", s["request"]),
                ]
            )
        )
    else:
        parts = re.split(r",|\s+in\s+", s["request"], maxsplit=1, flags=re.IGNORECASE)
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


def approval(s: State, runtime: Runtime):
    edits = interrupt({"plan": s["plan"].model_dump()})
    plan = s["plan"].model_copy(update=edits)
    if s.get("profile") and runtime.store:
        runtime.store.put(*memory_key(s), plan.model_dump())
    return {"plan": plan, "approved": True}


def next_step(s: State):
    if s["plan"].questions:
        return "clarify"
    return "approval" if s.get("review") else "fetch"


@tool
@shared_lookup()
def search_jobs(
    title: str, location: str, country: str, days: int, page: int = 1
) -> list[dict]:
    """Search Adzuna for one role and location within the given number of days."""
    if not 1 <= page <= 5:
        raise ValueError("Invalid page")
    if not re.fullmatch("[a-z]{2}", country):
        raise ValueError("Invalid country")
    response = get_jobs(
        f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}",
        params={
            "app_id": os.environ["ADZUNA_APP_ID"],
            "app_key": os.environ["ADZUNA_APP_KEY"],
            "what": title,
            "where": location,
            "max_days_old": days,
            "results_per_page": 50,
        },
        timeout=15,
    )

    return [
        {
            "title": j["title"],
            "company": j["company"]["display_name"],
            "location": j["location"]["display_name"],
            "url": j["redirect_url"].split("?", 1)[0],
            "description": j.get("description", ""),
            "created": j.get("created"),
            "minimum": j.get("salary_min"),
            "maximum": j.get("salary_max"),
            "predicted": j.get("salary_is_predicted"),
        }
        for j in response.json()["results"]
    ]


def preview(plan):
    response = get_jobs("https://www.arbeitnow.com/api/job-board-api", timeout=15)

    return [
        {
            "title": j["title"],
            "company": j["company_name"],
            "location": j["location"],
            "url": j["url"],
            "description": j["description"],
            "created": j["created_at"],
        }
        for j in response.json()["data"]
        if plan.location.casefold() in j["location"].casefold()
        and plan.role.casefold() in j["title"].casefold()
    ]


def fetch(s: State):
    p, n = s["plan"], s.get("attempts", 0)
    jobs = []
    extra = {}
    try:
        if is_live():
            days = [30, 45, 60][n]
            agent = model().bind_tools([search_jobs], tool_choice="search_jobs")
            call = agent.invoke(
                f"Use the original role for round 1. For round {n + 1}, use an equivalent "
                f"variant on retries. Search last {days} days. {p.model_dump_json()}"
            )
            args = call.tool_calls[0]["args"]
            params = {
                "title": args["title"]
                if not s.get("approved") or (n and args["title"] in p.variants)
                else p.role,
                "location": p.location,
                "country": p.country,
                "days": days,
            }
            jobs = []
            pages = 5 if not quota.hosted() and s.get("deep") and n == 0 else 1
            for page in range(1, pages + 1):
                rows = search_jobs.invoke({**params, "page": page})
                jobs.extend(rows)
                if len(rows) < 50:
                    break
        else:
            jobs = preview(p)
    except (
        httpx.HTTPError,
        TimeoutError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
    ):
        if not jobs:
            return {
                "warning": "The jobs service could not complete this search. Try again later."
            }
        extra["warning"] = (
            "A later jobs page failed. Results cover only the pages retrieved."
        )
    unique = {}
    for j in s.get("jobs", []) + jobs:
        if not isinstance(j, dict) or not all(
            isinstance(j.get(k), str) and j[k].strip()
            for k in ("title", "company", "location", "url")
        ):
            continue
        key = tuple(j[k].strip().casefold() for k in ("title", "company", "location"))
        if j["url"].startswith("https://"):
            unique[key] = j
    return {"jobs": list(unique.values()), "attempts": n + 1, **extra}


def route(s: State):
    if (
        is_live()
        and not quota.hosted()
        and not s.get("warning")
        and len(s["jobs"]) < 30
        and s["attempts"] < 3
    ):
        return "fetch"
    return "analysis"


# Limit provider calls across runs as well as within a single graph.
extraction_slots = BoundedSemaphore(4)
groq_slots = BoundedSemaphore(1)


def dispatch(s: State):
    if route(s) == "fetch":
        return "fetch"
    return [
        Send("extract_skills", docs) for docs in documents(s.get("jobs", []))
    ] or "analysis"


@shared_lookup(size=64, cacheable=lambda result: not result["fallback"], timeout=180)
def live_batch(provider, items):
    with groq_slots if provider == "groq" else extraction_slots:
        return extract_batch(dict(items), model())


def extract_skills(docs: dict[int, str]):
    if is_live():
        try:
            batch = live_batch(selected(), tuple(docs.items()))
        except TimeoutError:
            batch = extract_batch(docs, None)
            batch["fallback"] = True
    else:
        with extraction_slots:
            batch = extract_batch(docs, None)
    return {"batches": [batch]}


def analysis(s: State):
    jobs = s.get("jobs", [])
    market = aggregate(jobs, s["plan"].country, s.get("batches", []))
    if not is_live() or len(jobs) < 30 or s.get("warning"):
        for skill in market.skills:
            skill.confidence = "Low"
    return {"market": market}


def report(s: State):
    return {"brief": build_brief(s, is_live(), model() if is_live() else None)}


builder = StateGraph(State)
for node in (intake, clarify, approval, fetch, extract_skills, analysis, report):
    builder.add_node(node)
builder.add_edge(START, "intake")
builder.add_conditional_edges(
    "intake",
    next_step,
    ["clarify", "approval", "fetch"],
)
builder.add_edge("clarify", "intake")
builder.add_edge("approval", "fetch")
builder.add_conditional_edges(
    "fetch", dispatch, ["fetch", "extract_skills", "analysis"]
)
builder.add_edge("extract_skills", "analysis")
builder.add_edge("analysis", "report")
builder.add_edge("report", END)
