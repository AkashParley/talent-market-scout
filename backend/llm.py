"""Use only the selected provider. Never send credentials across providers."""

import os

import httpx
from langchain_openai import ChatOpenAI

import quota


def selected():
    choice = os.getenv("LLM_PROVIDER", "auto").strip().lower()
    if choice == "auto":
        choice = "groq" if os.getenv("GROQ_API_KEY") else "openai"
    if choice not in ("groq", "openai"):
        raise ValueError("LLM_PROVIDER must be groq, openai or auto")
    return choice if os.getenv(choice.upper() + "_API_KEY") else None


class GroqChat(ChatOpenAI):
    def with_structured_output(self, schema, **kwargs):
        return super().with_structured_output(
            schema, method="json_schema", strict=True, **kwargs
        )


def chat():
    provider = selected()
    if provider == "groq":
        options = {}
        if quota.hosted():
            options = {
                "http_client": httpx.Client(
                    follow_redirects=False,
                    event_hooks={
                        "request": [quota.before_groq],
                        "response": [quota.after_groq],
                    },
                ),
                "max_tokens": 1024,
            }
        return GroqChat(
            model=os.getenv("GROQ_MODEL") or "openai/gpt-oss-20b",
            api_key=os.environ["GROQ_API_KEY"],
            base_url="https://api.groq.com/openai/v1",
            reasoning_effort="low",
            temperature=0,
            timeout=40,
            max_retries=0 if quota.hosted() else 2,
            **options,
        )
    if provider == "openai":
        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL") or "gpt-4o-mini", timeout=25, max_retries=1
        )
    raise ValueError("Missing provider key")
