import { describe, it, expect } from "vitest";
import { applyGuardrails } from "../../src/router/guardrails";
import { ActionType, type Decision } from "../../src/types/agent";
import { makeToolContext } from "../helpers/tool-context";
import { ToolErrorCodes, type ToolError } from "../../src/types/tools";

function callTool(toolName: string): Decision {
  return { action: ActionType.CALL_TOOL, tool_name: toolName, args: {} };
}

function makeToolError(retryable: boolean): ToolError {
  return {
    toolName: "search",
    code: retryable ? ToolErrorCodes.TIMEOUT : ToolErrorCodes.BAD_REQUEST,
    message: "search failed",
    retryable,
    timestamp: 1700000000000,
  };
}

describe("applyGuardrails", () => {
  it("blocks retrieve_context when context is already present", () => {
    const decision = callTool("retrieve_context");
    const ctx = makeToolContext({ hasContext: true });

    const result = applyGuardrails(decision, ctx);

    expect(result).toEqual({ action: ActionType.FINAL_ANSWER });
  });

  it("does not block retrieve_context when there is no context", () => {
    const decision = callTool("retrieve_context");
    const ctx = makeToolContext({ hasContext: false });

    const result = applyGuardrails(decision, ctx);

    expect(result).toBe(decision);
  });

  it("blocks a tool that equals ctx.lastTool", () => {
    const decision = callTool("list_documents");
    const ctx = makeToolContext({ lastTool: "list_documents" });

    const result = applyGuardrails(decision, ctx);

    expect(result).toEqual({ action: ActionType.FINAL_ANSWER });
  });

  it("passes through a different tool than ctx.lastTool unchanged", () => {
    const decision = callTool("list_documents");
    const ctx = makeToolContext({ lastTool: "get_document_metadata" });

    const result = applyGuardrails(decision, ctx);

    expect(result).toBe(decision);
  });

  it("passes through an ask_user decision unchanged", () => {
    const decision: Decision = { action: ActionType.ASK_USER, message: "Which domain?" };

    const result = applyGuardrails(decision, makeToolContext());

    expect(result).toBe(decision);
  });

  it("passes through a final_answer decision unchanged", () => {
    const decision: Decision = { action: ActionType.FINAL_ANSWER };

    const result = applyGuardrails(decision, makeToolContext());

    expect(result).toBe(decision);
  });

  it("allows retrying the same tool below the retry limit when the error is retryable", () => {
    const decision = callTool("search");
    const ctx = makeToolContext({
      lastTool: "search",
      lastToolError: makeToolError(true),
      failedToolAttempts: { search: 1 },
      maxToolRetries: 2,
    });

    const result = applyGuardrails(decision, ctx);

    expect(result).toBe(decision);
  });

  it("blocks retrying the same tool once the retry limit is reached", () => {
    const decision = callTool("search");
    const ctx = makeToolContext({
      lastTool: "search",
      lastToolError: makeToolError(true),
      failedToolAttempts: { search: 2 },
      maxToolRetries: 2,
    });

    const result = applyGuardrails(decision, ctx);

    expect(result).toEqual({ action: ActionType.FINAL_ANSWER });
  });

  it("blocks retrying the same tool when the last error is not retryable", () => {
    const decision = callTool("search");
    const ctx = makeToolContext({
      lastTool: "search",
      lastToolError: makeToolError(false),
      failedToolAttempts: { search: 0 },
      maxToolRetries: 2,
    });

    const result = applyGuardrails(decision, ctx);

    expect(result).toEqual({ action: ActionType.FINAL_ANSWER });
  });
});
