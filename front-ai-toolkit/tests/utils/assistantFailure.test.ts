import { describe, expect, it } from "vitest";
import type { Message } from "../../src/hooks/useChatStream";
import { applyAssistantFailure } from "../../src/utils/assistantFailure";

const messages: Message[] = [
  {
    id: "user-1",
    role: "user",
    content: "Question",
  },
  {
    id: "assistant-1",
    role: "assistant",
    content: "Partial answer",
    isStreaming: true,
    agentStatus: "generating",
    citations: ["source-a.pdf"],
  },
  {
    id: "assistant-2",
    role: "assistant",
    content: "Other answer",
    isStreaming: true,
    agentStatus: "thinking",
  },
];

describe("applyAssistantFailure", () => {
  it("marks the matching message as failed", () => {
    const result = applyAssistantFailure(
      messages,
      "assistant-1",
      "Error: stream failed",
    );

    expect(result[1]).toEqual({
      id: "assistant-1",
      role: "assistant",
      content: "Error: stream failed",
      isStreaming: false,
      agentStatus: undefined,
      citations: ["source-a.pdf"],
    });
  });

  it("leaves other messages and the input array unchanged", () => {
    const result = applyAssistantFailure(
      messages,
      "assistant-1",
      "Error: stream failed",
    );

    expect(result.filter((msg) => msg.id !== "assistant-1")).toEqual([
      messages[0],
      messages[2],
    ]);
    expect(messages[1]).toMatchObject({
      content: "Partial answer",
      isStreaming: true,
      agentStatus: "generating",
    });
  });

  it("returns every message unchanged when no id matches", () => {
    const result = applyAssistantFailure(messages, "missing", "Error: oops");

    expect(result).toEqual(messages);
  });
});
