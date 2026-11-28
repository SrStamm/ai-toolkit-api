import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Fetch from "@/utils/api";
import {
  getJobStatus,
  ingestFileJob,
  ingestURLJob,
} from "@/services/ragServices";

vi.mock("@/utils/api", () => ({ default: vi.fn() }));

const apiMock = vi.mocked(Fetch);

const okResponse = (payload: unknown): Response =>
  ({ ok: true, json: async () => payload }) as Response;

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ragServices", () => {
  it("getJobStatus calls the templated path and maps the wire status", async () => {
    apiMock.mockResolvedValueOnce({
      job_id: "job-1",
      status: "queued",
      step: "queued",
    });

    await expect(getJobStatus("job-1")).resolves.toEqual({
      jobId: "job-1",
      status: "pending",
      progress: null,
      step: "queued",
      error: undefined,
    });
    expect(apiMock).toHaveBeenCalledWith({
      path: "/rag/job/job-1",
      method: "GET",
    });
  });

  it("ingestURLJob posts defaulted wire fields and maps the response", async () => {
    apiMock.mockResolvedValueOnce({ status: "queued", job_id: "job-2" });

    await expect(
      ingestURLJob({ url: "https://example.com/doc" }),
    ).resolves.toEqual({ status: "pending", jobId: "job-2" });
    expect(apiMock).toHaveBeenCalledWith({
      path: "/rag/ingest/job",
      method: "POST",
      body: {
        url: "https://example.com/doc",
        domain: "general",
        topic: "unknown",
      },
    });
  });

  it("ingestURLJob keeps explicit domain and topic values", async () => {
    apiMock.mockResolvedValueOnce({ status: "queued", job_id: "job-3" });

    await ingestURLJob({
      url: "https://example.com/doc",
      domain: "legal",
      topic: "contracts",
    });

    expect(apiMock).toHaveBeenCalledWith({
      path: "/rag/ingest/job",
      method: "POST",
      body: {
        url: "https://example.com/doc",
        domain: "legal",
        topic: "contracts",
      },
    });
  });

  it("ingestFileJob posts the FormData and maps the response", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      okResponse({ status: "queued", job_id: "job-4" }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["data"], "doc.pdf", { type: "application/pdf" });
    const formData = new FormData();
    formData.append("file", file);
    formData.append("domain", "legal");

    await expect(ingestFileJob(formData)).resolves.toEqual({
      status: "pending",
      jobId: "job-4",
    });
    expect(fetchMock).toHaveBeenCalledWith("/rag/ingest-file/job", {
      method: "POST",
      body: formData,
    });

    const body = fetchMock.mock.calls[0]?.[1]?.body as FormData;
    expect(body.get("file")).toEqual(file);
    expect(body.get("domain")).toBe("legal");
  });

  it("ingestFileJob throws on a failed upload response", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce({ ok: false, status: 500 }),
    );

    await expect(ingestFileJob(new FormData())).rejects.toThrow(
      "Ingest File Job failed: 500",
    );
  });
});
