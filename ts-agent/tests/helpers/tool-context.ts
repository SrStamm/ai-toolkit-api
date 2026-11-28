import type { ToolContext } from "../../src/types/agent";

export function makeToolContext(
  overrides: Partial<ToolContext> = {},
): ToolContext {
  return {
    hasContext: false,
    toolExecutionCount: 0,
    citations: [],
    failedToolAttempts: {},
    maxToolRetries: 1,
    ...overrides,
  };
}
