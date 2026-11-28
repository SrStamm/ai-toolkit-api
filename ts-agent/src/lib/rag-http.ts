import { HttpToolError, toCodeError } from "../types/tool-error";
import { logger } from "./logger";

const log = logger.child("rag-client");

export interface RagRequestContext {
  failureEvent: string;
  failureFields?: Record<string, unknown>;
}

export interface RagRequestResult {
  response: Response;
  elapsedMs: () => number;
}

export async function performRagRequest(
  url: string,
  init: RequestInit,
  context: RagRequestContext,
): Promise<RagRequestResult> {
  const startTime = Date.now();
  const response = await fetch(url, init);
  const elapsedMs = (): number => Date.now() - startTime;

  if (!response.ok) {
    const code = toCodeError(response);
    log.error(context.failureEvent, {
      ...(context.failureFields ?? {}),
      status: response.status,
      duration_ms: elapsedMs(),
    });
    throw new HttpToolError(
      response.status,
      code,
      `RAG request failed (${response.status})`,
    );
  }

  return { response, elapsedMs };
}
