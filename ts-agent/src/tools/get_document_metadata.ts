import { registerLoggedTool } from "./register_logged_tool";
import { httpClient } from "../lib/rag-client";
import { z } from "zod";

registerLoggedTool(
  "get_document_metadata",
  "Obtiene la metadata de un documento específico.",
  z.object({
    source: z.string(),
  }),
  async (input, _deps, signal, { log, startTime }) => {
    const result = await httpClient.getSourceMetadata(input.source, signal);

    log.info("execute_completed", {
      source: input.source,
      duration_ms: Date.now() - startTime,
    });

    return {
      ok: true,
      output: result.output,
      metadata: result.metadata,
    };
  },
  {
    start: (input) => ({ source: input.source }),
    error: (input) => ({ source: input.source }),
  },
);
