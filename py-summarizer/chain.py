"""LangChain summarization chain for policy diffs.

Uses LangChain's `with_structured_output` to enforce the response schema,
matching the TypeScript backend's structured-outputs approach. Supports both
Anthropic (Claude) and OpenAI models — the provider is chosen by which API
key is configured, with Anthropic preferred.
"""

from __future__ import annotations

import os

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable

from prompts import build_user_message, summarize_prompt
from schemas import ChangeSummary, SummarizeRequest, SummarizeResponse


DEFAULT_ANTHROPIC_MODEL = "claude-opus-4-8"  # matches src/lib/ai/claude.ts
DEFAULT_OPENAI_MODEL = "gpt-4o"


def _get_model() -> tuple[BaseChatModel, str, str]:
    """Instantiate the best available LLM.

    Returns the model instance, the provider label reported to the Next.js app
    and the model name.
    """
    if os.getenv("ANTHROPIC_API_KEY"):
        from langchain_anthropic import ChatAnthropic

        model_name = os.getenv("ANTHROPIC_MODEL") or DEFAULT_ANTHROPIC_MODEL
        return (
            ChatAnthropic(model=model_name, max_tokens=4096),
            "langchain-anthropic",
            model_name,
        )

    if os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI

        model_name = os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
        return (
            ChatOpenAI(model=model_name, max_tokens=4096),
            "langchain-openai",
            model_name,
        )

    raise RuntimeError(
        "No LLM API key found. Set ANTHROPIC_API_KEY or OPENAI_API_KEY."
    )


def build_chain() -> tuple[Runnable, str, str]:
    """Build the chain: prompt template → LLM with structured output.

    Returns the chain plus the provider label and model name.
    """
    llm, provider, model_name = _get_model()
    structured_llm = llm.with_structured_output(ChangeSummary)
    return summarize_prompt | structured_llm, provider, model_name


async def summarize(request: SummarizeRequest) -> SummarizeResponse:
    """Run the full summarization pipeline on a diff.

    Builds the user message from the hunks, invokes the LangChain chain,
    and returns a response compatible with the TypeScript API contract.
    """
    chain, provider, model_name = build_chain()

    user_message = build_user_message(
        company_name=request.company_name,
        document_type=request.document_type,
        document_title=request.document_title,
        hunks=[h.model_dump(by_alias=True) for h in request.hunks],
        changed_words=request.changed_words,
        total_words=request.total_words,
    )

    result = await chain.ainvoke({"user_message": user_message})
    if not isinstance(result, ChangeSummary):
        raise ValueError("model returned no parseable structured output")

    return SummarizeResponse(
        headline=result.headline,
        summary=result.summary,
        userImpact=result.user_impact,
        severity=result.severity.value,
        tags=list(result.tags),
        confidence=result.confidence.value,
        provider=provider,
        model=model_name,
    )
