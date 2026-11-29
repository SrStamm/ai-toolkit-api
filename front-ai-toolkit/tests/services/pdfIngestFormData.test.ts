import { afterEach, describe, expect, it, vi } from "vitest";
import { createPdfIngestFormData } from "@/services/pdfIngestFormData";
import { uploadAndIngestFile } from "@/services/agentServices";

const createFile = (): File =>
  new File(["pdf"], "report.pdf", { type: "application/pdf" });

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("createPdfIngestFormData", () => {
  it("appends file, replaces_source, domain and topic in order", () => {
    const file = createFile();

    const formData = createPdfIngestFormData(file, "legal", "contracts");

    expect([...formData.keys()]).toEqual([
      "file",
      "replaces_source",
      "domain",
      "topic",
    ]);
    expect(formData.get("file")).toBe(file);
    expect(formData.get("replaces_source")).toBe("report.pdf");
    expect(formData.get("domain")).toBe("legal");
    expect(formData.get("topic")).toBe("contracts");
  });

  it("keeps empty domain and topic untouched", () => {
    const formData = createPdfIngestFormData(createFile(), "", "");

    expect(formData.get("domain")).toBe("");
    expect(formData.get("topic")).toBe("");
  });
});

describe("PDF ingest call-site default policy", () => {
  it("agentServices preserves its no-default policy", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ status: "queued", job_id: "job-1" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await uploadAndIngestFile(createFile(), "", "");

    const body = fetchMock.mock.calls[0]?.[1]?.body as FormData;
    expect(body.get("domain")).toBe("");
    expect(body.get("topic")).toBe("");
  });
});
