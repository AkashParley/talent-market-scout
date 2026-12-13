import pytest
from llm import selected, chat


def test_groq_precedence(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("OPENAI_API_KEY", "offline-openai")
    monkeypatch.setenv("GROQ_API_KEY", "offline-groq")
    assert selected() == "groq"
    client = chat()
    assert client.openai_api_key.get_secret_value() == "offline-groq"
    assert client.openai_api_base == "https://api.groq.com/openai/v1"
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert selected() == "openai"
    monkeypatch.delenv("OPENAI_API_KEY")
    assert selected() is None
    with pytest.raises(ValueError):
        chat()
