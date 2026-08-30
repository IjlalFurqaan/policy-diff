import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { summarizeChange } from "@/lib/ai";
import { isLangChainAvailable, summarizeWithLangChain } from "@/lib/ai/langchain";
import { diffDocuments } from "@/lib/crawler/diff";

const BEFORE = [
  "This policy explains what we collect.",
  "We publish a summary of it every year.",
  "We hold data only as long as we need it.",
  "We retain your listening history for 12 months after it is created, after which it is deleted.",
  "Account records are kept while your account is open.",
  "We delete them 90 days after you close it.",
  "Our governing law is Irish law.",
  "Disputes go to the courts of Ireland.",
].join(" ");
const AFTER = BEFORE.replace("12 months", "36 months");

function input() {
  const diff = diffDocuments(BEFORE, AFTER);
  return {
    companyName: "Northwind Sound",
    documentType: "privacy" as const,
    documentTitle: null,
    hunks: diff.hunks,
    changedWords: diff.stats.addedWords + diff.stats.removedWords,
    totalWords: diff.stats.totalWords,
  };
}

const VALID_SUMMARY = {
  headline: "Listening history is now kept for 36 months instead of 12",
  summary: "The retention period for listening history changed from 12 months to 36 months.",
  userImpact: "Your listening history is kept three times longer.",
  severity: 3,
  tags: ["data-retention"],
  confidence: "high",
  provider: "langchain-anthropic",
  model: "claude-opus-4-8",
};

const HEALTHY = { status: "ok", providers: { anthropic: true, openai: false } };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

/** Routes fetch by path so health and summarize can be stubbed separately. */
function stubService(handlers: { health?: () => Response; summarize?: () => Response }) {
  const fetchMock = vi.fn(async (url: string | URL | Request) => {
    const path = new URL(String(url)).pathname;
    if (path === "/health" && handlers.health) return handlers.health();
    if (path === "/summarize" && handlers.summarize) return handlers.summarize();
    throw new TypeError("fetch failed");
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

beforeEach(() => {
  vi.stubEnv("LANGCHAIN_SUMMARIZER_URL", "http://summarizer.test/");
  vi.stubEnv("POLICY_DIFF_FAKE_SUMMARIZER", "");
  vi.stubEnv("ANTHROPIC_API_KEY", "");
  vi.spyOn(console, "warn").mockImplementation(() => {});
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("isLangChainAvailable", () => {
  it("is true only when the service is up with a provider key", async () => {
    stubService({ health: () => json(HEALTHY) });
    expect(await isLangChainAvailable()).toBe(true);

    stubService({ health: () => json({ status: "ok", providers: { anthropic: false, openai: false } }) });
    expect(await isLangChainAvailable()).toBe(false);

    stubService({ health: () => json({ unexpected: true }) });
    expect(await isLangChainAvailable()).toBe(false);

    stubService({});
    expect(await isLangChainAvailable()).toBe(false);
  });
});

describe("summarizeWithLangChain", () => {
  it("posts the camelCase contract and returns a validated result", async () => {
    const fetchMock = stubService({ summarize: () => json(VALID_SUMMARY) });
    const result = await summarizeWithLangChain(input());

    expect(result.provider).toBe("langchain-anthropic");
    expect(result.severity).toBe(3);
    expect(result.tags).toEqual(["data-retention"]);

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://summarizer.test/summarize");
    const body = JSON.parse(String(init.body));
    expect(Object.keys(body).sort()).toEqual(
      ["changedWords", "companyName", "documentTitle", "documentType", "hunks", "totalWords"].sort(),
    );
    expect(body.hunks[0]).toHaveProperty("contextBefore");
  });

  it("rejects a reply outside the contract", async () => {
    stubService({ summarize: () => json({ ...VALID_SUMMARY, severity: 9 }) });
    await expect(summarizeWithLangChain(input())).rejects.toThrow(/invalid summary/);

    stubService({ summarize: () => json({ ...VALID_SUMMARY, tags: ["made-up"] }) });
    await expect(summarizeWithLangChain(input())).rejects.toThrow(/invalid summary/);
  });

  it("surfaces an HTTP error", async () => {
    stubService({ summarize: () => json({ detail: "boom" }, 500) });
    await expect(summarizeWithLangChain(input())).rejects.toThrow(/returned 500/);
  });
});

describe("summarizeChange with SUMMARIZER_BACKEND=langchain", () => {
  beforeEach(() => vi.stubEnv("SUMMARIZER_BACKEND", "langchain"));

  it("uses the service when it is healthy", async () => {
    stubService({ health: () => json(HEALTHY), summarize: () => json(VALID_SUMMARY) });
    const result = await summarizeChange(input());
    expect(result.provider).toBe("langchain-anthropic");
    expect(result.confidence).toBe("high");
  });

  it("behaves as if unselected when the service is down", async () => {
    stubService({});
    const result = await summarizeChange(input());
    expect(result.provider).toBe("heuristic");
    // A clean quantity swap keeps the heuristic's own medium confidence.
    expect(result.confidence).toBe("medium");
  });

  it("forces low confidence once the service call has failed", async () => {
    stubService({ health: () => json(HEALTHY), summarize: () => json({}, 500) });
    const result = await summarizeChange(input());
    expect(result.provider).toBe("heuristic");
    expect(result.confidence).toBe("low");
  });

  it("is ignored when the backend is not selected", async () => {
    vi.stubEnv("SUMMARIZER_BACKEND", "");
    const fetchMock = stubService({ health: () => json(HEALTHY), summarize: () => json(VALID_SUMMARY) });
    const result = await summarizeChange(input());
    expect(result.provider).toBe("heuristic");
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
