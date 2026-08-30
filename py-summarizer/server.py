"""FastAPI server exposing the LangChain summarization chain.

Run with:
    uvicorn server:app --port 8100 --reload

The Next.js app calls POST /summarize with the same payload it builds for
the TypeScript summarizer. The response schema is identical, so the two
backends are interchangeable.

Only the Next.js server calls this service — never a browser — so there is no
CORS configuration. Keep it off the public internet.
"""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from chain import summarize
from schemas import SummarizeRequest, SummarizeResponse

# Share the Next.js app's env files; real environment variables win.
_ROOT = os.path.join(os.path.dirname(__file__), "..")
load_dotenv(os.path.join(_ROOT, ".env.local"))
load_dotenv(os.path.join(_ROOT, ".env"))

logger = logging.getLogger("py-summarizer")

app = FastAPI(
    title="Policy Diff — LangChain Summarizer",
    description=(
        "Python microservice that summarizes policy diffs using LangChain. "
        "Provides an alternative backend to the TypeScript Anthropic SDK "
        "integration, adding LangChain orchestration and multi-provider support."
    ),
    version="0.1.0",
)


@app.get("/health")
async def health():
    """Liveness check used by the Next.js app before dispatching."""
    return {
        "status": "ok",
        "providers": {
            "anthropic": bool(os.getenv("ANTHROPIC_API_KEY")),
            "openai": bool(os.getenv("OPENAI_API_KEY")),
        },
    }


@app.post("/summarize", response_model=SummarizeResponse)
async def summarize_endpoint(request: SummarizeRequest):
    """Summarize a policy diff using the LangChain chain.

    Accepts the same payload as the TypeScript summarizer and returns an
    identical response shape, so the Next.js app can switch between them
    without changing any downstream code.
    """
    try:
        return await summarize(request)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("summarization failed")
        raise HTTPException(
            status_code=500,
            detail=f"Summarization failed: {exc}",
        ) from exc
