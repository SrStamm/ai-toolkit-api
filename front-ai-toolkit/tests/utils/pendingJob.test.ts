import { describe, expect, it } from "vitest";
import { createPendingJob } from "../../src/utils/pendingJob";

describe("createPendingJob", () => {
  it("creates the URL ingestion job with the default starting message", () => {
    expect(createPendingJob("job-url", "ingestion-ui")).toEqual({
      id: "job-url",
      type: "job",
      source: "ingestion-ui",
      status: "pending",
      progress: 0,
      message: "Iniciando...",
    });
  });

  it("creates the PDF ingestion job with the upload message", () => {
    expect(
      createPendingJob("job-pdf", "ingestion-ui", "Subiendo..."),
    ).toEqual({
      id: "job-pdf",
      type: "job",
      source: "ingestion-ui",
      status: "pending",
      progress: 0,
      message: "Subiendo...",
    });
  });

  it("creates the agent chat job with the starting message", () => {
    expect(createPendingJob("job-agent", "agent-chat")).toEqual({
      id: "job-agent",
      type: "job",
      source: "agent-chat",
      status: "pending",
      progress: 0,
      message: "Iniciando...",
    });
  });
});
