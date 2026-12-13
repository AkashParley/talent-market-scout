"""Single-worker, same-origin demo boundary."""

import os
import secrets
from collections import deque
from contextvars import ContextVar
from time import monotonic
from uuid import UUID, uuid4, uuid5

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import quota

session = ContextVar("session", default=None)


def scoped(value):
    owner = session.get()
    return str(uuid5(owner, str(value))) if owner else str(value)


def install(app, dist, live):
    code = os.getenv("SCOUT_ACCESS_CODE", "")
    configured = any(
        os.getenv(k)
        for k in (
            "GROQ_API_KEY",
            "ADZUNA_APP_KEY",
            "ADZUNA_APP_ID",
            "SCOUT_ACCESS_CODE",
        )
    )
    if os.getenv("OPENAI_API_KEY") or (
        (live or configured)
        and not (
            live
            and quota.hosted()
            and len(code) >= 24
            and os.getenv("SCOUT_QUOTA_URL")
            and os.getenv("GROQ_API_KEY")
            and os.getenv("LLM_PROVIDER") == "groq"
            and os.getenv("GROQ_MODEL", "openai/gpt-oss-20b") == "openai/gpt-oss-20b"
        )
    ):
        raise RuntimeError("Incomplete protected provider configuration")
    window = deque()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            if request.method == "POST":
                if (
                    request.headers.get("sec-fetch-site", "same-origin")
                    != "same-origin"
                ):
                    return JSONResponse({"detail": "Use the Scout app."}, 403)
                if (
                    request.headers.get("content-type", "").split(";")[0]
                    != "application/json"
                ):
                    return JSONResponse({"detail": "JSON required."}, 415)
                size = request.headers.get("content-length", "")
                if not size.isdigit() or len(size) > 5 or int(size) > 8192:
                    return JSONResponse({"detail": "Request too large."}, 413)
                now = monotonic()
                while window and window[0] <= now - 60:
                    window.popleft()
                if len(window) >= 30:
                    return JSONResponse(
                        {"detail": "Demo busy. Retry in one minute."},
                        429,
                        headers={"Retry-After": "60"},
                    )
                window.append(now)
            cookie = request.cookies.get("__Host-scout", "")
            try:
                owner = UUID(cookie)
            except ValueError:
                owner = uuid4()
            supplied = request.headers.get("x-scout-code", "")
            if supplied and (
                not live or not secrets.compare_digest(supplied.encode(), code.encode())
            ):
                return JSONResponse({"detail": "Invalid live access code."}, 403)
            auth_token = quota.authorized.set(bool(supplied))
            token = session.set(owner)
            try:
                response = await call_next(request)
            finally:
                session.reset(token)
                quota.authorized.reset(auth_token)
            if not secrets.compare_digest(cookie.encode(), str(owner).encode()):
                response.set_cookie(
                    "__Host-scout",
                    str(owner),
                    secure=True,
                    httponly=True,
                    samesite="strict",
                )
            response.headers["Cache-Control"] = "no-store"
        else:
            response = await call_next(request)
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'",
            }
        )
        return response

    app.mount("/", StaticFiles(directory=dist, html=True))
