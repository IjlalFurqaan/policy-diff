"""Pydantic models shared across the Python summarizer.

The schemas mirror the TypeScript `ChangeSummary` type so the API boundary
stays identical regardless of which backend produced the result.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Confidence(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class Severity(int, Enum):
    editorial = 1
    minor_clarification = 2
    narrow_change = 3
    broad_change = 4
    fundamental_change = 5


CHANGE_TAGS = [
    "data-retention",
    "third-party-sharing",
    "arbitration",
    "pricing",
    "content-licensing",
    "account-termination",
    "tracking",
    "jurisdiction",
]

ChangeTag = Literal[
    "data-retention",
    "third-party-sharing",
    "arbitration",
    "pricing",
    "content-licensing",
    "account-termination",
    "tracking",
    "jurisdiction",
]


class DiffHunk(BaseModel):
    """A single changed passage with surrounding context."""

    index: int
    removed: str
    added: str
    context_before: str = Field(alias="contextBefore", default="")
    context_after: str = Field(alias="contextAfter", default="")

    model_config = {"populate_by_name": True}


class SummarizeRequest(BaseModel):
    """Payload the Next.js app sends to the Python summarizer."""

    company_name: str = Field(alias="companyName")
    document_type: Literal["tos", "privacy"] = Field(alias="documentType")
    document_title: str | None = Field(None, alias="documentTitle")
    hunks: list[DiffHunk]
    changed_words: int = Field(alias="changedWords")
    total_words: int = Field(alias="totalWords")

    model_config = {"populate_by_name": True}


class ChangeSummary(BaseModel):
    """The structured summary the LLM must produce."""

    headline: str = Field(
        description=(
            "One sentence, under 90 characters, stating what changed. "
            "No company name, no date, no hedging."
        ),
    )
    summary: str = Field(
        description=(
            "Two to four sentences in plain language describing only what the "
            "diff literally says was added, removed or reworded."
        ),
    )
    user_impact: str = Field(
        alias="userImpact",
        description=(
            "One or two sentences on what is now true for a user of the service "
            "that was not true before."
        ),
    )
    severity: Severity = Field(
        description=(
            "1 = editorial only. 2 = minor clarification. "
            "3 = a real but narrow change of obligation. "
            "4 = a broad change to user rights or company powers. "
            "5 = a fundamental change such as new data sharing, lost legal "
            "remedies, or new charges."
        ),
    )
    tags: list[ChangeTag] = Field(
        description="Every category the change touches. Empty if none apply.",
    )
    confidence: Confidence = Field(
        description=(
            "How certain the legal effect of the change is. Use low whenever "
            "the effect is ambiguous or the diff lacks the surrounding text "
            "needed to judge it."
        ),
    )

    model_config = {"populate_by_name": True}


class SummarizeResponse(BaseModel):
    """Full API response wrapping the summary with provider metadata."""

    headline: str
    summary: str
    user_impact: str = Field(alias="userImpact")
    severity: Literal[1, 2, 3, 4, 5]
    tags: list[ChangeTag]
    confidence: Literal["low", "medium", "high"]
    provider: Literal["langchain-anthropic", "langchain-openai"]
    model: str | None = None

    model_config = {"populate_by_name": True}
