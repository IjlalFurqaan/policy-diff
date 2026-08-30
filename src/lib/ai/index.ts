import { hasAnthropicKey, summarizeWithClaude } from "./claude";
import { summarizeWithHeuristic } from "./heuristic";
import { isLangChainAvailable, summarizeWithLangChain } from "./langchain";
import type { SummarizeInput } from "./prompt";
import type { SummarizerResult } from "./schema";

export type { SummarizeInput } from "./prompt";
export type { ChangeSummary, SummarizerResult } from "./schema";
export { changeSummarySchema } from "./schema";

export type Summarizer = (input: SummarizeInput) => Promise<SummarizerResult>;

/**
 * Test double for the end-to-end check on a machine with no API key. Produces
 * a deterministic, high-confidence summary so the publish path can be
 * exercised. Refuses to engage in production.
 */
function fakeSummarizerEnabled(): boolean {
  return (
    process.env.POLICY_DIFF_FAKE_SUMMARIZER === "1" &&
    process.env.NODE_ENV !== "production"
  );
}

function fakeSummarize(input: SummarizeInput): SummarizerResult {
  return { ...summarizeWithHeuristic(input), confidence: "high" };
}

/** True when the env explicitly opts into the Python LangChain backend. */
function preferLangChain(): boolean {
  return process.env.SUMMARIZER_BACKEND === "langchain";
}

/**
 * Summarize a policy change.
 *
 * Priority:
 *   1. Fake summarizer (dev only, for the e2e check).
 *   2. LangChain Python backend — when SUMMARIZER_BACKEND=langchain and the
 *      service is reachable with a provider configured.
 *   3. Claude via the Anthropic SDK — the default production path.
 *   4. Offline heuristic classifier — when no API key is configured.
 *
 * A failed model call (LangChain or Claude) falls through rather than aborting
 * the crawl: a change with a weak summary held for review is a better outcome
 * than a change nobody noticed. Once any model call has failed, the heuristic
 * result is forced to low confidence so nothing it produces is published
 * without a human. A service that is simply not running is not a failure —
 * the pipeline behaves exactly as if the backend had not been selected.
 */
export async function summarizeChange(
  input: SummarizeInput,
): Promise<SummarizerResult> {
  if (fakeSummarizerEnabled()) return fakeSummarize(input);

  let modelCallFailed = false;

  if (preferLangChain()) {
    if (await isLangChainAvailable()) {
      try {
        return await summarizeWithLangChain(input);
      } catch (error) {
        console.error("[summarizer] LangChain call failed, falling back:", error);
        modelCallFailed = true;
      }
    } else {
      console.warn("[summarizer] LangChain backend not reachable, falling back");
    }
  }

  if (hasAnthropicKey()) {
    try {
      return await summarizeWithClaude(input);
    } catch (error) {
      console.error("[summarizer] Claude call failed, falling back:", error);
      modelCallFailed = true;
    }
  }

  const fallback = summarizeWithHeuristic(input);
  return modelCallFailed ? { ...fallback, confidence: "low" } : fallback;
}

/** Low-confidence summaries are held for a human instead of published. */
export function shouldPublish(summary: SummarizerResult): boolean {
  return summary.confidence !== "low";
}
