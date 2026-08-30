"""HTTP contract tests for the FastAPI server, with the LLM chain stubbed out."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import server
from schemas import SummarizeRequest, SummarizeResponse

PAYLOAD = {
    "companyName": "Northwind Sound",
    "documentType": "privacy",
    "documentTitle": None,
    "hunks": [
        {
            "index": 0,
            "removed": "12",
            "added": "36",
            "contextBefore": "We retain your listening history for",
            "contextAfter": "months.",
        }
    ],
    "changedWords": 2,
    "totalWords": 120,
}


@pytest.fixture
def client():
    return TestClient(server.app)


def test_health_reports_configured_providers(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    body = client.get("/health").json()
    assert body == {"status": "ok", "providers": {"anthropic": True, "openai": False}}


def test_summarize_returns_camel_case_contract(client, monkeypatch):
    seen: dict = {}

    async def fake_summarize(request: SummarizeRequest) -> SummarizeResponse:
        seen["request"] = request
        return SummarizeResponse(
            headline="Listening history is now kept for 36 months",
            summary="The retention period changed from 12 to 36 months.",
            userImpact="Your listening history is kept longer.",
            severity=3,
            tags=["data-retention"],
            confidence="high",
            provider="langchain-anthropic",
            model="claude-opus-4-8",
        )

    monkeypatch.setattr(server, "summarize", fake_summarize)
    response = client.post("/summarize", json=PAYLOAD)

    assert response.status_code == 200
    body = response.json()
    assert body["userImpact"] == "Your listening history is kept longer."
    assert "user_impact" not in body
    assert body["provider"] == "langchain-anthropic"
    assert seen["request"].hunks[0].context_before.startswith("We retain")


def test_summarize_without_key_is_503(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    response = client.post("/summarize", json=PAYLOAD)
    assert response.status_code == 503


def test_rejects_malformed_payload(client):
    response = client.post("/summarize", json={**PAYLOAD, "documentType": "cookies"})
    assert response.status_code == 422


def test_response_model_rejects_out_of_contract_values():
    with pytest.raises(ValueError):
        SummarizeResponse(
            headline="h",
            summary="s",
            userImpact="u",
            severity=9,
            tags=["made-up"],
            confidence="sure",
            provider="langchain-anthropic",
        )
