import { describe, expect, it } from "vitest";
import { citationsFromDoneEvent } from "../../src/utils/citations";

describe("citationsFromDoneEvent", () => {
  it("reads citations from the done event metadata", () => {
    const doneEvent = {
      type: "done",
      content: "Answer text",
      sessionId: "session-1",
      metadata: {
        job_id: "job-1",
        citations: ["source-a.pdf", "source-b.pdf"],
      },
    };

    expect(citationsFromDoneEvent(doneEvent)).toEqual([
      "source-a.pdf",
      "source-b.pdf",
    ]);
  });

  it("ignores top-level citations when the done metadata has none", () => {
    const doneEvent = {
      type: "done",
      content: "Answer text",
      citations: ["legacy-source.pdf"],
      metadata: { job_id: "job-2" },
    };

    expect(citationsFromDoneEvent(doneEvent)).toEqual([]);
  });
});
