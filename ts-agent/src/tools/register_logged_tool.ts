import { z } from "zod";
import { logger, type Logger } from "../lib/logger";
import { registerTool } from "./registry";
import type { DependencyContainer, ToolResult } from "../types/tools";

export interface LoggedToolContext {
  log: Logger;
  startTime: number;
}

export interface LoggedToolOptions<TSchema extends z.ZodType> {
  start?: (input: z.output<TSchema>) => Record<string, unknown>;
  error?: (input: z.output<TSchema>) => Record<string, unknown>;
}

export type LoggedToolCall<TSchema extends z.ZodType> = (
  input: z.output<TSchema>,
  deps: DependencyContainer,
  signal: AbortSignal | undefined,
  context: LoggedToolContext,
) => Promise<ToolResult>;

export function registerLoggedTool<TSchema extends z.ZodType>(
  name: string,
  description: string,
  schema: TSchema,
  call: LoggedToolCall<TSchema>,
  options: LoggedToolOptions<TSchema> = {},
): void {
  const log = logger.child(`tool:${name}`);

  registerTool({
    name,
    description,
    schema,
    dependencies: [],
    execute: async (input, deps, signal) => {
      log.debug("execute_start", options.start?.(input));

      const startTime = Date.now();

      try {
        return await call(input, deps, signal, { log, startTime });
      } catch (err) {
        log.error("execute_failed", {
          ...options.error?.(input),
          duration_ms: Date.now() - startTime,
          error: err instanceof Error ? err.message : String(err),
        });
        throw err;
      }
    },
  });
}
