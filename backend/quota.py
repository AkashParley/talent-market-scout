import os
from contextvars import ContextVar

import psycopg

authorized = ContextVar("authorized", default=False)


class Limited(RuntimeError):
    pass


def hosted():
    return bool(os.getenv("SCOUT_DIST"))


def connect():
    return psycopg.connect(
        os.environ["SCOUT_QUOTA_URL"],
        connect_timeout=4,
        options="-c statement_timeout=4000",
    )


def reserve(provider, tokens=0):
    if not authorized.get():
        raise Limited("Live access required.")
    try:
        with connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(197351)")
            db.execute("""CREATE TABLE IF NOT EXISTS scout_usage (
              id bigserial PRIMARY KEY,provider text NOT NULL,tokens integer NOT NULL,
              ts timestamptz NOT NULL DEFAULT clock_timestamp())""")
            minute, day, total, tpm, tpd = db.execute(
                """
             SELECT count(*) FILTER (WHERE ts>now()-interval '61 seconds'),
                    count(*) FILTER (WHERE ts>now()-interval '24 hours'),count(*),
                    coalesce(sum(tokens) FILTER (WHERE ts>now()-interval '61 seconds'),0),
                    coalesce(sum(tokens) FILTER (WHERE ts>now()-interval '24 hours'),0)
             FROM scout_usage WHERE provider=%s""",
                (provider,),
            ).fetchone()
            if provider == "adzuna":
                if total >= 8 or day >= 2 or minute:
                    raise Limited(
                        "Adzuna demo limit (1/min, 2/day, 8 total). Use public preview."
                    )
            elif provider == "groq":
                if (
                    minute >= 8
                    or day >= 80
                    or tpm + tokens > 7400
                    or tpd + tokens > 100000
                ):
                    raise Limited(
                        "Groq demo budget reached. Wait a minute or use public preview."
                    )
            else:
                raise Limited("Unknown provider.")
            return db.execute(
                "INSERT INTO scout_usage(provider,tokens) VALUES (%s,%s) RETURNING id",
                (provider, tokens),
            ).fetchone()[0]
    except (psycopg.Error, KeyError) as exc:
        raise Limited("Live counters unavailable. Use public preview.") from exc


def before_groq(request):
    request.extensions["scout_id"] = reserve("groq", len(request.content) + 1024 + 256)


def after_groq(response):
    if response.status_code == 429:
        raise Limited("Groq throttled this request. Please wait and retry.")
    if not response.is_success:
        return
    response.read()
    used = response.json().get("usage", {}).get("total_tokens")
    if isinstance(used, int) and used > 0:
        try:
            with connect() as db:
                db.execute(
                    "UPDATE scout_usage SET tokens=%s WHERE id=%s",
                    (used, response.request.extensions["scout_id"]),
                )
        except psycopg.Error:
            pass  # Keep full reservation
