import { describe, expect, it } from "vitest";
import {
  RAG_PATHS,
  fromIngestJobResponse,
  fromJobStatusResponse,
  toOriginBaseUrl,
  toWireIngestUrl,
} from "../../src/adapters/rag-contracts";

type IngestUrlInput = Parameters<typeof toWireIngestUrl>[0];

describe("front rag-contracts adapter", () => {
  it("maps a queued job status to pending and renames wire fields", () => {
    expect(
      fromJobStatusResponse({
        job_id: "job-1",
        status: "queued",
        step: "waiting",
      }),
    ).toEqual({
      jobId: "job-1",
      status: "pending",
      progress: null,
      step: "waiting",
      error: undefined,
    });
  });

  it("keeps terminal statuses and maps explicit progress and error", () => {
    expect(
      fromJobStatusResponse({
        job_id: "job-2",
        status: "failed",
        progress: 75,
        step: "indexing",
        error: "boom",
      }),
    ).toEqual({
      jobId: "job-2",
      status: "failed",
      progress: 75,
      step: "indexing",
      error: "boom",
    });

    expect(
      fromJobStatusResponse({
        job_id: "job-3",
        status: "running",
        progress: null,
        step: "embedding",
        error: null,
      }),
    ).toEqual({
      jobId: "job-3",
      status: "running",
      progress: null,
      step: "embedding",
      error: undefined,
    });
  });

  it("turns an ingest job response into a pending view with the wire job id", () => {
    expect(fromIngestJobResponse({ status: "queued", job_id: "job-9" })).toEqual({
      status: "pending",
      jobId: "job-9",
    });
  });

  it("defaults ingest URL domain and topic when absent", () => {
    const input: IngestUrlInput = { url: "https://example.com/doc" };
    expect(toWireIngestUrl(input)).toEqual({
      url: "https://example.com/doc",
      domain: "general",
      topic: "unknown",
    });
  });

  it("preserves explicit ingest URL domain and topic", () => {
    const input: IngestUrlInput = {
      url: "https://example.com/doc",
      domain: "legal",
      topic: "contracts",
    };
    expect(toWireIngestUrl(input)).toEqual({
      url: "https://example.com/doc",
      domain: "legal",
      topic: "contracts",
    });
  });

  it("exposes only the RAG paths used by the frontend services", () => {
    expect(RAG_PATHS).toEqual({
      ingestJob: "/rag/ingest/job",
      ingestFileJob: "/rag/ingest-file/job",
      jobStatus: "/rag/job/{job_id}",
    });
  });

  it("normalizes legacy rag suffixes and trailing slashes from the origin base URL", () => {
    expect(toOriginBaseUrl("https://api.example.com/rag")).toBe(
      "https://api.example.com",
    );
    expect(toOriginBaseUrl("https://api.example.com/rag/")).toBe(
      "https://api.example.com",
    );
    expect(toOriginBaseUrl("https://api.example.com/")).toBe(
      "https://api.example.com",
    );
    expect(toOriginBaseUrl("https://api.example.com")).toBe(
      "https://api.example.com",
    );
  });
});
