"""Unit tests for the Python summarization chain.

Tests the prompt building and schema validation without calling an LLM.
"""

from __future__ import annotations

import pytest

from prompts import MAX_HUNK_CHARS, MAX_HUNKS, build_user_message
from schemas import (
    CHANGE_TAGS,
    ChangeSummary,
    Confidence,
    DiffHunk,
    Severity,
    SummarizeRequest,
)


def _make_hunk(index: int = 0, removed: str = "old", added: str = "new") -> dict:
    return {
        "index": index,
        "removed": removed,
        "added": added,
        "contextBefore": "Before this.",
        "contextAfter": "After this.",
    }


class TestBuildUserMessage:
    def test_basic_structure(self):
        msg = build_user_message(
            company_name="Acme",
            document_type="tos",
            document_title=None,
            hunks=[_make_hunk()],
            changed_words=10,
            total_words=1000,
        )
        assert "Acme" in msg
        assert "Terms of Service" in msg
        assert "<removed>old</removed>" in msg
        assert "<added>new</added>" in msg
        assert "10 of roughly 1000 words" in msg

    def test_privacy_label(self):
        msg = build_user_message(
            company_name="Acme",
            document_type="privacy",
            document_title="Our Privacy",
            hunks=[_make_hunk()],
            changed_words=5,
            total_words=500,
        )
        assert "Privacy Policy" in msg
        assert '"Our Privacy"' in msg

    def test_truncates_long_hunks(self):
        long_text = "x" * (MAX_HUNK_CHARS + 500)
        msg = build_user_message(
            company_name="Test",
            document_type="tos",
            document_title=None,
            hunks=[_make_hunk(removed=long_text)],
            changed_words=1,
            total_words=100,
        )
        assert "… [truncated]" in msg

    def test_limits_hunk_count(self):
        hunks = [_make_hunk(index=i) for i in range(MAX_HUNKS + 10)]
        msg = build_user_message(
            company_name="Test",
            document_type="tos",
            document_title=None,
            hunks=hunks,
            changed_words=50,
            total_words=1000,
        )
        assert "10 further changed passage(s) were omitted" in msg

    def test_includes_available_tags(self):
        msg = build_user_message(
            company_name="Test",
            document_type="tos",
            document_title=None,
            hunks=[_make_hunk()],
            changed_words=1,
            total_words=100,
        )
        for tag in CHANGE_TAGS:
            assert tag in msg


class TestSchemas:
    def test_change_summary_valid(self):
        summary = ChangeSummary(
            headline="Data retention period extended to 5 years",
            summary="The policy now states data is retained for 5 years.",
            userImpact="Your data is kept longer than before.",
            severity=Severity.narrow_change,
            tags=["data-retention"],
            confidence=Confidence.high,
        )
        assert summary.severity == 3
        assert summary.confidence == Confidence.high

    def test_change_summary_empty_tags(self):
        summary = ChangeSummary(
            headline="Minor editorial change",
            summary="A word was reworded.",
            userImpact="No practical effect.",
            severity=Severity.editorial,
            tags=[],
            confidence=Confidence.medium,
        )
        assert summary.tags == []

    def test_diff_hunk_alias(self):
        hunk = DiffHunk(
            index=0,
            removed="old",
            added="new",
            contextBefore="before",
            contextAfter="after",
        )
        assert hunk.context_before == "before"
        assert hunk.context_after == "after"

    def test_summarize_request_alias(self):
        req = SummarizeRequest(
            companyName="TestCorp",
            documentType="privacy",
            documentTitle=None,
            hunks=[],
            changedWords=5,
            totalWords=500,
        )
        assert req.company_name == "TestCorp"
        assert req.document_type == "privacy"
