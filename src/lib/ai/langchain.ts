import * as z from "zod/v4";

import type { SummarizeInput } from "./prompt";
import {
  SUMMARIZER_PROVIDERS,
  changeSummarySchema,
  type SummarizerResult,
} from "./schema";

/**
 * Client for the Python LangChain summarizer microservice (py-summarizer/).
 *
 * The service runs FastAPI and exposes `POST /summarize` with the same
 * input/output contract as the TypeScript Claude integration, so the pipeline
 * can switch between the two without any downstream change.
 *
 * The response crosses a process boundary, so it is validated against the same
 * schema the Anthropic path enforces through structured outputs — a malformed
 * reply is a failed call, never a published headline.
 */

export const DEFAULT_LANGCHAIN_URL = "http://localhost:8100";

const HEALTH_TIMEOUT_MS = 2_000;
const SUMMARIZE_TIMEOUT_MS = 60_000;

export class LangChainSummarizerError extends Error {}

/** Read per call so env loaded after import (scripts, tests) is honoured. */
function baseUrl(): string {
  const url = process.env.LANGCHAIN_SUMMARIZER_URL || DEFAULT_LANGCHAIN_URL;
  return url.replace(/\/+$/, "");
}

const healthSchema = z.object({
  status: z.literal("ok"),
  providers: z.object({ anthropic: z.boolean(), openai: z.boolean() }),
});

const responseSchema = changeSummarySchema.extend({
  provider: z.enum(SUMMARIZER_PROVIDERS),
  model: z.string().nullish(),
});

/** True when the service answers and has at least one provider key. */
export async function isLangChainAvailable(): Promise<boolean> {
  try {
    const response = await fetch(`${baseUrl()}/health`, {
      signal: AbortSignal.timeout(HEALTH_TIMEOUT_MS),
    });
    if (!response.ok) return false;
    const parsed = healthSchema.safeParse(await response.json());
    return (
      parsed.success &&
      (parsed.data.providers.anthropic || parsed.data.providers.openai)
    );
  } catch {
    return false;
  }
}

export async function summarizeWithLangChain(
  input: SummarizeInput,
): Promise<SummarizerResult> {
  const response = await fetch(`${baseUrl()}/summarize`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    signal: AbortSignal.timeout(SUMMARIZE_TIMEOUT_MS),
    body: JSON.stringify({
      companyName: input.companyName,
      documentType: input.documentType,
      documentTitle: input.documentTitle ?? null,
      hunks: input.hunks,
      changedWords: input.changedWords,
      totalWords: input.totalWords,
    }),
  });

  if (!response.ok) {
    const text = await response.text().catch(() => "");
    throw new LangChainSummarizerError(
      `LangChain summarizer returned ${response.status}: ${text.slice(0, 500)}`,
    );
  }

  const parsed = responseSchema.safeParse(await response.json());
  if (!parsed.success) {
    throw new LangChainSummarizerError(
      `LangChain summarizer returned an invalid summary: ${parsed.error.message}`,
    );
  }

  const { model, ...summary } = parsed.data;
  return { ...summary, model: model ?? undefined };
}
