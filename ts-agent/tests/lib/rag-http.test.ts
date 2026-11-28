import { vi, describe, it, expect, beforeEach, afterEach } from "vitest";

vi.mock("../../src/lib/logger", () => {
  const log = {
    debug: vi.fn(),
    info: vi.fn(),
    warn: vi.fn(),
    error: vi.fn(),
    child: vi.fn(() => log),
  };
  return { logger: log };
});

import { logger } from "../../src/lib/logger";
import { performRagRequest } from "../../src/lib/rag-http";
import { HttpToolError } from "../../src/types/tool-error";

describe("performRagRequest", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.clearAllMocks();
    fetchMock = vi.fn();
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    vi.spyOn(Date, "now").mockReturnValueOnce(1000).mockReturnValue(1050);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("performs the request and returns the response with an elapsed timer", async () => {
    const response = { ok: true, status: 200 } as Response;
    fetchMock.mockResolvedValue(response);
    const init: RequestInit = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: "q" }),
    };

    const result = await performRagRequest("http://rag/search", init, {
      failureEvent: "search_failed",
    });

    expect(fetchMock).toHaveBeenCalledWith("http://rag/search", init);
    expect(result.response).toBe(response);
    expect(result.elapsedMs()).toBe(50);
    expect(logger.error).not.toHaveBeenCalled();
  });

  it("throws HttpToolError with failure fields and duration log when response is not ok", async () => {
    fetchMock.mockResolvedValue({ ok: false, status: 429 } as Response);
    const init: RequestInit = { method: "GET" };

    const error = await performRagRequest(
      "http://rag/documents/metadata?source=a%2Fb",
      init,
      {
        failureEvent: "get_metadata_failed",
        failureFields: { source: "a/b" },
      },
    ).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(HttpToolError);
    if (!(error instanceof HttpToolError)) throw new Error("expected HttpToolError");
    expect(error.status).toBe(429);
    expect(error.code).toBe("RATE_LIMITED");
    expect(error.message).toBe("RAG request failed (429)");
    expect(logger.error).toHaveBeenCalledWith("get_metadata_failed", {
      source: "a/b",
      status: 429,
      duration_ms: 50,
    });
  });
});
